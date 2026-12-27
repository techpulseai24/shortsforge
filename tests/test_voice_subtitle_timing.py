import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shortsforge import normalize_subtitles, voice_timings  # noqa: E402


def test_subtitles_follow_voice_start_and_duration():
    subs = normalize_subtitles(
        ["치즈: 첫 대사", "몽이: 두 번째 대사"],
        voice_starts=[0.5, 3.0], voice_durations=[2.0, 1.25])
    assert [(s["start"], s["end"]) for s in subs] == [(0.5, 2.5), (3.0, 4.25)]


def test_explicit_timing_wins_over_voice():
    subs = normalize_subtitles(
        [{"text": "직접 지정", "start": 1.0, "duration": 0.8},
         {"text": "끝만 지정", "end": 5.0}],
        voice_starts=[0.0, 2.0], voice_durations=[3.0, 2.0])
    # 첫 자막은 직접 값, 두 번째는 end에서 음성 길이를 거꾸로 뺀다
    assert [(s["start"], s["end"]) for s in subs] == [(1.0, 1.8), (3.0, 5.0)]


def test_extra_subtitles_fall_back_to_estimate():
    subs = normalize_subtitles(
        ["하나", "둘", "셋"],
        voice_starts=[0.0], voice_durations=[2.0])
    assert (subs[0]["start"], subs[0]["end"]) == (0.0, 2.0)
    assert subs[1]["start"] == 2.2
    assert subs[2]["start"] > subs[1]["end"]


def test_voice_timings_probe_speed_and_sequential_start():
    probed = []

    def fake_probe(path):
        probed.append(path.name)
        return {"a.wav": 4.0, "b.wav": 3.0}[path.name]

    starts, durations = voice_timings(
        [{"file": "a.wav", "start": 1.0, "speed": 2.0},
         {"file": "b.wav"},
         {"file": "c.wav", "duration": 1.5, "pitch": 1.5}],
        Path("/tmp"), probe=fake_probe)
    # speed 2배면 재생 길이는 절반, start 없는 음성은 앞 음성 뒤에 이어진다
    assert durations == [2.0, 3.0, 1.5]
    assert starts == [1.0, 3.2, 6.4]
    # duration을 적은 음성은 파일을 읽지 않는다
    assert probed == ["a.wav", "b.wav"]


def test_validation():
    bad_calls = [
        lambda: normalize_subtitles(["가"], voice_durations=[0]),
        lambda: normalize_subtitles(["가"], voice_starts=[-1],
                                    voice_durations=[1.0]),
        lambda: voice_timings([{"file": "a.wav", "duration": 0}], Path("/tmp")),
        lambda: voice_timings(
            [{"file": "a.wav", "duration": 1.0, "speed": 3.0}], Path("/tmp")),
        lambda: voice_timings([{"duration": 1.0}], Path("/tmp")),
    ]
    for call in bad_calls:
        try:
            call()
        except ValueError:
            pass
        else:
            raise AssertionError("should reject")


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"ok {name}")
