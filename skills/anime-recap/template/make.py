"""アニメ要約動画の書き出し。台本は script.py。

  .venv/bin/python make.py tts              ナレーションを合成して各文の時刻と総尺を表示
  .venv/bin/python make.py plan             上に加えてカットの割り当て
  .venv/bin/python make.py sheet            全カットを縦長に切り抜いた一覧（work/plan_*.jpg）
  .venv/bin/python make.py render --draft   下書き（540x720 を拡大、速い）
  .venv/bin/python make.py render           本番（out/<TITLE>.mp4）

台本の書き方は README と script.py の頭を見る。
"""
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))
import media  # noqa: E402
import tts  # noqa: E402
from script import BEATS, TITLE  # noqa: E402

W, H = 1080, 1440            # 3:4 の縦長（元動画は 720x960）
GAP = 0.10                   # 文と文の間
CLIP_GAP = 0.30              # 原作音声の前後の間
LEAD = 0.25                  # 頭の間
TAIL = 1.6                   # 最後の余韻
BGM_DB = -13                 # 語りに対する BGM（元動画の実測）
LOUD = -11                   # 仕上がりの音量（LUFS）
FONT = "Noto Sans CJK JP"
LINE = 16                    # 1 行の字数の目安
TOP_H = 1.0                  # 素材の上から何割を使うか（字幕が焼き込まれた素材は 0.78 ほどにして下の帯を外す）
BGM = ROOT / "audio/bgm.wav"
KEY0 = media.default_key()
FPS = media.probe(KEY0)["fps"]
RATE = media.probe(KEY0)["rate"]
CLIP_CMD = ["uv", "run", "-q", "--index", "https://download.pytorch.org/whl/cpu", "--index-strategy",
            "unsafe-best-match", "--with", "demucs", "--with", "soundfile", "--with", "torch==2.15.0+cpu",
            "python", "-I", str(ROOT / "tools/clip.py")]


@dataclass
class Cut:
    key: str
    f0: int          # 素材のコマ番号
    x: float | None  # 切り抜きの横位置（0=左端, 1=右端, None=主役に自動で合わせる）
    zoom: float      # 終わりの拡大率
    t0: float = 0.0  # 動画上の開始秒
    dur: float = 0.0
    speed: float = 1.0
    hold: bool = False


SHOT = re.compile(r"^(?:(?P<key>[^:@*!]+):)?(?P<f>\d+)(?:@(?P<x>[\d.]+))?(?:\*(?P<z>[\d.]+))?(?P<hold>!)?$")


def parse_shot(s: str) -> Cut:
    """"[キー:]コマ[@横位置][*寄り][!]"  例: "12345"  "ep02:12345@0.3"  "12345*1.12"  "12345!"（止め絵）"""
    m = SHOT.match(s.strip())
    if not m:
        raise ValueError(f"ショットの書き方が違う: {s}")
    return Cut(m["key"] or KEY0, int(m["f"]), float(m["x"]) if m["x"] else None,
               float(m["z"]) if m["z"] else 1.06, hold=bool(m["hold"]))


CLIP = re.compile(r"^(?:(?P<key>[^@]+)@)?(?P<segs>[\d.\-+]+)$")


def parse_clip(s: str) -> tuple[str, list[tuple[float, float]]]:
    """"[キー@]開始-終了[+開始-終了...]"（秒）  例: "hf1@2076.2-2078.4+2083.5-2088.7" """
    m = CLIP.match(s.strip())
    if not m:
        raise ValueError(f"clip の書き方が違う: {s}")
    segs = [tuple(float(v) for v in seg.split("-")) for seg in m["segs"].split("+")]
    return m["key"] or KEY0, segs


@dataclass
class Sent:
    disp: str
    t0: float = 0.0
    dur: float = 0.0
    wav: str = ""
    clip: bool = False
    seg: tuple | None = None      # 原作音声のとき (キー, 開始秒)
    chunks: list = field(default_factory=list)   # [(表示, t0, t1)]


