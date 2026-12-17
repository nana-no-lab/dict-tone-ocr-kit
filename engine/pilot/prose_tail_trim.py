# -*- coding: utf-8 -*-
"""Round6: derived tone-tail trimming for UNRESOLVED prose-headline IPA tokens.

Why
---
The round-5 pipeline (tokens_generic.extract_tokens + ToneGlyph) leaves 7 of the 203
prose headline tokens with tone_status == "unresolved". In those tokens the tone mark is
still inside the base crop, which pollutes the IPA base recognizer. The original token
records and ToneGlyph gates are intentionally NOT modified here; this module only derives
a new right boundary `base_trim_x1` for tokens whose tone_status is exactly "unresolved".

Generic rules (image geometry + ToneGlyph outputs only; no gold, no entry-id/table
lookup, no page-8..11 constants; applicable to any page whose tokens use the same schema)
----------------------------------------------------------------------------------------
R1  relaxed single trailing tone atom:
    the rightmost connected component fails the strict is_tone_atom geometry gate, but is
    separated from the previous component (gap >= 1 px) and is still a tiny, sparse glyph
    that ToneGlyph labels as a tone class with confidence >= 0.90 under the relaxed box
    10<=w<=14, 12<=h<=18, 40<=area<=100, density<=0.55. Trim to `component.x - 1`.
    Safety gate (residual-tone check, added after ROUND7 QA): before R1 is applied, the
    candidate base crop [base_x0..component.x-1] is checked for a tone mark still fused
    into its right edge. The rightmost component inside that candidate crop is located;
    right-anchored slices of widths k=10..13 ending at its ink right edge are classified
    with ToneGlyph. If ANY slice is labelled as a non-noise tone class with confidence
    >= 0.90 (unchanged TONE_MIN_CONF), the candidate is not a pure base (typical case:
    a compound tone whose first atom is connected to the base letters), so R1 is rejected:
    base_trim_x1 stays the original base_x1, trim_applied=0, trim_rule="", and the votes
    plus the rejected R1 proposal are kept in trim_evidence/trim_reason.
    (Original strict gate is w 10..14, h 12..16, area 40..90, density<=0.55, conf>=0.90.)

R2  merged single connected block:
    the token has exactly one connected component (connects base letters with the tone
    tail), with w>=20 and area>=100 (same eligibility as the existing merged-slice path
    in tokens_generic). ToneGlyph is run on right-anchored slices k=10..13; if all four
    predictions are the same non-noise tone label and the minimum confidence is still
    >= 0.90, trim 12 px from tx1 (the same cut distance as the existing k=9..14 path).

R3  multi-fragment tail structure:
    starting from the rightmost component, collect the maximal trailing run of tiny
    "tone-fragment" components: w<=14, h<=18, area<=100, and NOT (ToneGlyph label is noise
    with confidence >= 0.90). Stop the run at any larger component or confident-noise
    component. Require >=2 fragments, at least one component before the run (so a base
    remains), and at least one fragment predicted by ToneGlyph as a non-noise tone label
    with confidence >= 0.90. Trim to `run_leftmost.x - 1`.

All confidence decisions use the unchanged ToneGlyph 0.90 gate (TONE_MIN_CONF).
Tone labels/status strings are never rewritten by this module: `tone_status`,
`tone_str`, `tone_conf` stay as recorded by prose_headline_tokens.json. The derived trim
is evidence-only for the base crop; downstream round6 scripts read `base_trim_x1`.

Outputs
-------
  output/prose_tail_trim.json                 203 derived records (original fields kept)
  debug/_prose_tail_trim_debug.json           detailed geometry/ToneGlyph evidence + summary
  debug/prose_tail_trim_before_after.png      visual before/after sheet for trimmed tokens
"""
from __future__ import annotations
import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "ToneGlyph"))

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from prose_lines import load_gray
from layout_general import comps_in
from tokens_generic import TONE_MIN_CONF, is_tone_atom
from toneglyph import ToneGlyph


def _safe_predict(tg, arr):
    """Full-book robustness: a blank/malformed/degenerate crop can raise inside prepare_glyph
    ('no ink after threshold'). Treat only that failed crop as noise (confidence 0); never let
    it abort a whole chunk; normal crops take the original unchanged path."""
    try:
        return tg.predict_crops([Image.fromarray(arr, "L")])[0]
    except (ValueError, IndexError):
        return SimpleNamespace(label="噪声", confidence=0.0)

