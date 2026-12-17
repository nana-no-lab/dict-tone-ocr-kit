# -*- coding: utf-8 -*-
"""Cross-page transfer probe: match page6/page7 base tokens against page5-only 39 whole-syllable prototypes."""
import json, sys
from collections import Counter
from pathlib import Path
import numpy as np
from layout_general import analyze_page, HERE
from template_lib import ink_patch, match, load_template_bank
from tokens_generic import extract_tokens
from toneglyph import ToneGlyph

bank = load_template_bank(HERE / "output" / "templates" / "ipa_base_templates.json")
tg = ToneGlyph()
allout = []
for fn in ["pdf53_printed6.png", "pdf54_printed7.png"]:
    pg = analyze_page(fn)
    toks = extract_tokens(pg, tg)
    print("==", fn, "tokens", len(toks))
    for t in toks:
        patch = ink_patch(pg["im"], t["base_x0"], t["base_x1"], t["a"], t["b"])
        sc = match(patch, bank)
        top, s1 = sc[0]; sec, s2 = sc[1]
        t2 = dict(t); t2.update(page=fn, top=top, sim=round(s1, 4), second=sec, sim2=round(s2, 4), margin=round(s1 - s2, 4))
        allout.append(t2)
        print("%02d.%d %-12s top=%-5s %.3f  second=%-5s %.3f  margin %.3f  tone=%s" % (t["no"], t["tok"], "x%d-%d" % (t["base_x0"], t["base_x1"]), top, s1, sec, s2, s1 - s2, t["tone_str"]))
    sims = [x["sim"] for x in allout if x["page"] == fn]
    print("  sim>=0.80:", sum(s >= 0.80 for s in sims), ">=0.75:", sum(s >= 0.75 for s in sims), ">=0.70:", sum(s >= 0.70 for s in sims), "of", len(sims), "min/median/max", min(sims), float(np.median(sims)), max(sims))
json.dump(allout, open(HERE / "debug" / "_crosspage_match.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
