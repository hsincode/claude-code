"""素材（src/<キー>.mp4|mkv）の読み込み。キーはファイル名から拡張子を除いたもの（例: hf1, ep01）。"""
import functools
import json
import subprocess
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DENOISE = "hqdn3d=luma_spatial=1.2:chroma_spatial=1.2:luma_tmp=2.5:chroma_tmp=2.5"
EXTS = (".mp4", ".mkv", ".webm", ".mov", ".m4v")


def sources() -> dict[str, Path]:
    return {p.stem: p for p in sorted((ROOT / "src").iterdir()) if p.suffix.lower() in EXTS}


def path(key: str) -> Path:
    return sources()[key]


def default_key() -> str:
    return next(iter(sources()))


@functools.lru_cache(None)
def probe(key: str) -> dict:
    out = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height,r_frame_rate:format=duration", "-of", "json",
                                   str(path(key))])
    j = json.loads(out)
    st = j["streams"][0]
    a, b = st["r_frame_rate"].split("/")
    return dict(w=int(st["width"]), h=int(st["height"]), fps=int(a) / int(b), rate=st["r_frame_rate"],
                dur=float(j["format"]["duration"]))


@functools.lru_cache(None)
def shots(key: str) -> list[dict]:
    p = ROOT / f"work/shots_{key}.json"
    return json.loads(p.read_text()) if p.exists() else []


def shot_end(key: str, f0: int) -> int:
    for s in shots(key):
        if s["s"] <= f0 < s["e"]:
            return s["e"]
    return f0 + int(10 * probe(key)["fps"])


def decode(key: str, f0: int, n: int, speed: float = 1.0, denoise: bool = True) -> np.ndarray:
    """f0 コマ目から n コマ（speed 倍速、0 で止め絵）を原寸 RGB で返す。"""
    pr = probe(key)
    w, h, fps = pr["w"], pr["h"], pr["fps"]
    m = max(1, int(np.ceil(n * speed)) + 1)
    cmd = ["ffmpeg", "-v", "fatal", "-nostdin", "-ss", f"{f0 / fps + 0.001:.4f}", "-i", str(path(key)),
           "-frames:v", str(m)] + (["-vf", DENOISE] if denoise else []) + ["-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE).stdout
    k = len(raw) // (w * h * 3)
    if k == 0:
        return np.zeros((n, h, w, 3), np.uint8)
    arr = np.frombuffer(raw[:k * w * h * 3], np.uint8).reshape(k, h, w, 3)
    idx = np.minimum((np.arange(n) * speed).astype(int), k - 1)
    return arr[idx]


def grab(key: str, t: float, width: int, proxy: bool = True) -> np.ndarray:
    """t 秒のコマを横 width で（一覧用。プロキシがあればそちらから）。"""
    pr = probe(key)
    p = ROOT / f"work/proxy/{key}.mp4"
    src = p if proxy and p.exists() else path(key)
    hh = int(round(width * pr["h"] / pr["w"]))
    raw = subprocess.run(["ffmpeg", "-v", "fatal", "-nostdin", "-ss", f"{max(0.0, t):.4f}", "-i", str(src),
                          "-frames:v", "1", "-vf", f"scale={width}:{hh}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         stdout=subprocess.PIPE).stdout
    if len(raw) != width * hh * 3:
        return np.full((hh, width, 3), 40, np.uint8)
    return np.frombuffer(raw, np.uint8).reshape(hh, width, 3)
