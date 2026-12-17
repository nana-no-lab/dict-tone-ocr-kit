# -*- coding: utf-8 -*-
"""Probe EasyOCR on bracket-isolated headword crops across scales/preprocessing."""
from pathlib import Path
import time, json
import cv2
import numpy as np
import easyocr

HERE = Path(__file__).resolve().parent
PAGE = HERE.parent / "pages" / "body5.png"
im = cv2.imdecode(np.fromfile(PAGE, np.uint8), cv2.IMREAD_GRAYSCALE)
bands = json.load(open(HERE / "debug" / "_bands_clean.json"))
cols = {"L": (55, 568), "R": (590, 1100)}

def comps_of(name, k, thr=170):
    a, b = bands[name][k]
    x0, x1 = cols[name]
    sub = (im[a:b + 1, x0:x1] < thr).astype(np.uint8)
    n, lab, stats, cent = cv2.connectedComponentsWithStats(sub, 8)
    cs = []
    for i in range(1, n):
        x, y, w, h, area = [int(v) for v in stats[i]]
        if area >= 3:
            cs.append((x0 + x, a + y, w, h, area))
    cs.sort()
    return cs

def thin_tall(c):
    return c[2] <= 8 and c[3] >= 26

heads = []
for name, rr in bands.items():
    for k, (a, b) in enumerate(rr):
        cs = comps_of(name, k)
        if cs and thin_tall(cs[0]) and cs[0][4] >= 120 and 5 <= cs[0][2] <= 8:
            ci = next((j for j in range(1, min(len(cs), 12)) if thin_tall(cs[j]) and cs[j][4] >= 130), None)
            if ci:
                heads.append((name, k, a, b, cs[0], cs[ci], cs))

reader = easyocr.Reader(["ch_sim", "en"], gpu=False, verbose=False)
results = []
for idx, (name, k, a, b, op, cl, cs) in enumerate(heads, 1):
    x0, x1 = op[0], cl[0] + cl[2]
    y0, y1 = a, b + 1
    crop = im[y0:y1, x0:x1]
    row = {"no": idx, "col": name, "band": k, "bbox": [int(x0), int(y0), int(x1), int(y1)]}
    for scale in (3, 4, 5):
        up = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        # white padding
        up = cv2.copyMakeBorder(up, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
        rgb = cv2.cvtColor(up, cv2.COLOR_GRAY2RGB)
        for tag, kwargs in (("plain", {}), ("allow", {"allowlist": "打河荷包思忆斧头鼓趁兴边顶败仗大翻斋晒色低仔鸡地气埋戏钉背语踭饱交叉抽武倒绽尿震对台探□"})):
            out = reader.readtext(rgb, detail=1, paragraph=False, mag_ratio=1.0, **kwargs)
            txt = "|".join(str(o[1]) for o in out)
            cf = max([float(o[2]) for o in out], default=0.0)
            row[f"{tag}_s{scale}"] = f"{txt} ({cf:.3f})"
    results.append(row)
    print(idx, name, k, row["bbox"], "|| s4plain:", row["plain_s4"], "|| s4allow:", row["allow_s4"], "|| s3plain:", row["plain_s3"], "|| s5plain:", row["plain_s5"], flush=True)
json.dump(results, open(HERE / "debug" / "_probe_words.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
