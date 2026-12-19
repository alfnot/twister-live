"""twister-live: Midi Fighter Twister als Device-Steuerung fuer Ableton Live (ueber AbletonOSC)."""

__version__ = "0.5.0"


def main() -> None:
    from .app import run

    run()
