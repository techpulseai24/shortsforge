#!/usr/bin/env python3
"""ShortsForge — 설정 파일 하나로 세로 쇼츠를 조립하는 작은 CLI.

클립 이어붙이기, 9:16 변환, 자막(ASS) 입히기, 장면별 음성 합치기,
썸네일 프레임 추출, 업로드 패킷 생성을 FFmpeg로 처리한다.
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


def normalize_subtitles(items: list) -> list[dict]:
    """대사 목록을 자막 목록으로 바꾼다.

    각 항목은 "화자: 대사" 문자열이거나 dict다. start/end가 없으면
    앞 자막 뒤에 대사 길이에 맞춘 구간을 자동으로 붙인다.
    """
    subs: list[dict] = []
    cursor = 0.0
    for item in items:
        if isinstance(item, str):
            speaker, sep, text = item.partition(":")
            sub = {"text": text.strip()} if sep else {"text": item.strip()}
            if sep and speaker.strip():
                sub["speaker"] = speaker.strip()
        else:
            sub = dict(item)
        start = float(sub.get("start", cursor))
        end = float(sub.get("end", start + estimate_duration(sub["text"])))
        sub["start"], sub["end"] = start, max(end, start + 0.1)
        cursor = sub["end"] + 0.2
        subs.append(sub)
    return subs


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
    if dialogue:
        subs = normalize_subtitles(dialogue)
        ass_path = output.with_suffix(".ass")
        write_ass(ass_path, subs, width, height)
        write_srt(output.with_suffix(".srt"), subs)
        # ffmpeg subtitles 필터용 경로 이스케이프
        esc = str(ass_path).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")
        filters.append(f"[vcat]subtitles='{esc}'[vout]")
        video_label = "[vout]"

    audio_label = None
    if voices:
        offset = len(clips)
        for j, voice in enumerate(voices):
            inputs += ["-i", str((base / voice["file"]).resolve())]
            delay = int(float(voice.get("start", 0)) * 1000)
            chain = voice_filter(voice)
            chain = f"{chain}," if chain else ""
            filters.append(f"[{offset + j}:a]{chain}adelay={delay}|{delay}[a{j}]")
        mix_in = "".join(f"[a{j}]" for j in range(len(voices)))
        filters.append(
            f"{mix_in}amix=inputs={len(voices)}:duration=longest:normalize=0,apad[aout]"
        )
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

    meta = cfg.get("upload")
    if meta:
        packet = output.with_name(output.stem + "-upload-packet.md")
        tags = ", ".join(meta.get("tags", []))
        packet.write_text(
            f"# {meta.get('title', output.stem)}\n\n"
            f"{meta.get('description', '')}\n\n"
            f"태그: {tags}\n",
            encoding="utf-8",
        )
        print(f"upload packet: {packet}")

    print(f"done: {output}")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="ShortsForge — 쇼츠 조립 도구")
    parser.add_argument("config", type=Path, help="프로젝트 설정 JSON")
    args = parser.parse_args()
    build(args.config.resolve())


if __name__ == "__main__":
    main()