def split_chunks(text: str) -> list[str]:
    """文を字幕の断片に分ける（読点・句点で切る。4 字以下の断片は次とつなぐ）。"""
    out, cur = [], ""
    for c in text:
        cur += c
        if c in "、。！？":
            out.append(cur)
            cur = ""
    if cur.strip():
        out.append(cur)
    merged = []
    for c in out:
        if merged and len(tts.display(merged[-1]).strip("、。")) <= 4:
            merged[-1] += c
        else:
            merged.append(c)
    return merged


def clean(s: str) -> str:
    return tts.display(s).strip("、。 ").replace("、", " ").replace("。", " ")


def clip_wav(key: str, a: float, b: float, raw: bool) -> str:
    out = ROOT / f"work/clips/{key}_{a:.2f}_{b:.2f}{'_raw' if raw else ''}.wav"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        print(f"clip {key} {a}-{b} を切り出し中…", flush=True)
        subprocess.run(CLIP_CMD + [str(media.path(key)), str(a), str(b), str(out)] + (["raw"] if raw else []),
                       check=True, stderr=subprocess.DEVNULL)
    return str(out)


def build():
    sents_all, beats = [], []
    t = LEAD
    for b in BEATS:
        bs = []
        if "clip" in b:
            # 原作音声: 区間ごとに 1 文。字幕は text を "|" で区間に分け、区間内は字数で按分
            key, segs = parse_clip(b["clip"])
            texts = b["text"].split("|")
            assert len(texts) == len(segs), f"text の | の数と区間の数が合わない: {b['clip']}"
            t += CLIP_GAP - GAP
            for (a, e), txt in zip(segs, texts):
                dur = e - a
                s = Sent(tts.display(txt), t, dur, clip_wav(key, a, e, b.get("raw", False)), True, (key, a))
                parts = [clean(p) for p in split_chunks(txt)]
                n = sum(len(p) for p in parts) or 1
                c0 = t
                for p in parts:
                    c1 = c0 + dur * len(p) / n
                    s.chunks.append((f"「{p}」", c0, c1))
                    c0 = c1
                bs.append(s)
                t += dur + GAP
            t += CLIP_GAP - GAP
        else:
            for line in b["say"]:
                d = tts.synth(tts.speak(line))
                s = Sent(tts.display(line), t, d["dur"], d["mp3"])
                parts = split_chunks(line)
                times = tts.chunk_times([tts.speak(p) for p in parts], d["words"], d["dur"])
                for p, (a, e) in zip(parts, times):
                    s.chunks.append((clean(p), t + a, t + e))
                bs.append(s)
                t += d["dur"] + GAP
        beats.append((b, bs))
        sents_all += bs
    total = t - GAP + TAIL
    # 字幕は次の断片の頭まで出しておく（文と文の間で消えないように）
    allc = [c for s in sents_all for c in s.chunks]
    for i in range(len(allc) - 1):
        if allc[i + 1][1] - allc[i][2] < 0.5:
            allc[i] = (allc[i][0], allc[i][1], allc[i + 1][1])
    k = 0
    for s in sents_all:
        s.chunks = allc[k:k + len(s.chunks)]
        k += len(s.chunks)

    cuts = []
    for i, (b, bs) in enumerate(beats):
        a = bs[0].t0 if i else 0.0
        e = beats[i + 1][1][0].t0 if i + 1 < len(beats) else total
        if "clip" in b and not b.get("shots"):
            # 原作音声で絵の指定がなければ、その場面の絵を音に合わせて流す
            for j, s in enumerate(bs):
                key, sa = s.seg
                c0 = a if j == 0 else s.t0
                c1 = bs[j + 1].t0 if j + 1 < len(bs) else e
                f0 = int(round((sa - (s.t0 - c0)) * FPS))
                cuts.append(Cut(key, f0, b.get("x"), 1.03, c0, c1 - c0, 1.0))
            continue
        shots = [parse_shot(x) for x in b["shots"]]
        bounds = a + np.arange(len(shots) + 1) / len(shots) * (e - a)
        for c, s0, s1 in zip(shots, bounds[:-1], bounds[1:]):
            c.t0, c.dur = float(s0), float(s1 - s0)
            avail = (media.shot_end(c.key, c.f0) - c.f0) / media.probe(c.key)["fps"]
            c.speed = 1.0 if avail >= c.dur else max(0.5, avail / c.dur)
            cuts.append(c)
    need = [(c.key, c.f0 + 6) for c in cuts if c.x is None]
    if need:
        from autox import autox
        ax = autox(need)
        for c in cuts:
            if c.x is None:
                c.x = ax[(c.key, c.f0 + 6)]
    return sents_all, cuts, total


