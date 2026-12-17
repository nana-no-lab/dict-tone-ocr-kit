# -*- coding: utf-8 -*-
"""Round5 evaluation: prose pages 8-11 headline tokens vs visual-reading gold.

Outputs:
  output/prose_ipa_eval.csv        per-token auto base + tone results joined with gold/correctness
  output/prose_round5_eval.json    per-page metrics for tone and IPA base
No recognizer thresholds are tuned here; this script only compares against reading_labels_prose.py.
"""
import csv, json, sys
from collections import Counter
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from reading_labels_prose import PROSE_BASE, PROSE_UNCERTAIN, PROSE_TONE_GOLD_UNRESOLVED

OUT = HERE / "output"
rows = json.load(open(OUT / "prose_ipa_tokens.json", encoding="utf-8"))
tokj = json.load(open(OUT / "prose_headline_tokens.json", encoding="utf-8"))
tokens = tokj["tokens"]
tmap = {(t["no"], t["tok"]): t for t in tokens}
assert len(PROSE_BASE) == len(tokens) == len(rows) == 203
eval_rows = []; metrics = {}
for r in rows:
    k = (r["entry_id"], r["tok"])
    g = PROSE_BASE[k]
    certain = k not in PROSE_UNCERTAIN
    acc = r["基字状态"] == "自动通过"
    r2 = dict(r)
    r2.update({"原图手读基字gold": g, "gold是否确定": "是" if certain else "不确定",
               "基字正确": "是" if (acc and r["基字候选"] == g) else ("否" if acc else "")})
    eval_rows.append(r2)

for n in (8, 9, 10, 11):
    rs = [r for r in eval_rows if r["printed_page"] == n]
    cert = [r for r in rs if r["gold是否确定"] == "是"]
    acc = [r for r in rs if r["基字状态"] == "自动通过"]
    accc = [r for r in cert if r["基字状态"] == "自动通过"]
    ok = [r for r in accc if r["基字正确"] == "是"]
    wrong = [(r["entry_id"], r["tok"], r["基字候选"], r["原图手读基字gold"]) for r in accc if r["基字正确"] != "是"]
    acc_unc = [r for r in acc if r["gold是否确定"] != "是"]
    ts = [tmap[(r["entry_id"], r["tok"])] for r in rs]
    t_auto = [t for t in ts if t["tone_status"] == "auto"]
    t_low = [t for t in ts if t["tone_status"] == "low"]
    t_unr = [t for t in ts if t["tone_status"] == "unresolved"]
    gold_tone = {}
    for t in ts:
        k = (t["no"], t["tok"])
        gt = PROSE_TONE_GOLD_UNRESOLVED.get(k, t["tone_str"])
        gold_tone[k] = gt
    t_auto_correct = [t for t in t_auto if t["tone_str"] == gold_tone[(t["no"], t["tok"])]]
    t_low_correct = [t for t in t_low if t["tone_str"] == gold_tone[(t["no"], t["tok"])]]
    metrics[str(n)] = {
        "ipa_base": {"tokens": len(rs), "gold_certain": len(cert), "gold_uncertain": len(rs) - len(cert),
                     "accepted_all": len(acc), "coverage_all": round(len(acc) / len(rs), 4),
                     "accepted_on_certain": len(accc), "correct_on_certain": len(ok),
                     "coverage_on_certain": round(len(accc) / len(cert), 4) if cert else None,
                     "precision_on_certain": round(len(ok) / len(accc), 4) if accc else None,
                     "wrong_accepted_on_certain": wrong,
                     "accepted_on_uncertain": [(r["entry_id"], r["tok"], r["基字候选"], r["原图手读基字gold"], r["基字方法"]) for r in acc_unc],
                     "method_counts_accepted_all": dict(Counter(r["基字方法"] for r in acc))},
        "tone": {"tokens": len(ts), "auto": len(t_auto), "auto_correct": len(t_auto_correct),
                 "auto_precision": round(len(t_auto_correct) / len(t_auto), 4) if t_auto else None,
                 "auto_coverage": round(len(t_auto) / len(ts), 4), "low_conf_pending": len(t_low),
                 "low_conf_correct_if_gold": len(t_low_correct),
                 "unresolved": len(t_unr),
                 "unresolved_detail": [(t["no"], t["tok"], t["tone_str"], gold_tone[(t["no"], t["tok"])]) for t in t_unr],
                 "low_conf_detail": [(t["no"], t["tok"], t["tone_str"], round(float(t["tone_conf"]), 4)) for t in t_low],
                 "compound_auto_tokens": [(t["no"], t["tok"], t["tone_str"]) for t in t_auto if "-" in t["tone_str"]]},
    }

# totals
cert = [r for r in eval_rows if r["gold是否确定"] == "是"]
acc = [r for r in eval_rows if r["基字状态"] == "自动通过"]
accc = [r for r in cert if r["基字状态"] == "自动通过"]
ok = [r for r in accc if r["基字正确"] == "是"]
metrics["total"] = {
    "tokens": len(eval_rows), "gold_certain": len(cert), "gold_uncertain": len(eval_rows) - len(cert),
    "accepted_all": len(acc), "coverage_all": round(len(acc) / len(eval_rows), 4),
    "accepted_on_certain": len(accc), "correct_on_certain": len(ok),
    "coverage_on_certain": round(len(accc) / len(cert), 4),
    "precision_on_certain": round(len(ok) / len(accc), 4),
    "wrong_accepted_on_certain": [(r["entry_id"], r["tok"], r["基字候选"], r["原图手读基字gold"]) for r in accc if r["基字正确"] != "是"],
    "tone_auto": sum(m["tone"]["auto"] for k, m in metrics.items() if k != "total"),
    "tone_auto_correct": sum(m["tone"]["auto_correct"] for k, m in metrics.items() if k != "total"),
    "tone_low": sum(m["tone"]["low_conf_pending"] for k, m in metrics.items() if k != "total"),
    "tone_unresolved": sum(m["tone"]["unresolved"] for k, m in metrics.items() if k != "total"),
}
metrics["total"]["tone_auto_precision"] = round(metrics["total"]["tone_auto_correct"] / metrics["total"]["tone_auto"], 4)
metrics["total"]["tone_auto_coverage"] = round(metrics["total"]["tone_auto"] / metrics["total"]["tokens"], 4)

with open(OUT / "prose_ipa_eval.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(eval_rows[0].keys())); w.writeheader(); w.writerows(eval_rows)
json.dump(metrics, open(OUT / "prose_round5_eval.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(metrics, ensure_ascii=False, indent=1))
