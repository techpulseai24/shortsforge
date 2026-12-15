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


def write_ass(path: Path, subs: list[dict], width: int, height: int) -> None:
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
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for sub in subs:
        text = sub["text"].replace("\n", r"\N")
        if sub.get("speaker"):
            text = f"[{sub['speaker']}] {text}"
        lines.append(
            f"Dialogue: 0,{ass_time(float(sub['start']))},{ass_time(float(sub['end']))},"
            f"Default,,0,0,0,,{text}"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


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
    if cfg.get("subtitles"):
        ass_path = output.with_suffix(".ass")
        write_ass(ass_path, cfg["subtitles"], width, height)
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
            filters.append(f"[{offset + j}:a]adelay={delay}|{delay}[a{j}]")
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