OUT = HERE / "output"
DEBUG = HERE / "debug"

# Relaxed geometry for R1 (only for a tail already failing the strict geometry gate).
R1_W = (10, 14)
R1_H = (12, 18)
R1_AREA = (40, 100)
R1_DENS_MAX = 0.55
# R1 residual-tone safety gate: right-anchored slices (same k window as R2; confidence gate TONE_MIN_CONF).
R1_RESIDUAL_SLICE_K = (10, 11, 12, 13)
# R2 right-anchored slice window and cut distance (same cut as existing merged-slice path).
R2_SLICE_K = (10, 11, 12, 13)
R2_TRIM_PX = 12
R2_MIN_W = 20
R2_MIN_AREA = 100
# R3 tiny-fragment geometry.
R3_MAX_W = 14
R3_MAX_H = 18
R3_MAX_AREA = 100

RULE_R1 = "relaxed-single-tail-atom"
RULE_R2 = "merged-slice-consensus(k=10..13)"
RULE_R3 = "multi-fragment-tail-structure"
RULE_NAMES = {
    RULE_R1: "R1 单尾原子略超几何门（ToneGlyph 0.90）；裁后基字右缘残调检查通过后方可按起始 x-1 裁剪",
    RULE_R2: "R2 单连通连块；右侧切片 k=10..13 一致（conf>=0.90）；从 tx1 裁 12px",
    RULE_R3: "R3 右侧连续>=2个微小调符碎片，含高置信非噪声 ToneGlyph 证据；按碎片最左 x-1 裁剪",
}


def _predict_comp(tg, gray, c):
    x, y, w, h, area = c
    pr = _safe_predict(tg, gray[y:y + h, x:x + w])
    return pr


def _comp_json(i, c, pr):
    x, y, w, h, area = c
    return {
        "index": i, "x": int(x), "y": int(y), "w": int(w), "h": int(h), "area": int(area),
        "density": round(area / float(w * h), 4),
        "tone_label": pr.label, "tone_conf": round(float(pr.confidence), 4),
    }


def _residual_tone_check(tg, gray, a, b, x0, x1):
    """R1 safety gate: is a confident tone atom still present at the candidate base right edge?

    Candidate base crop = [x0..x1] x [a..b].  Its rightmost connected component is found
    INSIDE that crop (so the already-removed trailing atom is not looked at).  Slices of
    width k in R1_RESIDUAL_SLICE_K are right-anchored at that component's own ink right
    edge (not at x1: x1 = last_atom.x-1 may leave a whitespace gap that would dilute the
    slice) and classified by the unchanged ToneGlyph.  Any slice labelled non-noise
    tone class with confidence >= TONE_MIN_CONF is confident residual-tone evidence.
    """
    cs = comps_in(gray, a, b, x0, x1)
    if not cs:
        return {"checked": False, "reason": "no ink component inside candidate base crop",
                "residual_tone_suspected": False, "slice_k": list(R1_RESIDUAL_SLICE_K),
                "conf_min": TONE_MIN_CONF}
    cx, cy, cw, ch, area = [int(v) for v in cs[-1]]
    right_x = cx + cw - 1
    votes = []
    for k in R1_RESIDUAL_SLICE_K:
        xs = right_x - k + 1
        if xs < x0:
            votes.append({"k": k, "x0": int(xs), "x1": int(right_x), "skipped": "slice wider than candidate crop"})
            continue
        arr = gray[cy:cy + ch, xs:right_x + 1]
        p = _safe_predict(tg, arr)
        votes.append({"k": k, "x0": int(xs), "x1": int(right_x), "label": p.label,
                      "conf": round(float(p.confidence), 4)})
    hits = [v for v in votes if "label" in v and v["label"] != "噪声" and v["conf"] >= TONE_MIN_CONF]
    return {"checked": True, "candidate_base_crop_x": [int(x0), int(x1)],
            "rightmost_component_inside_candidate": {"x": cx, "y": cy, "w": cw, "h": ch, "area": area},
            "anchor_x": right_x, "anchor": "right ink edge of rightmost component inside candidate crop",
            "slice_k": list(R1_RESIDUAL_SLICE_K), "votes": votes, "conf_min": TONE_MIN_CONF,
            "residual_tone_suspected": bool(hits), "hit_count": len(hits),
            "criteria": "any right-anchored slice (k in %s) labelled non-noise tone class with conf>=%.2f"
                        % ("/".join(str(k) for k in R1_RESIDUAL_SLICE_K), TONE_MIN_CONF)}


