#!/usr/bin/env python3
"""ShortsForge: 클립·음성·자막을 합쳐 세로 쇼츠 영상을 만드는 도구."""
import argparse, json, subprocess, sys, tempfile
from pathlib import Path

def run(cmd):
    print("+", " ".join(map(str, cmd)))
    subprocess.run(cmd, check=True)

def build(config_path):
    cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
    base = Path(config_path).parent
    width = cfg.get("width", 720); height = cfg.get("height", 1280)
    clips = cfg["clips"]; output = base / cfg.get("output", "output.mp4")
    with tempfile.TemporaryDirectory() as td:
        td = Path(td); parts = []
        for i, clip in enumerate(clips):
            src = base / clip["file"]; part = td / f"part{i}.mp4"
            vf = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},setsar=1"
            cmd = ["ffmpeg","-y","-i",str(src)]
            if clip.get("start") is not None: cmd += ["-ss", str(clip["start"])]
            if clip.get("duration") is not None: cmd += ["-t", str(clip["duration"])]
            cmd += ["-vf", vf, "-r","30","-c:v","libx264","-pix_fmt","yuv420p","-an",str(part)]
            run(cmd); parts.append(part)
        concat = td / "concat.txt"
        concat.write_text("\n".join(f"file '{p}'" for p in parts), encoding="utf-8")
        silent = td / "silent.mp4"
        run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(concat),"-c","copy",str(silent)])
        current = silent
        voices = cfg.get("voices", [])
        if voices:
            cmd = ["ffmpeg","-y","-i",str(current)]
            for v in voices: cmd += ["-i", str(base / v["file"])]
            filters = []
            for idx, v in enumerate(voices, start=1):
                delay = int(v.get("at", 0) * 1000)
                filters.append(f"[{idx}:a]adelay={delay}|{delay}[a{idx}]")
            labels = "".join(f"[a{idx}]" for idx in range(1, len(voices)+1))
            filters.append(f"{labels}amix=inputs={len(voices)}:normalize=0[aout]")
            voiced = td / "voiced.mp4"
            cmd += ["-filter_complex",";".join(filters),"-map","0:v","-map","[aout]","-c:v","copy","-c:a","aac",str(voiced)]
            run(cmd); current = voiced
        subs = cfg.get("subtitles")
        if subs:
            sub_path = (base / subs).resolve()
            final = td / "final.mp4"
            style = cfg.get("subtitle_style", "FontSize=22,PrimaryColour=&HFFFFFF,OutlineColour=&H000000,BorderStyle=1,Outline=2,Alignment=2,MarginV=60")
            run(["ffmpeg","-y","-i",str(current),"-vf",f"subtitles={sub_path}:force_style='{style}'","-c:a","copy",str(final)])
            current = final
        run(["ffmpeg","-y","-i",str(current),"-c","copy",str(output)])
    print(f"완료: {output}")
    thumb = cfg.get("thumbnail")
    if thumb:
        at = thumb.get("at", 1); out = base / thumb.get("output", "thumbnail.jpg")
        run(["ffmpeg","-y","-ss",str(at),"-i",str(output),"-frames:v","1",str(out)])
        print(f"썸네일: {out}")

if __name__ == "__main__":
    p = argparse.ArgumentParser(description="ShortsForge 쇼츠 편집기")
    p.add_argument("config", help="설정 JSON 파일 경로")
    args = p.parse_args()
    try:
        build(args.config)
    except subprocess.CalledProcessError as e:
        print(f"ffmpeg 오류: {e}", file=sys.stderr); sys.exit(1)
