# -*- coding: utf-8 -*-
"""6x montage of headwords needing glyph-form verification (traditional vs simplified)."""
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from layout_lib import load_page, detect_heads, HERE

im = load_page()
heads, _ = detect_heads(im)
font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 22)
OUT = HERE / "debug"
groups = {"uncertain_a": [4, 5, 8, 11, 12, 15], "uncertain_b": [18, 20, 21, 26, 27, 28]}
for name, ids in groups.items():
    rows = []
    for r in heads:
        if r["no"] in ids:
            x0, y0, x1, y1 = r["word_box"]
            a, b = r["y0"], r["y1"]
            crop = im[a - 2:b + 3, x0 - 2:x1 + 2]
            up = cv2.resize(crop, None, fx=5, fy=5, interpolation=cv2.INTER_LANCZOS4)
            rows.append((r["no"], up))
    W = max(u.shape[1] for _, u in rows) + 110
    H = sum(u.shape[0] + 14 for _, u in rows) + 10
    sheet = np.full((H, W, 3), 255, np.uint8)
    y = 6
    for no, up in rows:
        img = Image.fromarray(sheet)
        d = ImageDraw.Draw(img)
        d.text((6, y + 50), "%02d" % no, fill=(180, 0, 0), font=font)
        sheet = np.array(img)
        h, w = up.shape
        sheet[y:y + h, 96:96 + w] = up[..., None]
        y += h + 14
    cv2.imencode(".png", cv2.cvtColor(sheet, cv2.COLOR_RGB2BGR))[1].tofile(str(OUT / (name + ".png")))
    print(name, sheet.shape)