def wrap(s: str) -> str:
    if len(s) <= LINE + 1:
        return s
    mid = len(s) / 2
    best, bi = 1e9, len(s) // 2
    for i in range(3, len(s) - 2):
        score = abs(i - mid) - (3 if s[i - 1] in "をにがはでとのへもや " else 0) - (2 if s[i - 1] in "たてり" else 0)
        if score < best:
            best, bi = score, i
    return s[:bi].rstrip() + r"\N" + s[bi:].lstrip()


def ass_time(t: float) -> str:
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def write_ass(sents, path: Path):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{FONT},60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,1,0,1,4.2,1.5,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for s in sents:
        for txt, a, e in s.chunks:
            if txt:
                lines.append(f"Dialogue: 0,{ass_time(a)},{ass_time(e)},Sub,,0,0,0,,"
                             f"{{\\pos({W // 2},{int(H * 0.69)})}}{wrap(txt)}")
    path.write_text(head + "\n".join(lines) + "\n")


def render_cut(c: Cut, n: int, scale: float):
    """3:4 に切り抜き、ゆっくり寄る。scale は下書き用の縮小率。"""
    pr = media.probe(c.key)
    sw, sh = pr["w"], pr["h"] * TOP_H
    frames = media.decode(c.key, c.f0, n, 0.0 if c.hold else c.speed)
    ow, oh = int(W * scale), int(H * scale)
    cw = min(sw, sh * 3 / 4)
    out = []
    for i, fr in enumerate(frames):
        p = i / max(1, n - 1)
        p = p * p * (3 - 2 * p) * 0.6 + p * 0.4
        z = 1.0 + (c.zoom - 1.0) * p
        cx = float(np.clip(c.x * sw, cw / 2, sw - cw / 2))
        k = ow / (cw / z)
        M = np.array([[k, 0, ow / 2 - cx * k], [0, k, oh / 2 - sh / 2 * k]], np.float32)
        out.append(cv2.warpAffine(fr, M, (ow, oh), flags=cv2.INTER_LANCZOS4 if scale == 1 else cv2.INTER_AREA,
                                  borderMode=cv2.BORDER_REFLECT))
    return out


def load(path, sr, ch):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", str(ch), "-ar", str(sr), "-"],
                         stdout=subprocess.PIPE).stdout
    a = np.frombuffer(raw, np.float32)
    return a.reshape(-1, ch) if ch > 1 else a


def rms(x):
    x = x[np.abs(x) > 1e-3]
    return float(np.sqrt(np.mean(x ** 2))) if len(x) else 1.0


def mix_audio(sents, total, path: Path):
    import soundfile as sf
    sr = 48000
    n = int(total * sr) + sr
    narr = [load(s.wav, sr, 1) for s in sents]
    ref = rms(np.concatenate([a for a, s in zip(narr, sents) if not s.clip]))
    voice = np.zeros(n, np.float32)
    for a, s in zip(narr, sents):
        if s.clip:
            a = a * (ref / rms(a))          # 原作の声を語りと同じ大きさに
        i = int(s.t0 * sr)
        voice[i:i + len(a)] += a[:n - i]
    one = load(BGM, sr, 2)
    bgm = one
    xf = 2 * sr
    while len(bgm) < n:                     # 足りなければ曲の頭からつなぐ（2 秒のクロスフェード）
        ramp = np.linspace(0, 1, xf)[:, None]
        bgm = np.concatenate([bgm[:-xf], bgm[-xf:] * (1 - ramp) + one[:xf] * ramp, one[xf:]])
    bgm = bgm[:n].copy()
    fade, end = int(2.5 * sr), int(total * sr)
    bgm[end - fade:end] *= np.linspace(1, 0, fade)[:, None]
    bgm[end:] = 0
    g = 0.25 / ref
    out = voice[:, None] * g + bgm * (0.25 / rms(bgm.mean(1)) * 10 ** (BGM_DB / 20))
    tmp = path.with_suffix(".raw.wav")
    sf.write(tmp, out, sr, subtype="FLOAT")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp), "-af", f"loudnorm=I={LOUD}:TP=-1.0:LRA=11",
                    "-ar", str(sr), str(path)], check=True)
    tmp.unlink()


