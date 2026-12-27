#!/usr/bin/env python3
"""ShortsForge — 설정 파일 하나로 세로 쇼츠를 조립하는 작은 CLI.

클립 이어붙이기, 9:16 변환, 자막(ASS) 입히기, 장면별 음성 합치기,
대사 구간에서 자동으로 낮아지는 배경음악, 자막 글자·싱크 편집,
썸네일 프레임 추출,
업로드 패킷 생성을 FFmpeg로 처리한다.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str]) -> None:
    print("+", " ".join(cmd), file=sys.stderr)
    subprocess.run(cmd, check=True)


def ass_time(sec: float) -> str:
    h = int(sec // 3600)
    m = int(sec % 3600 // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def srt_time(sec: float) -> str:
    ms = round(sec * 1000)
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def estimate_duration(text: str) -> float:
    """대사 길이를 초 단위로 어림한다. 짧은 대사는 최소 1.2초 보여준다."""
    return max(1.2, min(6.0, 0.45 + len(text.replace(" ", "")) * 0.16))


def _subtitle_number(value, label: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{label}는 숫자여야 합니다: {value!r}")
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label}는 숫자여야 합니다: {value!r}") from None


def _apply_subtitle_timing(sub: dict, edit: dict, label: str) -> None:
    """자막 한 개에 시간 편집을 적용한다.

    start/end는 절대 시각(초), duration은 표시 길이(초)다. offset은
    구간 전체를 앞뒤로 밀고(양수면 늦게), start_offset/end_offset은
    시작/끝만 따로 움직인다. 한 편집에 같이 있으면 절대 시각·길이를
    먼저 정한 뒤 offset, start_offset/end_offset 순으로 적용한다.
    """
    if "start" in edit:
        sub["start"] = _subtitle_number(edit["start"], f"{label}.start")
    if "end" in edit:
        sub["end"] = _subtitle_number(edit["end"], f"{label}.end")
    if "duration" in edit:
        duration = _subtitle_number(edit["duration"], f"{label}.duration")
        if duration <= 0:
            raise ValueError(f"{label}.duration은 0보다 커야 합니다: {duration}")
        sub["end"] = sub["start"] + duration
    offset = edit.get("offset", edit.get("shift"))
    if offset is not None:
        shift = _subtitle_number(offset, f"{label}.offset")
        sub["start"] += shift
        sub["end"] += shift
    if "start_offset" in edit:
        sub["start"] += _subtitle_number(
            edit["start_offset"], f"{label}.start_offset")
    if "end_offset" in edit:
        sub["end"] += _subtitle_number(edit["end_offset"], f"{label}.end_offset")


def _apply_subtitle_text(sub: dict, edit: dict, label: str) -> None:
    """자막 글자와 화자를 바꾼다. speaker를 빈 문자열로 주면 화자를 지운다."""
    if "text" in edit:
        if not isinstance(edit["text"], str) or not edit["text"].strip():
            raise ValueError(f"{label}.text는 비어 있지 않은 문자열이어야 합니다")
        sub["text"] = edit["text"].strip()
    if "speaker" in edit:
        speaker = edit["speaker"]
        if speaker is None or (isinstance(speaker, str) and not speaker.strip()):
            sub.pop("speaker", None)
        elif isinstance(speaker, str):
            sub["speaker"] = speaker.strip()
        else:
            raise ValueError(f"{label}.speaker는 문자열이어야 합니다")
    if "hidden" in edit:
        sub["_hidden"] = bool(edit["hidden"])
    if edit.get("delete"):
        sub["_hidden"] = True


def probe_media_duration(path: Path) -> float:
    """ffprobe로 미디어 파일 길이를 초 단위로 읽는다."""
    if not shutil.which("ffprobe"):
        raise ValueError("음성 길이를 읽으려면 ffprobe가 필요합니다")
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True)
    try:
        duration = float(result.stdout.strip())
    except ValueError:
        raise ValueError(f"음성 길이를 읽을 수 없습니다: {path}") from None
    if duration <= 0:
        raise ValueError(f"음성 길이가 0보다 커야 합니다: {path} ({duration})")
    return duration


def voice_timings(voices: list, base: Path, probe=probe_media_duration):
    """음성 목록에서 자막용 (시작 시각, 실제 재생 길이) 목록을 만든다.

    길이는 파일에서 읽되, 항목에 duration을 적어 두면 그 값을 쓴다.
    speed를 준 음성은 재생 길이가 duration/speed로 줄어든다
    (pitch는 길이를 바꾸지 않는다). start가 없는 음성은 앞 음성이
    끝난 뒤 0.2초 간격으로 이어지는 것으로 본다.
    """
    starts: list[float] = []
    durations: list[float] = []
    cursor = 0.0
    for i, voice in enumerate(voices, 1):
        label = f"voices[{i}]"
        if not isinstance(voice, dict) or not voice.get("file"):
            raise ValueError(f"{label}.file이 필요합니다")
        if "duration" in voice:
            duration = _subtitle_number(voice["duration"], f"{label}.duration")
            if duration <= 0:
                raise ValueError(f"{label}.duration은 0보다 커야 합니다: {duration}")
        else:
            duration = probe((base / voice["file"]).resolve())
        speed = _subtitle_number(voice.get("speed", 1.0), f"{label}.speed")
        if not 0.5 <= speed <= 2.0:
            raise ValueError(f"{label}.speed는 0.5~2.0 사이여야 합니다: {speed}")
        duration /= speed
        if "start" in voice:
            start = _subtitle_number(voice["start"], f"{label}.start")
            if start < 0:
                raise ValueError(f"{label}.start는 0 이상이어야 합니다: {start}")
        else:
            start = cursor
        starts.append(start)
        durations.append(duration)
        cursor = max(cursor, start + duration + 0.2)
    return starts, durations


def normalize_subtitles(items: list, offset: float = 0.0,
                        edits: list | None = None,
                        voice_starts: list | None = None,
                        voice_durations: list | None = None) -> list[dict]:
    """대사 목록을 편집 가능한 자막 목록으로 바꾼다.

    각 항목은 "화자: 대사" 문자열이거나 dict다. dict에서는 text를 직접
    고칠 수 있고, start/end(절대 시각), duration(표시 길이),
    offset(구간 전체 이동), start_offset/end_offset(시작·끝만 이동),
    hidden(숨기기)을 줄 수 있다. start/end가 없으면 앞 자막 뒤에
    대사 길이에 맞춘 구간을 자동으로 붙이며, offset은 그 자동 구간만
    밀고 다음 자막의 자동 시작에는 영향을 주지 않는다.

    offset 인자는 전체 자막 싱크를 한꺼번에 미는 값(초, 양수면 늦게)이다.
    edits는 원래 목록의 1번부터 세는 index로 특정 자막만 골라
    text/speaker/start/end/duration/offset/start_offset/end_offset/hidden을
    덮어쓰는 목록이라, 자동 생성된 dialogue의 글자와 싱크도 고칠 수 있다.
    같은 index를 여러 번 적으면 순서대로 적용된다.

    voice_starts/voice_durations를 주면 순서가 같은 음성의 시작 시각과
    실제 길이에 맞춰 자동 구간을 잡는다. 자막에 start/end/duration을
    직접 적은 경우에는 그 값을 우선한다. 음성이 자막보다 적으면
    남는 자막은 대사 길이 추정으로 이어 붙인다.
    """
    global_offset = _subtitle_number(offset, "subtitle_offset")
    subs: list[dict] = []
    cursor = 0.0
    for i, item in enumerate(items, 1):
        label = f"subtitles[{i}]"
        if isinstance(item, str):
            speaker, sep, text = item.partition(":")
            sub = {"text": text.strip()} if sep else {"text": item.strip()}
            if sep and speaker.strip():
                sub["speaker"] = speaker.strip()
            raw: dict = {}
        elif isinstance(item, dict):
            raw = item
            sub = {}
            _apply_subtitle_text(sub, raw, label)
            if "text" not in sub:
                raise ValueError(f"{label}.text가 필요합니다")
        else:
            raise ValueError(f"{label}는 문자열이나 객체여야 합니다")

        duration = None
        if "duration" in raw:
            duration = _subtitle_number(raw["duration"], f"{label}.duration")
            if duration <= 0:
                raise ValueError(f"{label}.duration은 0보다 커야 합니다: {duration}")
        voice_duration = None
        if voice_durations is not None and i - 1 < len(voice_durations):
            voice_duration = _subtitle_number(
                voice_durations[i - 1], f"voice_durations[{i}]")
            if voice_duration <= 0:
                raise ValueError(
                    f"voice_durations[{i}]는 0보다 커야 합니다: {voice_duration}")
        if "start" in raw:
            start = _subtitle_number(raw["start"], f"{label}.start")
        elif "end" in raw and (duration is not None or voice_duration is not None):
            start = _subtitle_number(raw["end"], f"{label}.end") \
                - (duration if duration is not None else voice_duration)
        elif voice_starts is not None and i - 1 < len(voice_starts):
            start = _subtitle_number(voice_starts[i - 1], f"voice_starts[{i}]")
            if start < 0:
                raise ValueError(f"voice_starts[{i}]는 0 이상이어야 합니다: {start}")
        else:
            start = cursor
        if duration is not None:
            end = start + duration
        elif "end" in raw:
            end = _subtitle_number(raw["end"], f"{label}.end")
        elif voice_duration is not None:
            end = start + voice_duration
        else:
            end = start + estimate_duration(sub["text"])
        # 자동 배치는 편집 전 구간을 기준으로 이어 붙인다.
        cursor = max(cursor, end + 0.2)

        sub["start"], sub["end"] = start, end
        timing = {k: raw[k] for k in
                  ("offset", "shift", "start_offset", "end_offset") if k in raw}
        _apply_subtitle_timing(sub, timing, label)
        if global_offset:
            sub["start"] += global_offset
            sub["end"] += global_offset
        subs.append(sub)

    for j, edit in enumerate(edits or [], 1):
        label = f"subtitle_edits[{j}]"
        if not isinstance(edit, dict):
            raise ValueError(f"{label}는 객체여야 합니다")
        index = edit.get("index", edit.get("n"))
        if isinstance(index, bool) or not isinstance(index, int) \
                or not 1 <= index <= len(subs):
            raise ValueError(
                f"{label}.index는 1~{len(subs)} 사이 정수여야 합니다: {index!r}")
        _apply_subtitle_text(subs[index - 1], edit, label)
        _apply_subtitle_timing(subs[index - 1], edit, label)

    result: list[dict] = []
    for i, sub in enumerate(subs, 1):
        if sub.pop("_hidden", False):
            continue
        if sub["end"] <= 0:
            raise ValueError(f"자막 {i}번 구간이 0초 이전에 끝납니다: "
                             f"{sub['start']}~{sub['end']}")
        sub["start"] = max(0.0, sub["start"])
        if sub["end"] <= sub["start"]:
            raise ValueError(f"자막 {i}번은 end가 start보다 커야 합니다: "
                             f"{sub['start']}~{sub['end']}")
        clean = {"text": sub["text"], "start": sub["start"], "end": sub["end"]}
        if sub.get("speaker"):
            clean["speaker"] = sub["speaker"]
        result.append(clean)
    result.sort(key=lambda s: (s["start"], s["end"]))
    return result


def write_srt(path: Path, subs: list[dict]) -> None:
    blocks = []
    for i, sub in enumerate(subs, 1):
        text = sub["text"]
        if sub.get("speaker"):
            text = f"[{sub['speaker']}] {text}"
        blocks.append(
            f"{i}\n{srt_time(float(sub['start']))} --> "
            f"{srt_time(float(sub['end']))}\n{text}"
        )
    path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")


# 화자별 자막 색상 팔레트 (ASS는 &HAABBGGRR 순서). 등장 순서대로 배정한다.
SPEAKER_COLORS = [
    "&H00FFFFFF",  # 흰색
    "&H0000D7FF",  # 금색
    "&H00FF9E5E",  # 하늘색
    "&H009E8BFF",  # 분홍
    "&H007CFC00",  # 연두
    "&H00FF7F50",  # 산호
]


def speaker_styles(subs: list[dict]) -> dict[str, str]:
    """화자 이름 → ASS 스타일 이름. 화자가 없으면 빈 dict."""
    styles: dict[str, str] = {}
    for sub in subs:
        speaker = sub.get("speaker")
        if speaker and speaker not in styles:
            styles[speaker] = f"Speaker{len(styles) + 1}"
    return styles


def write_ass(path: Path, subs: list[dict], width: int, height: int) -> None:
    styles = speaker_styles(subs)
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, "
        "ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding",
        "Style: Default,Noto Sans CJK KR,44,&H00FFFFFF,&H000000FF,&H00000000,"
        "&H64000000,-1,0,0,0,100,100,0,0,1,3,1,2,40,40,90,1",
    ]
    for i, style in enumerate(styles.values()):
        color = SPEAKER_COLORS[i % len(SPEAKER_COLORS)]
        lines.append(
            f"Style: {style},Noto Sans CJK KR,44,{color},&H000000FF,&H00000000,"
            "&H64000000,-1,0,0,0,100,100,0,0,1,3,1,2,40,40,90,1"
        )
    lines += [
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for sub in subs:
        text = sub["text"].replace("\n", r"\N")
        style = styles.get(sub.get("speaker", ""), "Default")
        if sub.get("speaker"):
            text = f"[{sub['speaker']}] {text}"
        lines.append(
            f"Dialogue: 0,{ass_time(float(sub['start']))},{ass_time(float(sub['end']))},"
            f"{style},,0,0,0,,{text}"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _atempo_chain(factor: float) -> list[str]:
    """atempo 한 번에 걸 수 있는 범위(0.5~2.0)로 쪼갠다."""
    parts = []
    while factor > 2.0:
        parts.append("atempo=2.0")
        factor /= 2.0
    while factor < 0.5:
        parts.append("atempo=0.5")
        factor /= 0.5
    parts.append(f"atempo={factor:.6g}")
    return parts


def voice_filter(voice: dict) -> str:
    """음성 항목의 pitch/speed/volume을 ffmpeg 오디오 필터로 바꾼다.

    pitch: 음높이 배율(0.5~2.0, 기본 1.0). 길이는 그대로 유지한다.
    speed: 재생 속도 배율(0.5~2.0, 기본 1.0). 음높이는 그대로 유지한다.
    volume: 볼륨 배율(0~3.0, 기본 1.0).
    셋 다 기본값이면 빈 문자열을 돌려준다.
    """
    pitch = float(voice.get("pitch", 1.0))
    speed = float(voice.get("speed", 1.0))
    volume = float(voice.get("volume", 1.0))
    for name, value, lo, hi in (
        ("pitch", pitch, 0.5, 2.0),
        ("speed", speed, 0.5, 2.0),
        ("volume", volume, 0.0, 3.0),
    ):
        if not lo <= value <= hi:
            raise ValueError(f"voices.{name}는 {lo}~{hi} 사이여야 합니다: {value}")

    parts: list[str] = []
    if pitch != 1.0:
        # 샘플레이트를 속여 음높이를 바꾸고, atempo로 길이를 되돌린다.
        # 입력 샘플레이트와 무관하게 동작하도록 먼저 44100으로 맞춘다.
        parts += ["aresample=44100", f"asetrate={44100 * pitch:.6g}", "aresample=44100"]
        parts += _atempo_chain(1.0 / pitch)
    if speed != 1.0:
        parts += _atempo_chain(speed)
    if volume != 1.0:
        parts.append(f"volume={volume:.6g}")
    return ",".join(parts)


def bgm_settings(bgm) -> dict:
    """bgm 설정을 검증하고 기본값을 채운 dict로 돌려준다.

    문자열이면 파일 경로로 본다. dict 항목:
    file: 배경음악 파일 (필수)
    volume: 평소 볼륨 배율(0~3.0, 기본 0.35)
    duck: 대사 구간에서 volume에 곱할 비율(0~1.0, 기본 0.25)
    fade: 대사 시작 전/종료 후 볼륨이 오르내리는 시간(초, 0~2.0, 기본 0.25)
    loop: 영상이 끝날 때까지 반복할지 여부(기본 True)
    start: 배경음악 파일에서 시작할 위치(초, 기본 0)
    """
    if isinstance(bgm, str):
        bgm = {"file": bgm}
    if not isinstance(bgm, dict) or not bgm.get("file"):
        raise ValueError("bgm에는 file이 필요합니다")
    settings = {
        "file": bgm["file"],
        "volume": float(bgm.get("volume", 0.35)),
        "duck": float(bgm.get("duck", 0.25)),
        "fade": float(bgm.get("fade", 0.25)),
        "loop": bool(bgm.get("loop", True)),
        "start": float(bgm.get("start", 0)),
    }
    for name, lo, hi in (("volume", 0.0, 3.0), ("duck", 0.0, 1.0),
                         ("fade", 0.0, 2.0), ("start", 0.0, float("inf"))):
        if not lo <= settings[name] <= hi:
            raise ValueError(f"bgm.{name}는 {lo}~{hi} 사이여야 합니다: {settings[name]}")
    return settings


def dialogue_intervals(subs: list[dict], fade: float = 0.25) -> list[tuple[float, float]]:
    """자막 구간을 정렬하고, 겹치거나 페이드보다 짧게 떨어진 구간을 합친다.

    짧은 침묵마다 볼륨이 오르내리면 오히려 거슬리므로, 간격이
    페이드 시간의 두 배 이하이면 한 구간으로 이어서 낮춘다.
    """
    spans = sorted(
        (max(0.0, float(s["start"])), float(s["end"]))
        for s in subs if float(s["end"]) > float(s["start"])
    )
    merged: list[tuple[float, float]] = []
    for start, end in spans:
        if merged and start - merged[-1][1] <= 2 * fade:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def bgm_gain_at(t: float, intervals: list[tuple[float, float]],
                duck: float, fade: float) -> float:
    """시각 t에서 평소 볼륨에 곱할 비율. 대사 구간이면 duck, 밖이면 1.

    구간 시작 fade초 전부터 선형으로 내려가고, 종료 후 fade초에 걸쳐
    다시 올라온다. bgm_volume_filter의 식과 같은 계산이다.
    """
    depth = 0.0
    for start, end in intervals:
        if fade > 0:
            ramp = min((t - (start - fade)) / fade, ((end + fade) - t) / fade, 1.0)
        else:
            ramp = 1.0 if start <= t <= end else 0.0
        depth = max(depth, min(1.0, max(0.0, ramp)))
    return 1.0 - (1.0 - duck) * depth


def bgm_volume_filter(settings: dict, intervals: list[tuple[float, float]]) -> str:
    """배경음악 볼륨 필터. 대사 구간이 없거나 duck=1이면 고정 볼륨."""
    volume, duck, fade = settings["volume"], settings["duck"], settings["fade"]
    if not intervals or duck == 1.0 or volume == 0.0:
        return f"volume={volume:.6g}"
    ramps = []
    for start, end in intervals:
        if fade > 0:
            ramps.append(
                f"clip(min((t-({start - fade:.6g}))/{fade:.6g},"
                f"(({end + fade:.6g})-t)/{fade:.6g}),0,1)"
            )
        else:
            ramps.append(f"between(t,{start:.6g},{end:.6g})")
    depth = ramps[0] if len(ramps) == 1 else f"max({','.join(ramps)})"
    expr = f"{volume:.6g}*(1-{1.0 - duck:.6g}*{depth})"
    return f"volume='{expr}':eval=frame"


def upload_packet(meta: dict, output_name: str = "output.mp4") -> str:
    """제목·설명·태그를 업로드 화면에 그대로 복사할 수 있는 패킷으로 만든다.

    meta 항목:
    title: 영상 제목 (필수, 100자 이내)
    description: 설명 (선택)
    tags: 태그 목록 (선택, 중복·빈 값은 정리)
    hashtags: 설명 끝에 붙일 해시태그 목록 (선택, 없으면 태그에서 생성)
    pinned_comment: 고정 댓글 문구 (선택)
    checklist: 업로드 설정 체크리스트를 넣을지 여부 (기본 True)
    """
    if not isinstance(meta, dict):
        raise ValueError("upload는 객체여야 합니다")
    title = str(meta.get("title", "")).strip()
    if not title:
        raise ValueError("upload.title이 필요합니다")
    if len(title) > 100:
        raise ValueError(f"upload.title은 100자 이내여야 합니다: {len(title)}자")

    tags: list[str] = []
    for tag in meta.get("tags", []) or []:
        tag = str(tag).strip().lstrip("#")
        if tag and tag not in tags:
            tags.append(tag)

    raw_hashtags = meta.get("hashtags")
    if raw_hashtags is None:
        hashtags = [t.replace(" ", "") for t in tags[:5]]
    else:
        hashtags = []
        for tag in raw_hashtags or []:
            tag = str(tag).strip().lstrip("#").replace(" ", "")
            if tag and tag not in hashtags:
                hashtags.append(tag)

    description = str(meta.get("description", "")).strip()
    if hashtags:
        tag_line = " ".join(f"#{tag}" for tag in hashtags)
        description = f"{description}\n\n{tag_line}" if description else tag_line

    lines = [f"# 업로드 패킷 — {output_name}", "", "## 제목", title, "",
             "## 설명", description or "(설명 없음)", ""]
    if tags:
        lines += ["## 태그 (쉼표 구분, 그대로 복사)", ", ".join(tags), ""]
    pinned = str(meta.get("pinned_comment", "")).strip()
    if pinned:
        lines += ["## 고정 댓글", pinned, ""]
    if meta.get("checklist", True):
        lines += [
            "## 업로드 체크리스트",
            "- [ ] 공개 범위 확인",
            "- [ ] 변경된 콘텐츠(합성 미디어) 표시 여부 확인",
            "- [ ] 아동용 여부 확인",
            "- [ ] 유료 프로모션 여부 확인",
            "- [ ] 리믹스 허용 여부 확인",
            "- [ ] 언어 설정 확인",
            "- [ ] 썸네일 확인",
            "",
        ]
    return "\n".join(lines).rstrip() + "\n"


def write_upload_packet(cfg: dict, base: Path) -> Path:
    """설정의 upload 항목으로 패킷 파일만 만든다. 영상 빌드는 하지 않는다."""
    meta = cfg.get("upload")
    if not meta:
        raise ValueError("설정에 upload 항목이 없습니다")
    output = (base / cfg.get("output", "output.mp4")).resolve()
    packet = output.with_name(output.stem + "-upload-packet.md")
    packet.parent.mkdir(parents=True, exist_ok=True)
    packet.write_text(upload_packet(meta, output.name), encoding="utf-8")
    return packet


def build(config_path: Path) -> Path:
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg가 필요합니다. 설치 후 다시 실행해 주세요.")
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    base = config_path.parent
    width = int(cfg.get("width", 720))
    height = int(cfg.get("height", 1280))
    fps = int(cfg.get("fps", 24))
    clips = cfg["clips"]
    voices = cfg.get("voices", [])
    output = (base / cfg.get("output", "output.mp4")).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    inputs: list[str] = []
    filters: list[str] = []
    for i, clip in enumerate(clips):
        inputs += ["-ss", str(clip.get("start", 0)), "-t", str(clip["duration"]),
                   "-i", str((base / clip["file"]).resolve())]
        filters.append(
            f"[{i}:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},fps={fps},setsar=1,format=yuv420p[v{i}]"
        )
    concat_in = "".join(f"[v{i}]" for i in range(len(clips)))
    filters.append(f"{concat_in}concat=n={len(clips)}:v=1:a=0[vcat]")
    video_label = "[vcat]"

    dialogue = cfg.get("subtitles") or cfg.get("dialogue")
    subs: list[dict] = []
    if dialogue:
        # 기본값: 음성이 있으면 실제 음성 길이에 맞춰 자막 시간을 잡는다.
        # "subtitle_timing": "estimate"이면 대사 길이 추정만 쓴다.
        timing = cfg.get("subtitle_timing", "voice" if voices else "estimate")
        if timing not in ("voice", "estimate"):
            raise ValueError(
                f'subtitle_timing은 "voice"나 "estimate"여야 합니다: {timing!r}')
        voice_starts = voice_durations = None
        if timing == "voice" and voices:
            voice_starts, voice_durations = voice_timings(voices, base)
        subs = normalize_subtitles(
            dialogue,
            offset=cfg.get("subtitle_offset", cfg.get("subtitles_offset", 0.0)),
            edits=cfg.get("subtitle_edits", cfg.get("subtitles_edits")),
            voice_starts=voice_starts,
            voice_durations=voice_durations,
        )
    if subs:
        ass_path = output.with_suffix(".ass")
        write_ass(ass_path, subs, width, height)
        write_srt(output.with_suffix(".srt"), subs)
        # ffmpeg subtitles 필터용 경로 이스케이프
        esc = str(ass_path).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")
        filters.append(f"[vcat]subtitles='{esc}'[vout]")
        video_label = "[vout]"

    audio_label = None
    next_input = len(clips)
    if voices:
        offset = next_input
        for j, voice in enumerate(voices):
            inputs += ["-i", str((base / voice["file"]).resolve())]
            delay = int(float(voice.get("start", 0)) * 1000)
            chain = voice_filter(voice)
            chain = f"{chain}," if chain else ""
            filters.append(f"[{offset + j}:a]{chain}adelay={delay}|{delay}[a{j}]")
        next_input += len(voices)
        mix_in = "".join(f"[a{j}]" for j in range(len(voices)))
        filters.append(
            f"{mix_in}amix=inputs={len(voices)}:duration=longest:normalize=0[avoice]"
        )
        audio_label = "[avoice]"

    if cfg.get("bgm"):
        settings = bgm_settings(cfg["bgm"])
        if settings["loop"]:
            inputs += ["-stream_loop", "-1"]
        if settings["start"]:
            inputs += ["-ss", str(settings["start"])]
        inputs += ["-i", str((base / settings["file"]).resolve())]
        total = sum(float(clip["duration"]) for clip in clips)
        intervals = dialogue_intervals(subs, settings["fade"])
        filters.append(
            f"[{next_input}:a]aresample=44100,atrim=0:{total:.6g},"
            f"asetpts=PTS-STARTPTS,{bgm_volume_filter(settings, intervals)}[abgm]"
        )
        if audio_label:
            filters.append(
                f"{audio_label}[abgm]amix=inputs=2:duration=longest:"
                "normalize=0,apad[aout]"
            )
        else:
            filters.append("[abgm]apad[aout]")
        audio_label = "[aout]"
    elif audio_label:
        filters.append(f"{audio_label}apad[aout]")
        audio_label = "[aout]"

    cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters),
           "-map", video_label]
    if audio_label:
        cmd += ["-map", audio_label, "-c:a", "aac", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-movflags", "+faststart", str(output)]
    run(cmd)

    thumb = cfg.get("thumbnail")
    if thumb:
        thumb_path = (base / thumb.get("output", "thumbnail.jpg")).resolve()
        vf = f"scale={width}:{height}"
        if thumb.get("text"):
            text = thumb["text"].replace("'", r"\'").replace(":", r"\:")
            vf += (f",drawtext=font='Noto Sans CJK KR':text='{text}':"
                   "fontsize=64:fontcolor=white:borderw=4:bordercolor=black:"
                   "x=(w-text_w)/2:y=h-220")
        run(["ffmpeg", "-y", "-ss", str(thumb.get("at", 1)), "-i", str(output),
             "-frames:v", "1", "-vf", vf, str(thumb_path)])
        print(f"thumbnail: {thumb_path}")

    if cfg.get("upload"):
        print(f"upload packet: {write_upload_packet(cfg, base)}")

    print(f"done: {output}")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="ShortsForge — 쇼츠 조립 도구")
    parser.add_argument("config", type=Path, help="프로젝트 설정 JSON")
    parser.add_argument("--packet-only", action="store_true",
                        help="영상은 만들지 않고 업로드 패킷 파일만 생성")
    args = parser.parse_args()
    config_path = args.config.resolve()
    if args.packet_only:
        cfg = json.loads(config_path.read_text(encoding="utf-8"))
        print(f"upload packet: {write_upload_packet(cfg, config_path.parent)}")
        return
    build(config_path)


if __name__ == "__main__":
    main()
