from __future__ import annotations

from dataclasses import dataclass

import pygame

from config import EngineConfig


@dataclass(frozen=True)
class DriverControls:
    throttle: float = 0.0
    brake: float = 0.0
    shift_up: bool = False
    shift_down: bool = False
    toggle_transmission: bool = False


class XboxInput:
    def __init__(self, config: EngineConfig):
        self.config = config
        pygame.init()
        pygame.joystick.init()
        self.joystick = pygame.joystick.Joystick(0) if pygame.joystick.get_count() else None
        if self.joystick:
            self.joystick.init()
            pygame.event.pump()
            self._rt_rest = self._axis(config.right_trigger_axis)
            self._lt_rest = self._axis(config.left_trigger_axis)
            self.name = self.joystick.get_name()
        else:
            self._rt_rest = self._lt_rest = 0.0
            self.name = "未检测到手柄（可使用电脑控制）"
        self._last_a = self._last_b = self._last_x = False

    def _axis(self, index: int) -> float:
        if not self.joystick or index >= self.joystick.get_numaxes():
            return 0.0
        return float(self.joystick.get_axis(index))

    def _button(self, index: int) -> bool:
        return bool(self.joystick and index < self.joystick.get_numbuttons() and self.joystick.get_button(index))

    def _trigger(self, axis: int, rest: float) -> float:
        raw = self._axis(axis)
        span = max(0.1, 1.0 - rest)
        return max(0.0, min(1.0, (raw - rest) / span))

    def update(self, dt: float = 0.0) -> DriverControls:
        pygame.event.pump()
        throttle = self._trigger(self.config.right_trigger_axis, self._rt_rest)
        brake = self._trigger(self.config.left_trigger_axis, self._lt_rest)
        a = self._button(self.config.button_a)
        b = self._button(self.config.button_b)
        x = self._button(self.config.button_x)
        shift_up = a and not self._last_a
        shift_down = b and not self._last_b
        toggle = x and not self._last_x
        self._last_a, self._last_b, self._last_x = a, b, x
        return DriverControls(throttle, brake, shift_up, shift_down, toggle)

    def close(self) -> None:
        pygame.quit()
