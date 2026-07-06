from dataclasses import dataclass


@dataclass
class EngineConfig:
    # ---- 主要调音区 ----
    sample_rate: int = 44_100
    block_size: int = 512
    idle_rpm: float = 1_350.0
    max_rpm: float = 9_000.0
    gear_ratio: float = 9.2
    rise_smoothing: float = 7.0     # 1/s，越大升转越快
    fall_smoothing: float = 1.8     # 1/s，越大掉转越快
    wheel_rise: float = 1.7         # 1/s
    wheel_fall: float = 0.65        # 1/s
    max_current: float = 300.0
    distortion_amount: float = 1.35
    master_volume: float = 0.36
    low_frequency_thickness: float = 0.22
    mechanical_noise: float = 0.16

    # ---- 简化自动变速箱 / 车辆动力学 ----
    automatic_transmission: bool = True
    gear_ratios: tuple[float, ...] = (3.80, 2.25, 1.52, 1.16, 0.92, 0.74)
    shift_duration: float = 0.26
    shift_cooldown: float = 0.48
    upshift_rpm_low: float = 0.64   # maxRpm 比例，轻油门
    upshift_rpm_high: float = 0.88  # maxRpm 比例，重油门
    downshift_rpm: float = 0.34
    brake_strength: float = 1.0
    throttle_return_speed: float = 12.0
    brake_return_speed: float = 15.0

    # 五个循环采样的标定转速
    layer_base_rpms: tuple[float, ...] = (1_400.0, 2_700.0, 4_500.0, 6_500.0, 8_500.0)
    layer_names: tuple[str, ...] = ("idle", "low", "mid", "high", "redline")
    vehicle_preset: str = "honda_classic_125_single"

    # Xbox / SDL 常见映射；不同驱动可在这里修改
    left_y_axis: int = 1
    left_trigger_axis: int = 4
    right_trigger_axis: int = 5
    button_a: int = 0
    button_b: int = 1
    button_x: int = 2

    @property
    def max_wheel_rpm(self) -> float:
        return (self.max_rpm - self.idle_rpm) / self.gear_ratio
