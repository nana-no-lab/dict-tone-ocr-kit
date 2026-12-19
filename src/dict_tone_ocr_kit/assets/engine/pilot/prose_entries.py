# -*- coding: utf-8 -*-
"""Ordinary prose dictionary page parser (default printed pages 8-11; --pages for any prose pages).

Multi-evidence entry anchor, NOT single-character hard cut:
  * full-width opening bracket at the OCR-recognized line start, closed by a full-width closing bracket in head;
  * physical line begins near column body left edge (left_delta <= 16 px), not a centered syllable heading;
  * generic OCR-drop fallback: PP-OCRv6 occasionally drops the leading 【 of a real headword while the
    closing 】 stays within the first 16 raw characters; the printed leading glyph is verified by pixel
    geometry (narrow, tall, bracket-like merged glyph at the body-left edge). Raw OCR text is never edited.
  * once anchored, ALL physical lines until the next anchor belong to this entry, including wrapped
    definition lines, continuation quotation marks, and inline/cross-line citation brackets.
Inline brackets never create an entry because they are not at a line-leading anchor. Lines before the first
anchor in a column are continuation from the preceding page (unassigned); centered short phonetic headings
(e.g. t'a, na) are section headings, not entry starts and not definition continuation.
Head OCR candidates are raw PP-OCRv6 line output, never corrected using old OCR/tables.

Generic CLI (defaults reproduce the round-5/6 pages 8-11 outputs and paths):
  python prose_entries.py
  python prose_entries.py --pages 12-15 --lines-cache batch_p12_15/_prose_lines_ocr6.json --out-dir batch_p12_15
Outputs in --out-dir: prose_entries_summary.json/.csv, <entries-subdir>/*.png crops,
prose_p{n}_annotated.png, _anchor_fallback_diagnostics.json.
"""
from __future__ import annotations
import argparse, csv, json, os, re, sys
from collections import Counter, OrderedDict
from pathlib import Path
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
from prose_lines import load_gray, detect_columns
HERE = Path(__file__).resolve().parent
# A3 introduced empty-bracket anchors on exposed B diagnosis; A2 stays at its original frozen behavior.
# A4 inherits A3.
EMPTY_BRACKET_ANCHOR = os.environ.get("DICTOCR_NEWSCAN_PROFILE", "") in ("A3", "A4", "A5")
OUT = HERE / 'output'; DEBUG = HERE / 'debug'
ENTRY_OUT = OUT / 'prose_entries'; ENTRY_OUT.mkdir(parents=True, exist_ok=True)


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


def _leading_bracket_pixels(gray, l):
    """Return the merged leading glyphs of a physical line (pixel evidence only, no OCR text)."""
    from prose_headline_tokens import merge_glyphs
    from layout_general import comps_in
    cs = comps_in(gray, l['y0'], l['y1'], l['x0'], l['x1'])
    return merge_glyphs(cs)


def _column_left_edge_model(lines):
    """Fit the unindented column-left x(y) from trusted leading-【 lines.

    Scanned pages can be tilted: unindented line x0 drifts monotonically down a column
    (observed ~+24 px on a 1500 px-tall column). left_delta against the fixed column cx0 then
    overstates indentation. The 18 px near-left margin stays unchanged; it is applied to the
    residual from the fitted column edge. With fewer than 3 trusted lines or a short y span,
    return None so callers keep the legacy fixed-cx0 left_delta decision exactly.
    """
    trusted = []
    for l in lines:
        raw = l['ocr_raw'].strip()
        if (raw.startswith('【') and l['left_delta'] <= 18 and l['y0'] >= 180
                and 17 <= l['h'] <= 42):
            trusted.append(((l['y0'] + l['y1']) / 2.0, float(l['x0'])))
    if len(trusted) < 3:
        return None
    ys = np.array([t[0] for t in trusted]); xs = np.array([t[1] for t in trusted])
    if float(ys.max() - ys.min()) < 300:
        return None
    slope, intercept = np.polyfit(ys, xs, 1)
    return float(slope), float(intercept)


