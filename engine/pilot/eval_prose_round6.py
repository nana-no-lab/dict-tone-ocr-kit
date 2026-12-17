# -*- coding: utf-8 -*-
"""Round6 evaluation: prose pages 8-11 headline IPA base tokens vs visual-reading gold.

Only gold labels imported: reading_labels_prose.PROSE_BASE / PROSE_UNCERTAIN. The 18 uncertain
tokens are excluded from strict coverage/precision denominators exactly as in round5. This script
only compares already-produced outputs; it runs no recognizer and tunes no threshold.

Inputs:
  output/prose_ipa_tokens_round6.json                formal round6 rows (trim + round6 rime bank + channel gate)
  output/prose_ipa_tokens.json                       round5 baseline rows (read-only)
  output/prose_round6_offline_notrim_reference.json  optional but produced by the documented runner command:
        python run_prose_ipa_round6.py --ignore-trim --no-gate \
            --csv-out output/prose_round6_offline_notrim_reference.csv \
            --json-out output/prose_round6_offline_notrim_reference.json
Outputs:
  output/prose_round6_eval.json   per-page/total metrics, wrong_accepted, vs-round5 changes, old-misjudgment and offline checks
  output/prose_round6_eval.csv    round6 rows + gold/correctness + round5 comparison columns (new file; round5 files untouched)
"""
from __future__ import annotations
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from reading_labels_prose import PROSE_BASE, PROSE_UNCERTAIN

OUT = HERE / "output"
DEFAULT_ROUND6 = OUT / "prose_ipa_tokens_round6.json"
DEFAULT_ROUND5 = OUT / "prose_ipa_tokens.json"
DEFAULT_OFFLINE = OUT / "prose_round6_offline_notrim_reference.json"
DEFAULT_EVAL_JSON = OUT / "prose_round6_eval.json"
DEFAULT_EVAL_CSV = OUT / "prose_round6_eval.csv"

# Expected values from the predecessor's offline estimate / round5 report. Verification only;
# never used by any recognizer decision.
EXPECTED_OFFLINE = {
    "accepted_all": 155, "coverage_all": round(155 / 203, 4),
    "accepted_on_certain": 144, "correct_on_certain": 143, "wrong_on_certain": 1,
    "precision_on_certain": round(143 / 144, 4),
}
EXPECTED_OLD_MISJUDGMENTS = {
    "p11_R_e11.2": {"gold": "tsoŋ", "round5_wrong": True, "reference_fixed": True},
    "p11_L_e09.3": {"gold": "pan", "round5_wrong": True, "reference_still_wrong": True},
}


