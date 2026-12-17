# -*- coding: utf-8 -*-
import json, sys
from collections import Counter, defaultdict
from layout_general import analyze_page, HERE
from template_lib import ink_patch, load_template_bank, match
from tokens_generic import extract_tokens
from toneglyph import ToneGlyph
from reading_labels import VISUAL_BASE
from reading_labels_cross import P6_GOLD, P6_UNCERTAIN, P7_GOLD, P7_UNCERTAIN
from ipa_crosspage_method import *

inv, L, lexidx = load_lexicon()
print("lexicon inventory raw", len(inv), "unique", len(set(inv)), "extended unique", len(L), "skeleton keys", len(lexidx), "collisions", sum(len(v)>1 for v in lexidx.values()))
bank = load_template_bank(HERE / "output" / "templates" / "ipa_base_templates.json")
bank["tøy"] = bank.pop("tœy")
D = json.load(open(HERE / "debug" / "_probe_ipa_ocr6.json", encoding="utf-8"))
tg = ToneGlyph()
for fn, gold, uncertain in [("pdf53_printed6.png", P6_GOLD, P6_UNCERTAIN), ("pdf54_printed7.png", P7_GOLD, P7_UNCERTAIN)]:
    pg = analyze_page(fn); toks = extract_tokens(pg, tg)
    rawmap = {(r["no"], r["tok"]): r for r in D[fn]}
    print("==", fn, "gold tokens", len(gold), "uncertain excl", len(uncertain & set(gold)))
    stats = Counter(); stats_nc = Counter(); wrong = []; unresolved = []
    for t in toks:
        key = (t["no"], t["tok"])
        if key not in gold: continue
        raw = rawmap[key]
        patch = ink_patch(pg["im"], t["base_x0"], t["base_x1"], t["a"], t["b"])
        rec = decode_token(raw, patch, bank, lexidx, set(VISUAL_BASE))
        g = gold[key]; certain = key not in uncertain
        ok = rec["candidate"] == g
        stats[(rec["status"], ok)] += 1
        if certain: stats_nc[(rec["status"], ok)] += 1
        if not ok:
            wrong.append((key, g, rec["candidate"], rec["status"], rec["method"], raw["variants"]["p0_s3"][0], rec["sk_votes"], rec["lex_candidates"], rec["tmpl_top"], rec["tmpl_sim"]))
            print("  WRONG %02d.%d gold=%-6s got=%-7s [%s|%s] raw=%s sk=%s cands=%s tmpl=%s(%.3f)" % (key[0], key[1], g, rec["candidate"], rec["status"], rec["method"], raw["variants"]["p0_s3"][0], list(rec["sk_votes"]), rec["lex_candidates"], rec["tmpl_top"], rec["tmpl_sim"]))
        elif rec["status"] != "high":
            print("  okbut%s %02d.%d gold=%-6s got=%-7s [%s|%s] tmpl=%s(%.3f)" % (rec["status"], key[0], key[1], g, rec["candidate"], rec["status"], rec["method"], rec["tmpl_top"], rec["tmpl_sim"]))
    print("  ALL labelled: ", dict(stats), "accepted", sum(v for (s,o),v in stats.items() if s=="high"), "accepted correct", stats[("high",True)])
    print("  CERTAIN only:", dict(stats_nc), "accepted", sum(v for (s,o),v in stats_nc.items() if s=="high"), "accepted correct", stats_nc[("high",True)])
    # raw baseline p0 normalized apostrophes
    rawok = sum((rawmap[k]["variants"]["p0_s3"][0].replace("‘","'").replace("’","'") == gold[k]) for k in gold if k not in uncertain)
    print("  raw p0 exact on certain:", rawok, "/", sum(1 for k in gold if k not in uncertain))
