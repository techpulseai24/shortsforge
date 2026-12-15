import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from shortsforge import ass_time, write_ass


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
