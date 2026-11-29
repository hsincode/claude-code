"""ショットの主役の横位置（0〜1）を BiRefNet の前景マスクから求める。結果は work/autox.json にためる（"キー:コマ"）。

モデル: 環境変数 BIREFNET_ONNX、なければ ~/.cache/anime-recap/birefnet.onnx
（onnx-community/BiRefNet-ONNX の onnx/model.onnx、約 970MB）。1 コマ CPU で数秒。
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import media  # noqa: E402

CACHE = media.ROOT / "work/autox.json"
MODEL = Path(os.environ.get("BIREFNET_ONNX", Path.home() / ".cache/anime-recap/birefnet.onnx"))
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)
_sess = None


def _grab(key, f):
    fps = media.probe(key)["fps"]
    raw = subprocess.run(["ffmpeg", "-v", "fatal", "-nostdin", "-ss", f"{f / fps + 0.001:.4f}", "-i",
                          str(media.path(key)), "-frames:v", "1", "-vf", "scale=1024:1024", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE).stdout
    return np.frombuffer(raw, np.uint8).reshape(1024, 1024, 3)


def autox(items: list[tuple[str, int]]) -> dict:
    """[(キー, コマ)] → {(キー, コマ): 横位置}。モデルがなければ中央（0.5）。"""
    global _sess
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    todo = [(k, f) for k, f in items if f"{k}:{f}" not in cache]
    if todo and not MODEL.exists():
        print(f"autox: モデルがない（{MODEL}）。中央で切る", file=sys.stderr)
        return {(k, f): cache.get(f"{k}:{f}", 0.5) for k, f in items}
    if todo:
        import onnxruntime as ort
        if _sess is None:
            so = ort.SessionOptions()
            so.intra_op_num_threads = os.cpu_count() or 8
            _sess = ort.InferenceSession(str(MODEL), so, providers=["CPUExecutionProvider"])
        name = _sess.get_inputs()[0].name
        for i, (k, f) in enumerate(todo):
            x = (_grab(k, f).astype(np.float32) / 255.0 - MEAN) / STD
            y = _sess.run(None, {name: x.transpose(2, 0, 1)[None].astype(np.float32)})[-1].squeeze()
            m = 1 / (1 + np.exp(-y))
            m = np.where(m > 0.5, m, 0)
            h, w = m.shape
            mw = m * np.linspace(1.4, 0.6, h)[:, None]          # 上（顔のある側）を重く
            tot = mw.sum()
            cx = float((mw.sum(0) * np.arange(w)).sum() / tot / w) if tot > 0.01 * h * w else 0.5
            cache[f"{k}:{f}"] = round(cx, 3)
            CACHE.write_text(json.dumps(cache))
            print(f"autox {i + 1}/{len(todo)} {k}:{f} -> {cache[f'{k}:{f}']}", flush=True)
    return {(k, f): cache[f"{k}:{f}"] for k, f in items}
