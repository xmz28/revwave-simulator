from __future__ import annotations

import math
import threading
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from config import EngineConfig
from vehicle_presets import DEFAULT_PRESET, PRESETS, VehiclePreset


@dataclass
class EngineTelemetry:
    rear_wheel_rpm: float = 0.0
    bus_current: float = 0.0
    virtual_engine_rpm: float = 1200.0
    engine_load: float = 0.0
    weights: tuple[float, ...] = (1.0, 0.0, 0.0, 0.0, 0.0)


def _read_wav_mono(path: Path, target_rate: int) -> np.ndarray:
    with wave.open(str(path), "rb") as wav:
        channels, width, rate, frames = (
            wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getnframes()
        )
        raw = wav.readframes(frames)
    if width == 1:
        data = (np.frombuffer(raw, np.uint8).astype(np.float32) - 128.0) / 128.0
    elif width == 2:
        data = np.frombuffer(raw, "<i2").astype(np.float32) / 32768.0
    elif width == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3)
        values = b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16)
        values = (values ^ 0x800000) - 0x800000
        data = values.astype(np.float32) / 8388608.0
    elif width == 4:
        data = np.frombuffer(raw, "<i4").astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"不支持的 WAV 位深: {width * 8} bit")
    data = data.reshape(-1, channels).mean(axis=1)
    if rate != target_rate:
        count = max(2, round(len(data) * target_rate / rate))
        data = np.interp(np.linspace(0, len(data), count, endpoint=False), np.arange(len(data)), data).astype(np.float32)
    data -= float(np.mean(data))
    peak = float(np.max(np.abs(data))) or 1.0
    data = data / peak * 0.82
    # 把尾部逐渐变成开头的后续波形；随后丢弃开头重叠区，循环边界连续。
    fade = min(len(data) // 4, max(16, int(target_rate * 0.025)))
    t = np.linspace(0.0, 1.0, fade, dtype=np.float32)
    data[-fade:] = data[-fade:] * (1.0 - t) + data[:fade] * t
    return np.ascontiguousarray(data[fade:], dtype=np.float32)


def _synth_loop(base_rpm: float, sample_rate: int, preset: VehiclePreset, layer_index: int) -> np.ndarray:
    """Generate a deliberately imperfect V8-like loop, not a musical oscillator."""
    firing_hz = base_rpm / 60.0 * preset.firings_per_revolution
    pattern = max(1, preset.cylinders)
    firing_count = max(pattern * 6, pattern * round(firing_hz * 1.6 / pattern))
    n = max(2048, round(firing_count / firing_hz * sample_rate))
    preset_seed = sum((i + 1) * ord(ch) for i, ch in enumerate(preset.key))
    rng = np.random.default_rng(7300 + preset_seed + layer_index * 97)

    # Uneven cylinder strengths and tiny timing errors break the siren-like periodicity.
    impulses = np.zeros(n, dtype=np.float64)
    cylinder_gain = rng.uniform(1.0 - preset.roughness, 1.0 + preset.roughness, pattern)
    step = n / firing_count
    for k in range(firing_count):
        jitter = rng.normal(0.0, step * preset.roughness * 0.34)
        idx = int((k * step + jitter) % n)
        cycle_wander = 1.0 + preset.roughness * 0.55 * math.sin(2.0 * math.pi * k / firing_count * 3.0)
        impulses[idx] += cylinder_gain[k % pattern] * cycle_wander * rng.uniform(0.96, 1.04)

    # Short pressure crack followed by two exhaust/body resonances.
    kernel_len = min(n // 3, int(sample_rate * 0.085))
    kt = np.arange(kernel_len, dtype=np.float64) / sample_rate
    body_hz = preset.exhaust_resonance_hz * (1.0 + layer_index * 0.025)
    crack = np.exp(-kt * (58.0 + 38.0 * preset.combustion_sharpness))
    body = np.exp(-kt * preset.resonance_decay) * np.sin(2.0 * np.pi * body_hz * kt + 0.35)
    exhaust = np.exp(-kt * preset.resonance_decay * 0.67) * np.sin(2.0 * np.pi * body_hz * 2.27 * kt)
    kernel = preset.combustion_sharpness * crack + preset.bass * 0.56 * body + preset.brightness * 0.21 * exhaust
    out = np.convolve(np.r_[impulses, impulses], kernel, mode="full")[n:n + n]

    # Periodic, spectrally-shaped mechanical texture (no seam and no white hiss).
    bins = np.fft.rfftfreq(n, 1.0 / sample_rate)
    spectrum = rng.normal(size=len(bins)) + 1j * rng.normal(size=len(bins))
    cutoff = 760.0 + preset.brightness * 1_350.0 + layer_index * 180.0
    band = (bins / 90.0) / (1.0 + (bins / cutoff) ** 2)
    band[bins < 35.0] = 0.0
    texture = np.fft.irfft(spectrum * band, n=n)
    texture /= np.max(np.abs(texture)) or 1.0
    out += texture * (0.07 + preset.roughness * 0.38 + layer_index * 0.008)
    out -= out.mean()
    peak = np.percentile(np.abs(out), 99.5) or 1.0
    return (0.74 * np.tanh(out / peak)).astype(np.float32)


class EngineSoundEngine:
    def __init__(self, config: EngineConfig, assets_dir: Path):
        self.config = config
        self.assets_dir = assets_dir
        self._lock = threading.RLock()
        self.layers: list[np.ndarray] = []
        self.layer_sources: list[str] = []
        self.positions = np.zeros(len(config.layer_names), dtype=np.float64)
        self.telemetry = EngineTelemetry(virtual_engine_rpm=config.idle_rpm)
        self._target_wheel_rpm = 0.0
        self._target_current = 0.0
        self._target_engine_rpm: float | None = None
        self._shift_clutch = 1.0
        self._low_history = np.zeros(31, dtype=np.float32)
        self._mechanical_phase = 0.0
        self._last_output_sample = 0.0
        self._transition_remaining = 0
        self.current_preset = PRESETS[DEFAULT_PRESET]
        self.apply_preset(config.vehicle_preset, initial=True)

    @property
    def preset_description(self) -> str:
        return self.current_preset.description

    def apply_preset(self, preset_key: str, initial: bool = False) -> None:
        preset = PRESETS.get(preset_key, PRESETS[DEFAULT_PRESET])
        new_layers: list[np.ndarray] = []
        new_sources: list[str] = []
        preset_dir = self.assets_dir / preset.key
        for i, (name, rpm) in enumerate(zip(self.config.layer_names, preset.layer_rpms)):
            path = preset_dir / f"{name}.wav"
            legacy = self.assets_dir / f"{name}.wav"
            if path.exists():
                new_layers.append(_read_wav_mono(path, self.config.sample_rate))
                new_sources.append(f"{name}: {preset.key}/{path.name}")
            elif preset.key == DEFAULT_PRESET and legacy.exists():
                new_layers.append(_read_wav_mono(legacy, self.config.sample_rate))
                new_sources.append(f"{name}: {legacy.name}")
            else:
                new_layers.append(_synth_loop(rpm, self.config.sample_rate, preset, i))
                new_sources.append(f"{name}: {preset.display_name}合成")

        with self._lock:
            self.current_preset = preset
            self.config.vehicle_preset = preset.key
            self.config.idle_rpm = preset.idle_rpm
            self.config.max_rpm = preset.max_rpm
            self.config.gear_ratio = preset.gear_ratio
            self.config.layer_base_rpms = preset.layer_rpms
            self.config.distortion_amount = preset.distortion
            self.config.mechanical_noise = preset.mechanical
            self.config.low_frequency_thickness = min(0.62, 0.16 * preset.bass + 0.08)
            self.layers = new_layers
            self.layer_sources = new_sources
            self.positions = np.zeros(len(new_layers), dtype=np.float64)
            current = preset.idle_rpm if initial else float(np.clip(self.telemetry.virtual_engine_rpm, preset.idle_rpm, preset.max_rpm))
            self.telemetry = EngineTelemetry(0.0, 0.0, current, 0.0, tuple([1.0] + [0.0] * (len(new_layers) - 1)))
            self._target_wheel_rpm = 0.0
            self._target_current = 0.0
            self._target_engine_rpm = preset.idle_rpm
            self._shift_clutch = 1.0
            self._low_history.fill(0.0)
            self._transition_remaining = 0 if initial else int(self.config.sample_rate * 0.06)

    def set_inputs(self, rear_wheel_rpm: float, bus_current: float,
                   target_engine_rpm: float | None = None, shift_clutch: float = 1.0) -> None:
        with self._lock:
            self._target_wheel_rpm = float(np.clip(rear_wheel_rpm, 0.0, 10_000.0))
            self._target_current = float(np.clip(bus_current, 0.0, self.config.max_current))
            self._target_engine_rpm = None if target_engine_rpm is None else float(
                np.clip(target_engine_rpm, self.config.idle_rpm, self.config.max_rpm)
            )
            self._shift_clutch = float(np.clip(shift_clutch, 0.0, 1.0))

    def _weights(self, rpm: float) -> np.ndarray:
        bases = self.config.layer_base_rpms
        w = np.zeros(len(bases), dtype=np.float32)
        if rpm <= bases[0]:
            w[0] = 1.0
        elif rpm >= bases[-1]:
            w[-1] = 1.0
        else:
            for i in range(len(bases) - 1):
                if bases[i] <= rpm < bases[i + 1]:
                    x = (rpm - bases[i]) / (bases[i + 1] - bases[i])
                    w[i], w[i + 1] = 1.0 - x, x
                    break
        return w

    def render(self, frames: int) -> np.ndarray:
        with self._lock:
            return self._render_locked(frames)

    def _render_locked(self, frames: int) -> np.ndarray:
        c = self.config
        dt = frames / c.sample_rate
        if self._target_engine_rpm is None:
            desired_rpm = np.clip(c.idle_rpm + self._target_wheel_rpm * c.gear_ratio, c.idle_rpm, c.max_rpm)
        else:
            desired_rpm = self._target_engine_rpm
        old_rpm = self.telemetry.virtual_engine_rpm
        smoothing = c.rise_smoothing if desired_rpm > old_rpm else c.fall_smoothing
        if self._shift_clutch < 0.98:
            smoothing = max(smoothing, 11.0)
        rpm = old_rpm + (desired_rpm - old_rpm) * (1.0 - math.exp(-smoothing * dt))
        load = self._target_current / c.max_current
        weights = self._weights(rpm)
        indices = np.arange(frames, dtype=np.float64)
        mix = np.zeros(frames, dtype=np.float32)
        for i, (sample, base_rpm) in enumerate(zip(self.layers, c.layer_base_rpms)):
            speed = np.clip(rpm / base_rpm, 0.35, 2.5)
            pos = (self.positions[i] + indices * speed) % len(sample)
            lo = pos.astype(np.int64)
            frac = (pos - lo).astype(np.float32)
            played = sample[lo] * (1.0 - frac) + sample[(lo + 1) % len(sample)] * frac
            mix += played * weights[i]
            self.positions[i] = (self.positions[i] + frames * speed) % len(sample)

        # Add body from the sound itself instead of adding a tonal sine oscillator.
        joined = np.concatenate((self._low_history, mix))
        cumulative = np.cumsum(np.r_[0.0, joined], dtype=np.float64)
        low = ((cumulative[32:] - cumulative[:-32]) / 32.0).astype(np.float32)
        self._low_history = joined[-31:].copy()
        mix += low * c.low_frequency_thickness * (0.35 + 0.65 * load)

        # A little deterministic valve/gear texture follows RPM but is not pitched music.
        noise_step = 0.37 + rpm / c.max_rpm * 0.9
        noise_pos = self._mechanical_phase + indices * noise_step
        mechanical = np.sin(noise_pos * 1.731) * np.sin(noise_pos * 0.117)
        mix += mechanical.astype(np.float32) * c.mechanical_noise * (0.08 + 0.22 * load)
        self._mechanical_phase = float((self._mechanical_phase + frames * noise_step) % (2.0 * np.pi * 1000.0))

        drive = 1.0 + c.distortion_amount * load
        shaped = np.tanh(mix * drive) / np.tanh(drive)
        volume = c.master_volume * (0.42 + 0.58 * load)
        output = np.clip(shaped * volume, -0.98, 0.98).astype(np.float32)
        if self._transition_remaining > 0:
            count = min(frames, self._transition_remaining)
            done = int(c.sample_rate * 0.06) - self._transition_remaining
            alpha = (done + np.arange(count, dtype=np.float32)) / max(1, int(c.sample_rate * 0.06))
            output[:count] = self._last_output_sample * (1.0 - alpha) + output[:count] * alpha
            self._transition_remaining -= count
        self._last_output_sample = float(output[-1]) if len(output) else self._last_output_sample
        self.telemetry = EngineTelemetry(
            self._target_wheel_rpm, self._target_current, float(rpm), float(load), tuple(float(x) for x in weights)
        )
        return output
