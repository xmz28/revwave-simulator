from __future__ import annotations

import math
from dataclasses import dataclass

from config import EngineConfig
from input_xbox import DriverControls


@dataclass(frozen=True)
class DrivetrainState:
    wheel_rpm: float
    speed_kmh: float
    target_engine_rpm: float
    bus_current: float
    throttle: float
    brake: float
    gear: int
    automatic: bool
    shifting: bool
    clutch: float


class TransmissionController:
    """Small, tunable automatic transmission and longitudinal vehicle model."""

    def __init__(self, config: EngineConfig):
        self.config = config
        self.automatic = config.automatic_transmission
        self.gear = 1
        self.wheel_rpm = 0.0
        self._shift_time = 0.0
        self._cooldown = 0.0
        self._shift_from_rpm = config.idle_rpm
        self._shift_to_rpm = config.idle_rpm

    @property
    def final_drive(self) -> float:
        return self.config.gear_ratio / self.config.gear_ratios[0]

    def overall_ratio(self, gear: int | None = None) -> float:
        selected = self.gear if gear is None else gear
        return self.config.gear_ratios[selected - 1] * self.final_drive

    def reset(self) -> None:
        self.gear = 1
        self.wheel_rpm = 0.0
        self._shift_time = self._cooldown = 0.0
        self._shift_from_rpm = self._shift_to_rpm = self.config.idle_rpm

    def set_automatic(self, enabled: bool) -> None:
        self.automatic = bool(enabled)
        self.config.automatic_transmission = self.automatic
        if not self.automatic:
            self.gear = 1
            self._shift_time = 0.0

    def request_shift(self, direction: int) -> None:
        if self.automatic or self._shift_time > 0.0 or self._cooldown > 0.0:
            return
        self._begin_shift(self.gear + (1 if direction > 0 else -1))

    def _begin_shift(self, new_gear: int) -> None:
        new_gear = max(1, min(len(self.config.gear_ratios), new_gear))
        if new_gear == self.gear:
            return
        self._shift_from_rpm = max(self.config.idle_rpm, self.wheel_rpm * self.overall_ratio())
        self.gear = new_gear
        self._shift_to_rpm = max(self.config.idle_rpm, self.wheel_rpm * self.overall_ratio())
        self._shift_time = self.config.shift_duration
        self._cooldown = self.config.shift_cooldown

    def _auto_shift(self, throttle: float, brake: float, engine_rpm: float) -> None:
        if not self.automatic or self._shift_time > 0.0 or self._cooldown > 0.0:
            return
        max_rpm = self.config.max_rpm
        up_fraction = self.config.upshift_rpm_low + (self.config.upshift_rpm_high - self.config.upshift_rpm_low) * throttle
        if self.gear < len(self.config.gear_ratios) and engine_rpm > max_rpm * up_fraction:
            self._begin_shift(self.gear + 1)
            return
        down_limit = max(self.config.idle_rpm * 1.35, max_rpm * self.config.downshift_rpm)
        if self.gear > 1 and (engine_rpm < down_limit or (brake > 0.45 and engine_rpm < max_rpm * 0.48)):
            self._begin_shift(self.gear - 1)

    def update(self, controls: DriverControls, dt: float) -> DrivetrainState:
        dt = max(0.0, min(dt, 0.1))
        throttle = max(0.0, min(1.0, controls.throttle))
        brake = max(0.0, min(1.0, controls.brake))
        if not self.automatic:
            if controls.shift_up:
                self.request_shift(1)
            if controls.shift_down:
                self.request_shift(-1)

        self._cooldown = max(0.0, self._cooldown - dt)
        engine_before = max(self.config.idle_rpm, self.wheel_rpm * self.overall_ratio())
        self._auto_shift(throttle, brake, engine_before)

        if self._shift_time > 0.0:
            self._shift_time = max(0.0, self._shift_time - dt)
            progress = 1.0 - self._shift_time / max(0.01, self.config.shift_duration)
            # Clutch opens in the middle and re-engages near the end.
            clutch = max(0.08, abs(progress * 2.0 - 1.0))
            target_engine = self._shift_from_rpm + (self._shift_to_rpm - self._shift_from_rpm) * progress
        else:
            clutch = 1.0
            target_engine = max(self.config.idle_rpm, self.wheel_rpm * self.overall_ratio())

        # More wheel torque in low gears; drag grows gently with road speed.
        ratio_factor = self.overall_ratio() / max(0.01, self.config.gear_ratio)
        drive_accel = throttle * (285.0 + 255.0 * ratio_factor) * clutch
        rolling_drag = 13.0 + self.wheel_rpm * 0.018
        engine_brake = (1.0 - throttle) * (16.0 + 34.0 * ratio_factor)
        brake_decel = brake * self.config.brake_strength * 920.0
        acceleration = drive_accel - rolling_drag - engine_brake - brake_decel
        if self.wheel_rpm <= 0.0 and acceleration < 0.0:
            acceleration = 0.0
        self.wheel_rpm = max(0.0, self.wheel_rpm + acceleration * dt)

        max_wheel = self.config.max_rpm / max(0.01, self.overall_ratio(len(self.config.gear_ratios)))
        self.wheel_rpm = min(self.wheel_rpm, max_wheel * 1.05)
        if self._shift_time <= 0.0:
            target_engine = max(self.config.idle_rpm, self.wheel_rpm * self.overall_ratio())
        target_engine = min(self.config.max_rpm, target_engine)
        effective_current = throttle * self.config.max_current * (0.18 + 0.82 * clutch)
        # Display-scale wheel model: top gear/redline is roughly 200 km/h.
        speed_kmh = self.wheel_rpm * 0.050
        return DrivetrainState(
            self.wheel_rpm, speed_kmh, target_engine, effective_current, throttle, brake,
            self.gear, self.automatic, self._shift_time > 0.0, clutch,
        )
