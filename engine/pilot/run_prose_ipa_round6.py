# -*- coding: utf-8 -*-
"""Round6: prose headline IPA base decoding on derived trimmed crops.

Inputs (all produced by the reusable pipeline; no gold is read here):
  output/prose_headline_tokens.json              original round5 token geometry (untouched)
  output/prose_tail_trim.json                    derived base_trim_x1 per token (prose_tail_trim.py)
  debug/_probe_ipa_ocr6_prose_round6.json        PP-OCRv6 5-variant readings of the round6 crops
  output/templates/ipa_base_templates.json       page5 whole-syllable template bank (unchanged)
  output/prose_entries_summary.json              page -> source render mapping

Recognizer calls are the existing unchanged functions:
  * ipa_crosspage_method.decode_token(raw, patch, bank, lexidx, VISUAL_BASE)
  * grapheme_templates.compose_candidate(gray, derived_token, raw, rime_bank)   # round6 bank includes 8 clean table rimes + m/n onset widths
  * ipa_channel_gate.fuse_channels(rec, comp)                                    # generic fallback + template-vs-grapheme consistency gate

Outputs (round5 files are never overwritten):
  output/prose_ipa_tokens_round6.csv   203 rows, final crop coordinates incl. trim, status/candidate/method/reason/evidence
  output/prose_ipa_tokens_round6.json  same rows as JSON

Optional verification mode (explicit output paths required):
  python run_prose_ipa_round6.py --ignore-trim --no-gate \
      --csv-out output/prose_round6_offline_notrim_reference.csv \
      --json-out output/prose_round6_offline_notrim_reference.json
  reproduces the predecessor's untrimmed offline estimate (round5 cache + round6 rime bank,
  no channel gate) so the evaluation can compare it with the formal round6 output.
"""
from __future__ import annotations
import argparse
import csv
import json
import os
import sys
from collections import Counter
from pathlib import Path
import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "ToneGlyph"))

from prose_lines import load_gray
from template_lib import ink_patch, load_template_bank
from ipa_crosspage_method import decode_token, load_lexicon, VARIANTS
from grapheme_templates import build_rime_bank, compose_candidate, norm_raw
from reading_labels import VISUAL_BASE
from ipa_channel_gate import fuse_channels

OUT = HERE / "output"
DEBUG = HERE / "debug"

# Opt-in new-scan calibration profile A1. Unset/other values keep the legacy decoder path intact.
NEWSCAN_PROFILE = os.environ.get("DICTOCR_NEWSCAN_PROFILE", "") in ("A1", "A2", "A3", "A4", "A5")
NEWSCAN_A5 = os.environ.get("DICTOCR_NEWSCAN_PROFILE", "") == "A5"
NEWSCAN_BLUR_SIGMA = 0.9
NEWSCAN_SHAPE_SIM = 0.90
NEWSCAN_SHAPE_MARGIN = 0.15
NEWSCAN_SHAPE_MIN_VOTES = 4
NEWSCAN_RAW_ONLY_SUPPORT_SIM = 0.85


def _reject_multiview(rec):
    out = dict(rec)
    out.update(status="拒识-待核", candidate="", method="reject-multiview",
               reason="unblurred view accepted but smoothed view did not support it (failed multi-view consistency)")
    return out


def _a5_template_u_coda_guard(rec, comp, raw):
    """A5: whole-template transfer must not turn an n-coda token into -u when 4+/5 raw
    coarse variants end in n. Keep an independently accepted grapheme n-coda candidate;
    otherwise abstain rather than emit a known-conflicting template transfer.
    """
    if not NEWSCAN_A5:
        return rec
    if rec.get("status") != "自动通过" or not str(rec.get("method", "")).startswith("page5-whole-template"):
        return rec
    cand = str(rec.get("candidate", ""))
    if not cand.endswith("u"):
        return rec
    raws = [norm_raw(raw["variants"][k][0]) for k in VARIANTS]
    n_votes = sum(1 for s in raws if s.endswith("n"))
    if n_votes < 4:
        return rec
    out = dict(rec)
    if comp.get("status") == "自动通过" and str(comp.get("candidate", "")).endswith("n"):
        out.update(candidate=comp["candidate"], method="grapheme-compositional(onset+rime)",
                   status="自动通过",
                   reason="A5 template-u coda guard: raw coarse coda n %d/5; grapheme n-coda candidate %s used instead of template %s" % (
                       n_votes, comp.get("candidate"), cand))
        return out
    out.update(candidate="", status="拒识-待核", method="reject-template-u-coda-n(A5)",
               reason="A5 template-u coda guard: whole-template %s ends u but raw coarse coda n %d/5; grapheme channel did not auto-accept an n-coda candidate" % (
                   cand, n_votes))
    return out


