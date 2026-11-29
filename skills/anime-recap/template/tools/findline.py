"""原作の台詞の正確な時刻を探す（単語ごとの時刻）。clip の区間決めに使う。

  uv run -q --with faster-whisper --with "av<14" python -I tools/findline.py hf1 2068 2090
"""
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import media  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

key, t0, t1 = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t0), "-t", str(t1 - t0), "-i", str(media.path(key)),
                    "-vn", "-ac", "1", "-ar", "16000", tmp.name], check=True)
    m = WhisperModel("large-v3", device="cpu", compute_type="int8")
    segs, _ = m.transcribe(tmp.name, language="ja", word_timestamps=True, beam_size=5)
    for s in segs:
        print(f"[{t0 + s.start:8.2f} - {t0 + s.end:8.2f}] {s.text.strip()}")
        print("   " + " ".join(f"{w.word.strip()}@{t0 + w.start:.2f}-{t0 + w.end:.2f}" for w in s.words))