def _no_trim(tok, reason, evidence=None):
    return {
        "entry_id": tok["no"], "printed_page": int(tok["page"]), "col": tok["col"], "tok": int(tok["tok"]),
        "a_y0": int(tok["a"]), "b_y1": int(tok["b"]), "tx0": int(tok["tx0"]), "tx1": int(tok["tx1"]),
        "base_x0": int(tok["base_x0"]), "base_x1_original": int(tok["base_x1"]),
        "tone_status": tok["tone_status"], "tone_str": tok["tone_str"],
        "tone_conf": round(float(tok["tone_conf"]), 4),
        "base_trim_x1": int(tok["base_x1"]), "trim_applied": 0,
        "trim_rule": "", "trim_rule_zh": "", "trim_reason": reason,
        "trim_evidence": evidence or {},
    }


def evaluate_token(gray, tok, tg):
    """Return a derived trim record for one token (pure: no files written)."""
    if tok["tone_status"] != "unresolved":
        return _no_trim(tok, "tone_status=%s, not unresolved: derived x1 equals original base_x1" % tok["tone_status"])
    a, b, tx0, tx1 = int(tok["a"]), int(tok["b"]), int(tok["tx0"]), int(tok["tx1"])
    cs = comps_in(gray, a, b, tx0, tx1)
    prs = [_predict_comp(tg, gray, c) for c in cs]
    evid = {"n_components": len(cs), "components": [_comp_json(i, c, p) for i, (c, p) in enumerate(zip(cs, prs))]}
    chosen = None  # (x1, rule, reason, rule_evidence)
    r1_blocked = None  # residual-tone safety gate rejected R1: keep original x1, trim_applied=0
    # ---- R1: relaxed single trailing tone atom ------------------------------------
    if len(cs) >= 2:
        cl, pr_last = cs[-1], prs[-1]
        x, y, w, h, area = [int(v) for v in cl]
        density = area / float(w * h)
        gap = int(x - (cs[-2][0] + cs[-2][2]))
        strict_ok = bool(is_tone_atom(cl, pr_last))
        relaxed = bool(pr_last.label != "噪声" and float(pr_last.confidence) >= TONE_MIN_CONF
                       and R1_W[0] <= w <= R1_W[1] and R1_H[0] <= h <= R1_H[1]
                       and R1_AREA[0] <= area <= R1_AREA[1] and density <= R1_DENS_MAX and gap >= 1)
        r1 = {"last_component": _comp_json(len(cs) - 1, cl, pr_last), "gap_from_previous_px": gap,
              "strict_geometry_gate_pass": strict_ok, "relaxed_gate_pass": relaxed,
              "relaxed_gate": {"w": list(R1_W), "h": list(R1_H), "area": list(R1_AREA),
                               "density_max": R1_DENS_MAX, "conf_min": TONE_MIN_CONF, "gap_min_px": 1}}
        evid["R1"] = r1
        if relaxed and not strict_ok:
            cand_x1 = x - 1
            check = _residual_tone_check(tg, gray, a, b, int(tok["base_x0"]), cand_x1)
            r1["proposed_base_x1"] = cand_x1
            r1["residual_tone_check"] = check
            if check["residual_tone_suspected"]:
                r1["safety_gate_blocked"] = True
                r1_blocked = {"proposed_x1": cand_x1, "hits": [v for v in check["votes"]
                              if "label" in v and v["label"] != "噪声" and v["conf"] >= TONE_MIN_CONF]}
            else:
                r1["safety_gate_blocked"] = False
                chosen = (cand_x1, RULE_R1,
                          "R1 rightmost component %dx%d area=%d density=%.2f gap=%d predicted %s conf=%.4f (>=%.2f); strict tone-atom geometry fails, relaxed tail gate passes; residual-tone check on candidate base right edge finds no slice k=%s with non-noise conf>=%.2f -> base_x1=%d"
                          % (w, h, area, density, gap, pr_last.label, float(pr_last.confidence), TONE_MIN_CONF,
                             "/".join(str(k) for k in R1_RESIDUAL_SLICE_K), TONE_MIN_CONF, cand_x1), r1)
    # ---- R2: single connected merged block ---------------------------------------
    if chosen is None and len(cs) == 1:
        c = cs[0]
        x, y, w, h, area = [int(v) for v in c]
        votes = []
        if w >= R2_MIN_W and area >= R2_MIN_AREA:
            for k in R2_SLICE_K:
                arr = gray[a:b + 1, tx1 - k + 1:tx1 + 1]
                p = _safe_predict(tg, arr)
                votes.append({"k": k, "label": p.label, "conf": round(float(p.confidence), 4)})
        labels = [v["label"] for v in votes]
        consensus = bool(votes and len(set(labels)) == 1 and labels[0] != "噪声"
                         and min(v["conf"] for v in votes) >= TONE_MIN_CONF)
        r2 = {"single_component": {"x": x, "y": y, "w": w, "h": h, "area": area},
              "eligible_w_ge": R2_MIN_W, "eligible_area_ge": R2_MIN_AREA,
              "slice_k": list(R2_SLICE_K), "votes": votes, "consensus_pass": consensus,
              "trim_px": R2_TRIM_PX, "conf_min": TONE_MIN_CONF}
        evid["R2"] = r2
        if consensus:
            chosen = (tx1 - R2_TRIM_PX, RULE_R2,
                      "R2 single connected component %dx%d area=%d; right slices k=%s all %s with min conf %.4f>=%.2f -> trim %dpx from tx1=%d to base_x1=%d"
                      % (w, h, area, "/".join(str(k) for k in R2_SLICE_K), labels[0],
                         min(v["conf"] for v in votes), TONE_MIN_CONF, R2_TRIM_PX, tx1, tx1 - R2_TRIM_PX), r2)
    # ---- R3: multi-fragment trailing tone structure ------------------------------
    if chosen is None and len(cs) >= 2:
        run = []
        stop_info = None
        for i in range(len(cs) - 1, -1, -1):
            c, p = cs[i], prs[i]
            x, y, w, h, area = [int(v) for v in c]
            small = bool(w <= R3_MAX_W and h <= R3_MAX_H and area <= R3_MAX_AREA)
            confident_noise = bool(p.label == "噪声" and float(p.confidence) >= TONE_MIN_CONF)
            if not small:
                stop_info = {"index": i, "reason": "geometry outside tone-fragment box", "component": _comp_json(i, c, p)}
                break
            if confident_noise:
                stop_info = {"index": i, "reason": "confident noise (>=0.90) looks like a normal letter", "component": _comp_json(i, c, p)}
                break
            run.append(i)
        run = list(reversed(run))
        conf_evidence = [i for i in run if prs[i].label != "噪声" and float(prs[i].confidence) >= TONE_MIN_CONF]
        r3 = {"fragment_run_indices": run,
              "fragment_run": [_comp_json(i, cs[i], prs[i]) for i in run],
              "stop": stop_info, "min_fragments": 2,
              "has_base_before_run": bool(run and run[0] >= 1),
              "confident_tone_evidence": [{"index": i, "label": prs[i].label, "conf": round(float(prs[i].confidence), 4)} for i in conf_evidence],
              "fragment_box": {"w_max": R3_MAX_W, "h_max": R3_MAX_H, "area_max": R3_MAX_AREA},
              "conf_min": TONE_MIN_CONF}
        evid["R3"] = r3
        if len(run) >= 2 and run[0] >= 1 and conf_evidence:
            left_x = int(cs[run[0]][0])
            chosen = (left_x - 1, RULE_R3,
                      "R3 trailing run of %d tone-like fragments (indices %s, leftmost x=%d) after a base; fragment predictions include confident non-noise %s conf=%.4f>=%.2f; trim tail structure -> base_x1=%d (tone_status/str unchanged)"
                      % (len(run), run, left_x, prs[conf_evidence[0]].label, float(prs[conf_evidence[0]].confidence), TONE_MIN_CONF, left_x - 1), r3)
    if chosen is None:
        if r1_blocked is not None:
            hits_txt = ", ".join("k=%d %s conf=%.4f" % (v["k"], v["label"], v["conf"]) for v in r1_blocked["hits"])
            return _no_trim(tok,
                            "R1 relaxed tail gate proposed base_x1=%d but the residual-tone safety gate rejected it: candidate base crop right edge still shows confident non-noise tone evidence (%s; conf>=%.2f); keep original base_x1=%d, trim_applied=0 (tone_status/tone_str unchanged)"
                            % (r1_blocked["proposed_x1"], hits_txt, TONE_MIN_CONF, int(tok["base_x1"])), evid)
        return _no_trim(tok, "tone_status=unresolved but no generic tail rule matched; derived x1 equals original base_x1", evid)
    new_x1, rule, reason, rule_evid = chosen
    if not (int(tok["base_x0"]) <= new_x1 < int(tok["base_x1"])):
        return _no_trim(tok, "rule %s proposed x1=%s outside [base_x0,original base_x1); ignored" % (rule, new_x1), evid)
    rec = _no_trim(tok, reason, evid)
    rec.update(base_trim_x1=int(new_x1), trim_applied=1, trim_rule=rule, trim_rule_zh=RULE_NAMES[rule])
    return rec