def build_rows(tokens_path=None, trim_path=None, probe_path=None, entries_path=None,
               bank_path=None, verbose=True, ignore_trim=False, use_channel_gate=True):
    tokens_path = Path(tokens_path or (OUT / "prose_headline_tokens.json"))
    trim_path = Path(trim_path or (OUT / "prose_tail_trim.json"))
    probe_path = Path(probe_path or (DEBUG / "_probe_ipa_ocr6_prose_round6.json"))
    entries_path = Path(entries_path or (OUT / "prose_entries_summary.json"))
    bank_path = Path(bank_path or (OUT / "templates" / "ipa_base_templates.json"))
    inv, L, lexidx = load_lexicon()
    bank = load_template_bank(bank_path)
    rime_bank = build_rime_bank()
    outj = json.load(open(tokens_path, encoding="utf-8"))
    trimj = None if ignore_trim else json.load(open(trim_path, encoding="utf-8"))
    tmap = {(r["entry_id"], r["tok"]): r for r in trimj["tokens"]} if trimj is not None else {}
    raws = {(r["no"], r["tok"]): r for r in json.load(open(probe_path, encoding="utf-8"))}
    allr = json.load(open(entries_path, encoding="utf-8"))
    pages = {}
    blur_pages = {}
    rows = []
    for t in outj["tokens"]:
        key = (t["no"], t["tok"])
        if ignore_trim:
            tr = {"base_trim_x1": int(t["base_x1"]), "trim_applied": 0, "trim_rule": "",
                  "trim_reason": "offline/no-trim check mode: original base_x1, derived trim not applied",
                  "trim_evidence": {}}
        else:
            tr = tmap[key]
        raw = raws[key]
        n = int(t["page"])
        if n not in pages:
            pages[n] = load_gray(allr[str(n)]["source_render"])
        gray = pages[n]
        x0, x1 = int(t["base_x0"]), int(tr["base_trim_x1"])
        a, b = int(t["a"]), int(t["b"])
        if not (raw["x0"] == x0 and raw["x1"] == x1 and raw["a"] == a and raw["b"] == b):
            raise RuntimeError("round6 probe cache geometry mismatch for %s.%s: raw x%d..%d y%d..%d vs trim x%d..%d y%d..%d"
                               % (t["no"], t["tok"], raw["x0"], raw["x1"], raw["a"], raw["b"], x0, x1, a, b))
        trim_applied = int(tr["trim_applied"])
        derived = dict(t)
        derived["base_x1"] = x1
        patch = ink_patch(gray, x0, x1, a, b)
        rec = decode_token(raw, patch, bank, lexidx, set(VISUAL_BASE))
        comp = compose_candidate(gray, derived, raw, rime_bank)
        if use_channel_gate:
            rec, gate = fuse_channels(rec, comp)
            rec = _a5_template_u_coda_guard(rec, comp, raw)
        else:
            gate = {"gate": "", "template_overruled_candidate": "", "template_overruled_reason": ""}
            if rec["status"] != "自动通过" and comp.get("status") == "自动通过":
                rec.update(candidate=comp["candidate"], method="grapheme-compositional(onset+rime)", status="自动通过", reason=comp["reason"])
        decision = "legacy"
        raw_status, raw_candidate = rec["status"], rec["candidate"]
        b_status = b_candidate = ""; b_sim = ""; b_margin = ""
        if NEWSCAN_PROFILE and use_channel_gate:
            if n not in blur_pages:
                blur_pages[n] = cv2.GaussianBlur(gray, (0, 0), NEWSCAN_BLUR_SIGMA)
            gb = blur_pages[n]
            patch_b = ink_patch(gb, x0, x1, a, b)
            rec_b = decode_token(raw, patch_b, bank, lexidx, set(VISUAL_BASE))
            comp_b = compose_candidate(gb, derived, raw, rime_bank)
            rec_b, gate_b = fuse_channels(rec_b, comp_b)
            rec_b = _a5_template_u_coda_guard(rec_b, comp_b, raw)
            b_status, b_candidate = rec_b["status"], rec_b["candidate"]
            b_sim, b_margin = comp_b.get("rime_sim", ""), comp_b.get("rime_margin", "")
            r_auto = rec["status"] == "自动通过"
            b_auto = rec_b["status"] == "自动通过"
            b_ext = b_auto
            shape_override = False
            if (not b_auto and str(comp_b.get("reason", "")).startswith("rime shape hypothesis contradicts raw vowel class")
                    and float(comp_b.get("rime_sim", 0) or 0) >= NEWSCAN_SHAPE_SIM
                    and float(comp_b.get("rime_margin", 0) or 0) >= NEWSCAN_SHAPE_MARGIN
                    and int(comp_b.get("onset_votes", 0) or 0) >= NEWSCAN_SHAPE_MIN_VOTES
                    and comp_b.get("rime") and comp_b.get("onset") is not None):
                b_ext = True; shape_override = True
                rec_b_accepted = dict(rec_b)
                cand = str(comp_b.get("onset") or "") + str(comp_b.get("rime"))
                rec_b_accepted.update(status="自动通过", candidate=cand,
                                      method="grapheme-compositional(onset+rime)+shape-override",
                                      reason="smoothed-shape override: rime sim %.4f margin %.4f (>=%.2f/>=%.2f), onset votes %s; raw-vowel-class conflict tolerated by high shape confidence" % (
                                          float(comp_b["rime_sim"]), float(comp_b["rime_margin"]), NEWSCAN_SHAPE_SIM, NEWSCAN_SHAPE_MARGIN, comp_b.get("onset_votes")))
            else:
                rec_b_accepted = rec_b
            if r_auto and b_ext:
                if rec["candidate"] == rec_b_accepted["candidate"]:
                    decision = "both-agree"
                else:
                    decision = "conflict-prefer-raw"
                    rec = dict(rec); rec["reason"] = rec.get("reason", "") + "；双视图分歧，保留未平滑原图候选"
                comp = comp_b if False else comp
            elif r_auto and not b_ext:
                if float(comp_b.get("rime_sim", 0) or 0) >= NEWSCAN_RAW_ONLY_SUPPORT_SIM:
                    decision = "raw-only-blur-supports-shape"
                    rec = dict(rec); rec["reason"] = rec.get("reason", "") + "；平滑视图未自动通过但形状相似度支持原图候选"
                else:
                    decision = "raw-only-rejected-by-blur"
                    rec = _reject_multiview(rec); comp = comp_b; gate = gate_b
            elif (not r_auto) and b_ext:
                decision = "blur-auto" if b_auto else "blur-shape-override"
                rec = rec_b_accepted; comp = comp_b; gate = gate_b
            else:
                decision = "both-reject"
        rows.append({
            "entry_id": t["no"], "printed_page": t["page"], "col": t["col"], "tok": t["tok"],
            "a_y0": t["a"], "b_y1": t["b"], "tok_x0": t["tx0"], "tok_x1": t["tx1"],
            "base_x0": x0, "base_x1": x1,
            "调符簇": t["tone_str"], "调符状态": t["tone_status"], "调符最低置信": round(float(t["tone_conf"]), 4),
            "调符裁进基字crop": int(t["tone_status"] == "unresolved" and not trim_applied),
            "基字状态": rec["status"], "基字候选": rec["candidate"], "基字方法": rec["method"],
            "粗读候选_未定音": rec.get("coarse_raw_candidate", ""), "粗读五变体一致": rec.get("raw_unanimous"),
            "模板最近": rec["tmpl_top"], "模板相似度": rec["tmpl_sim"], "模板次优": rec["tmpl_second"], "模板次优相似度": rec["tmpl_sim2"],
            "五粗读原文": " || ".join("%s:%s(%.2f)" % (k, raw["variants"][k][0], raw["variants"][k][1]) for k in VARIANTS),
            "字素_粗读首": comp.get("onset", ""), "字素_粗读首票数": comp.get("onset_votes", ""),
            "字素_韵母候选": comp.get("rime", ""), "字素_韵母模板相似度": comp.get("rime_sim", ""),
            "字素_韵母次优相似度": comp.get("rime_second_sim", ""), "字素_韵母相似度优势": comp.get("rime_margin", ""),
            "字素_切分偏移": comp.get("rime_shift", ""), "字素_合成候选": comp.get("composed", ""), "字素_门控结果": comp.get("status", ""),
            "字素_拒识原因": comp.get("reason", ""),
            "说明": rec.get("reason", ""),
            # ---- round6 derived/audit fields ----
            "base_x1_原始": int(t["base_x1"]),
            "trim_applied": trim_applied, "trim_rule": tr["trim_rule"], "trim_reason": tr["trim_reason"],
            "trim_evidence_json": json.dumps(tr.get("trim_evidence", {}), ensure_ascii=False) if trim_applied else "",
            "原始调符裁进crop": int(t["tone_status"] == "unresolved"),
            "通道门控": gate["gate"],
            "被覆盖的模板候选": gate["template_overruled_candidate"],
            "通道门控说明": gate["template_overruled_reason"],
            "多视图_原图状态": raw_status, "多视图_原图候选": raw_candidate,
            "多视图_平滑状态": b_status, "多视图_平滑候选": b_candidate,
            "多视图_平滑韵母相似度": b_sim, "多视图_平滑韵母优势": b_margin,
            "多视图_决策": decision,
        })
    return rows


