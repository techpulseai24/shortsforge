import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shortsforge import normalize_subtitles  # noqa: E402


def test_text_and_absolute_times():
    subs = normalize_subtitles([
        {"speaker": "치즈", "text": "고친 글자", "start": 1.0, "end": 2.5},
        {"text": "길이로 지정", "start": 3.0, "duration": 1.8},
        {"text": "끝에서 거꾸로", "end": 6.0, "duration": 2.0},
    ])
    assert subs[0] == {"text": "고친 글자", "start": 1.0, "end": 2.5,
                       "speaker": "치즈"}
    assert (subs[1]["start"], subs[1]["end"]) == (3.0, 4.8)
    assert (subs[2]["start"], subs[2]["end"]) == (4.0, 6.0)


def test_per_subtitle_offset_keeps_next_auto_start():
    subs = normalize_subtitles([
        "치즈: 첫 대사예요",
        {"speaker": "몽이", "text": "조금 늦게", "offset": 0.5},
        "집사: 다음 대사",
    ])
    # 두 번째만 0.5초 밀리고, 세 번째 자동 시작은 밀리기 전 구간 기준이다
    assert subs[1]["start"] == subs[0]["end"] + 0.2 + 0.5
    assert subs[2]["start"] < subs[1]["end"] + 0.2


def test_start_end_offset_trim_and_extend():
    subs = normalize_subtitles([
        {"text": "다듬기", "start": 1.0, "end": 3.0,
         "start_offset": 0.3, "end_offset": -0.5},
    ])
    assert (subs[0]["start"], subs[0]["end"]) == (1.3, 2.5)


def test_global_offset_and_clamp_to_zero():
    subs = normalize_subtitles(
        [{"text": "가", "start": 0.2, "end": 1.2},
         {"text": "나", "start": 2.0, "end": 3.0}], offset=-0.5)
    assert (subs[0]["start"], subs[0]["end"]) == (0.0, 0.7)
    assert (subs[1]["start"], subs[1]["end"]) == (1.5, 2.5)


def test_edits_rewrite_dialogue_text_speaker_and_sync():
    subs = normalize_subtitles(
        ["치즈: 원래 글자", "몽이: 두 번째", "집사: 세 번째"],
        edits=[
            {"index": 1, "text": "바꾼 글자", "offset": 0.2},
            {"index": 2, "speaker": "", "start": 5.0, "duration": 1.0},
            {"index": 3, "hidden": True},
        ])
    assert len(subs) == 2
    assert subs[0]["text"] == "바꾼 글자" and subs[0]["start"] == 0.2
    assert "speaker" not in subs[1]
    assert (subs[1]["start"], subs[1]["end"]) == (5.0, 6.0)


def test_edits_apply_in_order_and_sort_by_start():
    subs = normalize_subtitles(
        [{"text": "먼저", "start": 4.0, "end": 5.0},
         {"text": "나중", "start": 1.0, "end": 2.0}],
        edits=[{"index": 1, "offset": 1.0}, {"index": 1, "text": "또 고침"}])
    assert [s["text"] for s in subs] == ["나중", "또 고침"]
    assert subs[1]["start"] == 5.0


def test_hidden_item_keeps_auto_gap():
    subs = normalize_subtitles([
        "치즈: 보이는 대사",
        {"text": "숨긴 대사", "hidden": True},
        "몽이: 다음 대사",
    ])
    assert [s["text"] for s in subs] == ["보이는 대사", "다음 대사"]
    # 숨긴 자막 자리만큼 간격이 남아 음성 싱크가 유지된다
    assert subs[1]["start"] > subs[0]["end"] + 1.0


def test_validation():
    bad_calls = [
        lambda: normalize_subtitles([{"text": "x", "start": 2, "end": 1}]),
        lambda: normalize_subtitles([{"text": "x", "duration": 0}]),
        lambda: normalize_subtitles([{"text": "  "}]),
        lambda: normalize_subtitles([{"start": 0, "end": 1}]),
        lambda: normalize_subtitles(["가"], edits=[{"index": 2, "text": "나"}]),
        lambda: normalize_subtitles(["가"], edits=[{"index": 1, "text": ""}]),
        lambda: normalize_subtitles(["가"], offset="늦게"),
        lambda: normalize_subtitles(
            [{"text": "x", "start": 0, "end": 1}], offset=-2),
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