def _font(size=20):
    for p in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/arial.ttf"):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    return ImageFont.load_default()


def make_before_after_sheet(records, pages, path, scale=5):
    """Visual before/after comparison for every trimmed token (all coords page-global)."""
    applied = [r for r in records if r["trim_applied"]]
    if not applied:
        return None
    f_small = _font(17)
    f_big = _font(20)
    pad = 12
    label_w = 720
    max_w = max(r["tx1"] - r["tx0"] + 1 for r in applied)
    after_w = max_w + 2
    row_h = 30 * scale + 42
    width = pad * 3 + label_w + max_w * scale + after_w * scale + 20
    height = 58 + row_h * len(applied) + pad
    canvas = Image.new("RGB", (width, height), "white")
    d = ImageDraw.Draw(canvas)
    d.text((pad, 12), "Round6 tone-tail trim: BEFORE (token tx0..tx1, red line = derived base_trim_x1)  ->  AFTER (base crop)", fill="black", font=f_big)
    d.text((pad, 34), "ToneGlyph / conf gate 0.90 unchanged; original prose_headline_tokens.json untouched; no gold read", fill=(80, 80, 80), font=f_small)
    y = 58
    for r in applied:
        g = pages[r["printed_page"]]
        a, b = r["a_y0"], r["b_y1"]
        x0, x1 = r["tx0"], r["tx1"]
        tx = int(r["base_trim_x1"])
        arr = g[a:b + 1, x0:x1 + 1]
        before = Image.fromarray(arr).convert("RGB").resize(((x1 - x0 + 1) * scale, (b - a + 1) * scale), Image.Resampling.NEAREST)
        arr2 = g[a:b + 1, x0:tx + 1]
        after = Image.fromarray(arr2).convert("RGB").resize(((tx - x0 + 1) * scale, (b - a + 1) * scale), Image.Resampling.NEAREST)
        bx = pad + label_w
        by = y + 30
        canvas.paste(before, (bx, by))
        # red vertical line at the cut boundary (x = base_trim_x1)
        lx = bx + (tx - x0 + 1) * scale - 1
        d.line([(lx, by - 4), (lx, by + before.size[1] + 4)], fill=(220, 0, 0), width=2)
        ax = bx + max_w * scale + 36
        canvas.paste(after, (ax, by))
        d.text((pad, y + 4), "%s  tok=%d  y=%d..%d  page x=%d..%d  ->  base x=%d..%d" % (
            r["entry_id"], r["tok"], a, b, x0, x1, x0, tx), fill="black", font=f_small)
        d.text((pad, y + 30), "rule=%s  (base_trim_x1: %d -> %d; trimmed %d px)" % (
            r["trim_rule"], r["base_x1_original"], tx, r["base_x1_original"] - tx), fill=(0, 90, 160), font=f_small)
        d.text((bx, y + 4), "BEFORE token crop", fill=(120, 0, 0), font=f_small)
        d.text((ax, y + 4), "AFTER base crop (%d px)" % (tx - x0 + 1), fill=(0, 110, 0), font=f_small)
        y += row_h
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path)
    return path