def load_rows(path):
    rows = json.load(open(path, encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError("expected list of token rows in %s" % path)
    return rows


def annotate(rows):
    out = []
    keys = set()
    for r in rows:
        k = (r["entry_id"], r["tok"])
        if k in keys:
            raise ValueError("duplicate token key %r" % (k,))
        keys.add(k)
        if k not in PROSE_BASE:
            raise KeyError("token %r has no gold label" % (k,))
        g = PROSE_BASE[k]
        certain = k not in PROSE_UNCERTAIN
        acc = r["基字状态"] == "自动通过"
        r2 = dict(r)
        r2["原图手读基字gold"] = g
        r2["gold是否确定"] = "是" if certain else "不确定"
        r2["基字正确"] = "是" if (acc and r["基字候选"] == g) else ("否" if acc else "")
        out.append(r2)
    return out


def metrics_for(rows):
    tokens = len(rows)
    cert = [r for r in rows if r["gold是否确定"] == "是"]
    acc = [r for r in rows if r["基字状态"] == "自动通过"]
    accc = [r for r in cert if r["基字状态"] == "自动通过"]
    ok = [r for r in accc if r["基字正确"] == "是"]
    wrong_cert = [(r["entry_id"], r["tok"], r["基字候选"], r["原图手读基字gold"], r["基字方法"]) for r in accc if r["基字正确"] != "是"]
    wrong_all = [(r["entry_id"], r["tok"], r["基字候选"], r["原图手读基字gold"], r["基字方法"], int((r["entry_id"], r["tok"]) not in PROSE_UNCERTAIN))
                 for r in acc if r["基字正确"] != "是"]
    return {
        "tokens": tokens,
        "gold_certain": len(cert),
        "gold_uncertain": tokens - len(cert),
        "accepted_all": len(acc),
        "coverage_all": round(len(acc) / tokens, 4) if tokens else None,
        "accepted_on_certain": len(accc),
        "correct_on_certain": len(ok),
        "wrong_on_certain": len(wrong_cert),
        "coverage_on_certain": round(len(accc) / len(cert), 4) if cert else None,
        "precision_on_certain": round(len(ok) / len(accc), 4) if accc else None,
        "method_counts_accepted_all": dict(Counter(r["基字方法"] for r in acc)),
        "method_counts_accepted_on_certain": dict(Counter(r["基字方法"] for r in accc)),
        "wrong_accepted": [{"entry_id": e, "tok": t, "候选": c, "gold": g, "方法": m, "gold_certain": bool(cert)} for e, t, c, g, m, cert in wrong_all],
        "wrong_accepted_on_certain": [list(x) for x in wrong_cert],
        "accepted_on_uncertain": [{"entry_id": r["entry_id"], "tok": r["tok"], "候选": r["基字候选"], "gold": r["原图手读基字gold"], "方法": r["基字方法"]} for r in acc if r["gold是否确定"] != "是"],
        "trim_applied_counts": {
            "applied": sum(int(r.get("trim_applied", 0)) for r in rows),
            "by_rule": dict(Counter(r.get("trim_rule", "") for r in rows if int(r.get("trim_applied", 0)))),
        },
    }


def metrics_by_page(ann):
    pages = sorted(set(int(r["printed_page"]) for r in ann))
    return {str(n): metrics_for([r for r in ann if int(r["printed_page"]) == n]) for n in pages}


def delta_dict(a, b):
    keys = sorted(set(a) | set(b))
    return {k: b.get(k, 0) - a.get(k, 0) for k in keys}


def build_comparison(ann6, ann5, met6, met5):
    pages6 = met6["pages"]; pages5 = met5["pages"]
    met6 = met6["total"]; met5 = met5["total"]
    r6map = {(r["entry_id"], r["tok"]): r for r in ann6}
    r5map = {(r["entry_id"], r["tok"]): r for r in ann5}
    order = [(r["entry_id"], r["tok"]) for r in ann6]
    new_accepts = []; new_rejects = []; token_changes = []; fixed_wrong = []; regressed = []
    for k in order:
        r5, r6 = r5map[k], r6map[k]
        a5 = r5["基字状态"] == "自动通过"; a6 = r6["基字状态"] == "自动通过"
        c5, c6 = r5["基字候选"], r6["基字候选"]
        m5, m6 = r5["基字方法"], r6["基字方法"]
        g = r6["原图手读基字gold"]; certain = r6["gold是否确定"] == "是"
        base = {"entry_id": k[0], "tok": k[1], "gold": g, "gold_certain": certain}
        if a6 and not a5:
            item = dict(base)
            item.update({"round5_status": r5["基字状态"], "round6_status": r6["基字状态"], "round6_candidate": c6,
                         "round6_method": m6, "correct_vs_gold": c6 == g, "trim_applied": int(r6.get("trim_applied", 0)),
                         "trim_rule": r6.get("trim_rule", ""), "channel_gate": r6.get("通道门控", "")})
            new_accepts.append(item)
        if a5 and not a6:
            item = dict(base)
            item.update({"round5_status": r5["基字状态"], "round5_candidate": c5, "round5_method": m5,
                         "round5_correct_vs_gold": c5 == g, "round6_status": r6["基字状态"],
                         "round6_reason": r6.get("说明", ""), "trim_applied": int(r6.get("trim_applied", 0)),
                         "trim_rule": r6.get("trim_rule", "")})
            new_rejects.append(item)
        if r5["基字状态"] != r6["基字状态"] or c5 != c6 or m5 != m6:
            if a5 and a6:
                if c5 != c6:
                    if c5 != g and c6 == g: ctype = "accepted_both_wrong_to_correct"
                    elif c5 == g and c6 != g: ctype = "accepted_both_correct_to_wrong"
                    else: ctype = "accepted_both_candidate_changed"
                else: ctype = "accepted_both_method_changed"
            elif a6 and not a5: ctype = "new_accept"
            elif a5 and not a6: ctype = "new_reject"
            else: ctype = "status_changed_rejected_both"
            ch = dict(base)
            ch.update({"change_type": ctype,
                       "round5_status": r5["基字状态"], "round5_candidate": c5, "round5_method": m5,
                       "round6_status": r6["基字状态"], "round6_candidate": c6, "round6_method": m6,
                       "round5_correct_vs_gold": bool(a5 and c5 == g), "round6_correct_vs_gold": bool(a6 and c6 == g),
                       "trim_applied": int(r6.get("trim_applied", 0)), "trim_rule": r6.get("trim_rule", ""),
                       "channel_gate": r6.get("通道门控", "")})
            token_changes.append(ch)
            if ctype == "accepted_both_wrong_to_correct":
                fixed_wrong.append(ch)
            if ctype == "accepted_both_correct_to_wrong":
                regressed.append(ch)
    new_correct = [x for x in new_accepts if x["correct_vs_gold"]]
    new_correct_cert = [x for x in new_correct if x["gold_certain"]]
    new_wrong = [x for x in new_accepts if not x["correct_vs_gold"]]
    m5_all = met5["method_counts_accepted_all"]; m6_all = met6["method_counts_accepted_all"]
    m5_cert = met5["method_counts_accepted_on_certain"]; m6_cert = met6["method_counts_accepted_on_certain"]
    return {
        "new_accepts": new_accepts,
        "new_correct_accepts": new_correct,
        "new_correct_accepts_on_certain": new_correct_cert,
        "new_wrong_accepts": new_wrong,
        "new_rejects": new_rejects,
        "new_rejects_on_certain": [x for x in new_rejects if x["gold_certain"]],
        "new_rejects_on_uncertain": [x for x in new_rejects if not x["gold_certain"]],
        "fixed_wrong_accepts": fixed_wrong,
        "regressed_correct_to_wrong": regressed,
        "token_changes": token_changes,
        "method_counts_accepted_all": {"round5": m5_all, "round6": m6_all, "delta": delta_dict(m5_all, m6_all)},
        "method_counts_accepted_on_certain": {"round5": m5_cert, "round6": m6_cert, "delta": delta_dict(m5_cert, m6_cert)},
        "deltas": {
            "accepted_all": met6["accepted_all"] - met5["accepted_all"],
            "coverage_all": round(met6["coverage_all"] - met5["coverage_all"], 4),
            "accepted_on_certain": met6["accepted_on_certain"] - met5["accepted_on_certain"],
            "correct_on_certain": met6["correct_on_certain"] - met5["correct_on_certain"],
            "wrong_on_certain": met6["wrong_on_certain"] - met5["wrong_on_certain"],
            "coverage_on_certain": round(met6["coverage_on_certain"] - met5["coverage_on_certain"], 4),
            "precision_on_certain": round(met6["precision_on_certain"] - met5["precision_on_certain"], 4),
        },
        "per_page": {n: {
            "accepted_all_delta": pages6[n]["accepted_all"] - pages5[n]["accepted_all"],
            "correct_on_certain_delta": pages6[n]["correct_on_certain"] - pages5[n]["correct_on_certain"],
            "wrong_on_certain_delta": pages6[n]["wrong_on_certain"] - pages5[n]["wrong_on_certain"],
        } for n in pages6},
    }


def old_misjudgments_check(ann5, ann6, ref_by_key=None):
    r5map = {(r["entry_id"], r["tok"]): r for r in ann5}
    r6map = {(r["entry_id"], r["tok"]): r for r in ann6}
    out = {}
    for name, exp in EXPECTED_OLD_MISJUDGMENTS.items():
        eid, tok = name.split(".", 1)
        k = (eid, int(tok)); g = exp["gold"]
        r5, r6 = r5map[k], r6map[k]
        r5_wrong = bool(r5["基字状态"] == "自动通过" and r5["基字候选"] != g)
        r6_correct = bool(r6["基字状态"] == "自动通过" and r6["基字候选"] == g)
        item = {"entry_id": eid, "tok": int(tok), "gold": g,
                "round5": {"状态": r5["基字状态"], "候选": r5["基字候选"], "方法": r5["基字方法"], "wrong": r5_wrong},
                "round6": {"状态": r6["基字状态"], "候选": r6["基字候选"], "方法": r6["基字方法"],
                           "通道门控": r6.get("通道门控", ""), "被覆盖的模板候选": r6.get("被覆盖的模板候选", ""),
                           "correct": r6_correct},
                "fixed_in_round6": bool(r5_wrong and r6_correct)}
        if ref_by_key is not None and k in ref_by_key:
            rr = ref_by_key[k]
            ref_wrong = bool(rr["基字状态"] == "自动通过" and rr["基字候选"] != g)
            item["offline_reference"] = {"状态": rr["基字状态"], "候选": rr["基字候选"], "wrong": ref_wrong}
            item["matches_expected_reference"] = (ref_wrong == exp.get("reference_still_wrong", not exp.get("reference_fixed", False)))
        out[name] = item
    return out


def offline_estimate_check(ann6, met6, ref_rows):
    if ref_rows is None:
        return {"available": False, "expected": EXPECTED_OFFLINE,
                "note": "offline reference file missing; generate with run_prose_ipa_round6.py --ignore-trim --no-gate --csv-out output/prose_round6_offline_notrim_reference.csv --json-out output/prose_round6_offline_notrim_reference.json"}
    annr = annotate(ref_rows)
    metr = metrics_for(annr)
    actual = {k: metr[k] for k in EXPECTED_OFFLINE}
    mismatches = {k: {"expected": v, "actual": actual[k]} for k, v in EXPECTED_OFFLINE.items() if actual[k] != v}
    refmap = {(r["entry_id"], r["tok"]): r for r in annr}
    old = old_misjudgments_check(ann6, ann6, refmap)
    # for offline reference expectation of old misjudgments, compare reference candidates to gold directly
    ref_old = {}
    for name, exp in EXPECTED_OLD_MISJUDGMENTS.items():
        eid, tok = name.split(".", 1); k = (eid, int(tok)); g = exp["gold"]; rr = refmap[k]
        ref_wrong = bool(rr["基字状态"] == "自动通过" and rr["基字候选"] != g)
        ref_old[name] = {"gold": g, "reference_status": rr["基字状态"], "reference_candidate": rr["基字候选"],
                         "reference_wrong": ref_wrong, "fixed_in_reference": bool(rr["基字状态"] == "自动通过" and rr["基字候选"] == g),
                         "matches_expected": bool(ref_wrong == exp.get("reference_still_wrong", not exp.get("reference_fixed", False)))}
    r6map = {(r["entry_id"], r["tok"]): r for r in ann6}
    newly_vs_ref = []
    still_after_trim = []
    for k, rr in refmap.items():
        r6 = r6map[k]
        a_ref = rr["基字状态"] == "自动通过"; a6 = r6["基字状态"] == "自动通过"
        if a6 and not a_ref:
            newly_vs_ref.append({"entry_id": k[0], "tok": k[1], "candidate": r6["基字候选"], "gold": r6["原图手读基字gold"],
                                 "correct_vs_gold": r6["基字候选"] == r6["原图手读基字gold"], "method": r6["基字方法"],
                                 "trim_applied": int(r6.get("trim_applied", 0)), "trim_rule": r6.get("trim_rule", ""),
                                 "channel_gate": r6.get("通道门控", "")})
        if r6.get("trim_applied") and not a6:
            still_after_trim.append({"entry_id": k[0], "tok": k[1], "gold": r6["原图手读基字gold"],
                                     "status": r6["基字状态"], "trim_rule": r6["trim_rule"], "reason": r6.get("说明", "")})
    return {
        "available": True,
        "reference_source": "output/prose_round6_offline_notrim_reference.json generated by run_prose_ipa_round6.py --ignore-trim --no-gate (round5 untrimmed cache + round6 rime bank, round5 fusion policy without channel gate)",
        "expected_offline_estimate": EXPECTED_OFFLINE,
        "reference_actual": actual,
        "reference_matches_expected": not mismatches,
        "mismatches": mismatches,
        "reference_old_misjudgments": ref_old,
        "reference_old_misjudgments_match_expected": all(v["matches_expected"] for v in ref_old.values()),
        "formal_round6": {"accepted_all": met6["accepted_all"], "accepted_on_certain": met6["accepted_on_certain"],
                          "correct_on_certain": met6["correct_on_certain"], "wrong_on_certain": met6["wrong_on_certain"],
                          "precision_on_certain": met6["precision_on_certain"]},
        "formal_minus_reference": {"accepted_all": met6["accepted_all"] - metr["accepted_all"],
                                   "accepted_on_certain": met6["accepted_on_certain"] - metr["accepted_on_certain"],
                                   "correct_on_certain": met6["correct_on_certain"] - metr["correct_on_certain"],
                                   "wrong_on_certain": met6["wrong_on_certain"] - metr["wrong_on_certain"]},
        "tokens_newly_accepted_vs_reference": newly_vs_ref,
        "trimmed_still_rejected": still_after_trim,
    }


def run(round6_path=None, round5_path=None, offline_path=None, eval_json_path=None, eval_csv_path=None, verbose=True):
    round6_path = Path(round6_path or DEFAULT_ROUND6)
    round5_path = Path(round5_path or DEFAULT_ROUND5)
    offline_path = Path(offline_path or DEFAULT_OFFLINE)
    eval_json_path = Path(eval_json_path or DEFAULT_EVAL_JSON)
    eval_csv_path = Path(eval_csv_path or DEFAULT_EVAL_CSV)
    if eval_json_path.name == "prose_round5_eval.json" or eval_csv_path.name == "prose_ipa_eval.csv":
        raise SystemExit("refusing to overwrite round5 evaluation outputs")
    rows6 = annotate(load_rows(round6_path))
    rows5 = annotate(load_rows(round5_path))
    if not (len(rows6) == len(rows5) == len(PROSE_BASE)):
        raise ValueError("row count mismatch: round6=%d round5=%d PROSE_BASE=%d" % (len(rows6), len(rows5), len(PROSE_BASE)))
    if {(r["entry_id"], r["tok"]) for r in rows6} != {(r["entry_id"], r["tok"]) for r in rows5}:
        raise ValueError("round6/round5 token sets differ")
    pages6 = metrics_by_page(rows6); pages5 = metrics_by_page(rows5)
    met6 = {"pages": pages6, "total": metrics_for(rows6)}
    met5 = {"pages": pages5, "total": metrics_for(rows5)}
    comp = build_comparison(rows6, rows5, met6, met5)
    ref_rows = load_rows(offline_path) if offline_path.exists() else None
    refmap = {(r["entry_id"], r["tok"]): r for r in annotate(ref_rows)} if ref_rows is not None else None
    trim_effect = []
    r5map = {(r["entry_id"], r["tok"]): r for r in rows5}
    for r in rows6:
        if not int(r.get("trim_applied", 0)):
            continue
        r5 = r5map[(r["entry_id"], r["tok"])]
        trim_effect.append({
            "entry_id": r["entry_id"], "tok": r["tok"], "trim_rule": r["trim_rule"],
            "base_x1_original": r.get("base_x1_原始", r5.get("base_x1")), "base_trim_x1": r["base_x1"],
            "调符状态": r["调符状态"], "调符簇": r["调符簇"],
            "round5_status": r5["基字状态"], "round5_candidate": r5["基字候选"], "round5_method": r5["基字方法"],
            "round6_status": r["基字状态"], "round6_candidate": r["基字候选"], "round6_method": r["基字方法"],
            "round6_reason": r.get("说明", ""), "gold": r["原图手读基字gold"], "gold_certain": r["gold是否确定"] == "是",
            "round6_correct_vs_gold": bool(r["基字状态"] == "自动通过" and r["基字候选"] == r["原图手读基字gold"]),
        })
    result = {
        "schema": "prose_round6_eval_v1",
        "labels": {"source": "reading_labels_prose.py", "imports": ["PROSE_BASE", "PROSE_UNCERTAIN"],
                   "prose_base_tokens": len(PROSE_BASE), "uncertain_excluded_from_strict_denominator": len(PROSE_UNCERTAIN),
                   "strict_denominator_tokens": len(PROSE_BASE) - len(PROSE_UNCERTAIN)},
        "round6": met6,
        "round5_baseline": {"source": "output/prose_ipa_tokens.json", "pages": pages5, "total": metrics_for(rows5)},
        "vs_round5": comp,
        "trim_effect": {
            "applied_count": len(trim_effect),
            "rule_counts": dict(Counter(x["trim_rule"] for x in trim_effect)),
            "newly_accepted_correct_count": sum(1 for x in trim_effect if x["round6_status"] == "自动通过" and x["round6_correct_vs_gold"]),
            "newly_accepted_wrong_count": sum(1 for x in trim_effect if x["round6_status"] == "自动通过" and not x["round6_correct_vs_gold"]),
            "still_rejected_count": sum(1 for x in trim_effect if x["round6_status"] != "自动通过"),
            "tokens": trim_effect,
        },
        "old_misjudgments_check": old_misjudgments_check(rows5, rows6, refmap),
        "offline_estimate_check": offline_estimate_check(rows6, met6["total"], ref_rows),
        "tone_status_counts": {"round5": dict(Counter(r["调符状态"] for r in rows5)), "round6": dict(Counter(r["调符状态"] for r in rows6))},
    }
    eval_json_path.parent.mkdir(parents=True, exist_ok=True)
    json.dump(result, open(eval_json_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # CSV: round6 rows + gold/correctness + round5 comparison columns
    csv_rows = []
    for r in rows6:
        r5 = r5map[(r["entry_id"], r["tok"])]
        r2 = dict(r)
        r2["round5_基字状态"] = r5["基字状态"]; r2["round5_基字候选"] = r5["基字候选"]; r2["round5_基字方法"] = r5["基字方法"]
        csv_rows.append(r2)
    eval_csv_path.parent.mkdir(parents=True, exist_ok=True)
    with open(eval_csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys())); w.writeheader(); w.writerows(csv_rows)
    if verbose:
        print(json.dumps({"round6_total": met6["total"], "round5_total": met5["total"], "vs_round5": {
            "new_correct_accepts": [(x["entry_id"], x["tok"], x["round6_candidate"], x["round6_method"]) for x in comp["new_correct_accepts"]],
            "new_wrong_accepts": comp["new_wrong_accepts"],
            "new_rejects": [(x["entry_id"], x["tok"], x["round5_candidate"], x["gold"], x["gold_certain"]) for x in comp["new_rejects"]],
            "fixed_wrong_accepts": [(x["entry_id"], x["tok"], x["round5_candidate"], x["round6_candidate"]) for x in comp["fixed_wrong_accepts"]],
            "deltas": comp["deltas"],
        }, "trim_effect": {k: result["trim_effect"][k] for k in ("applied_count", "rule_counts", "newly_accepted_correct_count", "still_rejected_count")},
           "old_misjudgments_check": {k: {"round6": v["round6"], "fixed": v["fixed_in_round6"]} for k, v in result["old_misjudgments_check"].items()},
           "offline_check": {k: result["offline_estimate_check"].get(k) for k in ("available", "reference_matches_expected", "reference_old_misjudgments_match_expected", "formal_minus_reference")}}, ensure_ascii=False, indent=1))
        print("wrote", eval_json_path, eval_csv_path)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round6", default=None)
    ap.add_argument("--round5", default=None)
    ap.add_argument("--offline-ref", default=None)
    ap.add_argument("--eval-json", default=None)
    ap.add_argument("--eval-csv", default=None)
    a = ap.parse_args()
    run(a.round6, a.round5, a.offline_ref, a.eval_json, a.eval_csv)


if __name__ == "__main__":
    main()
