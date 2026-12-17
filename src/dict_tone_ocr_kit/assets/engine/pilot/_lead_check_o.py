# -*- coding: utf-8 -*-
"""Lead check: crop disputed page6/7 o-vowel tokens + clean prototypes at 8x side by side."""
import csv, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from prose_lines import load_gray

def tokrow(tag, no, tok):
    with open(HERE / "output" / ("crosspage_%s_tokens.csv" % tag), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if int(r["序号"]) == no and int(r["音节序号"]) == tok:
                return r
    return None

items = []
page6 = load_gray("pdf53_printed6.png"); page7 = load_gray("pdf54_printed7.png")
for tag, g, no, tok, lab in [("p6", page6, 7, 3, "p6 7.3 (gold pɔŋ)"), ("p6", page6, 16, 3, "p6 16.3 (gold fɔŋ?)"),
                             ("p7", page7, 4, 2, "p7 4.2 (gold kɔŋ)"), ("p7", page7, 5, 2, "p7 5.2 (gold kɔŋ)"),
                             ("p7", page7, 7, 2, "p7 7.2 (old gold fɔŋ)"), ("p7", page7, 10, 2, "p7 10.2 (old gold fɔŋ)"),
                             ("p7", page7, 12, 2, "p7 12.2 (old gold t'ɔŋ)"), ("p7", page7, 16, 2, "p7 16.2 (gold koŋ)")]:
    r = tokrow(tag, no, tok)
    if r is None:
        print("missing", tag, no, tok); continue
    x0, x1, y0, y1 = int(r["x0"]), int(r["x1"]), int(r["y0"]), int(r["y1"])
    print(tag, no, tok, "box", x0, x1, y0, y1, "newcand", r.get("基字候选", ""), "gold", r.get("原图手读基字gold", ""), "status", r.get("基字状态", ""), "raw", r.get("粗读候选_未定音", ""), "tmpl", r.get("模板最近", ""))
    pad = 4
    cr = g[y0 - pad:y1 + pad + 1, x0 - pad:x1 + pad + 1]
    items.append((lab + "  auto=" + (r.get("基字候选", "") or "-"), cr))

# clean prototypes: new oŋ (p42 87,1557,114,1576) and old ɔŋ (p42 485,298,511,316)
tab = Path(__file__).resolve().parent.parent.parent / "音节表识别" / "pdf_34_44"
g42 = load_gray(tab / "page_042.png")
for lab, (x0, y0, x1, y1) in [("clean NEW oŋ proto p42 y1557", (87, 1557, 114, 1576)),
                              ("clean OLD ɔŋ proto p42 y298", (485, 298, 511, 316))]:
    items.append((lab, g42[y0 - 4:y1 + 5, x0 - 4:x1 + 5]))

tiles = []
for lab, cr in items:
    im = Image.fromarray(cr).convert("L").resize((cr.shape[1] * 8, cr.shape[0] * 8), Image.BICUBIC)
    tiles.append((lab, im))
f = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 15)
W = 1250
x = y = 8; rowh = 0; placed = []
for lab, im in tiles:
    if x + im.width > W - 8:
        x = 8; y += rowh + 34; rowh = 0
    placed.append((x, y, lab, im)); x += im.width + 18; rowh = max(rowh, im.height)
H = y + rowh + 40
canvas = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(canvas)
for x, y, lab, im in placed:
    canvas.paste(im.convert("RGB"), (x, y))
    d.text((x, y + im.height + 4), lab, font=f, fill=(0, 0, 0))
canvas.save(HERE / "debug" / "_lead_o_check_p6_p7.png")
print("saved", canvas.size)
