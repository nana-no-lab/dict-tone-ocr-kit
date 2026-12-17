# -*- coding: utf-8 -*-
"""Round3: render page5 prototype crops (first occurrence) with a pixel ruler for onset/rime boundary annotation."""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
HERE = Path(__file__).resolve().parent
from layout_general import analyze_page
from tokens_generic import extract_tokens
from toneglyph import ToneGlyph
from reading_labels import VISUAL_BASE
pg = analyze_page(HERE.parent / 'pages' / 'body5.png'); toks = extract_tokens(pg, ToneGlyph()); im = pg['im']
seen = set(); rows = []
for i, t in enumerate(toks):
    lab = VISUAL_BASE[i]
    if lab in seen: continue
    seen.add(lab); rows.append((lab, t))
font = ImageFont.truetype(r'C:/Windows/Fonts/consola.ttf', 20)
for part, chunk in enumerate([rows[:20], rows[20:]]):
    W = 640; RH = 118; H = RH * len(chunk) + 10
    canvas = Image.new('RGB', (W, H), 'white'); d = ImageDraw.Draw(canvas)
    for j, (lab, t) in enumerate(chunk):
        sl = im[t['a']:t['b'], t['base_x0']:t['base_x1']]
        crop = Image.fromarray(sl).resize((sl.shape[1]*3, sl.shape[0]*3), Image.Resampling.NEAREST).convert('RGB')
        y0 = j * RH + 8; xorigin = 200
        canvas.paste(crop, (xorigin, y0))
        d.text((8, y0 + 25), lab, font=font, fill='black')
        for x in range(0, sl.shape[1] + 1, 2):
            xx = xorigin + x * 3
            hh = 14 if x % 10 == 0 else (9 if x % 4 == 0 else 4)
            d.line((xx, y0 + 96, xx, y0 + 96 + hh), fill=(200, 0, 0) if hh == 14 else (130, 130, 130))
            if x % 10 == 0:
                d.text((xx - 12, y0 + 96 + hh), str(x), font=font, fill=(160, 0, 0))
    canvas.save(HERE / 'debug' / ('boundary_sheet_%d.png' % (part + 1)))
    print('saved', part + 1, len(chunk))
