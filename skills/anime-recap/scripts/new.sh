#!/usr/bin/env bash
# 要約動画の作業場所を作る。
#   new.sh <作業場所> <キー=素材> [<キー=素材> ...] [--bgm 曲ファイル]
#   例: new.sh ~/ghq/github.com/hsincode/frieren-recap ep01=~/Downloads/ep01.mkv ep02=~/Downloads/ep02.mkv
# キーは英数字（台本で "ep02:12345" のように使う）。最初のものが既定。BGM を省くと Kiiiu_「lucky2」を取ってくる。
set -euo pipefail
SKILL="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$1"; shift
BGM=""
PAIRS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --bgm) BGM="$2"; shift 2 ;;
    *) PAIRS+=("$1"); shift ;;
  esac
done
[ ${#PAIRS[@]} -gt 0 ] || { echo "素材を 1 つ以上（キー=パス）"; exit 1; }
mkdir -p "$DEST"/{src,work,audio,out,tools}
cp -n "$SKILL"/template/make.py "$DEST"/
cp -n "$SKILL"/template/tools/*.py "$DEST"/tools/
for p in "${PAIRS[@]}"; do
  key="${p%%=*}"; f="${p#*=}"; f="${f/#\~/$HOME}"
  [ -f "$f" ] || { echo "ない: $f"; exit 1; }
  ext="${f##*.}"
  ln -sfn "$(realpath "$f")" "$DEST/src/$key.${ext,,}"
done
if [ -n "$BGM" ]; then
  ffmpeg -v error -y -i "$BGM" -ar 48000 -ac 2 "$DEST/audio/bgm.wav"
elif [ ! -f "$DEST/audio/bgm.wav" ]; then
  # Kiiiu_「lucky2」（YouTube の Topic 版、144 秒。足りない分は make.py が頭からつなぐ）
  yt-dlp -q -x --audio-format wav -o "$DEST/audio/lucky2.%(ext)s" "https://www.youtube.com/watch?v=wquWbPra-iQ"
  ln -sfn lucky2.wav "$DEST/audio/bgm.wav"
fi
if [ ! -f "$DEST/script.py" ]; then
  first="${PAIRS[0]%%=*}"
  cat > "$DEST/script.py" <<PY
"""台本。書き方は ~/.claude/skills/anime-recap/references/example_script.py の頭、語り口は style.md。"""
TITLE = "要約"

BEATS = [
    dict(say=["ここに語り。"], shots=["$first:0"]),
]
PY
fi
cd "$DEST"
[ -d .venv ] || uv venv -q --python 3.12 .venv
uv pip install -q --python .venv/bin/python numpy opencv-python-headless soundfile edge-tts pillow onnxruntime
mkdir -p ~/.cache/anime-recap
if [ ! -e ~/.cache/anime-recap/birefnet.onnx ]; then
  echo "BiRefNet がない: ~/.cache/anime-recap/birefnet.onnx（onnx-community/BiRefNet-ONNX の onnx/model.onnx）。ないと切り抜きは中央になる"
fi
echo "作業場所: $DEST"
