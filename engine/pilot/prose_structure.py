# -*- coding: utf-8 -*-
"""Round4 ordinary-dictionary headline structure prototype (independent of table pages5-7).

PP-OCRv6 rec word_info groups characters by predicted type (cn / en&num). For a headline:
  [【词目】 bracket head] [Latin/IPA transcription groups] [Chinese definition start ...]
We derive OCR-text candidates for the three fields and approximate x boundaries from CTC character time slots,
then map them back to page pixels. These are STRUCTURE CANDIDATES, not a validated phonetic transcription:
OCR errors in head/rare IPA/tone marks are preserved verbatim and confidence is reported. Definition may continue
on later physical lines; this prototype only labels the start on the headline (full body block is grouped separately).
"""
from __future__ import annotations
import argparse, csv, json
from pathlib import Path
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFont
from rapidocr import RapidOCR
import re
from prose_lines import load_gray, HERE
OUT = HERE / 'output'; ENT = OUT / 'prose_entries'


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


def build_one(eng, g, rec, src_render, cols, n, eid, col, entry_in_col, structures):
    l = next(l for l in rec['lines'][col] if l['line_id'] == structures['line_ids'].split('|')[0])
    crop = g[l['y0']:l['y1'] + 1, l['x0']:l['x1'] + 1]
    up = cv2.copyMakeBorder(crop, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
    up = cv2.resize(up, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    ro = eng(cv2.cvtColor(up, cv2.COLOR_GRAY2RGB), return_word_box=True, return_single_char_box=True)
    wi = ro.word_results[0]
    groups = [{'words': list(w), 'cols': list(c), 'confs': list(cf), 'type': str(t).split('.')[-1].split(':')[0]}
              for w, c, t, cf in zip(wi.words, wi.word_cols, wi.word_types, wi.char_confs)]
    # Character-level split on RAW OCR text is more reliable than word_types for tone marks:
    # PP-OCRv6 often labels a tone symbol (」/ł/+/~/tone digit) as CN; cutting at the first CN group
    # truncated the IPA of ~40 entries in our first attempt. Instead:
    #   head = leading 【...】; IPA = following non-CJK raw characters until the first CJK ideograph.
    # Trailing opening punctuation/definition markers ( "(" or "①" ) are moved to definition start.
    rawtxt = ro.txts[0]
    mh = re.match(r'^(【[^】]{1,16}】)', rawtxt)
    ocr_open_missing = False
    if mh:
        head_raw = mh.group(1); head_len_raw = len(head_raw)
    else:
        # Generic OCR-drop fallback: the opening 【 was dropped but the closing 】 is still within
        # the first 16 raw characters (the anchor itself was already verified by pixel geometry in
        # prose_entries). Time-slot index math below stays on raw character positions.
        m2 = re.match(r'^([^【】]{1,16}】)', rawtxt)
        if not m2:
            return {'entry_id': eid, 'printed_page': n, 'col': col, 'line_id': l['line_id'], 'structure_status': '缺【】词目头待核',
                    'head_brackets_ocr_candidate': '', 'ipa_region_ocr_candidate': '', 'definition_start_ocr_candidate': rawtxt,
                    'group_types_sequence': '|'.join(gr['type'] for gr in groups), 'definition_start_on_line': 0,
                    'headline_x0': l['x0'], 'headline_x1': l['x1'], 'head_x1_approx': l['x0'], 'ipa_x1_approx': l['x0'], 'line_y0': l['y0'], 'line_y1': l['y1'], 'raw_line_conf': l['ocr_conf']}
        ocr_open_missing = True
        head_len_raw = len(m2.group(1)); head_raw = '【' + m2.group(1)
    rest = rawtxt[head_len_raw:]
    mc = re.search(r'[\u3400-\u9fff]', rest)
    if not mc:
        return {'entry_id': eid, 'printed_page': n, 'col': col, 'line_id': l['line_id'], 'structure_status': '头行仅词目+IPA（释义转到下一行）',
                'head_brackets_ocr_candidate': head_raw, 'ipa_region_ocr_candidate': rest.strip(), 'definition_start_ocr_candidate': '',
                'group_types_sequence': '|'.join(gr['type'] for gr in groups), 'definition_start_on_line': 0,
                'headline_x0': l['x0'], 'headline_x1': l['x1'], 'head_x1_approx': int(round(l['x0'] + len(head_raw) / max(1, len(rawtxt)) * (l['x1'] - l['x0']))), 'ipa_x1_approx': l['x1'], 'line_y0': l['y0'], 'line_y1': l['y1'], 'raw_line_conf': l['ocr_conf']}
    i_cjk = mc.start()
    ipa_trim = rest[:i_cjk].rstrip()
    moved = ''
    while ipa_trim and ipa_trim[-1] in "([{（【☆①-⑳❶-❿※*:：":
        moved = ipa_trim[-1] + moved; ipa_trim = ipa_trim[:-1].rstrip()
    ipa_raw = ipa_trim.strip()
    def_rest = rest[len(ipa_trim):].lstrip()
    def_raw = def_rest if (moved and def_rest.startswith(moved)) else (moved + def_rest)
    flat_chars = []; flat_cols = []; flat_confs = []
    for gr in groups:
        for ch, ci, cf in zip(gr['words'], gr['cols'], gr['confs']):
            flat_chars.append(ch); flat_cols.append(ci); flat_confs.append(cf)
    flat = ''.join(flat_chars)
    textlen = float(wi.line_txt_len); upw = up.shape[1]
    def col_to_orig(c): return l['x0'] + c / textlen * upw / 2.0 - 10.0
    def boundary_at_raw_char(rawidx):
        # rawidx = number of raw OCR characters before boundary; spaces not represented in word chars
        prefix = rawtxt[:rawidx].replace(' ', '')
        k = len(prefix)
        if k <= 0: return l['x0']
        if k >= len(flat_cols): return l['x1']
        c = (flat_cols[k - 1] + flat_cols[k]) / 2.0
        return int(round(max(l['x0'], min(l['x1'], col_to_orig(c)))))
    hx1 = ix1 = None; struct_status = 'ok（OCR漏开括号·像素补锚）' if ocr_open_missing else 'ok'
    if ipa_raw and def_raw:
        hx1 = boundary_at_raw_char(head_len_raw)
        ix1 = boundary_at_raw_char(len(rawtxt) - len(rest) + len(ipa_trim))
        if not (l['x0'] < hx1 < ix1 < l['x1']): struct_status = '边界非单调待核'
    else:
        struct_status = '字段定位不全待核'
    hx1 = hx1 or l['x0']; ix1 = ix1 or l['x0']
    return {'entry_id': eid, 'printed_page': n, 'col': col, 'line_id': l['line_id'],
            'structure_status': struct_status,
            'head_brackets_ocr_candidate': head_raw, 'ipa_region_ocr_candidate': ipa_raw, 'definition_start_ocr_candidate': def_raw,
            'group_types_sequence': '|'.join(gr['type'] for gr in groups),
            'headline_x0': l['x0'], 'headline_x1': l['x1'], 'head_x1_approx': hx1, 'ipa_x1_approx': ix1,
            'head_region_width_px': hx1 - l['x0'], 'ipa_region_width_px': ix1 - hx1,
            'definition_start_x_approx': ix1, 'line_y0': l['y0'], 'line_y1': l['y1'],
            'definition_start_on_line': 1,
            'region_boundary_basis': 'PP-OCRv6 rec word_cols time-slot midpoint, approximate ±1 glyph; structure only',
            'raw_line_conf': l['ocr_conf'], 'full_definition_continued_in_entry_block': 1}


def main(argv=None):
    ap = argparse.ArgumentParser(description='Prose headline structure candidates (generic pages)')
    ap.add_argument('--pages', default='8-11', help='printed pages, e.g. 12-15 (default 8-11)')
    ap.add_argument('--summary', default=str(OUT / 'prose_entries_summary.json'),
                    help='prose_entries_summary.json (default output/prose_entries_summary.json)')
    ap.add_argument('--lines-cache', default=str(HERE / 'debug' / '_prose_lines_ocr6.json'),
                    help='line-level OCR cache (default debug/_prose_lines_ocr6.json)')
    ap.add_argument('--out-dir', default=str(OUT),
                    help='output directory for structure json/csv + overlays (default output)')
    args = ap.parse_args(argv)
    pages = parse_pages(args.pages)
    out_dir = Path(args.out_dir).resolve(); out_dir.mkdir(parents=True, exist_ok=True)
    if out_dir == OUT.resolve() and pages != [8, 9, 10, 11]:
        raise SystemExit('refusing to overwrite protected output/* with pages %r; pass --out-dir for a separate batch directory' % (pages,))
    allr = json.load(open(args.summary, encoding='utf-8'))
    rawcache = json.load(open(args.lines_cache, encoding='utf-8'))
    eng = RapidOCR(params={"Global.use_det": False, "Global.use_cls": False, "Global.log_level": "error", "Global.text_score": 0.0})
    rows = []
    for n in pages:
        r = allr[str(n)]; g = load_gray(r['source_render']); rec = rawcache[str(n)]
        for e in r['entries']:
            rows.append(build_one(eng, g, rec, r['source_render'], r['cols'], n, e['entry_id'], e['col'], e['entry_in_col'], e))
        # optional overlay of structurally localized headline regions per page
        rgb = Image.fromarray(g).convert('RGB'); d = ImageDraw.Draw(rgb)
        for e, s in zip(r['entries'], rows[-len(r['entries']):]):
            y0, y1 = s['line_y0'], s['line_y1']; x0, x1 = s['headline_x0'], s['headline_x1']; hx1 = s['head_x1_approx']; ix1 = s['ipa_x1_approx']
            if s['structure_status'] == 'ok' and s.get('headline_x0', 0) and s.get('head_x1_approx', 0) > s.get('headline_x0', 0):
                d.rectangle((x0 - 2, y0 - 2, hx1, y1 + 2), outline=(0, 160, 0), width=2)
                d.rectangle((hx1, y0 - 2, ix1, y1 + 2), outline=(0, 90, 220), width=2)
                d.rectangle((ix1, y0 - 2, x1 + 2, y1 + 2), outline=(180, 120, 0), width=2)
        rgb.save(out_dir / ('prose_p%d_structure_overlay.png' % n))
    # Keep the same CSV schema on zero-entry batches (all pages empty) instead of crashing on rows[0].
    keys = list(rows[0].keys()) if rows else [
        'entry_id', 'printed_page', 'col', 'line_id', 'structure_status',
        'head_brackets_ocr_candidate', 'ipa_region_ocr_candidate', 'definition_start_ocr_candidate',
        'group_types_sequence', 'headline_x0', 'headline_x1', 'head_x1_approx', 'ipa_x1_approx',
        'head_region_width_px', 'ipa_region_width_px', 'definition_start_x_approx',
        'line_y0', 'line_y1', 'definition_start_on_line', 'region_boundary_basis',
        'raw_line_conf', 'full_definition_continued_in_entry_block']
    with open(out_dir / 'prose_headline_structure.csv', 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)
    json.dump(rows, open(out_dir / 'prose_headline_structure.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    from collections import Counter
    print('total', len(rows), 'status', dict(Counter(r['structure_status'] for r in rows)))
    print('non-default status:', [(r['entry_id'], r['structure_status'], r.get('group_types_sequence', '')) for r in rows if r['structure_status'] != 'ok'])
    for r in rows[:6]:
        print(r['entry_id'], '| head:', r['head_brackets_ocr_candidate'], '| ipa:', r['ipa_region_ocr_candidate'], '| def:', r['definition_start_ocr_candidate'][:20], '| x:', r['headline_x0'], r['head_x1_approx'], r['ipa_x1_approx'], r['headline_x1'])


if __name__ == '__main__':
    main()