def classify_lines(gray, rec, fallback_log=None):
    """Return physical lines with role: entry_anchor / continuation / centered_heading / orphan_before_first_anchor."""
    lines_all = rec['lines']; cols = rec['cols']; result = OrderedDict()
    if fallback_log is None:
        fallback_log = []
    for col in ('L', 'R'):
        cx0, cx1 = cols[col]; colcenter = (cx0 + cx1) / 2.0
        cur = None; role_override = {}; n_entry = 0
        edge_model = _column_left_edge_model(lines_all[col])
        for idx, l in enumerate(lines_all[col]):
            raw = l['ocr_raw'].strip()
            width = l['x1'] - l['x0']; center = (l['x0'] + l['x1']) / 2.0
            centered = width < 180 and abs(center - colcenter) < 25 and not raw.startswith('【')
            if centered:
                role = 'centered_heading'; cur = None   # closes previous entry; later lines cannot belong to it
            else:
                m = re.match(r'^【([^】]{0,16})】' if EMPTY_BRACKET_ANCHOR else r'^【([^】]{1,16})】', raw)
                if edge_model is not None:
                    mid_y = (l['y0'] + l['y1']) / 2.0
                    effective_delta = l['x0'] - (edge_model[0] * mid_y + edge_model[1])
                else:
                    effective_delta = l['left_delta']
                # same 18 px margin, applied against the skew-corrected column edge when it can be fitted
                near_left = effective_delta <= 18.0
                pixel_open_bracket = False
                # Generic fallback: OCR dropped the leading full-width opening bracket of a real headword
                # (raw still carries '】' within the first 16 characters). Verify with pixels that the line
                # begins with a bracket-like glyph: narrow, tall, enough ink. Head OCR candidate stays raw.
                if (not m and '【' not in raw[:17] and '】' in raw[:17] and near_left
                        and l['y0'] >= 180 and 17 <= l['h'] <= 42):
                    try:
                        gl = _leading_bracket_pixels(gray, l)
                    except Exception:
                        gl = []
                    if gl and 4 <= gl[0][2] <= 11 and gl[0][3] >= 24 and gl[0][4] >= 80:
                        pixel_open_bracket = True
                        fallback_log.append({'col': col, 'line_id': l['line_id'], 'y0': int(l['y0']), 'y1': int(l['y1']),
                                             'ocr_raw': raw, 'leading_glyph_box': [int(v) for v in gl[0]],
                                             'head_candidate': raw.split('】', 1)[0].strip(),
                                             'reason': 'OCR dropped leading 【; pixel bracket glyph + closing 】 present'})
                # full-width leading bracket + closing bracket + body-left geometry; OCR raw itself stays unedited
                if (m or pixel_open_bracket) and near_left and l['y0'] >= 180 and 17 <= l['h'] <= 42:
                    role = 'entry_anchor'; n_entry += 1; cur = {'col': col, 'index': n_entry, 'lines': []}
                elif cur is not None:
                    role = 'continuation'
                else:
                    role = 'orphan_before_first_anchor'
            l = dict(l); l['role'] = role
            if role in ('entry_anchor', 'continuation', 'orphan_before_first_anchor'):
                if cur is None and role == 'orphan_before_first_anchor':
                    result.setdefault(col + '_orphan', []).append(l); continue
                cur['lines'].append(l)
                if role == 'entry_anchor':
                    result['%s_%02d' % (col, cur['index'])] = cur
            elif role == 'centered_heading':
                result.setdefault(col + '_headings', []).append(l)
    return result


def _stack_strips(strips):
    """Vertical stitch of column strips (used for entries that wrap to the other column or next page)."""
    if not strips: return None
    W = max(s.shape[1] for s in strips); H = sum(s.shape[0] for s in strips) + 8 * (len(strips) - 1)
    out = np.full((H, W), 255, np.uint8); y = 0
    for s in strips:
        out[y:y + s.shape[0], :s.shape[1]] = s; y += s.shape[0] + 8
    return out


def _column_strip(gray, cols, lines, col):
    sel = [l for l in lines if l['col'] == col]
    if not sel: return None
    y0 = max(0, min(l['y0'] for l in sel) - 4); y1 = min(gray.shape[0] - 1, max(l['y1'] for l in sel) + 4)
    c0 = max(0, cols[col][0] - 5); c1 = min(gray.shape[1] - 1, cols[col][1] + 5)
    return gray[y0:y1 + 1, c0:c1 + 1]