def render(draft: bool):
    sents, cuts, total = build()
    out = ROOT / "out" / ("draft.mp4" if draft else f"{TITLE}.mp4")
    out.parent.mkdir(exist_ok=True)
    ass = ROOT / "work/subs.ass"
    write_ass(sents, ass)
    wav = ROOT / "work/mix.wav"
    mix_audio(sents, total, wav)
    scale = 0.5 if draft else 1.0
    ow, oh = int(W * scale), int(H * scale)
    nframes = int(round(total * FPS))
    vf = f"scale={W}:{H}:flags=bicubic,ass={ass}" if draft else f"ass={ass}"
    enc = subprocess.Popen([
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{ow}x{oh}", "-r", RATE,
        "-i", "-", "-i", str(wav), "-vf", vf, "-c:v", "libx264", "-preset", "veryfast" if draft else "slow",
        "-crf", "26" if draft else "17", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
        "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    done = 0
    for i, c in enumerate(cuts):
        end = int(round((c.t0 + c.dur) * FPS)) if i + 1 < len(cuts) else nframes
        if end - done <= 0:
            continue
        for fr in render_cut(c, end - done, scale):
            enc.stdin.write(fr.tobytes())
        done = end
        print(f"\r{i + 1}/{len(cuts)}", end="", flush=True)
    enc.stdin.close()
    enc.wait()
    print("\n->", out, f"{total:.1f}s")


def sheet():
    from PIL import Image, ImageDraw, ImageFont
    sents, cuts, total = build()
    tw, th, per = 180, 240, 40
    fp = Path("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc")
    font = ImageFont.truetype(str(fp), 15) if fp.exists() else ImageFont.load_default()
    for pi in range(0, len(cuts), per):
        group = cuts[pi:pi + per]
        sh = Image.new("RGB", (10 * (tw + 4), ((len(group) + 9) // 10) * (th + 4)), (20, 20, 24))
        for j, c in enumerate(group):
            fr = media.decode(c.key, c.f0 + 4, 1, 1.0, denoise=False)[0]
            pr = media.probe(c.key)
            uh = int(pr["h"] * TOP_H)
            cw = int(min(pr["w"], uh * 3 / 4))
            cx = int(np.clip(c.x * pr["w"], cw / 2, pr["w"] - cw / 2))
            im = Image.fromarray(fr[:uh, cx - cw // 2: cx + cw // 2]).resize((tw, th))
            d = ImageDraw.Draw(im)
            d.rectangle([0, 0, tw, 20], fill=(0, 0, 0))
            d.text((3, 2), f"{pi + j} {c.t0:.0f}s {c.key}:{c.f0}", fill=(255, 255, 0), font=font)
            sh.paste(im, ((j % 10) * (tw + 4), (j // 10) * (th + 4)))
        p = ROOT / f"work/plan_{pi // per}.jpg"
        sh.save(p, quality=85)
        print(p)


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "plan"
    if cmd in ("tts", "plan"):
        sents, cuts, total = build()
        for s in sents:
            print(f"{s.t0:7.2f} {s.dur:5.2f} {'[原作] ' if s.clip else ''}{s.disp}")
        nar = sum(len(s.disp) for s in sents if not s.clip)
        clip = sum(s.dur for s in sents if s.clip)
        print(f"total {total:.1f}s, {len(cuts)} cuts, 語り {nar} 字, 原作音声 {clip:.1f}s")
        if cmd == "plan":
            for c in cuts:
                print(f"  {c.t0:7.2f} +{c.dur:4.2f} {c.key}:{c.f0} x{c.x} z{c.zoom} sp{c.speed:.2f}")
    elif cmd == "sheet":
        sheet()
    elif cmd == "render":
        render("--draft" in sys.argv)


if __name__ == "__main__":
    main()
