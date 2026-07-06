from pathlib import Path

from audio_output import AudioOutput
from config import EngineConfig
from engine_sound_engine import EngineSoundEngine
from input_xbox import XboxInput
from transmission import TransmissionController
from ui import EngineDashboard


def main() -> None:
    config = EngineConfig()
    engine = EngineSoundEngine(config, Path(__file__).parent / "assets")
    xbox = XboxInput(config)
    transmission = TransmissionController(config)
    audio = AudioOutput(engine, config)
    EngineDashboard(config, engine, xbox, audio, transmission).run()


if __name__ == "__main__":
    main()
