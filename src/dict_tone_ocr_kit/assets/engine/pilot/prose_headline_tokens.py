# -*- coding: utf-8 -*-
"""Round5: ordinary-dictionary (prose) headline IPA token + tone-atom extraction (default pages 8-11; --pages for others).

Reuses the table-page tone logic unchanged (tokens_generic.extract_tokens + ToneGlyph):
  * locate the closing full-width bracket and the first CJK definition glyph on the headline band
    using connected components merged vertically where a scan splits one glyph into fragments;
  * IPA region = between closing bracket and first definition glyph (or end of line if the
    definition starts on the next physical line);
  * split the region into syllable tokens by ink-column gaps; trailing small components of each
    token are classified by ToneGlyph and gated by the same geometry/confidence rules.
No thresholds, model weights or table-page behaviour are changed here.
"""
from __future__ import annotations
import argparse, csv, json, os, sys
from collections import Counter, OrderedDict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from prose_lines import load_gray
from layout_general import comps_in
from tokens_generic import extract_tokens, tokenize, is_tone_atom, GAP_SPLIT, TONE_MIN_CONF

OUT = HERE / "output"
DEBUG = HERE / "debug"
PAGES = (8, 9, 10, 11)
# Opt-in profile for the high-resolution new scan. Default behavior (unset or any
# other value) is byte-for-byte the legacy path used for the frozen old outputs.
# A1: (1) drop tiny isolated specks before bracket/definition boundary analysis;
#     (2) stop alternate-reading detection at the first tall/wide CJK glyph;
#     (3) require CJK-like width when choosing the first definition glyph and
#         allow a 66 px (instead of 60 px) gap between the first two definition glyphs.
NEWSCAN_PROFILE_NAME = os.environ.get("DICTOCR_NEWSCAN_PROFILE", "")
NEWSCAN_PROFILE = NEWSCAN_PROFILE_NAME in ("A1", "A2", "A3", "A4", "A5")
BOUNDARY_PAIR_GAP = 66 if NEWSCAN_PROFILE else 60
# Narrow tall strokes (e.g. the centre stroke of 小) are real definition fragments;
# only isolated <=3px specks are dropped, so no width minimum is imposed here.
BOUNDARY_MIN_DEF_WIDTH = 0


