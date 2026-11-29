"""素材ごとにプロキシ（横 480）を作り、カットを検出してショット表 work/shots_<キー>.json を作る。

  .venv/bin/python tools/scan.py            # src/ の全部（済んだものは飛ばす）
  .venv/bin/python tools/scan.py ep01 ep02  # 指定したものだけ
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import media  # noqa: E402

ROOT = media.ROOT
W, H = 128, 72


def proxy(key):
    out = ROOT / f"work/proxy/{key}.mp4"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    fps = media.probe(key)["fps"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(media.path(key)), "-vf", "scale=480:-2",
                    "-r", f"{fps:.6f}", "-c:v", "libx264", "-crf", "27", "-g", "24", "-an", str(out)], check=True)
    return out


def detect(d, hi=11.0, ratio=2.4):
    """差分の山: 両隣 3 コマの最大の ratio 倍以上で、絶対値も hi 以上。"""
    cuts = []
    for i in range(1, len(d)):
        if d[i] < hi:
            continue
        nb = np.concatenate([d[max(0, i - 3):i], d[i + 1:i + 4]])
        if nb.size and d[i] >= ratio * max(nb.max(), 1e-3):
            cuts.append(i)
    return cuts


def scan(key):
    dst = ROOT / f"work/shots_{key}.json"
    if dst.exists():
        print(key, "済み")
        return
    p = proxy(key)
    pr = subprocess.Popen(["ffmpeg", "-v", "fatal", "-nostdin", "-i", str(p), "-vf", f"scale={W}:{H}:flags=area",
                           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    fs = W * H * 3
    prev, diff, luma = None, [], []
    while True:
        buf = pr.stdout.read(fs * 64)
        if not buf:
            break
        k = len(buf) // fs
        a = np.frombuffer(buf[:k * fs], np.uint8).reshape(k, H, W, 3).astype(np.float32)
        for f in a:
            diff.append(0.0 if prev is None else float(np.abs(f - prev).mean()))
            luma.append(float(f.mean()))
            prev = f
    pr.wait()
    d, L = np.array(diff), np.array(luma)
    cuts = detect(d)
    starts, ends = [0] + cuts, cuts + [len(d)]
    out = [dict(s=int(s), e=int(e), motion=float(d[s + 1:e].mean()) if e - s > 1 else 0.0,
                luma=float(L[s:e].mean())) for s, e in zip(starts, ends) if e - s >= 2]
    dst.write_text(json.dumps(out))
    print(f"{key}: {len(d)} コマ, {len(out)} ショット")


if __name__ == "__main__":
    for k in (sys.argv[1:] or list(media.sources())):
        scan(k)
