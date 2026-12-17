import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shortsforge import voice_filter


def test_defaults_are_empty():
    assert voice_filter({}) == ""
    assert voice_filter({"pitch": 1.0, "speed": 1.0, "volume": 1.0}) == ""


def test_pitch_keeps_duration():
    chain = voice_filter({"pitch": 1.25})
    assert "asetrate=55125" in chain
    assert "atempo=0.8" in chain


def test_speed_and_volume():
    chain = voice_filter({"speed": 1.5, "volume": 0.8})
    assert chain == "atempo=1.5,volume=0.8"


def test_out_of_range_rejected():
    for bad in ({"pitch": 3.0}, {"speed": 0.1}, {"volume": 9.0}):
        try:
            voice_filter(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"should reject {bad}")