def parse_pages(s):
    out = []
    for part in str(s).split(','):
        part = part.strip()
        if not part:
            continue
        if '-' in part:
            a, b = part.split('-', 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def merge_glyphs(cs, xov=0.6, vgap=6):
    """Merge connected components that are vertical fragments of one printed glyph.

    A scan can split e.g. the opening bracket 【 or a Chinese character into pieces sharing the
    same x-extent. Fragments overlap in x (>=60% of the narrower one) and are <=6 px apart
    vertically. Original components stay untouched for tone-atom prediction; this merged list
    is only used to locate bracket / definition boundaries.
    """
    comps = [list(x) for x in cs]
    changed = True
    while changed:
        changed = False
        comps.sort(key=lambda t: (t[0], t[1]))
        out = []; used = [False] * len(comps)
        for i, a in enumerate(comps):
            if used[i]:
                continue
            x, y, w, h, ar = a
            for j in range(i + 1, len(comps)):
                if used[j]:
                    continue
                X, Y, W, H, AR = comps[j]
                ox = min(x + w, X + W) - max(x, X)
                gap = max(y, Y) - min(y + h, Y + H)
                if ox >= xov * min(w, W) and gap <= vgap:
                    nx = min(x, X); ny = min(y, Y); nx1 = max(x + w, X + W); ny1 = max(y + h, Y + H)
                    x, y, w, h, ar = nx, ny, nx1 - nx, ny1 - ny, ar + AR
                    used[j] = True; changed = True
            out.append((x, y, w, h, ar))
        comps = out
    comps.sort(key=lambda t: (t[0], t[1]))
    return comps


def _recover_tiny_ipa_end(gl, ci, line_x1):
    """Full-book fallback for headlines where tall IPA letters (h/l/k/t/m...) or a
    parenthesis were mistaken for the first definition glyph, leaving a tiny IPA region.

    A real definition begins at least ~25px after the closing bracket with a CJK-sized glyph
    (w 18..32, h>=21, ink area>=150), followed within the next 3 glyphs by another large
    glyph (w>=18, h>=17, area>=150) no more than 25px to its right (small detached strokes
    or punctuation between the two are allowed). Merged wide IPA clusters (w>32) and tall
    IPA letters close to the bracket (rel<25px) are thus not taken as the definition start.
    If no such run exists on this line, let the IPA region run to the end of the line (the
    definition continues on the next physical line).
    Only invoked when the original region is <12px wide, so normal entries never change.
    """
    def candidate(g, rel):
        x, y, w, h, ar = g
        return rel >= 25 and 18 <= w <= 32 and h >= 21 and ar >= 150
    def mate(g):
        x, y, w, h, ar = g
        return w >= 18 and h >= 17 and ar >= 150
    cr = int(gl[ci][0] + gl[ci][2])
    for k in range(ci + 1, len(gl)):
        if not candidate(gl[k], int(gl[k][0]) - cr):
            continue
        for m in range(k + 1, min(len(gl), k + 4)):
            if not mate(gl[m]):
                continue
            gap = gl[m][0] - (gl[k][0] + gl[k][2])
            if 0 <= gap <= 25:
                return int(gl[k][0]), [int(v) for v in gl[k]], "tiny-cjk-run"
    return int(line_x1) + 1, "", "tiny-line-end"


def parse_headline(gray, line, col, entry_id, page, hx1_est=None, _force_ci=None):
    """Return a head record for tokens_generic.extract_tokens + boundary evidence."""
    a, b, x0, x1 = line["y0"], line["y1"], line["x0"], line["x1"]
    cs = comps_in(gray, a, b, x0, x1)
    if NEWSCAN_PROFILE:
        # Drop tiny isolated specks once, before both boundary analysis and tone-atom
        # assignment, so a 2x2 dirt dot after a tone mark cannot hide that tone.
        cs = [c for c in cs if not (c[2] <= 3 and c[3] <= 3 and c[4] < 20)]
    gl = merge_glyphs(cs)
    rec = {"entry_id": entry_id, "page": page, "col": col, "line_id": line["line_id"],
           "y0": int(a), "y1": int(b), "line_x0": int(x0), "line_x1": int(x1),
           "n_components": len(cs), "n_glyphs_merged": len(gl), "parse_status": "", "ipa_region": None,
           "close_box": "", "first_def_box": ""}
    if not gl:
        rec["parse_status"] = "空行带-待核"; return rec, None
    # Ignore tiny scan-noise specks before the opening bracket (e.g. p113/p271/p328).
    start = 0
    while start < len(gl) and gl[start][2] <= 4 and gl[start][3] <= 4 and gl[start][4] < 25:
        start += 1
    if start >= len(gl):
        rec["parse_status"] = "空行带-待核"; return rec, None
    gx, gy, gw, gh, gar = gl[start]
    if not (4 <= gw <= 11 and gh >= 24 and gar >= 80):
        rec["parse_status"] = "缺开括号-待核"; rec["glyph_head"] = gl[:4]; return rec, None
    # Candidate closing brackets: narrow, tall isolated glyphs after the opening bracket. A Chinese
    # headword character can be split into a narrow tall radical fragment (e.g. 扌 of 打, or a
    # left/right split of 乏), so multiple candidates may occur. The PP-OCRv6 character time-slot
    # estimate of the head end (hx1_est, approximate) picks the bracket closest to the true
    # head/transcription boundary; the actual region cut still comes from pixel geometry.
    cands = []
    for j in range(start + 1, len(gl)):
        x, y, w, h, ar = gl[j]
        if 4 <= w <= 11 and h >= 24 and ar >= 80 and abs(y - gy) <= 6:
            right = x + w
            if j + 1 < len(gl) and gl[j + 1][0] < right:
                continue  # overlapping next glyph -> stroke fragment of a wider character
            cands.append((j, right))
    if not cands:
        # A scan can widen the closing bracket to 12px (e.g. p258/p396); only when no strict
        # candidate exists, accept a slightly wider narrow-tall glyph.
        for j in range(start + 1, len(gl)):
            x, y, w, h, ar = gl[j]
            if 4 <= w <= 12 and h >= 24 and ar >= 80 and abs(y - gy) <= 6:
                right = x + w
                if j + 1 < len(gl) and gl[j + 1][0] < right:
                    continue
                cands.append((j, right))
    if not cands:
        rec["parse_status"] = "缺闭括号-待核"; rec["glyph_head"] = gl[:8]; return rec, None
    if _force_ci is not None:
        ci = int(_force_ci)
    elif hx1_est is not None:
        ci, _ = min(cands, key=lambda t: abs(t[1] - hx1_est))
        rec["close_candidates"] = [c[1] for c in cands]
        rec["close_ocr_est"] = int(hx1_est)
    else:
        ci = cands[0][0]
    rec["close_box"] = [int(v) for v in gl[ci]]
    close_right = int(gl[ci][0] + gl[ci][2])
    # Parenthetical pronunciation alternate inside the transcription, e.g. ka saŋ (或 ts'aŋ):
    # a narrow tall parenthesis group that contains small IPA-like glyphs (h<=20) and at least one
    # wider/taller glyph (或) is an alternate-reading note, NOT the start of the Chinese definition.
    # The primary IPA region ends at its opening parenthesis; the alternate is not tokenized as an
    # extra syllable (tokens stay aligned with the headword's primary reading).
    alt_cut = None; alt_close_right = None
    for k in range(ci + 1, len(gl)):
        gx, gy, gw, gh, gar = gl[k]
        if NEWSCAN_PROFILE and gh >= 22 and gw >= 14:
            break  # first tall/wide glyph = definition text has started
        if not (4 <= gw <= 11 and gh >= 22):
            continue
        for m in range(k + 1, min(len(gl), k + 11)):
            X, Y, W, H, AR = gl[m]
            if not (4 <= W <= 11 and H >= 22):
                continue
            if X - (gx + gw) < 8:
                continue
            inner = gl[k + 1:m]
            # A real alternate reading carries a run of >=2 consecutive Latin/IPA glyphs sized
            # 8<=h<=20 px, w<=40 px after the 或 character. CJK stroke fragments inside a glyph
            # are flat (h<8) or isolated, so they never form such a run (e.g. 抓's two short strokes
            # or 的's dot-strokes in old pages are excluded).
            run = best_run = 0
            for x in inner:
                if 8 <= x[3] <= 20 and x[2] <= 40:
                    run += 1; best_run = max(best_run, run)
                else:
                    run = 0
            has_wide = any(x[2] >= 14 and x[3] >= 20 for x in inner)
            if best_run >= 2 and has_wide and 4 <= len(inner) <= 10:
                alt_cut = int(gx); alt_close_right = int(X + W)
            break
        if alt_cut is not None:
            break
    # Definition-start glyph: Chinese definition text is a run of tall (>=22px) glyphs, whereas IPA
    # letters and tone marks are <=20px high (misread/merged Latin letters can look wide but stay <=20).
    # Short CJK glyphs (e.g. 口 18x19, 小 split into 3 strokes, 比 split into 2) and the last IPA
    # letters (e.g. a tone glyph 10-17px before the definition) are handled by backtracking over
    # small fragments adjacent to the first tall CJK glyph.
    tall = [k for k in range(ci + 1, len(gl)) if gl[k][3] >= 22 and gl[k][2] >= BOUNDARY_MIN_DEF_WIDTH
            and (alt_close_right is None or gl[k][0] >= alt_close_right)]
    d0 = None
    for k in tall:
        if any(0 < gl[m][0] - gl[k][0] <= BOUNDARY_PAIR_GAP for m in tall if m > k):
            d0 = k; break
    if d0 is not None:
        dx = int(gl[d0][0]); j = d0 - 1
        while j > ci:
            gx, gy, gw, gh, gar = gl[j]
            gap = dx - (gx + gw)
            if gap > 12 or gap < -4:
                break
            # fragments of the first CJK glyph (short strokes, a tall hook touching adjoined dots,
            # or a short complete CJK glyph such as 口 that is wider and heavier than any letter)
            if gh < 22 or gap <= 2:
                dx = int(gx); j -= 1
            else:
                break
        def_x = dx; rec["first_def_box"] = [int(v) for v in gl[d0]]
        rec["definition_on_headline"] = 1
    else:
        def_x = int(x1) + 1; rec["definition_on_headline"] = 0
    if alt_cut is not None and alt_cut < def_x:
        def_x = alt_cut
    if def_x <= close_right:
        if _force_ci is None:
            # Candidate retry: on crowded headlines the approximate OCR time-slot estimate can
            # pick an inner stroke of a headword glyph as the closing bracket (or mask a slightly
            # wider true bracket). If the chosen candidate yields no valid IPA/definition
            # boundary, try the other narrow-tall candidates / a slightly wider one (<=12px).
            trials = [(j, r) for j, r in cands if j != ci]
            for j in range(start + 1, len(gl)):
                x, y, w, h, ar = gl[j]
                if 4 <= w <= 12 and h >= 24 and ar >= 80 and abs(y - gy) <= 6:
                    right = x + w
                    if j + 1 < len(gl) and gl[j + 1][0] < right:
                        continue
                    if all(t[0] != j for t in trials + [(ci, close_right)]):
                        trials.append((j, right))
            trials.sort(key=lambda t: abs(t[1] - (int(hx1_est) if hx1_est is not None else t[1])))
            for j, right in trials:
                rec2, head2 = parse_headline(gray, line, col, entry_id, page,
                                             hx1_est=right, _force_ci=j)
                if head2 is not None:
                    rec2["close_candidates"] = [int(c[1]) for c in cands] + [int(r) for _, r in trials if r not in [c[1] for c in cands]]
                    rec2["close_ocr_est"] = int(hx1_est) if hx1_est is not None else None
                    rec2["ipa_fallback"] = "alt-close-candidate"
                    return rec2, head2
        rec["parse_status"] = "边界非正-待核"; return rec, None
    if def_x - close_right < 12:
        new_def_x, new_first_def, how = _recover_tiny_ipa_end(gl, ci, int(x1))
        if new_def_x > close_right:
            def_x = new_def_x
            rec["first_def_box"] = new_first_def
            rec["definition_on_headline"] = 1 if new_first_def else 0
            rec["ipa_fallback"] = how
    rec["ipa_region"] = (close_right, def_x)
    rec["parse_status"] = "ok"
    head = {"no": entry_id, "col": col, "band": 0, "y0": int(a), "y1": int(b),
            "ipa_region": (close_right, def_x), "comps": cs}
    return rec, head


def build_page(n, allr, rawcache, struct=None):
    rr = allr[str(n)]
    g = load_gray(rr["source_render"])
    rec_lines = rawcache[str(n)]["lines"]
    bounds = []; heads = []
    for e in rr["entries"]:
        lid = e["line_ids"].split("|")[0]
        line = next(x for x in rec_lines[e["col"]] if x["line_id"] == lid)
        hx1_est = None
        if struct is not None:
            s = struct.get(e["entry_id"], {})
            est = s.get("head_x1_approx")
            # Only use the OCR time-slot estimate when it lies to the right of the headline start;
            # a structure-failure placeholder equals line_x0 and carries no boundary information.
            if est is not None and int(est) > int(line["x0"]):
                hx1_est = est
        rec, head = parse_headline(g, line, e["col"], e["entry_id"], n, hx1_est=hx1_est)
        rec.update(entry_in_col=e["entry_in_col"], global_index=e["global_index"],
                   first_line_ocr_candidate=e["first_line_ocr_candidate"],
                   first_line_ocr_conf=e["first_line_ocr_conf"],
                   headword_ocr_candidate=e["headword_ocr_candidate"])
        bounds.append(rec)
        if head is not None:
            heads.append(head)
    return g, bounds, heads


def draw_token_overlay(g, rr, bounds, toks, path):
    """Per-page diagnostic: entry boxes (gray), IPA region (blue bracket), token spans by tone_status."""
    from PIL import Image, ImageDraw, ImageFont
    rgb = Image.fromarray(g).convert("RGB"); d = ImageDraw.Draw(rgb)
    try:
        font = ImageFont.truetype(r"C:/Windows/Fonts/consola.ttf", 15)
    except Exception:
        font = ImageFont.load_default()
    colors = {"auto": (0, 150, 0), "low": (220, 130, 0), "unresolved": (210, 0, 0)}
    for e in rr["entries"]:
        d.rectangle((e["x0"] - 2, e["y0"] - 2, e["x1"] + 2, e["y1"] + 2), outline=(150, 150, 150), width=1)
        d.text((max(0, e["x0"] - 4), max(0, e["y1"] - 14)), e["entry_id"], font=font, fill=(120, 120, 120))
    for b in bounds:
        if b.get("parse_status") == "ok" and b.get("ipa_region"):
            ix0, ix1 = b["ipa_region"]
            d.rectangle((ix0 - 1, b["y0"] - 3, ix1, b["y1"] + 3), outline=(30, 100, 230), width=1)
            if isinstance(b.get("close_box"), list) and len(b["close_box"]) == 5:
                cx, cy, cw, ch, _ = b["close_box"]
                d.rectangle((cx, cy, cx + cw, cy + ch), outline=(0, 0, 0), width=1)
    for t in toks:
        col = colors.get(t["tone_status"], (160, 0, 160))
        d.rectangle((t["tx0"], t["a"] - 1, t["tx1"], t["b"] + 1), outline=col, width=1)
        d.rectangle((t["base_x0"], t["b"] - 3, t["base_x1"], t["b"]), fill=col)
        d.text((t["tx0"], max(0, t["a"] - 17)), "%s.%d %s" % (t["no"].split("_", 1)[1], t["tok"], t["tone_str"]), font=font, fill=col)
    rgb.save(path)


def run(write_json=True, pages=None, summary_path=None, lines_cache=None, struct_path=None, out_dir=None, overlay=False):
    from toneglyph import ToneGlyph
    tg = ToneGlyph()
    out_dir = Path(out_dir).resolve() if out_dir is not None else OUT.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    pages = list(pages) if pages is not None else list(PAGES)
    if out_dir == OUT.resolve() and pages != [8, 9, 10, 11]:
        raise SystemExit("refusing to overwrite protected output/* with pages %r; pass --out-dir for a separate batch directory" % (pages,))
    summary_path = Path(summary_path) if summary_path is not None else out_dir / "prose_entries_summary.json"
    lines_cache = Path(lines_cache) if lines_cache is not None else DEBUG / "_prose_lines_ocr6.json"
    struct_path = Path(struct_path) if struct_path is not None else out_dir / "prose_headline_structure.json"
    allr = json.load(open(summary_path, encoding="utf-8"))
    rawcache = json.load(open(lines_cache, encoding="utf-8"))
    if struct_path.exists():
        struct = {x["entry_id"]: x for x in json.load(open(struct_path, encoding="utf-8"))}
    else:
        print("WARNING: structure file not found, bracket choice falls back to first candidate:", struct_path)
        struct = None
    alltokens = []; allbounds = []
    for n in pages:
        g, bounds, heads = build_page(n, allr, rawcache, struct)
        toks = extract_tokens({"im": g, "heads": heads}, tg)
        # drop noise specks (ink area < 20 px) that are not IPA syllables
        toks = [t for t in toks if int((g[t["a"]:t["b"] + 1, t["tx0"]:t["tx1"] + 1] < 170).sum()) >= 20]
        for t in toks:
            t["page"] = n
        alltokens.extend(toks); allbounds.extend(bounds)
        if overlay:
            draw_token_overlay(g, allr[str(n)], bounds, toks, out_dir / ("prose_p%d_token_overlay.png" % n))
        print("p%d heads=%d parsed=%d tokens=%d tones=%s methods=%s compound=%d" % (
            n, len(bounds), len(heads), len(toks),
            dict(Counter(t["tone_status"] for t in toks)),
            dict(Counter(t["tone_method"] for t in toks)),
            sum("-" in t["tone_str"] for t in toks)))
    # attach entry info
    bmap = {b["entry_id"]: b for b in allbounds}
    rows = []
    for t in alltokens:
        b = bmap[t["no"]]
        rows.append({
            "entry_id": t["no"], "printed_page": t["page"], "col": t["col"],
            "headword_ocr_candidate": b["headword_ocr_candidate"],
            "first_line_ocr_candidate": b["first_line_ocr_candidate"],
            "line_id": b["line_id"], "a_y0": t["a"], "b_y1": t["b"],
            "ipa_region_x0": b["ipa_region"][0], "ipa_region_x1": b["ipa_region"][1],
            "tok": t["tok"], "tx0": t["tx0"], "tx1": t["tx1"],
            "base_x0": t["base_x0"], "base_x1": t["base_x1"],
            "tone_str": t["tone_str"], "tone_conf": round(t["tone_conf"], 4),
            "tone_status": t["tone_status"], "tone_method": t["tone_method"],
            "n_tone_atoms": len(t["tone_atoms"]),
            "tone_atoms_json": json.dumps(t["tone_atoms"], ensure_ascii=False),
        })
    if write_json:
        if pages == [8, 9, 10, 11]:
            src_desc = "pages 8-11 renders, prose parser anchors only"
        else:
            src_desc = "pages %s renders, prose parser anchors only" % (",".join(str(p) for p in pages))
        json.dump({"policy": {"tone_model": "ToneGlyph (tone_glyph.pt), unchanged",
                              "tokenize_gap_split_px": GAP_SPLIT,
                              "drop_narrow_no_tone_A4": NEWSCAN_PROFILE_NAME in ("A4", "A5"),
                              "tone_min_conf": TONE_MIN_CONF,
                              "newscan_profile": NEWSCAN_PROFILE_NAME if NEWSCAN_PROFILE else "legacy",
                              "boundary_pair_gap": BOUNDARY_PAIR_GAP,
                              "boundary_min_def_width": BOUNDARY_MIN_DEF_WIDTH,
                              "source": src_desc},
                   "pages": {str(n): {k: v for k, v in Counter(t["tone_status"] for t in alltokens if t["page"] == n).items()} for n in pages},
                   "bounds": allbounds, "tokens": alltokens},
                  open(out_dir / "prose_headline_tokens.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        if rows:
            with open(out_dir / "prose_headline_tokens.csv", "w", encoding="utf-8-sig", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    return allbounds, alltokens


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Prose headline IPA token + tone-atom extraction")
    ap.add_argument("--pages", default="8-11", help="printed pages, e.g. 12-15 (default 8-11)")
    ap.add_argument("--summary", default=None, help="summary JSON (default <out-dir>/prose_entries_summary.json)")
    ap.add_argument("--lines-cache", default=None, help="line-level OCR cache (default debug/_prose_lines_ocr6.json)")
    ap.add_argument("--structure", default=None, help="headline structure JSON (default <out-dir>/prose_headline_structure.json)")
    ap.add_argument("--out-dir", default=None, help="output directory (default output)")
    ap.add_argument("--overlay", action="store_true", help="write prose_p{n}_token_overlay.png diagnostics")
    args = ap.parse_args()
    bounds, tokens = run(pages=parse_pages(args.pages), summary_path=args.summary, lines_cache=args.lines_cache,
                         struct_path=args.structure, out_dir=args.out_dir, overlay=args.overlay)
    print("bounds non-ok:", [(b["entry_id"], b["parse_status"]) for b in bounds if b["parse_status"] != "ok"])
    for t in tokens:
        if t["tone_status"] != "auto":
            print("NON-AUTO", t["no"], t["tok"], t["tone_str"], t["tone_status"], t["tone_method"],
                  "conf", round(t["tone_conf"], 4), "x", t["tx0"], t["tx1"], "base", t["base_x0"], t["base_x1"],
                  "atoms", [(a["x"], a["y"], a["w"], a["h"], a["label"], a["conf"]) for a in t["tone_atoms"]])
