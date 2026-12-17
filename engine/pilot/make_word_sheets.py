# -*- coding: utf-8 -*-
"""Build high-magnification sheets of bracket-isolated Chinese headwords."""
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from layout_lib import load_page, detect_heads, HERE

im = load_page()
heads, _ = detect_heads(im)
OUT = HERE / "debug"
font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 22)
scale = 4
rows = []
for r in heads:
    x0, y0, x1, y1 = r["word_box"]
    # include brackets region from open to close for context; crop exact y band
    a, b = r["y0"], r["y1"]
    crop = im[a - 2:b + 3, x0 - 2:x1 + 2]
    up = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    rows.append((r, up))
per = 8
for si in range(0, len(rows), per):
    chunk = rows[si:si + per]
    W = max(u.shape[1] for _, u in chunk) + 110
    H = sum(u.shape[0] + 12 for _, u in chunk) + 12
    sheet = np.full((H, W, 3), 255, np.uint8)
    y = 6
    for r, up in chunk:
        img = Image.fromarray(sheet)
        d = ImageDraw.Draw(img)
        d.text((6, y + 35), "%02d %s" % (r["no"], r["col"]), fill=(180, 0, 0), font=font)
        sheet = np.array(img)
        h, w = up.shape
        sheet[y:y + h, 96:96 + w] = up[..., None]
        y += up.shape[0] + 12
    cv2.imencode(".png", cv2.cvtColor(sheet, cv2.COLOR_RGB2BGR))[1].tofile(str(OUT / ("word_sheet_%d.png" % (si // per + 1))))
    print("word sheet", si // per + 1, sheet.shape)
