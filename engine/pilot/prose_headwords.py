# -*- coding: utf-8 -*-
"""Round6: generic Chinese-headword three-state OCR for ordinary (prose) dictionary pages.

Source of truth is ONLY the clean page renders + geometric head-line anchors.  Old line-OCR
candidates are kept as a reference column and are never used as ground truth.  Nothing here is
hard-coded per entry or per page: pass a summary JSON (page renders + entry head-line anchors) and
the matching bounds JSON; every entry in the selected pages is processed automatically.

Input contract (same schema as the pilot files produced for printed pages 8-11):
  --summary  output/prose_entries_summary.json
      { "<printed_page>": { "source_render": "<file under pages/ or absolute path>",
                            "entries": [ {entry_id, printed_page, col, entry_in_col,
                                          global_index, headword_ocr_candidate (old OCR, REFERENCE
                                          ONLY) ...}, ... ] }, ... }
  --bounds   output/prose_headline_tokens.json
      { "bounds": [ {entry_id, y0, y1, line_x0, line_x1, close_box:[x,y,w,h,area], ...}, ... ] }
  Both may contain more pages than --pages; default = all numeric pages present in --summary.
  The render is loaded with prose_lines.load_gray (relative names resolve under 独立词条试核/pages/).
  Nothing from the old line OCR is used for recognition or gating.

Method = page-5 PP-OCRv6 six-variant scheme (run_pipeline.py lines 312-372) migrated to headwords:
  * page 5 read the INNER headword region (inside 【】, brackets excluded).  Here the same inner
    region is cut from the recomputed opening-bracket glyph (gl[0]) to the existing close_box x0,
    rows line_y0-1 .. line_y1+2 (same vertical margin as page 5's im[a-1:b+2]).
  * six variants (tag, scale, white pad): s2_p0, s3_p0, s4_p0, s2_p6, s3_p6, s2_p10; white pad,
    INTER_CUBIC resize, RGB, RapidOCR rec-only (use_det/use_cls False, text_score 0.0).
  * raw = "|".join(txts); norm = re.sub(r"[^\u4e00-\u9fff□]", "", raw); conf = max(scores).
  * plurality vote over non-empty norm; page-5 strict-extension rule; support/mean/min conf over
    matching variants.  Three states (thresholds UNCHANGED from page 5):
        自动通过  : support == 6 and mean_conf >= 0.93
        待核      : support >= 5 and mean_conf >= 0.85   (page-5 label 待核-中置信)
        拒识      : otherwise                            (page-5 label 拒识-低置信/不一致)
  * Conservative additions for prose (they can only HOLD BACK, never promote), applied only when
    the page-5 rule would say 自动通过:
        - any of the six raw strings contains ASCII/pipe characters;
        - voted candidate contains the unread-glyph placeholder □;
        - candidate length disagrees with the pixel-width character estimate.
    The character pitch is NOT a fixed constant: per page it is the median of inner_width/len(cand)
    over that page's clean page-5 auto-pass candidates (no ASCII, no □); pages with <3 calibration
    entries use the median over all such entries; if calibration is unavailable the length gate is
    skipped.  The estimate is a structural diagnostic only, never a transcription source.
  * Optional visual-audit holds file (default output/<prefix>_visual_holds.json if present):
    a list of {entry_id, reason} recorded after a human/agent enlarged-crop visual check.  It can
    only demote 自动通过→待核 and never changes candidate text or promotes anything.  The final
    status is kept separately from status_automatic (automatic gates only) and
    status_page5_rule_only (vote/confidence gate alone).
  * One auxiliary run on the bracket-INCLUSIVE block (【…】) is recorded for diagnosis only and never
    enters the vote/gate.  Its render boxes are recomputed from pixels, not from any old OCR.

Chinese policy: keep printed traditional / variant forms as printed; never convert to simplified
or substitute characters; low-confidence candidates stay 待核/拒识 and are not confirmed.

Outputs (defaults, all under pilot/):
  output/prose_headwords.json (list of records, one per entry), output/prose_headwords.csv,
  output/prose_headwords_crops/<entry_id>.png (bracket-inclusive block +3 px context),
  output/prose_headwords_crops/<entry_id>_inner.png (exact OCR input),
  debug/_prose_headwords_ocr.json (OCR cache), debug/_prose_headwords_meta.json (run metadata).

Run:
  python prose_headwords.py
  python prose_headwords.py --refresh
  python prose_headwords.py --pages 8,9,10,11 --summary output/prose_entries_summary.json --bounds output/prose_headline_tokens.json
  python prose_headwords.py --pages 8-40 --prefix prose_headwords_p8_40   # whole-book batch style
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
from collections import Counter, OrderedDict
from pathlib import Path
from statistics import median

import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from prose_lines import load_gray  # noqa: E402
from layout_general import comps_in  # noqa: E402
from prose_headline_tokens import merge_glyphs  # noqa: E402

OUT = Path(os.environ.get("DICTOCR_HEADWORD_OUT") or (HERE / "output"))
DEBUG = Path(os.environ.get("DICTOCR_WORK_DEBUG") or (HERE / "debug"))
DEFAULT_PREFIX = "prose_headwords"

# Same six preprocessing variants, in the same order, as run_pipeline.py WORD_VARIANTS.
WORD_VARIANTS = [("s2_p0", 2, 0), ("s3_p0", 3, 0), ("s4_p0", 4, 0), ("s2_p6", 2, 6), ("s3_p6", 3, 6), ("s2_p10", 2, 10)]

# Page-5 gates, unchanged.
AUTO_MIN_SUPPORT = 6
AUTO_MIN_CONF = 0.93
REVIEW_MIN_SUPPORT = 5
REVIEW_MIN_CONF = 0.85

CHINESE_POLICY = "保留原书印刷繁体/异体原形；不生成规范化简体列；OCR置信不足仅标待核/拒识，不因繁简改字"
KEEP_CN_RE = re.compile(r"[^\u4e00-\u9fff□]")
ASCII_PRINTABLE_RE = re.compile(r"[\x21-\x7e]")
MIN_CALIB_ENTRIES = 3


def keep_cn(s):
    """Identical to page-5 run_pipeline.keep_cn: keep CJK unified ideographs + placeholder box."""
    return KEEP_CN_RE.sub("", s)


def parse_pages(s):
    if s is None:
        return None
    if isinstance(s, (list, tuple)):
        return [int(x) for x in s]
    out = []
    for part in str(s).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def load_visual_holds(path):
    """Optional visual-audit holds: {entry_id: {reason, ...}}. Only used to demote auto→待核."""
    if not path:
        return {}
    p = Path(path)
    if not p.exists():
        return {}
    d = json.load(open(p, encoding="utf-8"))
    holds = d.get("holds", []) if isinstance(d, dict) else d
    out = {}
    for h in holds or []:
        if isinstance(h, dict) and h.get("entry_id"):
            out[str(h["entry_id"])] = h
    return out


def load_inputs(summary_path, bounds_path, pages=None):
    """Load page renders map + entry anchors + bounds for the selected pages (generic, no hard-coded count)."""
    summary = json.load(open(summary_path, encoding="utf-8"))
    tok = json.load(open(bounds_path, encoding="utf-8"))
    bounds_list = tok["bounds"] if isinstance(tok, dict) else tok
    bounds = {b["entry_id"]: b for b in bounds_list}
    if not isinstance(summary, dict):
        raise RuntimeError("summary JSON must be a dict keyed by printed page (pilot schema)")
    avail = sorted([int(k) for k in summary if str(k).isdigit()])
    if not avail:
        raise RuntimeError("no numeric printed-page keys found in summary %s" % summary_path)
    if pages is None:
        pages = avail
    for pg in pages:
        if str(pg) not in summary:
            raise RuntimeError("summary %s has no printed page %s (available: %s)" % (summary_path, pg, avail))
    entries, sources = [], {}
    for pg in pages:
        pgs = summary[str(pg)]
        src = pgs.get("source_render")
        if not src:
            raise RuntimeError("summary page %s lacks source_render" % pg)
        sources[int(pg)] = src
        for e in pgs.get("entries", []):
            ep = int(e.get("printed_page", pg))
            if ep != int(pg):
                raise RuntimeError("entry %s printed_page=%s but listed under page %s" % (e.get("entry_id"), ep, pg))
            entries.append(e)
    if not entries:
        raise RuntimeError("no entries found for pages %s" % (pages,))
    if all("global_index" in e for e in entries):
        entries.sort(key=lambda r: int(r["global_index"]))
    return sources, bounds, entries, [int(p) for p in pages]


def geometry(gray, b):
    """Recompute merged glyphs exactly as prose_headline_tokens.parse_headline did; return bracket and cut boxes.

    All boxes are (x0, y0, x1, y1) with exclusive right/bottom ends for slicing, except the raw
    [x, y, w, h, area] boxes copied from the connected-component geometry.
    """
    y0, y1 = int(b["y0"]), int(b["y1"])
    lx0, lx1 = int(b["line_x0"]), int(b["line_x1"])
    cs = comps_in(gray, y0, y1, lx0, lx1)
    gl = merge_glyphs(cs)
    if not gl:
        raise RuntimeError("no merged glyphs in head line band")
    op = [int(v) for v in gl[0]]
    cl = [int(v) for v in b["close_box"]]
    if not (4 <= op[2] <= 11 and op[3] >= 24):
        raise RuntimeError("leading glyph is not bracket-like: %r" % (op,))
    if not any([int(v) for v in t] == cl for t in gl):
        raise RuntimeError("close_box not found among recomputed merged glyphs: %r" % (cl,))
    if op[0] != lx0:
        raise RuntimeError("leading glyph does not start at line_x0: %r vs %r" % (op[0], lx0))
    close_right = cl[0] + cl[2]
    ix0 = op[0] + op[2] + 1          # first column right of the opening bracket 【
    ix1 = cl[0]                      # closing bracket 】 starts here
    if not (ix0 < ix1 and cl[0] >= lx0):
        raise RuntimeError("invalid inner headword span %r..%r" % (ix0, ix1))
    inner_w = ix1 - ix0
    return {
        "y0": y0, "y1": y1, "line_x0": lx0, "line_x1": lx1,
        "open_box": op, "close_box": cl, "close_right": int(close_right),
        "inner_box": (int(ix0), int(y0 - 1), int(ix1), int(y1 + 2)),
        "block_box": (int(lx0), int(y0 - 1), int(close_right), int(y1 + 2)),
        "inner_width": int(inner_w),
        "n_components": len(cs), "n_glyphs_merged": len(gl),
    }


def save_crops(gray, eid, geom, crops_dir):
    """Save (a) bracket-inclusive headword block with 3 px context margin, (b) exact inner OCR input."""
    h, w = gray.shape
    m = 3
    bx0 = max(0, geom["line_x0"] - m)
    bx1 = min(w, geom["close_right"] + m)
    by0 = max(0, geom["y0"] - m)
    by1 = min(h, geom["y1"] + 1 + m)
    block = gray[by0:by1, bx0:bx1]
    Image.fromarray(block).save(crops_dir / ("%s.png" % eid))
    ix0, iy0, ix1, iy1 = geom["inner_box"]
    inner = gray[iy0:iy1, ix0:ix1]
    Image.fromarray(inner).save(crops_dir / ("%s_inner.png" % eid))


def load_cache(cache_path):
    if cache_path.exists():
        try:
            c = json.load(open(cache_path, encoding="utf-8"))
            if isinstance(c, dict) and isinstance(c.get("items"), dict):
                c.setdefault("meta", {})
                return c
        except Exception:
            pass
    return {"meta": {"variants": [{"variant": t, "scale": s, "pad": p} for t, s, p in WORD_VARIANTS],
                     "model": "RapidOCR 3.x default PP-OCRv6 rec-only, use_det=False, use_cls=False"},
            "items": {}}


def save_cache(cache, cache_path):
    tmp = cache_path.with_suffix(cache_path.suffix + ".tmp")
    json.dump(cache, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    tmp.replace(cache_path)


def make_engine():
    import os
    from rapidocr import RapidOCR
    params = {"Global.use_det": False, "Global.use_cls": False,
              "Global.log_level": "error", "Global.text_score": 0.0}
    # Optional explicit thread cap (helps when several headword chunks share one CPU);
    # default stays -1 = RapidOCR original behaviour.
    intra = os.environ.get("RAPIDOCR_INTRA_THREADS")
    if intra:
        params["EngineConfig.onnxruntime.intra_op_num_threads"] = int(intra)
        params["EngineConfig.onnxruntime.inter_op_num_threads"] = 1
    return RapidOCR(params=params)


def ocr_variants(eng, region_gray):
    variants = []
    for tag, fx, pad in WORD_VARIANTS:
        c = cv2.copyMakeBorder(region_gray, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255) if pad else region_gray
        c = cv2.resize(c, None, fx=fx, fy=fx, interpolation=cv2.INTER_CUBIC)
        out = eng(cv2.cvtColor(c, cv2.COLOR_GRAY2RGB))
        raw = "|".join(out.txts or ())
        conf = max([float(x) for x in (out.scores or ())], default=0.0)
        variants.append({"variant": tag, "scale": fx, "pad": pad, "raw": raw, "norm": keep_cn(raw), "conf": round(conf, 4)})
    return variants


def get_variants(eng, cache, cache_path, eid, mode, gray, box, refresh=False):
    """RapidOCR six variants with geometry-validated cache reuse. Returns (variants, cache_hit)."""
    x0, y0, x1, y1 = [int(v) for v in box]
    region = gray[y0:y1, x0:x1]
    store = cache.setdefault("items", {}).setdefault(eid, {})
    hit = store.get(mode)
    if (not refresh) and hit and hit.get("input_box") == [x0, y0, x1, y1] \
            and hit.get("input_shape") == list(region.shape) and len(hit.get("variants", [])) == len(WORD_VARIANTS):
        return hit["variants"], True
    variants = ocr_variants(eng, region)
    store[mode] = {"mode": mode, "input_box": [x0, y0, x1, y1], "input_shape": list(region.shape), "variants": variants}
    save_cache(cache, cache_path)
    return variants, False


def vote_gate(variants):
    """Page-5 vote + strict-extension + three-state gate (run_pipeline.py lines 348-369), verbatim logic."""
    n = len(variants)
    cnt = Counter(v["norm"] for v in variants if v["norm"])
    plurality_candidate, plurality_support, longest_ext = "", 0, False
    if cnt:
        plurality_candidate, plurality_support = cnt.most_common(1)[0]
        cand, support = plurality_candidate, plurality_support
        # minority strict-extension rule: keep longer reading as candidate, low support
        if any(v["norm"].startswith(cand) and len(v["norm"]) > len(cand) for v in variants):
            cand = max([v["norm"] for v in variants if v["norm"].startswith(cand)], key=len)
            support = sum(1 for v in variants if v["norm"] == cand)
            longest_ext = True
        matching = [v["conf"] for v in variants if v["norm"] == cand]
        mean_conf = round(float(np.mean(matching)), 4)
        min_conf = round(float(min(matching)), 4)
    else:
        cand, support, mean_conf, min_conf = "", 0, 0.0, 0.0
    if support == AUTO_MIN_SUPPORT and mean_conf >= AUTO_MIN_CONF:
        base_status = "自动通过"
    elif support >= REVIEW_MIN_SUPPORT and mean_conf >= REVIEW_MIN_CONF:
        base_status = "待核"
    else:
        base_status = "拒识"
    votes = OrderedDict((k, int(v)) for k, v in cnt.most_common())
    return {"candidate": cand, "support": int(support), "n_variants": n, "support_str": "%d/%d" % (support, n),
            "mean_conf": float(mean_conf), "min_conf": float(min_conf), "status": base_status, "votes": votes,
            "plurality_candidate": plurality_candidate, "plurality_support": int(plurality_support),
            "longest_extension_applied": bool(longest_ext)}


def ascii_chars_in(variants):
    return sorted(set(ASCII_PRINTABLE_RE.findall("".join(v["raw"] for v in variants))))


def suspicion_evidence(variants, cand, expected_chars):
    raw_join = "".join(v["raw"] for v in variants)
    ascii_chars = sorted(set(ASCII_PRINTABLE_RE.findall(raw_join)))
    dropped = set()
    for v in variants:
        # KEEP_CN_RE matches characters that are NOT kept by keep_cn(); findall = dropped chars.
        dropped |= set(KEEP_CN_RE.findall(v["raw"])) - set(" \t\r\n\u3000")
    has_placeholder = int("□" in cand)
    if expected_chars is not None and cand:
        len_consistent = (len(cand) == expected_chars)
    else:
        len_consistent = None
    return {"suspicious_ascii": int(bool(ascii_chars)), "ascii_chars": ascii_chars,
            "has_placeholder": has_placeholder, "dropped_chars": sorted(dropped),
            "len_consistent": len_consistent, "cand_len": len(cand)}


def estimate_pitches(work):
    """Per-page character pitch (px/char) from clean page-5 auto-pass candidates; global fallback.

    Only a page with >= MIN_CALIB_ENTRIES such entries yields its own median; otherwise the pooled
    median over all such entries is used; with no calibration at all the length gate is skipped.
    This is a structural diagnostic estimated from pixels + high-confidence read lengths, not truth.
    """
    ratios_by_page = {}
    all_ratios = []
    for w in work:
        g = w.get("gate")
        if g is None or w.get("geom") is None:
            continue
        cand = g["candidate"]
        if g["status"] != "自动通过" or not cand or "□" in cand:
            continue
        if ascii_chars_in(w["variants"]):
            continue
        ratio = float(w["geom"]["inner_width"]) / float(len(cand))
        ratios_by_page.setdefault(w["pg"], []).append((ratio, w["eid"]))
        all_ratios.append(ratio)
    page_pitch, page_n = {}, {}
    for pg, vals in ratios_by_page.items():
        if len(vals) >= MIN_CALIB_ENTRIES:
            page_pitch[int(pg)] = float(median([v[0] for v in vals]))
            page_n[int(pg)] = len(vals)
    global_pitch = float(median(all_ratios)) if all_ratios else None
    return page_pitch, page_n, global_pitch


def build_notes(base_status, auto_status, gate, susp, expected_chars, holds, pitch_src="", visual_hold_reason=""):
    n = gate["n_variants"]
    cand = gate["candidate"]
    parts = []
    if auto_status == "自动通过":
        parts.append("页5口径：六变体规范化文本完全一致且平均置信≥0.93，自动通过；最终候选仅为OCR自动读法，未作人工金标准确权")
    elif auto_status == "待核" and base_status == "自动通过":
        parts.append("按票数与置信已达页5自动通过门，但保守附加门只收紧未放松：%s；降为待核，候选不可当已确认" % "、".join(holds))
    elif auto_status == "待核":
        parts.append("页5口径：支持%d/%d、平均置信%.4f，达待核门（≥5票且均值≥0.85）但未达自动通过门（须六票一致且均值≥0.93）；中置信待核，候选不可当已确认" % (gate["support"], n, gate["mean_conf"]))
    else:
        if not cand:
            parts.append("页5口径：六变体均无可保留汉字候选；低置信/无非空输出，拒识，需逐字核原图")
        else:
            parts.append("页5口径：支持%d/%d、平均置信%.4f，未达待核门（需≥5票且均值≥0.85）；低置信/不一致拒识，候选不可当已确认" % (gate["support"], n, gate["mean_conf"]))
    if gate["longest_extension_applied"]:
        parts.append("最长前缀扩展规则生效：多数票“%s”(%d票)被改为更长候选“%s”(%d票)" % (gate["plurality_candidate"], gate["plurality_support"], cand, gate["support"]))
    if susp["suspicious_ascii"]:
        parts.append("六变体原文含可疑ASCII/竖线字符[%s]，明示不可信" % " ".join(susp["ascii_chars"]))
    if susp["has_placeholder"]:
        parts.append("候选含占位符□（该字未被OCR读出），须逐字核原图")
    if cand and susp["len_consistent"] is False:
        parts.append("候选%d字与词目块像素宽度估计%d字不一致（页内字距校准%s），须核原图" % (len(cand), expected_chars, pitch_src))
    if visual_hold_reason:
        parts.append("目视核查附加（不属于自动门、不改候选字）：%s；原自动通过暂降为待核，请人工按原图确认原形" % visual_hold_reason)
    parts.append(CHINESE_POLICY)
    return "；".join(parts)


CSV_FIELDS = [
    "entry_id", "printed_page", "col", "entry_in_col", "global_index",
    "headword_raw_candidate", "headword_final_candidate", "status", "conf_tier",
    "status_page5_rule_only", "status_automatic", "hold_reasons", "visual_hold_reason",
    "support", "support_n", "mean_conf", "min_conf",
    "votes_json", "variants_json",
    "suspicious_ascii", "suspicious_ascii_chars", "has_placeholder", "dropped_non_cjk_chars",
    "expected_chars_est", "cand_len", "len_consistent", "char_pitch_px_used", "pitch_source",
    "crop_path", "inner_crop_path",
    "input_box_inner_x0", "input_box_inner_y0", "input_box_inner_x1", "input_box_inner_y1",
    "block_box_x0", "block_box_y0", "block_box_x1", "block_box_y1",
    "open_box_xywha", "close_box_xywha", "line_y0", "line_y1", "line_x0", "inner_width",
    "n_components", "n_glyphs_merged",
    "plurality_candidate", "plurality_support", "longest_extension_applied",
    "ref_old_line_ocr_candidate", "ref_old_candidate_same",
    "aux_block_candidate", "aux_block_support", "aux_block_mean_conf", "aux_block_min_conf",
    "aux_block_base_status", "aux_block_same_as_primary",
    "notes",
]


def record_to_csv_row(r):
    g = r.get("aux_block") or {}
    ib = r["input_box_inner"]
    bb = r["block_box"]
    return {
        "entry_id": r["entry_id"], "printed_page": r["printed_page"], "col": r["col"],
        "entry_in_col": r["entry_in_col"], "global_index": r["global_index"],
        "headword_raw_candidate": r["headword_raw_candidate"],
        "headword_final_candidate": r["headword_final_candidate"],
        "status": r["status"], "conf_tier": r["conf_tier"],
        "status_page5_rule_only": r["status_page5_rule_only"], "status_automatic": r["status_automatic"],
        "hold_reasons": "、".join(r["hold_reasons"]), "visual_hold_reason": r["visual_hold_reason"],
        "support": r["support"], "support_n": r["support_n"], "mean_conf": "%.4f" % r["mean_conf"], "min_conf": "%.4f" % r["min_conf"],
        "votes_json": json.dumps(r["votes"], ensure_ascii=False),
        "variants_json": json.dumps(r["variants"], ensure_ascii=False),
        "suspicious_ascii": r["suspicious_ascii"], "suspicious_ascii_chars": " ".join(r["suspicious_ascii_chars"]),
        "has_placeholder": r["has_placeholder"], "dropped_non_cjk_chars": " ".join(r["dropped_non_cjk_chars"]),
        "expected_chars_est": "" if r["expected_chars_est"] is None else r["expected_chars_est"],
        "cand_len": r["cand_len"],
        "len_consistent": "" if r["len_consistent"] is None else int(bool(r["len_consistent"])),
        "char_pitch_px_used": "" if r["char_pitch_px_used"] is None else "%.3f" % r["char_pitch_px_used"],
        "pitch_source": r["pitch_source"],
        "crop_path": r["crop_path"], "inner_crop_path": r["inner_crop_path"],
        "input_box_inner_x0": ib[0], "input_box_inner_y0": ib[1], "input_box_inner_x1": ib[2], "input_box_inner_y1": ib[3],
        "block_box_x0": bb[0], "block_box_y0": bb[1], "block_box_x1": bb[2], "block_box_y1": bb[3],
        "open_box_xywha": ",".join(str(v) for v in r["open_box"]), "close_box_xywha": ",".join(str(v) for v in r["close_box"]),
        "line_y0": r["line_y0"], "line_y1": r["line_y1"], "line_x0": r["line_x0"], "inner_width": r["inner_width"],
        "n_components": r["n_components"], "n_glyphs_merged": r["n_glyphs_merged"],
        "plurality_candidate": r["plurality_candidate"], "plurality_support": r["plurality_support"],
        "longest_extension_applied": int(bool(r["longest_extension_applied"])),
        "ref_old_line_ocr_candidate": r["ref_old_line_ocr_candidate"],
        "ref_old_candidate_same": int(bool(r["ref_old_candidate_same"])),
        "aux_block_candidate": g.get("candidate", ""), "aux_block_support": g.get("support", ""),
        "aux_block_mean_conf": "" if "mean_conf" not in g else "%.4f" % g["mean_conf"],
        "aux_block_min_conf": "" if "min_conf" not in g else "%.4f" % g["min_conf"],
        "aux_block_base_status": g.get("status_page5_rule_only", ""),
        "aux_block_same_as_primary": "" if "same_as_primary_candidate" not in g else int(bool(g["same_as_primary_candidate"])),
        "notes": r["notes"],
    }


def summarize(records, page_pitch=None, global_pitch=None):
    stats = {"total": len(records), "by_status": OrderedDict(), "by_page": OrderedDict()}
    for st in ("自动通过", "待核", "拒识"):
        stats["by_status"][st] = sum(1 for r in records if r["status"] == st)
    for pg in sorted(set(r["printed_page"] for r in records)):
        rs = [r for r in records if r["printed_page"] == pg]
        row = OrderedDict([("total", len(rs))] + [(st, sum(1 for r in rs if r["status"] == st)) for st in ("自动通过", "待核", "拒识")])
        row["base_rule_only"] = OrderedDict((st, sum(1 for r in rs if r["status_page5_rule_only"] == st)) for st in ("自动通过", "待核", "拒识"))
        row["automatic_only"] = OrderedDict((st, sum(1 for r in rs if r["status_automatic"] == st)) for st in ("自动通过", "待核", "拒识"))
        stats["by_page"][str(pg)] = row
    stats["suspicious_ascii"] = sum(1 for r in records if r["suspicious_ascii"])
    stats["has_placeholder"] = sum(1 for r in records if r["has_placeholder"])
    stats["len_inconsistent_with_candidate"] = sum(1 for r in records if r["len_consistent"] is False)
    stats["len_consistent_true"] = sum(1 for r in records if r["len_consistent"] is True)
    stats["base_auto_held_back"] = sum(1 for r in records if r["status_page5_rule_only"] == "自动通过" and r["status"] != "自动通过")
    stats["auto_gate_held_back_structural"] = sum(1 for r in records if r["status_page5_rule_only"] == "自动通过" and r["status_automatic"] != "自动通过")
    stats["visual_holds_applied"] = sum(1 for r in records if r["status_automatic"] == "自动通过" and r["status"] != "自动通过")
    stats["automatic_pass_before_visual_holds"] = sum(1 for r in records if r["status_automatic"] == "自动通过")
    stats["old_candidate_agreement"] = sum(1 for r in records if r["ref_old_candidate_same"])
    aux = [r["aux_block"] for r in records if r.get("aux_block")]
    stats["aux_block_available"] = len(aux)
    if aux:
        stats["aux_block_same_as_primary"] = sum(1 for a in aux if a["same_as_primary_candidate"])
        stats["aux_block_base_status"] = {st: sum(1 for a in aux if a["status_page5_rule_only"] == st) for st in ("自动通过", "待核", "拒识")}
        stats["primary_auto_with_aux_same"] = sum(1 for r in records if r["status"] == "自动通过" and r.get("aux_block") and r["aux_block"]["same_as_primary_candidate"])
        stats["primary_auto_with_aux_different"] = sum(1 for r in records if r["status"] == "自动通过" and r.get("aux_block") and not r["aux_block"]["same_as_primary_candidate"])
    if page_pitch is not None:
        stats["page_char_pitch_px"] = {str(k): round(v, 3) for k, v in sorted(page_pitch.items())}
    if global_pitch is not None:
        stats["global_char_pitch_px"] = round(global_pitch, 3)
    return stats


def run(refresh=False, skip_aux=False, summary_path=None, bounds_path=None, pages=None, prefix=DEFAULT_PREFIX,
        quiet=False, holds_path=None):
    OUT.mkdir(exist_ok=True)
    DEBUG.mkdir(exist_ok=True)
    summary_path = Path(summary_path) if summary_path else OUT / "prose_entries_summary.json"
    bounds_path = Path(bounds_path) if bounds_path else OUT / "prose_headline_tokens.json"
    crops_dir = OUT / (prefix + "_crops")
    cache_path = DEBUG / ("_" + prefix + "_ocr.json")
    meta_path = DEBUG / ("_" + prefix + "_meta.json")
    out_json = OUT / (prefix + ".json")
    out_csv = OUT / (prefix + ".csv")
    crops_dir.mkdir(exist_ok=True)
    if holds_path is None:
        holds_path = OUT / (prefix + "_visual_holds.json")
    visual_holds = load_visual_holds(holds_path)
    sources, bounds, entries, pages = load_inputs(summary_path, bounds_path, pages=pages)
    cache = load_cache(cache_path)
    eng = make_engine()
    grays = {}
    for pg in pages:
        grays[int(pg)] = load_gray(sources[int(pg)])
    t0 = time.time()
    work = []
    for k, e in enumerate(entries, 1):
        eid = e["entry_id"]
        if eid not in bounds:
            raise RuntimeError("entry %s has no bounds record in %s" % (eid, bounds_path))
        pg = int(e.get("printed_page", 0))
        if pg not in grays:
            raise RuntimeError("entry %s is on page %s which is not in selected pages %s" % (eid, pg, pages))
        gray = grays[pg]
        b = bounds[eid]
        try:
            geom = geometry(gray, b)
        except Exception as exc:
            # Full-book robustness: a rare malformed headline box / noise fragment must not abort
            # an entire multi-hour batch. Degrade just this entry to an explicit reject record.
            work.append({"k": k, "e": e, "eid": eid, "pg": pg, "geom": None, "variants": [],
                         "gate": None, "aux": None, "error": "%s: %s" % (type(exc).__name__, exc)})
            if not quiet:
                print("  [degrade-reject] %s: %s" % (eid, exc), flush=True)
            continue
        save_crops(gray, eid, geom, crops_dir)
        variants, hit = get_variants(eng, cache, cache_path, eid, "inner", gray, geom["inner_box"], refresh)
        g = vote_gate(variants)
        aux, aux_hit = None, None
        if not skip_aux:
            bvariants, aux_hit = get_variants(eng, cache, cache_path, eid, "block", gray, geom["block_box"], refresh)
            gb = vote_gate(bvariants)
            aux = {
                "input_box": [int(v) for v in geom["block_box"]],
                "candidate": gb["candidate"],
                "status_page5_rule_only": gb["status"],
                "support": gb["support_str"],
                "support_n": gb["support"],
                "mean_conf": gb["mean_conf"],
                "min_conf": gb["min_conf"],
                "votes": gb["votes"],
                "variants": bvariants,
                "plurality_candidate": gb["plurality_candidate"],
                "longest_extension_applied": gb["longest_extension_applied"],
                "same_as_primary_candidate": bool(gb["candidate"] == g["candidate"] and g["candidate"] != ""),
                "note": "含括号整块【…】六变体辅助对照：仅诊断，不参与主判/三态门控",
            }
        work.append({"k": k, "e": e, "eid": eid, "pg": pg, "geom": geom, "variants": variants, "gate": g, "aux": aux})
        if not quiet:
            print("  ocr [%02d/%d] %-10s base=%-4s cand=%-8s votes=%s mean=%.4f" % (
                k, len(entries), eid, g["status"], g["candidate"] or "(空)", g["support_str"], g["mean_conf"]), flush=True)

    page_pitch, page_n, global_pitch = estimate_pitches(work)
    records = []
    for w in work:
        e, eid, pg, geom, variants, g, aux = w["e"], w["eid"], w["pg"], w["geom"], w["variants"], w["gate"], w["aux"]
        if w.get("error"):
            old_cand = str(e.get("headword_ocr_candidate", ""))
            rec = OrderedDict()
            rec["entry_id"] = eid
            rec["printed_page"] = pg
            rec["col"] = e.get("col", "")
            rec["entry_in_col"] = int(e.get("entry_in_col", 0))
            rec["global_index"] = int(e.get("global_index", w["k"]))
            rec["headword_raw_candidate"] = old_cand
            rec["headword_final_candidate"] = ""
            rec["status"] = "拒识"
            rec["conf_tier"] = "低"
            rec["status_page5_rule_only"] = "拒识"
            rec["status_automatic"] = "拒识"
            rec["hold_reasons"] = []
            rec["visual_hold_reason"] = ""
            rec["support"] = "0/6"
            rec["support_n"] = 0
            rec["mean_conf"] = 0.0
            rec["min_conf"] = 0.0
            rec["votes"] = {}
            rec["variants"] = []
            rec["suspicious_ascii"] = 0
            rec["suspicious_ascii_chars"] = []
            rec["has_placeholder"] = 0
            rec["dropped_non_cjk_chars"] = []
            rec["expected_chars_est"] = None
            rec["cand_len"] = 0
            rec["len_consistent"] = None
            rec["char_pitch_px_used"] = None
            rec["pitch_source"] = "none"
            rec["crop_path"] = ""
            rec["inner_crop_path"] = ""
            rec["crop_rel_to_pilot"] = True
            rec["source_render"] = sources[pg]
            rec["input_box_inner"] = [0, 0, 0, 0]
            rec["block_box"] = [0, 0, 0, 0]
            rec["open_box"] = []
            rec["close_box"] = []
            rec["line_y0"] = int(e.get("y0", 0))
            rec["line_y1"] = int(e.get("y1", 0))
            rec["line_x0"] = int(e.get("x0", 0))
            rec["inner_width"] = 0
            rec["n_components"] = 0
            rec["n_glyphs_merged"] = 0
            rec["plurality_candidate"] = ""
            rec["plurality_support"] = 0
            rec["longest_extension_applied"] = False
            rec["ref_old_line_ocr_candidate"] = old_cand
            rec["ref_old_candidate_same"] = False
            rec["aux_block"] = None
            rec["notes"] = "几何异常降级拒识：" + w["error"]
            records.append(rec)
            continue
        cand = g["candidate"]
        if pg in page_pitch:
            pitch, pitch_src = page_pitch[pg], "page_median(n=%d)" % page_n.get(pg, 0)
        elif global_pitch:
            pitch, pitch_src = global_pitch, "global_median"
        else:
            pitch, pitch_src = None, "none"
        expected = max(1, int(round(geom["inner_width"] / pitch))) if pitch else None
        susp = suspicion_evidence(variants, cand, expected)
        base_status = g["status"]
        status = base_status
        holds = []
        if base_status == "自动通过":
            if susp["suspicious_ascii"]:
                holds.append("六变体原文含ASCII/竖线字符[%s]" % " ".join(susp["ascii_chars"]))
            if susp["has_placeholder"]:
                holds.append("候选含占位符□")
            if expected is not None and susp["len_consistent"] is False:
                holds.append("候选%d字与像素宽度估计%d字不一致" % (susp["cand_len"], expected))
            if holds:
                status = "待核"
        auto_status = status
        vh = visual_holds.get(eid)
        vhr = ""
        if vh and status == "自动通过":
            status = "待核"
            vhr = str(vh.get("reason") or vh.get("observed") or "目视核查疑原形不符")
        conf_tier = {"自动通过": "高", "待核": "中", "拒识": "低"}[status]
        notes = build_notes(base_status, auto_status, g, susp, expected, holds, pitch_src, vhr)
        old_cand = str(e.get("headword_ocr_candidate", ""))
        rec = OrderedDict()
        rec["entry_id"] = eid
        rec["printed_page"] = pg
        rec["col"] = e.get("col", "")
        rec["entry_in_col"] = int(e.get("entry_in_col", 0))
        rec["global_index"] = int(e.get("global_index", w["k"]))
        rec["headword_raw_candidate"] = cand            # OCR voted candidate; NOT ground truth
        rec["headword_final_candidate"] = cand if status == "自动通过" else ""
        rec["status"] = status                           # 自动通过 / 待核 / 拒识
        rec["conf_tier"] = conf_tier                     # 高 / 中 / 低 (aligned with status)
        rec["status_page5_rule_only"] = base_status
        rec["status_automatic"] = auto_status            # after automatic conservative gates, before visual holds
        rec["hold_reasons"] = holds
        rec["visual_hold_reason"] = vhr
        rec["support"] = g["support_str"]
        rec["support_n"] = g["support"]
        rec["mean_conf"] = g["mean_conf"]
        rec["min_conf"] = g["min_conf"]
        rec["votes"] = g["votes"]
        rec["variants"] = variants                       # primary input = inner (bracket-excluded) crop
        rec["suspicious_ascii"] = susp["suspicious_ascii"]
        rec["suspicious_ascii_chars"] = susp["ascii_chars"]
        rec["has_placeholder"] = susp["has_placeholder"]
        rec["dropped_non_cjk_chars"] = susp["dropped_chars"]
        rec["expected_chars_est"] = expected
        rec["cand_len"] = susp["cand_len"]
        rec["len_consistent"] = susp["len_consistent"]
        rec["char_pitch_px_used"] = round(pitch, 4) if pitch else None
        rec["pitch_source"] = pitch_src
        rec["crop_path"] = str(crops_dir / ("%s.png" % eid))
        rec["inner_crop_path"] = str(crops_dir / ("%s_inner.png" % eid))
        rec["crop_rel_to_pilot"] = True
        rec["source_render"] = sources[pg]
        rec["input_box_inner"] = [int(v) for v in geom["inner_box"]]
        rec["block_box"] = [int(v) for v in geom["block_box"]]
        rec["open_box"] = geom["open_box"]
        rec["close_box"] = geom["close_box"]
        rec["line_y0"] = geom["y0"]
        rec["line_y1"] = geom["y1"]
        rec["line_x0"] = geom["line_x0"]
        rec["inner_width"] = geom["inner_width"]
        rec["n_components"] = geom["n_components"]
        rec["n_glyphs_merged"] = geom["n_glyphs_merged"]
        rec["plurality_candidate"] = g["plurality_candidate"]
        rec["plurality_support"] = g["plurality_support"]
        rec["longest_extension_applied"] = g["longest_extension_applied"]
        rec["ref_old_line_ocr_candidate"] = old_cand     # previous round line OCR candidate: reference only, NOT gold
        rec["ref_old_candidate_same"] = bool(old_cand and old_cand == cand)
        rec["aux_block"] = aux
        rec["notes"] = notes
        records.append(rec)
        if not quiet:
            print("[%02d/%d] %-10s %-4s %-8s cand=%-8s votes=%s mean=%.4f min=%.4f ascii=%d len=%s%s" % (
                w["k"], len(entries), eid, status, g["support_str"], cand or "(空)", json.dumps(g["votes"], ensure_ascii=False),
                g["mean_conf"], g["min_conf"], susp["suspicious_ascii"], susp["len_consistent"],
                " [HELD→待核]" if (base_status == "自动通过" and status != "自动通过") else ""), flush=True)

    stats = summarize(records, page_pitch, global_pitch)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=1)
    with open(out_csv, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in records:
            w.writerow(record_to_csv_row(r))
    meta = {
        "generated_by": "pilot/prose_headwords.py",
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "n_entries": len(records),
        "pages": pages,
        "summary_input": str(summary_path),
        "bounds_input": str(bounds_path),
        "prefix": prefix,
        "model": cache["meta"].get("model"),
        "variant_order": [t for t, _, _ in WORD_VARIANTS],
        "variants_spec": cache["meta"].get("variants"),
        "thresholds": {"auto": {"min_support": AUTO_MIN_SUPPORT, "min_mean_conf": AUTO_MIN_CONF},
                       "review": {"min_support": REVIEW_MIN_SUPPORT, "min_mean_conf": REVIEW_MIN_CONF}},
        "primary_mode": "inner (bracket-excluded, page-5 inner_box equivalent); rows line_y0-1..line_y1+2",
        "aux_mode": "block (bracket-inclusive 【…】); diagnostic only, not in gate",
        "chinese_policy": CHINESE_POLICY,
        "visual_holds_input": str(holds_path) if holds_path else None,
        "visual_holds_n": len(visual_holds),
        "visual_holds_note": "visual audit holds can only demote auto→待核; they never change candidate text or promote entries; status_automatic is the automatic-gates-only status",
        "char_pitch_calibration": {"rule": "median inner_width/len(cand) over clean page-5 auto-pass candidates (no ASCII, no □, candidate non-empty); per page if >= %d entries else global median; no calibration => length gate skipped" % MIN_CALIB_ENTRIES,
                                   "page_pitch_px": {str(k): round(v, 4) for k, v in sorted(page_pitch.items())},
                                   "page_calibration_n": {str(k): v for k, v in sorted(page_n.items())},
                                   "global_pitch_px": round(global_pitch, 4) if global_pitch else None},
        "stats": stats,
        "elapsed_sec": round(time.time() - t0, 2),
        "old_candidate_note": "ref_old_line_ocr_candidate is previous-round line OCR candidate, reference only, never ground truth",
    }
    json.dump(meta, open(meta_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    if not quiet:
        print("\n=== 三态统计（主判：括号内裁剪 + 页5六变体门控）===")
        print(json.dumps(stats, ensure_ascii=False, indent=1))
        print("\n=== 待核/拒识/可疑列表 ===")
        for r in records:
            if r["status"] != "自动通过" or r["suspicious_ascii"] or r["has_placeholder"] or r["len_consistent"] is False:
                print("  %-10s %-4s raw=%-10s votes=%s mean=%.4f min=%.4f ascii=%d%s len=%s%s" % (
                    r["entry_id"], r["status"], r["headword_raw_candidate"] or "(空)", r["support"],
                    r["mean_conf"], r["min_conf"], r["suspicious_ascii"], " □" if r["has_placeholder"] else "",
                    r["len_consistent"], " held" if r["hold_reasons"] else ""))
        print("\nelapsed %.1fs | wrote %s, %s, %s/ crops (%d entries)" % (time.time() - t0, out_json, out_csv, crops_dir, len(records)))
    return records, stats


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Round6 generic Chinese headword three-state OCR (PP-OCRv6 six variants, page-5 gates)")
    ap.add_argument("--summary", default=None, help="page summary JSON keyed by printed page with source_render + entries (default output/prose_entries_summary.json)")
    ap.add_argument("--bounds", default=None, help="bounds JSON with 'bounds' list incl. close_box per entry (default output/prose_headline_tokens.json)")
    ap.add_argument("--pages", default=None, help="comma list or range, e.g. 8,9,10,11 or 8-11; default all numeric pages present in --summary")
    ap.add_argument("--prefix", default=DEFAULT_PREFIX, help="output/cache filename prefix (default prose_headwords)")
    ap.add_argument("--refresh", action="store_true", help="ignore OCR cache and re-run all RapidOCR calls")
    ap.add_argument("--no-aux", action="store_true", help="skip bracket-inclusive diagnostic six-variant run")
    ap.add_argument("--holds", default=None, help="optional visual-audit holds JSON (default output/<prefix>_visual_holds.json if it exists); only demotes 自动通过→待核, never changes text")
    ap.add_argument("--no-holds", action="store_true", help="ignore any visual-audit holds file")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    run(refresh=args.refresh, skip_aux=args.no_aux, summary_path=args.summary, bounds_path=args.bounds,
        pages=parse_pages(args.pages), prefix=args.prefix, quiet=args.quiet,
        holds_path=("" if args.no_holds else args.holds))