def write_rows(rows, csv_path=None, json_path=None, verbose=True):
    csv_path = Path(csv_path or (OUT / "prose_ipa_tokens_round6.csv"))
    json_path = Path(json_path or (OUT / "prose_ipa_tokens_round6.json"))
    if csv_path.name == "prose_ipa_tokens.csv" or json_path.name == "prose_ipa_tokens.json":
        raise SystemExit("refusing to overwrite round5 outputs")
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    json.dump(rows, open(json_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if verbose:
        for n in sorted(set(r["printed_page"] for r in rows)):
            rs = [r for r in rows if r["printed_page"] == n]
            acc = [r for r in rs if r["基字状态"] == "自动通过"]
            print("page", n, "tokens", len(rs), "accepted", len(acc), "coverage %.4f" % (len(acc) / len(rs)),
                  "methods", dict(Counter(r["基字方法"] for r in acc)), "trimmed", sum(r["trim_applied"] for r in rs))
        print("total tokens", len(rows), "accepted", sum(r["基字状态"] == "自动通过" for r in rows),
              "trimmed", sum(r["trim_applied"] for r in rows),
              "gate_overrides", [(r["entry_id"], r["tok"], r["被覆盖的模板候选"], r["基字候选"]) for r in rows if r["通道门控"]])
        print("wrote", csv_path, json_path)
    return csv_path, json_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tokens", default=None)
    ap.add_argument("--trim", default=None)
    ap.add_argument("--probe", default=None)
    ap.add_argument("--entries", default=None)
    ap.add_argument("--bank", default=None)
    ap.add_argument("--csv-out", default=None)
    ap.add_argument("--json-out", default=None)
    ap.add_argument("--ignore-trim", action="store_true", help="verification only: use original base_x1 and round5 untrimmed cache")
    ap.add_argument("--no-gate", action="store_true", help="verification only: disable template-vs-grapheme consistency gate (round5 fusion policy)")
    a = ap.parse_args()
    if (a.ignore_trim or a.no_gate) and (not a.csv_out or not a.json_out):
        raise SystemExit("verification mode (--ignore-trim / --no-gate) requires explicit --csv-out and --json-out")
    probe = a.probe
    if probe is None and a.ignore_trim:
        probe = str(DEBUG / "_probe_ipa_ocr6_prose.json")
    rows = build_rows(a.tokens, a.trim, probe, a.entries, a.bank, ignore_trim=a.ignore_trim, use_channel_gate=not a.no_gate)
    write_rows(rows, a.csv_out, a.json_out)


if __name__ == "__main__":
    main()
