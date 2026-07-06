from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class VehiclePreset:
    key: str
    display_name: str
    description: str
    cylinders: int
    firings_per_revolution: float
    idle_rpm: float
    max_rpm: float
    gear_ratio: float
    layer_rpms: tuple[float, float, float, float, float]
    exhaust_resonance_hz: float
    resonance_decay: float
    combustion_sharpness: float
    roughness: float
    brightness: float
    bass: float
    distortion: float
    mechanical: float


PRESETS: dict[str, VehiclePreset] = {
    "honda_classic_125_single": VehiclePreset(
        "honda_classic_125_single", "本田经典 125cc 单缸", "轻量单缸、怠速突突、高转清脆",
        1, 0.5, 1_350, 9_000, 9.2, (1_400, 2_700, 4_500, 6_500, 8_500),
        92, 23, 1.18, 0.18, 1.08, 0.82, 1.28, 0.27,
    ),
    "honda_classic_i4": VehiclePreset(
        "honda_classic_i4", "本田经典直四摩托", "高转、紧致、机械感清晰",
        4, 2.0, 1_150, 10_500, 9.8, (1_200, 3_000, 5_500, 7_800, 10_000),
        118, 42, 1.05, 0.045, 1.35, 0.72, 1.15, 0.25,
    ),
    "santana_i4": VehiclePreset(
        "santana_i4", "大众普桑直四", "老式直四、朴素、略带粗粝",
        4, 2.0, 850, 6_200, 8.1, (900, 1_900, 3_200, 4_700, 6_000),
        76, 30, 0.90, 0.095, 0.88, 1.05, 1.35, 0.18,
    ),
    "tractor_diesel": VehiclePreset(
        "tractor_diesel", "老式柴油拖拉机", "低转、重脉冲、点火不均匀",
        3, 1.5, 680, 2_650, 5.2, (700, 1_100, 1_550, 2_050, 2_550),
        49, 18, 1.35, 0.21, 0.52, 1.55, 2.10, 0.31,
    ),
    "family_sedan": VehiclePreset(
        "family_sedan", "普通自然吸气轿车", "平顺、克制、日常直四",
        4, 2.0, 780, 6_800, 8.5, (800, 1_800, 3_300, 4_900, 6_500),
        70, 34, 0.78, 0.052, 0.82, 0.92, 0.90, 0.12,
    ),
    "bmw_x5_i6": VehiclePreset(
        "bmw_x5_i6", "宝马 X5 涡轮直六", "平顺、厚实、负载下更有压迫感",
        6, 3.0, 680, 7_000, 8.9, (700, 1_700, 3_100, 4_900, 6_700),
        64, 38, 0.86, 0.032, 0.95, 1.30, 1.55, 0.14,
    ),
}

DEFAULT_PRESET = "honda_classic_125_single"
