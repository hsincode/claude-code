"""原作の台詞の区間 [t0, t1] から声だけを取り出す（Demucs）。結果は work/clips/ にためる。

make.py から呼ばれる（torch が重いので uv の一時環境で動かす）:
  uv run -q --index https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match \
     --with demucs --with soundfile --with "torch==2.15.0+cpu" python -I tools/clip.py SRC T0 T1 OUT.wav [raw]
raw を付けると分離せず原音のまま（効果音や息づかいごと使いたいとき）。
"""
import subprocess
import sys
import tempfile

import numpy as np
import soundfile as sf

src, t0, t1, out = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
raw = len(sys.argv) > 5 and sys.argv[5] == "raw"
PAD = 1.0  # 分離の前後に余白（端の音がにごらないように）
with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
    a = max(0.0, t0 - PAD)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(a), "-t", str(t1 - a + PAD), "-i", src, "-vn",
                    "-ac", "2", "-ar", "44100", tmp.name], check=True)
    x, sr = sf.read(tmp.name, dtype="float32")
    if not raw:
        import torch
        from demucs.apply import apply_model
        from demucs.pretrained import get_model
        m = get_model("htdemucs")
        m.eval()
        w = torch.from_numpy(x.T.copy())
        ref = w.mean(0)
        w = (w - ref.mean()) / (ref.std() + 1e-8)
        with torch.no_grad():
            y = apply_model(m, w[None], device="cpu", split=True, overlap=0.25, progress=False)[0]
        y = y * ref.std() + ref.mean()
        x = y[m.sources.index("vocals")].T.numpy()
    i0 = int((t0 - a) * sr)
    x = x[i0:i0 + int((t1 - t0) * sr)].mean(1)
    f = int(0.03 * sr)
    x[:f] *= np.linspace(0, 1, f)
    x[-f:] *= np.linspace(1, 0, f)
    sf.write(out, x, sr)
