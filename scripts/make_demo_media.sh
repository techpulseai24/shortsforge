#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p demo
ffmpeg -y -f lavfi -i testsrc2=size=720x1280:rate=24:duration=3 -c:v libx264 -pix_fmt yuv420p demo/clip1.mp4
ffmpeg -y -f lavfi -i smptebars=size=720x1280:rate=24:duration=3 -c:v libx264 -pix_fmt yuv420p demo/clip2.mp4
ffmpeg -y -f lavfi -i sine=frequency=440:duration=1 -c:a libmp3lame demo/voice1.mp3
echo "데모 미디어 준비 완료: demo/"
echo "실행: python3 shortsforge.py examples/demo.json"