def run_page(n, write_images=True, lines_cache=None, out_dir=None, entry_subdir='prose_entries', fallback_log=None):
    out_dir = Path(out_dir).resolve() if out_dir is not None else OUT
    entry_out = out_dir / entry_subdir
    entry_out.mkdir(parents=True, exist_ok=True)
    lines_cache = Path(lines_cache).resolve() if lines_cache is not None else DEBUG / '_prose_lines_ocr6.json'
    rec = json.load(open(lines_cache, encoding='utf-8'))[str(n)]
    g = load_gray(rec['source_render']); cols = rec['cols']
    groups = classify_lines(g, rec, fallback_log=fallback_log)
    # Newspaper-style column flow: top-of-right-column orphan lines continue the last entry of the LEFT column
    # on the same printed page. Attach them before serializing entries/crops.
    right_orphans = groups.pop('R_orphan', [])
    right_orphans_attached = 0
    last_left_key = None
    for key in groups:
        if key.startswith('L_') and not key.endswith(('_orphan', '_headings')): last_left_key = key
    if right_orphans and last_left_key:
        for l in right_orphans: l['role'] = 'continuation_after_column_break'
        groups[last_left_key]['lines'].extend(right_orphans)
        right_orphans_attached = len(right_orphans)
    elif right_orphans:
        # No left-column entry to continue (e.g. an all-orphan / zero-entry page): keep them reported as orphans.
        groups['R_orphan'] = right_orphans
    entries = []
    for key, grp in groups.items():
        if not key.startswith(('L_', 'R_')) or key.endswith('_orphan') or key.endswith('_headings'): continue
        ls = grp['lines']; first = ls[0]; raw = first['ocr_raw']; col = grp['col']
        m = re.match(r'^【([^】]{0,16})】' if EMPTY_BRACKET_ANCHOR else r'^【([^】]{1,16})】', raw.strip())
        if m:
            head_ocr = m.group(1)
        elif '】' in raw.strip()[:17] and '【' not in raw.strip()[:17]:
            # pixel-fallback anchor (OCR dropped the opening bracket); raw candidate text stays unedited
            head_ocr = raw.strip().split('】', 1)[0].strip()
        else:
            head_ocr = ''
        conf = first['ocr_conf']
        conf_tier = '高' if conf >= .85 else ('中' if conf >= .70 else '低')
        # Detection evidence is the physical anchor; head transcription is separate and never corrected.
        suspicious = bool(re.search(r'[A-Za-z0-9|\[\]□]', head_ocr))
        detect_status = '起点已定（原文候选需核）' if (suspicious or conf < .70) else '起点已定（原文候选常规置信）'
        x0 = min(l['x0'] for l in ls); x1 = max(l['x1'] for l in ls); y0 = min(l['y0'] for l in ls); y1 = max(l['y1'] for l in ls)
        eid = 'p%d_%s_e%02d' % (n, col, grp['index'])
        hp = entry_out / (eid + '_headline.png'); fp = entry_out / (eid + '_full.png')
        if write_images:
            a = max(0, y0 - 4); b = min(g.shape[0] - 1, first['y1'] + 4); c = max(0, first['x0'] - 4); d = min(g.shape[1] - 1, first['x1'] + 4)
            Image.fromarray(g[a:b + 1, c:d + 1]).save(hp)
            strips = []
            for c in ('L', 'R'):
                s = _column_strip(g, cols, ls, c)
                if s is not None: strips.append(s)
            img = _stack_strips(strips)
            Image.fromarray(img).save(fp)
        entries.append({'entry_id': eid, 'printed_page': n, 'col': col, 'entry_in_col': grp['index'], 'global_index': len(entries) + 1,
            'headword_ocr_candidate': head_ocr, 'first_line_ocr_candidate': raw, 'first_line_ocr_conf': conf, 'first_line_conf_tier': conf_tier,
            'anchor_detection_status': detect_status, 'head_ocr_suspicious_ascii': int(suspicious),
            'n_physical_lines': len(ls), 'y0': y0, 'y1': y1, 'x0': x0, 'x1': x1,
            'first_line_y0': first['y0'], 'first_line_y1': first['y1'], 'first_line_x0': first['x0'], 'first_line_x1': first['x1'],
            'line_ids': '|'.join(l['line_id'] for l in ls),
            'headline_crop_path': str(hp.relative_to(HERE.parent)).replace('\\', '/') if hp.is_relative_to(HERE.parent) else str(hp).replace('\\', '/'),
            'full_entry_crop_path': str(fp.relative_to(HERE.parent)).replace('\\', '/') if fp.is_relative_to(HERE.parent) else str(fp).replace('\\', '/'),
            'continues_to_next_page_possible': ''})
    # flag last entry in each col: it may continue on next page
    for col in ('L', 'R'):
        samecol = [e for e in entries if e['col'] == col]
        if samecol: samecol[-1]['continues_to_next_page_possible'] = 1
    # annotated evidence image
    if write_images:
        rgb = Image.fromarray(g).convert('RGB'); d = ImageDraw.Draw(rgb)
        font = ImageFont.truetype(r'C:/Windows/Fonts/consola.ttf', 18)
        entry_map = {l['line_id']: (e, l['role']) for e in entries for l in groups['%s_%02d' % (e['col'], e['entry_in_col'])]['lines']}
        for col in ('L', 'R'):
            for l in rec['lines'][col]:
                if l['line_id'] in entry_map:
                    e, lrole = entry_map[l['line_id']]
                    color = (220, 30, 30) if lrole == 'entry_anchor' else (40, 110, 220)
                    d.rectangle((l['x0'] - 2, l['y0'] - 2, l['x1'] + 2, l['y1'] + 2), outline=color, width=2)
                    if lrole == 'entry_anchor':
                        d.text((max(0, cols[col][0] - 28), l['y0'] + 2), str(e['global_index']), font=font, fill=(200, 0, 0))
        for key in ('L_headings', 'R_headings'):
            for l in groups.get(key, []):
                d.rectangle((l['x0'] - 2, l['y0'] - 2, l['x1'] + 2, l['y1'] + 2), outline=(200, 140, 0), width=2)
        for key in ('L_orphan', 'R_orphan'):
            for l in groups.get(key, []):
                d.rectangle((l['x0'] - 2, l['y0'] - 2, l['x1'] + 2, l['y1'] + 2), outline=(120, 120, 120), width=2)
        rgb.save(out_dir / ('prose_p%d_annotated.png' % n))
    return {'page': n, 'source_render': rec['source_render'], 'cols': cols, 'lines_L': len(rec['lines']['L']), 'lines_R': len(rec['lines']['R']),
            'entry_count': len(entries), 'entries_L': sum(e['col'] == 'L' for e in entries), 'entries_R': sum(e['col'] == 'R' for e in entries),
            'right_orphan_lines_attached_to_last_left_entry': right_orphans_attached,
            'centered_headings': {k: [(l['y0'], l['ocr_raw']) for l in groups.get(k, [])] for k in ('L_headings', 'R_headings')},
            'orphan_lines': {k: [(l['line_id'], l['ocr_raw']) for l in groups.get(k, [])] for k in ('L_orphan', 'R_orphan')},
            'entries': entries, '_groups': groups}


