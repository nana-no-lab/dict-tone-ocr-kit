# -*- coding: utf-8 -*-
"""High-zoom adjudication of p6 (16,3) vowel vs open/closed prototypes and controls."""
import csv, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from prose_lines import load_gray

def tokrow(tag, no, tok):
    with open(HERE / "output" / ("crosspage_%s_tokens.csv" % tag), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if int(r["序号"]) == no and int(r["音节序号"]) == tok:
                return r
p6 = load_gray("pdf53_printed6.png"); p7 = load_gray("pdf54_printed7.png")
tab = Path(__file__).resolve().parent.parent.parent / "音节表识别" / "pdf_34_44"
g42 = load_gray(tab / "page_042.png"); g44 = load_gray(tab / "page_044.png"); g43 = load_gray(tab / "page_043.png")
crops = []
for tag, g, no, tok, lab in [("p6", p6, 16, 3, "p6 16.3"), ("p6", p6, 7, 3, "p6 7.3 (control open)"),
                             ("p7", p7, 7, 2, "p7 7.2"), ("p7", p7, 4, 2, "p7 4.2 (control open)")]:
    r = tokrow(tag, no, tok)
    x0, x1, y0, y1 = int(r["x0"]), int(r["x1"]), int(r["y0"]), int(r["y1"])
    crops.append((lab, g[y0 - 2:y1 + 3, x0 - 2:x1 + 3]))
# clean prototypes: closed oŋ (p42 87,1557,114,1576), old ɔŋ (p42 485,298,511,316), closed ok/fok(700,601,726,619), open ɔk/pɔk(287,514,311,532)
crops.append(("closed oŋ proto", g42[1557 - 3:1576 + 4, 87 - 3:114 + 4]))
crops.append(("open ɔŋ proto", g42[298 - 3:316 + 4, 485 - 3:511 + 4]))
crops.append(("closed ok proto", g44[601 - 3:619 + 4, 700 - 3:726 + 4]))
crops.append(("open ɔk proto", g44[514 - 3:532 + 4, 287 - 3:311 + 4]))
# also find rows around moŋ etc on p42? skip
f = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 20)
tiles = []
for lab, cr in crops:
    im = Image.fromarray(cr).convert("L").resize((cr.shape[1] * 12, cr.shape[0] * 12), Image.BICUBIC)
    tiles.append((lab, im))
# two columns
colw = max(im.width for _, im in tiles) + 30
rowh = max(im.height for _, im in tiles) + 56
rows = (len(tiles) + 1) // 2
canvas = Image.new("RGB", (colw * 2, rowh * rows + 10), "white"); d = ImageDraw.Draw(canvas)
for i, (lab, im) in enumerate(tiles):
    cx = (i % 2) * colw + 15; cy = (i // 2) * rowh + 8
    canvas.paste(im.convert("RGB"), (cx, cy))
    d.text((cx, cy + im.height + 6), lab, font=f, fill=(0, 0, 0))
canvas.save(HERE / "debug" / "_lead_o_check_p6_16_3.png")
print("saved", canvas.size)