def run(tokens_path=None, entries_path=None, out_path=None, debug_path=None, image_path=None, verbose=True):
    tokens_path = Path(tokens_path or (OUT / "prose_headline_tokens.json"))
    entries_path = Path(entries_path or (OUT / "prose_entries_summary.json"))
    out_path = Path(out_path or (OUT / "prose_tail_trim.json"))
    debug_path = Path(debug_path or (DEBUG / "_prose_tail_trim_debug.json"))
    image_path = Path(image_path or (DEBUG / "prose_tail_trim_before_after.png"))
    tokj = json.load(open(tokens_path, encoding="utf-8"))
    allr = json.load(open(entries_path, encoding="utf-8"))
    tg = ToneGlyph()
    pages = {}
    records = []
    for t in tokj["tokens"]:
        n = int(t["page"])
        if n not in pages:
            pages[n] = load_gray(allr[str(n)]["source_render"])
        rec = evaluate_token(pages[n], t, tg)
        records.append(rec)
    policy = {
        "tone_model": "ToneGlyph unchanged; confidence gate TONE_MIN_CONF=%.2f" % TONE_MIN_CONF,
        "applies_only_to": "tone_status == 'unresolved'",
        "original_tokens_untouched": True,
        "reads_gold": False,
        "no_entry_id_or_page_hardcoding": True,
        "rules": {
            RULE_R1: {"geometry_relaxed": {"w": list(R1_W), "h": list(R1_H), "area": list(R1_AREA), "density_max": R1_DENS_MAX, "gap_from_prev_min_px": 1}, "conf_min": TONE_MIN_CONF, "cut": "last_component.x - 1",
                      "residual_tone_safety_gate": {"slice_k": list(R1_RESIDUAL_SLICE_K), "anchor": "right ink edge of rightmost component inside candidate base crop [base_x0, last_component.x-1]", "conf_min": TONE_MIN_CONF, "reject_if": "any slice labelled non-noise tone class with conf>=conf_min", "on_reject": "trim_applied=0, base_trim_x1=original base_x1, trim_rule='', proposal+votes kept in trim_evidence"}},
            RULE_R2: {"eligible": {"single_component": True, "w_min": R2_MIN_W, "area_min": R2_MIN_AREA}, "slice_k": list(R2_SLICE_K), "conf_min": TONE_MIN_CONF, "cut": "tx1 - %d" % R2_TRIM_PX},
            RULE_R3: {"fragment": {"w_max": R3_MAX_W, "h_max": R3_MAX_H, "area_max": R3_MAX_AREA}, "min_fragments": 2, "conf_min": TONE_MIN_CONF, "needs_confident_non_noise_fragment": True, "cut": "run_leftmost.x - 1"},
        },
        "tone_status_and_str_preserved": True,
    }
    counts = Counter(r["trim_rule"] for r in records if r["trim_applied"])
    unresolved = [r for r in records if r["tone_status"] == "unresolved"]
    summary = {
        "tokens": len(records), "unresolved_tokens": len(unresolved),
        "trim_applied": sum(r["trim_applied"] for r in records),
        "trim_rule_counts": dict(counts),
        "trim_applied_list": [(r["entry_id"], r["tok"], r["base_x1_original"], r["base_trim_x1"], r["trim_rule"]) for r in records if r["trim_applied"]],
        "unresolved_without_trim": [(r["entry_id"], r["tok"], r["trim_reason"]) for r in unresolved if not r["trim_applied"]],
        "tone_status_after": dict(Counter(r["tone_status"] for r in records)),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    json.dump({"policy": policy, "summary": summary, "tokens": records}, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    debug_path.parent.mkdir(parents=True, exist_ok=True)
    json.dump({"policy": policy, "summary": summary, "unresolved_detail": unresolved,
               "before_after_sheet": str(image_path)}, open(debug_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    img = make_before_after_sheet(records, pages, image_path)
    summary["before_after_sheet"] = str(img) if img else None
    if verbose:
        print("prose_tail_trim:", json.dumps(summary, ensure_ascii=False, indent=1))
        print("wrote", out_path, debug_path, img)
    return records, summary


def main():
    ap = argparse.ArgumentParser(description="Round6 derived tone-tail trimming for unresolved prose tokens")
    ap.add_argument("--tokens", default=None)
    ap.add_argument("--entries", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--debug-out", default=None)
    ap.add_argument("--image-out", default=None)
    a = ap.parse_args()
    run(a.tokens, a.entries, a.out, a.debug_out, a.image_out)


if __name__ == "__main__":
    main()
