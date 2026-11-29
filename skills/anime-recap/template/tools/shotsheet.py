"""ショットの一覧画像（頭の少し後の絵・コマ番号・長さ・動き）。台本のショット選びに使う。

  .venv/bin/python tools/shotsheet.py hf1 1200 1500            # 秒で範囲
  .venv/bin/python tools/shotsheet.py hf1 1200 1500 -o work/ss.jpg --cols 10 --w 192 --minlen 8
"""
import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import media  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("key")
ap.add_argument("t0", type=float)
ap.add_argument("t1", type=float)
ap.add_argument("-o", default=str(media.ROOT / "work/ss.jpg"))
ap.add_argument("--cols", type=int, default=10)
ap.add_argument("--w", type=int, default=192)
ap.add_argument("--minlen", type=int, default=8, help="これより短いショット（コマ）は省く")
ap.add_argument("--max", type=int, default=100)
a = ap.parse_args()
fps = media.probe(a.key)["fps"]
f0, f1 = a.t0 * fps, a.t1 * fps
sel = [s for s in media.shots(a.key) if s["e"] > f0 and s["s"] < f1 and s["e"] - s["s"] >= a.minlen][:a.max]
if not sel:
    sys.exit("ショットがない（tools/scan.py を先に）")
with ThreadPoolExecutor(8) as ex:
    ims = list(ex.map(lambda s: Image.fromarray(media.grab(a.key, (s["s"] + min(3, s["e"] - s["s"] - 1)) / fps + 0.01, a.w)), sel))
font = ImageFont.truetype("/usr/share/fonts/TTF/JetBrainsMono-Regular.ttf", 11) \
    if Path("/usr/share/fonts/TTF/JetBrainsMono-Regular.ttf").exists() else ImageFont.load_default()
h = ims[0].height
rows = (len(ims) + a.cols - 1) // a.cols
sheet = Image.new("RGB", (a.cols * (a.w + 3), rows * (h + 3)), (30, 30, 36))
for i, (im, s) in enumerate(zip(ims, sel)):
    d = ImageDraw.Draw(im)
    lab = f"{s['s']} +{s['e'] - s['s']} m{s['motion']:.0f}"
    d.rectangle([0, 0, 8 + len(lab) * 7, 15], fill=(0, 0, 0))
    d.text((3, 1), lab, font=font, fill=(120, 255, 160))
    sheet.paste(im, ((i % a.cols) * (a.w + 3), (i // a.cols) * (h + 3)))
sheet.save(a.o, quality=88)
print(a.o, sheet.size, len(sel), "ショット")
