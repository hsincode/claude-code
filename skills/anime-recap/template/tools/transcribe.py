"""素材の台詞を書き起こす（時刻つき、1 行ずつ追記）→ work/transcript_<キー>.txt

  uv run -q --with faster-whisper --with "av<14" python -I tools/transcribe.py hf1
CPU で尺の 0.6 倍ほどかかる（2 時間の映画で約 70 分）。重い処理と並べると遅くなる。台本の裏取りに使う。
"""
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import media  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

for key in sys.argv[1:] or list(media.sources()):
    out = media.ROOT / f"work/transcript_{key}.txt"
    with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(media.path(key)), "-vn", "-ac", "1", "-ar", "16000",
                        tmp.name], check=True)
        m = WhisperModel("large-v3", device="cpu", compute_type="int8")
        segs, _ = m.transcribe(tmp.name, language="ja", vad_filter=True, beam_size=1,
                               condition_on_previous_text=False)
        with open(out, "w") as f:
            for s in segs:
                f.write(f"{s.start:8.1f} {s.end:8.1f} {s.text.strip()}\n")
                f.flush()
    print("->", out)
