# -*- coding: utf-8 -*-
"""Column-projection runs inside IPA region: tokenize letters/tones by gaps."""
from layout_lib import load_page, detect_heads, INK_T
import numpy as np

im = load_page()
heads, _ = detect_heads(im)
for r in heads:
    a, b = r["y0"], r["y1"]
    x0, x1 = r["ipa_region"]
    ink = (im[a:b + 1, x0:x1] < INK_T)
    col = ink.any(axis=0)
    xs = np.where(col)[0]
    runs = []
    for x in xs:
        if runs and x <= runs[-1][1] + 1:
            runs[-1][1] = x
        else:
            runs.append([x, x])
    s = []
    prev_end = None
    for (u, v) in runs:
        gap = (u - prev_end - 1) if prev_end is not None else 0
        s.append("%d-%d(w%d,g%d)" % (x0 + u, x0 + v, v - u + 1, gap))
        prev_end = v
    print("%02d %s %s" % (r["no"], r["col"], " ".join(s)))
