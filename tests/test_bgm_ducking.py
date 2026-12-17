import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shortsforge import (  # noqa: E402
    bgm_gain_at,
    bgm_settings,
    bgm_volume_filter,
    dialogue_intervals,
)


def test_settings_defaults_and_shorthand():
    assert bgm_settings("bgm.mp3") == {
        "file": "bgm.mp3", "volume": 0.35, "duck": 0.25,
        "fade": 0.25, "loop": True, "start": 0.0,
    }
    custom = bgm_settings({"file": "b.wav", "volume": 0.5, "duck": 0.1,
                           "fade": 0, "loop": False, "start": 3})
    assert custom["duck"] == 0.1 and custom["loop"] is False


def test_settings_validation():
    for bad in ({}, {"file": "b", "duck": 1.5}, {"file": "b", "volume": -1},
                {"file": "b", "fade": 3}, {"file": "b", "start": -1}):
        try:
            bgm_settings(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"should reject {bad}")


def test_dialogue_intervals_merge():
    subs = [{"start": 3.0, "end": 4.0}, {"start": 1.0, "end": 2.0},
            {"start": 2.4, "end": 2.8}, {"start": 8.0, "end": 9.0}]
    # 2.0~2.4 간격 0.4초는 페이드 0.25의 두 배 이하라 한 구간으로 합쳐진다
    assert dialogue_intervals(subs, fade=0.25) == [(1.0, 4.0), (8.0, 9.0)]
    assert dialogue_intervals([], fade=0.25) == []


def test_gain_curve():
    intervals = [(2.0, 4.0)]
    assert bgm_gain_at(0.0, intervals, duck=0.25, fade=0.5) == 1.0
    assert bgm_gain_at(1.75, intervals, duck=0.25, fade=0.5) == 0.625
    assert bgm_gain_at(3.0, intervals, duck=0.25, fade=0.5) == 0.25
    assert bgm_gain_at(4.25, intervals, duck=0.25, fade=0.5) == 0.625
    assert bgm_gain_at(5.0, intervals, duck=0.25, fade=0.5) == 1.0
    # fade=0이면 구간 경계에서 바로 바뀐다
    assert bgm_gain_at(1.99, intervals, duck=0.25, fade=0) == 1.0
    assert bgm_gain_at(2.0, intervals, duck=0.25, fade=0) == 0.25


def test_volume_filter():
    settings = bgm_settings({"file": "b", "volume": 0.4, "duck": 0.25, "fade": 0.5})
    expr = bgm_volume_filter(settings, [(2.0, 4.0)])
    assert expr.startswith("volume='0.4*(1-0.75*clip(")
    assert expr.endswith("':eval=frame")
    # 대사 구간이 없거나 duck=1이면 고정 볼륨
    assert bgm_volume_filter(settings, []) == "volume=0.4"
    no_duck = bgm_settings({"file": "b", "volume": 0.4, "duck": 1})
    assert bgm_volume_filter(no_duck, [(2.0, 4.0)]) == "volume=0.4"
    # 여러 구간은 max로 합치고, fade=0이면 between을 쓴다
    hard = bgm_settings({"file": "b", "volume": 0.4, "duck": 0.5, "fade": 0})
    assert "max(between(t,1,2),between(t,5,6))" in bgm_volume_filter(
        hard, [(1.0, 2.0), (5.0, 6.0)])


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"ok {name}")
