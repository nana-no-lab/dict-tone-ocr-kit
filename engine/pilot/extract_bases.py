# -*- coding: utf-8 -*-
"""Tone-atom detection right-to-left + cut base part of each IPA token; build labeled sheets."""
from pathlib import Path
import sys, json
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from layout_lib import load_page, detect_heads, INK_T, HERE

sys.path.insert(0, str(HERE.parent.parent / "ToneGlyph"))
from toneglyph import ToneGlyph

im = load_page()
heads, _ = detect_heads(im)
tg = ToneGlyph()
OUT = HERE / "debug"


def tokenize(x0, x1, a, b, gap_split=12):
    ink = (im[a:b + 1, x0:x1] < INK_T)
    col = ink.any(axis=0)
    xs = np.where(col)[0]
    runs = []
    for x in xs:
        if runs and x <= runs[-1][1] + 1:
            runs[-1][1] = x
        else:
            runs.append([int(x), int(x)])
    toks = []
    for u, v in runs:
        if toks and (u - toks[-1][1] - 1) < gap_split:
            toks[-1][1] = v
        else:
            toks.append([u, v])
    return [(int(x0 + u), int(x0 + v)) for u, v in toks]


def is_tone_atom(c, pred):
    x, y, w, h, a = c
    dens = a / float(w * h)
    return (pred.label != "噪声" and pred.confidence >= 0.90 and 40 <= a <= 90
            and 10 <= w <= 14 and 12 <= h <= 16 and dens <= 0.55)


records = []
for r in heads:
    a, b = r["y0"], r["y1"]
    x0, x1 = r["ipa_region"]
    toks = tokenize(x0, x1, a, b)
    cs = [c for c in r["comps"] if x0 - 2 <= c[0] < x1]
    for ti, (tx0, tx1) in enumerate(toks):
        tcs = [c for c in cs if tx0 - 1 <= c[0] + c[2] / 2 <= tx1 + 1]
        preds = []
        for c in tcs:
            cx, cy, cw, ch, ca = c
            pr = tg.predict_crops([Image.fromarray(im[cy:cy + ch, cx:cx + cw], "L")])[0]
            preds.append(pr)
        tone_atoms = []
        for c, pr in zip(reversed(tcs), reversed(preds)):
            if is_tone_atom(c, pr):
                tone_atoms.append((c, pr))
            else:
                break
        tone_atoms = list(reversed(tone_atoms))  # left to right
        rec = {
            "no": r["no"], "col": r["col"], "band": r["band"], "tok": ti + 1,
            "tx0": int(tx0), "tx1": int(tx1), "a": int(a), "b": int(b),
            "tone_atoms": [{"x": c[0], "y": c[1], "w": c[2], "h": c[3], "a": c[4],
                            "label": pr.label, "conf": round(float(pr.confidence), 4),
                            "probs": {k: round(float(v), 3) for k, v in pr.probabilities.items()}}
                           for c, pr in tone_atoms],
            "n_atoms": len(tcs),
        }
        if tone_atoms:
            base_x1 = tone_atoms[0][0][0] - 1
        else:
            base_x1 = tx1
        rec["base_x0"] = tx0
        rec["base_x1"] = base_x1
        rec["tone_str"] = "-".join(c["label"] for c in rec["tone_atoms"]) if tone_atoms else ""
        records.append(rec)

json.dump(records, open(OUT / "_base_records.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("tokens", len(records))
font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 22)
# sheets: each row token id + base upscaled 4x + tone annotations
rows = []
for rec in records:
    a, b = rec["a"], rec["b"]
    crop = im[a:b + 1, rec["tx0"]:rec["tx1"] + 1]
    up = cv2.resize(crop, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
    rows.append((rec, up))
per = 8
for si in range(0, len(rows), per):
    chunk = rows[si:si + per]
    W = max(u.shape[1] for _, u in chunk) + 300
    H = sum(u.shape[0] + 12 for _, u in chunk) + 12
    sheet = np.full((H, W, 3), 255, np.uint8)
    y = 8
    for rec, up in chunk:
        img = Image.fromarray(sheet)
        d = ImageDraw.Draw(img)
        d.text((6, y + 30), "%02d.%d" % (rec["no"], rec["tok"]), fill=(180, 0, 0), font=font)
        d.text((90, y + 30), rec["tone_str"] or "??", fill=(0, 110, 0), font=font)
        sheet = np.array(img)
        h, w = up.shape
        # draw red line at base cut
        cut = int((rec["base_x1"] - rec["tx0"] + 1) * 4)
        sheet[y:y + h, 250:250 + w] = up[..., None]
        if 0 < cut < w:
            sheet[y:y + h, 250 + cut:250 + cut + 2] = (255, 0, 0)
        y += h + 12
    cv2.imencode(".png", cv2.cvtColor(sheet, cv2.COLOR_RGB2BGR))[1].tofile(str(OUT / ("base_sheet_%d.png" % (si // per + 1))))
    print("sheet", si // per + 1, sheet.shape)

# report tokens with no tone or double tones
print("no tone:", [(r["no"], r["tok"]) for r in records if not r["tone_atoms"]])
print("2+ tones:", [(r["no"], r["tok"], r["tone_str"]) for r in records if len(r["tone_atoms"]) > 1])
print("tone labels:", {k: sum(1 for r in records for c in r["tone_atoms"] if c["label"] == k) for k in ["55","53","35","33","21","23","22"]})
