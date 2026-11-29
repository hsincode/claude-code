"""ナレーションの合成（Edge 読み上げの Brian 多言語、+60%）。

文ごとに mp3 と単語の時刻を work/tts/<hash>.{mp3,json} に置く（同じ文は作り直さない）。
台本の表記: {表示|よみ} … 字幕は「表示」、読み上げは「よみ」。
"""
import asyncio
import hashlib
import json
import re
import subprocess
from pathlib import Path

import edge_tts

ROOT = Path(__file__).resolve().parent.parent
VOICE = "en-US-BrianMultilingualNeural"
RATE = "+60%"
CACHE = ROOT / "work/tts"
RUBY = re.compile(r"\{([^|}]+)\|([^}]+)\}")
PUNCT = "、。，．！？!?「」『』（）()・…― 　"


def display(s: str) -> str:
    return RUBY.sub(lambda m: m.group(1), s)


def speak(s: str) -> str:
    return RUBY.sub(lambda m: m.group(2), s)


def key(text: str) -> str:
    return hashlib.sha1(f"{VOICE}|{RATE}|{text}".encode()).hexdigest()[:16]


async def _synth(text: str, mp3: Path, js: Path):
    c = edge_tts.Communicate(text, VOICE, rate=RATE, boundary="WordBoundary")
    audio = bytearray()
    words = []
    async for ch in c.stream():
        if ch["type"] == "audio":
            audio += ch["data"]
        elif ch["type"] == "WordBoundary":
            words.append({"t": ch["offset"] / 1e7, "d": ch["duration"] / 1e7, "w": ch["text"]})
    mp3.write_bytes(bytes(audio))
    dur = float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp3)]).decode())
    js.write_text(json.dumps({"text": text, "dur": dur, "words": words}, ensure_ascii=False))


def synth(text: str) -> dict:
    """読み上げ文 → {mp3, dur, words}（キャッシュあり）。"""
    CACHE.mkdir(parents=True, exist_ok=True)
    k = key(text)
    mp3, js = CACHE / f"{k}.mp3", CACHE / f"{k}.json"
    if not js.exists():
        for i in range(4):
            try:
                asyncio.run(_synth(text, mp3, js))
                break
            except Exception as e:  # 一時的な失敗は数回やり直す
                if i == 3:
                    raise
                print("retry", e)
    d = json.loads(js.read_text())
    d["mp3"] = str(mp3)
    return d


def chunk_times(chunks_speak: list[str], words: list[dict], dur: float) -> list[tuple[float, float]]:
    """字幕の区切り（読み上げ文の断片）ごとの開始・終了時刻を単語の時刻から求める。"""
    # 単語の文字を 1 字ずつ時刻に展開する（記号は除く）
    chars = []
    for w in words:
        t = [c for c in w["w"] if c not in PUNCT]
        for i, c in enumerate(t):
            chars.append((c, w["t"] + w["d"] * i / max(1, len(t)), w["t"] + w["d"] * (i + 1) / max(1, len(t))))
    stream = "".join(c for c, _, _ in chars)
    out = []
    pos = 0
    for ch in chunks_speak:
        s = "".join(c for c in ch if c not in PUNCT)
        if not s:
            out.append(None)
            continue
        j = stream.find(s[:2], pos) if len(s) >= 2 else stream.find(s, pos)
        if j < 0:
            j = pos
        k = min(len(chars) - 1, j + len(s) - 1)
        out.append([chars[min(j, len(chars) - 1)][1], chars[k][2]])
        pos = j + len(s)
    # 隙間を詰める: 次の断片の頭まで表示しておく
    res = []
    for i, v in enumerate(out):
        if v is None:
            continue
        res.append(v)
    for i in range(len(res) - 1):
        res[i][1] = res[i + 1][0]
    if res:
        res[0][0] = 0.0
        res[-1][1] = dur
    return [tuple(v) for v in res]
