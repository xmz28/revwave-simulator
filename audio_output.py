from __future__ import annotations

import re
import threading
from dataclasses import dataclass

import sounddevice as sd

from config import EngineConfig
from engine_sound_engine import EngineSoundEngine

try:
    from pycaw.pycaw import AudioUtilities
except Exception:  # UI still works; automatic Windows endpoint detection is optional.
    AudioUtilities = None


@dataclass(frozen=True)
class AudioDeviceInfo:
    index: int
    label: str
    name: str
    host_api: str


class AudioOutput:
    def __init__(self, engine: EngineSoundEngine, config: EngineConfig):
        self.engine = engine
        self.config = config
        self.stream = None
        self.running = False
        self.follow_system_default = True
        self.selected_device: int | None = None
        self.current_device_name = ""
        self.system_endpoint_name = ""
        self.last_status = ""
        self._lock = threading.RLock()

    def _callback(self, outdata, frames, time_info, status) -> None:
        if status:
            self.last_status = str(status)
        outdata[:, 0] = self.engine.render(frames)

    @staticmethod
    def _normalise_name(name: str) -> str:
        name = name.lower().replace("扬声器", "").replace("speakers", "")
        return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", name)

    def get_system_default_name(self) -> str:
        if AudioUtilities is None:
            return ""
        try:
            device = AudioUtilities.GetSpeakers()
            return str(device.FriendlyName or "") if device else ""
        except Exception:
            return ""

    def list_output_devices(self) -> list[AudioDeviceInfo]:
        devices = sd.query_devices()
        host_apis = sd.query_hostapis()
        result = []
        for index, device in enumerate(devices):
            if int(device["max_output_channels"]) < 1:
                continue
            try:
                sd.check_output_settings(device=index, channels=1, dtype="float32", samplerate=self.config.sample_rate)
            except Exception:
                continue
            host_name = str(host_apis[int(device["hostapi"])]["name"])
            name = str(device["name"])
            result.append(AudioDeviceInfo(index, f"{name}  ·  {host_name}", name, host_name))
        return result

    def _resolve_system_default(self) -> int | None:
        endpoint = self.get_system_default_name()
        self.system_endpoint_name = endpoint
        devices = self.list_output_devices()
        if endpoint:
            target = self._normalise_name(endpoint)
            matches = [d for d in devices if target in self._normalise_name(d.name) or self._normalise_name(d.name) in target]
            if matches:
                # DirectSound/MME commonly accept 44.1 kHz in shared mode. Some WASAPI
                # endpoints expose only their 48 kHz mix rate and are filtered above.
                preference = {"windows directsound": 0, "mme": 1, "windows wasapi": 2, "windows wdm-ks": 3}
                matches.sort(key=lambda d: preference.get(d.host_api.lower(), 9))
                return matches[0].index
        try:
            fallback = int(sd.default.device[1])
            return fallback if fallback >= 0 else None
        except Exception:
            return None

    def _dispose_stream(self) -> None:
        if self.stream is not None:
            try:
                if self.running:
                    self.stream.stop()
            finally:
                self.stream.close()
                self.stream = None
                self.running = False

    def _create_stream(self) -> None:
        device = self._resolve_system_default() if self.follow_system_default else self.selected_device
        if device is None:
            raise RuntimeError("没有找到可用的音频输出设备")
        self.selected_device = device
        info = sd.query_devices(device)
        self.current_device_name = str(info["name"])
        self.stream = sd.OutputStream(
            samplerate=self.config.sample_rate,
            blocksize=self.config.block_size,
            device=device,
            channels=1,
            dtype="float32",
            latency="low",
            callback=self._callback,
        )

    def start(self) -> None:
        with self._lock:
            if self.running:
                return
            if self.stream is None:
                self._create_stream()
            self.stream.start()
            self.running = True

    def stop(self) -> None:
        with self._lock:
            if self.running and self.stream is not None:
                self.stream.stop()
                self.running = False

    def select_device(self, device_index: int | None, follow_system: bool) -> None:
        with self._lock:
            was_running = self.running
            self._dispose_stream()
            self.follow_system_default = follow_system
            self.selected_device = device_index
            if was_running:
                self.start()

    def refresh_and_reopen(self) -> None:
        """Refresh PortAudio's cached Windows endpoints, preserving play state."""
        with self._lock:
            was_running = self.running
            self._dispose_stream()
            sd._terminate()
            sd._initialize()
            if was_running:
                self.start()

    def poll_system_default(self) -> bool:
        """Return True after moving playback to a newly selected Windows endpoint."""
        if not self.follow_system_default:
            return False
        endpoint = self.get_system_default_name()
        if not endpoint or endpoint == self.system_endpoint_name:
            return False
        self.refresh_and_reopen()
        return True

    def close(self) -> None:
        with self._lock:
            self._dispose_stream()