def main(argv=None):
    ap = argparse.ArgumentParser(description='Prose dictionary entry anchors / crops (generic pages)')
    ap.add_argument('--pages', default='8-11', help='printed pages, e.g. 12-15 (default 8-11)')
    ap.add_argument('--lines-cache', default=str(DEBUG / '_prose_lines_ocr6.json'),
                    help='line-level OCR cache JSON (default debug/_prose_lines_ocr6.json)')
    ap.add_argument('--out-dir', default=str(OUT),
                    help='output directory for prose_entries_summary.json/.csv + annotated images (default output)')
    ap.add_argument('--entries-subdir', default='prose_entries',
                    help='sub-directory of --out-dir holding entry crops (default prose_entries)')
    ap.add_argument('--no-images', action='store_true', help='skip crops/annotated image (JSON/CSV only)')
    args = ap.parse_args(argv)
    pages = parse_pages(args.pages)
    out_dir = Path(args.out_dir).resolve(); out_dir.mkdir(parents=True, exist_ok=True)
    if out_dir.resolve() == OUT.resolve() and pages != [8, 9, 10, 11]:
        raise SystemExit('refusing to overwrite protected output/* with pages %r; pass --out-dir for a separate batch directory' % (pages,))
    allr = {}; rows = []; fallback_log = []
    for n in pages:
        flog = []
        r = run_page(n, write_images=not args.no_images, lines_cache=args.lines_cache, out_dir=out_dir,
                     entry_subdir=args.entries_subdir, fallback_log=flog)
        for item in flog:
            item['page'] = n
        fallback_log.extend(flog)
        allr[str(n)] = r; rows += r['entries']
        if r['entries']:
            last_l = [e for e in r['entries'] if e['col'] == 'L']
            if last_l and r['right_orphan_lines_attached_to_last_left_entry']:
                last_l[-1]['continues_to_next_page_possible'] = 0
                last_l[-1]['continuation_lines_after_column_break_attached'] = r['right_orphan_lines_attached_to_last_left_entry']
        print('page%d lines=%d+%d entries=%d (%dL+%dR) centerheads=%s orphans=%s' % (n, r['lines_L'], r['lines_R'], r['entry_count'], r['entries_L'], r['entries_R'],
              [len(v) for v in r['centered_headings'].values()], [len(v) for v in r['orphan_lines'].values()]))
    # Cross-page flow: top-of-left-column orphans on page pages[i] attach to the final entry of the
    # previously selected page (reading order). Pages not selected are never touched.
    for n in pages[1:]:
        orphans = allr[str(n)]['orphan_lines']['L_orphan']
        prev = allr.get(str(pages[pages.index(n) - 1]))
        if orphans and prev and prev['entries']:
            # orphan_lines records are copies; full line dicts are those classified in page n left column.
            glines = []
            for lid, raw in orphans:
                line = next(l for l in allr[str(n)].get('_groups', {}).get('L_orphan', []) if l['line_id'] == lid)
                line['role'] = 'continuation_from_previous_page'; glines.append(line)
            pe = prev['entries'][-1]
            plines = next(g['lines'] for g in prev['_groups'].values() if isinstance(g, dict) and g.get('lines') and any(x['line_id'] == pe['line_ids'].split('|')[0] for x in g['lines']))
            plines.extend(glines)
            pe['n_physical_lines'] = len(plines); pe['line_ids'] = '|'.join(l['line_id'] for l in plines)
            pe['y1'] = max(pe['y1'], max(l['y1'] for l in glines)); pe['x0'] = min(pe['x0'], min(l['x0'] for l in glines)); pe['x1'] = max(pe['x1'], max(l['x1'] for l in glines))
            pe['cross_page_lines_attached'] = len(glines); pe['continues_to_next_page_possible'] = 0
            # regenerate full-entry crop for previous page entry
            pg = load_gray(allr[str(n)]['source_render']); cols_n = allr[str(n)]['cols']
            existing = np.array(Image.open(HERE.parent / pe['full_entry_crop_path']).convert('L'))
            extra = _column_strip(pg, cols_n, glines, 'L')
            Image.fromarray(_stack_strips([existing, extra])).save(HERE.parent / pe['full_entry_crop_path'])
            allr[str(n)]['orphan_lines']['L_orphan'] = []
    # flag any entry that is the last of right column: it may continue on the next page, unless it is
    # on a page before a later selected page (original: printed_page < 11 -> 0).
    last_page = max(pages)
    for r in allr.values():
        for e in r['entries']:
            if e['col'] == 'R' and r['entries'][-1]['entry_id'] == e['entry_id'] and e['printed_page'] < last_page:
                e['continues_to_next_page_possible'] = 0
            if 'cross_page_lines_attached' not in e: e['cross_page_lines_attached'] = 0
        r.pop('_groups', None)
    keys = ['entry_id', 'printed_page', 'col', 'global_index', 'headword_ocr_candidate', 'first_line_ocr_candidate', 'first_line_ocr_conf', 'first_line_conf_tier', 'anchor_detection_status', 'head_ocr_suspicious_ascii', 'n_physical_lines', 'y0', 'y1', 'x0', 'x1', 'first_line_y0', 'first_line_y1', 'first_line_x0', 'first_line_x1', 'line_ids', 'headline_crop_path', 'full_entry_crop_path', 'cross_page_lines_attached', 'continuation_lines_after_column_break_attached', 'continues_to_next_page_possible']
    with open(out_dir / 'prose_entries_summary.csv', 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    json.dump(allr, open(out_dir / 'prose_entries_summary.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump({'fallback_anchor_count': len(fallback_log), 'fallbacks': fallback_log},
              open(out_dir / '_anchor_fallback_diagnostics.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('wrote', len(rows), 'entries to', out_dir, '| pixel-fallback anchors:', len(fallback_log))


if __name__ == '__main__':
    main()
