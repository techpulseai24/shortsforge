import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from shortsforge import ass_time, normalize_subtitles, srt_time, write_ass, write_srt


def test_ass_time():
    assert ass_time(0) == "0:00:00.00"
    assert ass_time(65.5) == "0:01:05.50"
    assert ass_time(3723.25) == "1:02:03.25"


def test_write_ass(tmp_path):
    path = tmp_path / "subs.ass"
    write_ass(path, [{"start": 0.3, "end": 3.1, "speaker": "치즈", "text": "나도 채널권 있어"}], 720, 1280)
    content = path.read_text(encoding="utf-8")
    assert "[치즈] 나도 채널권 있어" in content
    assert "PlayResX: 720" in content


def test_dialogue_to_subtitles(tmp_path):
    subs = normalize_subtitles(["집사: 리모컨 어디 갔어?", "치즈: 몽이 방석 봐"])
    assert subs[0]["speaker"] == "집사"
    assert subs[1]["start"] > subs[0]["end"]
    path = tmp_path / "subs.srt"
    write_srt(path, subs)
    content = path.read_text(encoding="utf-8")
    assert "[치즈] 몽이 방석 봐" in content
    assert srt_time(65.5) == "00:01:05,500"


def test_speaker_colors(tmp_path):
    subs = normalize_subtitles(["집사: 안녕", "치즈: 냥", "집사: 또 왔네"])
    path = tmp_path / "subs.ass"
    write_ass(path, subs, 720, 1280)
    content = path.read_text(encoding="utf-8")
    assert "Style: Speaker1" in content
    assert "Style: Speaker2" in content
    assert content.count(",Speaker1,,") == 2
    assert content.count(",Speaker2,,") == 1
