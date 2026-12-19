# -*- coding: utf-8 -*-
"""Ordinary prose dictionary-page layout: columns -> physical text lines (ink bands), independent of entry parsing.
Pages 8-11 are NOT table pages; do not import/change table pipeline behavior here.
"""
from __future__ import annotations
import os
from pathlib import Path
import cv2, numpy as np
from PIL import Image
HERE = Path(__file__).resolve().parent


def load_gray(path):
    p = Path(path)
    if not p.is_absolute(): p = Path(os.environ.get("DICTOCR_PAGES_DIR") or (HERE.parent / 'pages')) / p
    # cv2.imread cannot open non-ASCII Windows paths; PIL handles them.
    return np.array(Image.open(p).convert('L'))


def _ink_runs(mask):
    """Contiguous True runs as inclusive (start, end) intervals."""
    runs = []; st = None
    for i, v in enumerate(mask):
        if v and st is None: st = i
        if not v and st is not None:
            runs.append((st, i - 1)); st = None
    if st is not None: runs.append((st, len(mask) - 1))
    return runs


def _layout_clean_ink(gray, thr=170):
    """Ink with page furniture removed for column/line layout (never edits the source image or OCR).

    Two non-text structures otherwise corrupt x/y projections on some scans:
      * a thin vertical rule in the gutter (may be straight, tilted, slightly broken or short on
        sparse section-start pages): a connected component in the body taller than any normal glyph
        stroke (>=60 px, vs. text band max_h=42) and narrow (<=45 px bbox), covering >=85% of its
        height rows. It is not required to span the full page: a sparse page may have only 2-7 lines;
      * a large centered page title above the two columns (e.g. the phonetic headword `ia`/`iɛ`):
        a short narrow horizontal band (<25% page width) centered near the page midpoint and located
        before the first wide body band (>=45% page width). It is not a text line in either column;
        its ink must not bridge the two column blocks. Column-internal centered headings lie far
        from the page midpoint, and a narrow right-column continuation line lies below the first wide
        body band, so neither is removed.
    """
    ink = gray < thr
    H, W = ink.shape
    y0, y1 = 180, min(1780, H)
    clean = ink.copy()
    if y1 > y0:
        body = np.ascontiguousarray(ink[y0:y1])
        nlab, lab, stats, _ = cv2.connectedComponentsWithStats(body.astype(np.uint8), connectivity=8)
        for i in range(1, nlab):
            x, y, w, h, area = [int(v) for v in stats[i]]
            if h < 60 or w > 45:
                continue
            comp = lab[:, x:x + w] == i
            rows_covered = int(comp.any(axis=1).sum())
            if rows_covered < 0.85 * h:
                continue
            yy, xx = np.nonzero(comp)
            clean[yy + y0, xx + x] = False

        # Centered page-title rows: narrow + near the page midpoint + above the first wide body band.
        # The last condition excludes real narrow continuation lines inside a column lower on the page.
        raw_rows = [(ra + y0, rb + y0) for ra, rb in _ink_runs(clean[y0:y1].any(axis=1))]
        wide_y = None
        for a, b in raw_rows:
            cols = np.nonzero(clean[a:b + 1].any(axis=0))[0]
            if cols.size and (cols[-1] - cols[0] + 1) >= 0.45 * W:
                wide_y = a
                break
        limit = wide_y if wide_y is not None else y1
        chains = []; cur = None
        for a, b in raw_rows:
            if b >= limit:
                break
            if cur is not None and a - cur[1] - 1 <= 8:
                cols = np.nonzero(clean[cur[0]:b + 1].any(axis=0))[0]
                if cols.size:
                    width = cols[-1] - cols[0] + 1
                    center = (cols[0] + cols[-1]) / 2.0
                    if width < 0.25 * W and abs(center - W / 2.0) < 0.08 * W:
                        cur = (cur[0], b)
                        continue
            if cur is not None: chains.append(cur)
            cur = (a, b)
        if cur is not None: chains.append(cur)
        for a, b in chains:
            cols = np.nonzero(clean[a:b + 1].any(axis=0))[0]
            if not cols.size:
                continue
            width = cols[-1] - cols[0] + 1
            center = (cols[0] + cols[-1]) / 2.0
            if (15 <= b - a + 1 <= 120 and width < 0.25 * W
                    and abs(center - W / 2.0) < 0.08 * W):
                clean[a:b + 1] = False
    return clean


