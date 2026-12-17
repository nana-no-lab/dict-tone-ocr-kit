# -*- coding: utf-8 -*-
"""Read final artefacts and compute metrics quoted in REPORT.md."""
import csv, json, re
from collections import Counter
from pathlib import Path
from reading_labels import VISUAL_WORD, VISUAL_WORD_UNCERTAIN, USER_CONFIRMED

HERE = Path(__file__).resolve().parent
OUT = HERE / "output"
rows = list(csv.DictReader(open(OUT / "body5_entries.csv", encoding="utf-8-sig")))
toks = json.load(open(OUT / "body5_tokens_debug.json", encoding="utf-8"))["tokens"]
meta = json.load(open(OUT / "run_meta.json", encoding="utf-8"))

print("== layout")
print("entries", len(rows), "cols", Counter(r["列"] for r in rows), "pages", Counter(r["页数"] for r in rows), "first syllable", Counter(r["首字音节"] for r in rows))

print("== tone")
print("token count", len(toks), "tone_status", Counter(t["tone_status"] for t in toks), "tone_method", Counter(t["tone_method"] for t in toks))
auto = [t for t in toks if t["tone_status"] == "自动通过"]
print("auto tone conf min/median:", min(t["tone_conf"] for t in auto), sorted(t["tone_conf"] for t in auto)[len(auto)//2])
# separate auto by method excluding merged slice
sep = [t for t in auto if "single" in t["tone_atoms"][0]["method"] or t["tone_atoms"][0]["method"].startswith("single")] if auto and "method" in auto[0]["tone_atoms"][0] else []
print("auto single-conf min:", min(t["tone_conf"] for t in auto if t["tone_method"] == "单独连通域"))
for t in toks:
    if t["tone_status"] != "自动通过" or "-" in t["tone_str"] or t["tone_method"] != "单独连通域":
        print("  special", t["no"], t["tok"], t["base_pred"], t["tone_str"], "conf", t["tone_conf"], t["tone_status"], t["tone_method"])
print("tone labels per atom cluster count", Counter(l for t in toks for l in t["tone_str"].split("-") if l), "total marks", sum(len(t["tone_str"].split("-")) for t in toks))

print("== base templates")
nonproto = [t for t in toks if not (t["base_pred"] == t["visual_base_check"])]
print("matched", sum(t["base_match_ok"] for t in toks), "/", len(toks), "nonproto", sum(1 for t in toks if t["base_status"] != "高"), "status", Counter(t["base_status"] for t in toks))
nonproto = [t for t in toks if t["base_status"] != "高" or t["base_sim"] < 1.0]
# tokens whose sim<1.0 are non-prototype
ns = [t for t in toks if t["base_sim"] < 0.9999]
print("non-prototype count", len(ns), "sim min/median/max", min(t["base_sim"] for t in ns), sorted(t["base_sim"] for t in ns)[len(ns)//2], max(t["base_sim"] for t in ns))
print("non-prototype sim>=0.8:", sum(t["base_sim"] >= 0.8 for t in ns), "of", len(ns))
for t in toks:
    if t["base_status"] != "高":
        print("  not-high", t["no"], t["tok"], t["base_pred"], "sim", t["base_sim"], "second", t["base_second"], t["base_second_sim"], t["base_status"])

print("== rows")
print("word status", Counter(r["词目状态"] for r in rows), "ipa status", Counter(r["音标状态"] for r in rows), "overall", Counter(r["整条状态"] for r in rows))
print("user examples", [(r["序号"], r["词语中文"], r["词语音标"]) for r in rows if int(r["序号"]) in USER_CONFIRMED])
strict = sum(r["词语中文"] == VISUAL_WORD[int(r["序号"])] for r in rows)
print("OCR vote exact printed forms:", strict, "/", len(rows))
print("non-uncertain exact:", sum(r["词语中文"] == VISUAL_WORD[int(r["序号"])] for r in rows if int(r["序号"]) not in VISUAL_WORD_UNCERTAIN), "/", len(rows) - len(VISUAL_WORD_UNCERTAIN))
for s in (3, 4, 5, 6):
    ok = 0; confs = []
    for r in rows:
        parts = dict(p.split(":", 1) for p in r["OCR四尺度原文"].split(" || "))
        txt, cf = parts["s%d" % s].rsplit("(", 1)
        pred = re.sub(r"[^\u4e00-\u9fff□]", "", txt)
        ok += pred == VISUAL_WORD[int(r["序号"])]
        confs.append(float(cf[:-1]))
    print("  plain scale", s, "exact", ok, "/", len(rows))
auto_wrong = [(r["序号"], r["词语中文"], r["词目状态"]) for r in rows if r["词目状态"] == "自动通过" and r["词语中文"] != VISUAL_WORD[int(r["序号"])]]
print("auto word wrong:", auto_wrong)
print("candidate correct but pending:", [(r["序号"], r["词语中文"], r["词目OCR置信"]) for r in rows if r["词目状态"] == "待核" and r["词语中文"] == VISUAL_WORD[int(r["序号"])]])
print("pending rows:")
for r in rows:
    if r["整条状态"] == "待核":
        print("  ", r["序号"], r["词语中文"], "|", r["词语音标"], "|", r["备注"])
# confidence of wrong high confidence examples
for r in rows:
    if int(r["序号"]) in (12, 16, 25, 3):
        print("  conf example", r["序号"], r["词语中文"], r["词目OCR置信"], r["OCR四尺度原文"])
# inputs untouched metadata
for p in [HERE.parent / "pages" / "body5.png", HERE.parent.parent / "ToneGlyph" / "toneglyph" / "models" / "tone_glyph.pt"]:
    print("input", p.name, p.stat().st_size, p.stat().st_mtime_ns)
print("runtime", meta["runtime_sec"])
