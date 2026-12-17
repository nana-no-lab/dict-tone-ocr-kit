# -*- coding: utf-8 -*-
"""Make a user-facing confirmation sheet for the few unsettled prose-page phonetic glyphs."""
import json, sys
from pathlib import Path
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from prose_lines import load_gray

OUT = HERE / "output"
out = json.load(open(OUT / "prose_headline_tokens.json", encoding="utf-8"))
allr = json.load(open(OUT / "prose_entries_summary.json", encoding="utf-8"))
for eid in ("p11_R_e07", "p11_R_e11", "p11_L_e09", "p11_L_e04", "p8_L_e04"):
    n = int(eid.split("_")[0][1:])
    e = next(x for x in allr[str(n)]["entries"] if x["entry_id"] == eid)
    print(eid, e["headword_ocr_candidate"], "|", e["first_line_ocr_candidate"][:70])
items = [
    ("p11_R_e07", 2, "第11页右栏第7条（茶泡）：p'au 后是复合调符簇，第1块是33，\n第2块像35（模型仅0.73，不敢自动定）。请确认：是 33-35 吗？"),
    ("p11_R_e11", 2, "第11页右栏第11条：印刷元音看着是闭合 o（与 moŋ/loŋ 同形，\n不是 hɔ/kɔŋ 的开 ɔ）。请确认：是 tsoŋ 而不是 tsɔŋ？"),
    ("p11_L_e09", 3, "第11页左栏第9条第3个音节：印刷字形是 p-a-n + 22调形。\n请确认：是 pan 而不是模型自动给的 pau？"),
    ("p11_L_e04", 4, "第11页左栏第4条第4个音节：印刷是 t + 元音 + 35调形。\n请确认：元音是 ɛ 还是 e？（我看着像 ɛ）"),
    ("p8_L_e04", 3, "第8页左栏第4条第3个音节：k' + 元音 + p + 55调形。\n请确认：元音是 ɛ 还是 e？（我看着像 ɛ）"),
]
f = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 17)
tiles = []
for eid, tok, cap in items:
    t = next(x for x in out["tokens"] if x["no"] == eid and x["tok"] == tok)
    g = load_gray(allr[str(t["page"])]["source_render"])
    pad = 6
    cr = g[t["a"] - pad:t["b"] + pad + 1, t["tx0"] - pad:t["tx1"] + pad + 1]
    cr = cv2.resize(cr, None, fx=6, fy=6, interpolation=cv2.INTER_CUBIC)
    tiles.append((eid, tok, cap, cr))
W = 760
H = 0
for eid, tok, cap, cr in tiles:
    lines = cap.count("\n") + 1
    H += cr.shape[0] + lines * 24 + 40
canvas = Image.new("RGB", (W, H), "white")
d = ImageDraw.Draw(canvas)
y = 6
for eid, tok, cap, cr in tiles:
    canvas.paste(Image.fromarray(cr).convert("RGB"), (14, y + 4))
    yy = y + cr.shape[0] + 12
    for ln in cap.split("\n"):
        d.text((14, yy), ln, font=f, fill=(0, 0, 0))
        yy += 24
    y = yy + 16
canvas.save(OUT / "待确认音标_第8-11页.png")
print("saved", canvas.size)
