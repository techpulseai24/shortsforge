import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from shortsforge import upload_packet, write_upload_packet


def test_packet_has_copyable_sections():
    text = upload_packet({
        "title": "리모컨 실종 사건",
        "description": "치즈와 몽이의 1분 극장",
        "tags": ["방구석1분극장", "고양이", "고양이", ""],
        "pinned_comment": "해석은 댓글에!",
    }, "episode.mp4")
    assert "## 제목\n리모컨 실종 사건" in text
    assert "치즈와 몽이의 1분 극장\n\n#방구석1분극장 #고양이" in text
    assert "방구석1분극장, 고양이" in text
    assert "## 고정 댓글\n해석은 댓글에!" in text
    assert "## 업로드 체크리스트" in text


def test_explicit_hashtags_and_no_checklist():
    text = upload_packet({
        "title": "제목",
        "tags": ["태그 하나"],
        "hashtags": ["#shorts"],
        "checklist": False,
    })
    assert "#shorts" in text
    assert "체크리스트" not in text


def test_title_required_and_length():
    for meta in ({"description": "제목 없음"}, {"title": "가" * 101}):
        try:
            upload_packet(meta)
        except ValueError:
            pass
        else:
            raise AssertionError(f"ValueError가 나야 합니다: {meta}")


def test_write_packet_only():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = {"output": "out/ep.mp4",
               "upload": {"title": "제목", "tags": ["a"]}}
        packet = write_upload_packet(cfg, Path(tmp))
        assert packet.name == "ep-upload-packet.md"
        assert "제목" in packet.read_text(encoding="utf-8")


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"ok {name}")
