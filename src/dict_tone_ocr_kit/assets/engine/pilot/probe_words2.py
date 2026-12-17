# -*- coding: utf-8 -*-
"""Probe EasyOCR on inner (no brackets) Chinese headword crops, multi-scale, plain + full charset allowlist."""
from pathlib import Path
import json, time
import cv2
import numpy as np
import easyocr
from layout_lib import load_page, detect_heads, HERE

im = load_page()
heads, _ = detect_heads(im)
reader = easyocr.Reader(["ch_sim", "en"], gpu=False, verbose=False)

# Broad allowlist of common simplified+traditional chars (no page-specific expected chars injected).
common = ("打河荷包思忆憶斧头頭鼓趁兴興边邊顶頂預预败敗仗大翻斋齋晒曬色低仔鸡雞地气氣埋理戏戲钉釘背语語踭饱飽交又抽武倒绽椗尿震对對台臺探口用六個個子玩的賭博坐卧在吸收凉涼或把衣物放置上使其時去城隍廟據說可以邀福管理料呢間房都有人會顧及我咁唔佢肯攞咗先算否定語區別別管才多他混入院白看暗行手勢使眼肘拱喂咪啊起俗字打嗝兒遊遊戲北方叫長短兩根木棍勝可繼續淪輸擊將品過來個樽瓶放容易跌倒頭朝春落滴墨熟胸無點編作丁轉")
allow = "".join(sorted(set(common)))
res = []
for r in heads:
    a, b = r["y0"], r["y1"]
    ix0, iy0, ix1, iy1 = r["inner_box"]
    x0, x1 = ix0 - 1, ix1 + 1
    y0, y1 = a - 1, b + 2
    crop = im[y0:y1, x0:x1]
    row = {"no": r["no"], "col": r["col"], "bbox": [int(x0), int(y0), int(x1), int(y1)]}
    for scale in (3, 4, 5, 6):
        up = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        up = cv2.copyMakeBorder(up, 24, 24, 24, 24, cv2.BORDER_CONSTANT, value=255)
        rgb = cv2.cvtColor(up, cv2.COLOR_GRAY2RGB)
        for tag, kw in (("plain", {}), ("allow", {"allowlist": allow})):
            out = reader.readtext(rgb, detail=1, paragraph=False, mag_ratio=1.0, **kw)
            txt = "|".join(str(o[1]) for o in out)
            cf = max([float(o[2]) for o in out], default=0.0)
            row["%s_s%d" % (tag, scale)] = [txt, round(cf, 3)]
    res.append(row)
    print("%02d %s inner[%d,%d,%d,%d]" % (r["no"], r["col"], x0, y0, x1, y1), flush=True)
    for tag in ("plain", "allow"):
        print("    ", tag, "  ".join("s%d=%r(%.2f)" % (s, row["%s_s%d" % (tag, s)][0], row["%s_s%d" % (tag, s)][1]) for s in (3, 4, 5, 6)), flush=True)
json.dump(res, open(HERE / "debug" / "_probe_words2.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