def detect_columns(gray, thr=170):
    clean = _layout_clean_ink(gray, thr)
    H, W = gray.shape
    y1 = min(1780, H)
    colink = clean[180:y1].sum(axis=0)
    # Keep ANY ink-projection run (no >=20 px width filter): an isolated leading-bracket column
    # 【 is only ~6-8 px wide and separated from the body by a few blank columns.
    all_runs = _ink_runs(colink > 2)
    if len(all_runs) < 2:
        raise ValueError('expected two text columns, got %r' % (all_runs,))
    # Sub-3px projection slivers can be rule anti-alias residue or binding specks sitting in the
    # gutter (e.g. a 2px residue after removing a rule). Ignore such a sliver ONLY for locating the
    # gutter when it is isolated by >=12px blank on both sides (or is at a page margin). Sparse
    # columns can legitimately contain 1-2px stroke fragments between nearby runs; those and all
    # other runs are kept for column-bound expansion below (so column ranges remain complete).
    gap_probe_runs = []
    for i, r in enumerate(all_runs):
        if r[1] - r[0] + 1 < 3:
            left_gap = r[0] - all_runs[i - 1][1] - 1 if i > 0 else 10 ** 9
            right_gap = all_runs[i + 1][0] - r[1] - 1 if i + 1 < len(all_runs) else 10 ** 9
            if left_gap >= 12 and right_gap >= 12:
                continue
        gap_probe_runs.append(r)
    runs = gap_probe_runs if len(gap_probe_runs) >= 2 else all_runs
    # Sparse pages have only a few text lines, so their x projection may fragment into many short
    # runs with internal blank gaps of 15-25 px; fixed small-gap clustering would wrongly merge the
    # whole page into one block. Instead locate the gutter: the widest blank gap between projection
    # runs whose midpoint is near the page centre. Gutter gaps on observed pages are 18-59 px and
    # clearly wider than gaps inside one column (<=24 px, usually 1-6 px). Margin noise gaps are far
    # from the page centre and are not considered.
    gaps = []
    for i in range(len(runs) - 1):
        gap = runs[i + 1][0] - runs[i][1] - 1
        mid = (runs[i][1] + runs[i + 1][0]) / 2.0
        gaps.append((i, gap, mid))
    cands = [(i, gap) for i, gap, mid in gaps if gap >= 16 and abs(mid - W / 2.0) < 0.20 * W]
    if cands:
        k, gutter = max(cands, key=lambda t: (t[1], -abs(gaps[t[0]][2] - W / 2.0)))
        # Expand each main column outward from the gutter. On dense pages (gutter <45 px, observed
        # 16-42 px) glyph/bracket fragments sit within <=6 px and 12 px is plenty; this also avoids
        # bridging an isolated binding-margin blob across a ~13 px gap (p107). Sparse section-start
        # pages have a wider gutter (observed 53-59 px) and fragmented columns with internal gaps up
        # to 24 px, so allow up to half the gutter width (26-30 px). Far margin noise still stays out.
        max_internal_gap = 12.0 if gutter < 45 else max(12.0, 0.5 * gutter)
        il = all_runs.index(runs[k])
        ir = all_runs.index(runs[k + 1])
        left = all_runs[il]
        j = il
        while j - 1 >= 0 and left[0] - all_runs[j - 1][1] - 1 <= max_internal_gap:
            left = (all_runs[j - 1][0], left[1])
            j -= 1
        right = all_runs[ir]
        j = ir
        while j + 1 < len(all_runs) and all_runs[j + 1][0] - right[1] - 1 <= max_internal_gap:
            right = (right[0], all_runs[j + 1][1])
            j += 1
        cols = [left, right]
    else:
        # A5 long-tail layout fallback: some dense pages have a near-zero gutter (e.g. p30:
        # columns touch after the thin gutter rule is removed), so no >=16 px candidate exists.
        # Only when the previous code would fail, split at the narrow blank nearest page centre.
        if os.environ.get("DICTOCR_NEWSCAN_PROFILE", "") in ("A5",) and len(all_runs) >= 2:
            near = [(abs(gaps[i][2] - W / 2.0), gaps[i][1], i) for i in range(len(gaps)) if abs(gaps[i][2] - W / 2.0) < 0.10 * W]
            if near:
                _, _, k = min(near)
                cols = [(all_runs[0][0], runs[k][1]), (runs[k + 1][0], all_runs[-1][1])]
                return {'L': cols[0], 'R': cols[1]}
        # Dense-page fallback (also the previous behaviour): merge small gaps and take the two widest.
        clusters = []
        for a, b in all_runs:
            if clusters and a - clusters[-1][1] - 1 <= 12:
                clusters[-1] = (clusters[-1][0], b)
            else:
                clusters.append((a, b))
        ranked = sorted(clusters, key=lambda r: r[1] - r[0], reverse=True)
        if len(ranked) < 2: raise ValueError('expected two text columns, got %r' % (clusters,))
        cols = sorted(ranked[:2])
    return {'L': cols[0], 'R': cols[1]}


def detect_text_lines(gray, cols, thr=170, y_start=175, y_end=1845, min_h=17, max_h=42, min_ink=20):
    # Layout ink mask removes vertical rules and centered page titles; otherwise a tilted rule inside
    # a column's x-range would connect every row band, and partial title fragments would look like lines.
    # Columns on pages 8-15 exclude the rule entirely, so their line bands are unchanged.
    ink = _layout_clean_ink(gray, thr)
    out = {'L': [], 'R': []}
    for col, (cx0, cx1) in cols.items():
        ri = ink[y_start:y_end, cx0:cx1 + 1].sum(axis=1)
        mask = ri > 1
        runs = []; st = None
        for i, v in enumerate(mask):
            if v and st is None: st = i
            if not v and st is not None:
                runs.append((st + y_start, i - 1 + y_start)); st = None
        if st is not None: runs.append((st + y_start, len(mask) - 1 + y_start))
        # merge bands separated by <=1 blank row (diacritics/hairline fragments); text lines are separated by ~8px
        merged = []
        for a, b in runs:
            if merged and a - merged[-1][1] <= 2:
                merged[-1] = (merged[-1][0], b)
            else: merged.append((a, b))
        for a, b in merged:
            h = b - a + 1
            sub = ink[a:b + 1, cx0:cx1 + 1]
            if not (min_h <= h <= max_h) or int(sub.sum()) < min_ink: continue
            ys, xs = np.nonzero(sub)
            pf = float(ink[a:b + 1, cx0:cx1 + 1].mean())
            out[col].append({'col': col, 'y0': int(a), 'y1': int(b), 'x0': int(cx0 + xs.min()), 'x1': int(cx0 + xs.max()),
                             'cx0': int(cx0), 'cx1': int(cx1), 'h': int(h), 'ink_density': round(pf, 4)})
    return out
