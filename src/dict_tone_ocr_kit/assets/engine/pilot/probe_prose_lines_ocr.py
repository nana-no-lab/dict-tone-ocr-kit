# -*- coding: utf-8 -*-
"""Cache PP-OCRv6 line-level raw candidates for prose pages (fresh recognition, no old OCR).

Default invocation (no arguments) is byte-compatible with the round-5/6 run: printed pages 8-11,
columns + physical lines from prose_lines.py, rec-only PP-OCRv6 with unchanged preprocessing
(crop -> 10 px white border -> gray2RGB -> 2x cubic), output debug/_prose_lines_ocr6.json.

Generic parameters:
  --pages   printed pages, e.g. 12-15 or 8,9,10,11 (default 8-11)
  --out     output JSON path (default debug/_prose_lines_ocr6.json); parent dirs are created
  --pages-dir  directory with rendered pdf{idx+1}_printed{n}.png (default ../pages)
"""
import argparse
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import cv2
from PIL import Image
import numpy as np
from rapidocr import RapidOCR
from prose_lines import detect_columns, detect_text_lines


def _atomic_json_dump(obj, path):
    """Write JSON in the destination directory, fsync, then atomically replace the target."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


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


def main():
    ap = argparse.ArgumentParser(description='Line-level PP-OCRv6 raw cache for prose pages')
    ap.add_argument('--pages', default='8-11',
                    help='printed pages, e.g. 12-15 or 8,9,10,11 (default 8-11)')
    ap.add_argument('--out', default=str(HERE / 'debug' / '_prose_lines_ocr6.json'),
                    help='output JSON path (default debug/_prose_lines_ocr6.json)')
    ap.add_argument('--pages-dir', default=os.environ.get("DICTOCR_PAGES_DIR") or str(HERE.parent / 'pages'),
                    help='directory holding pdf{idx+1}_printed{n}.png renders (default ../pages)')
    ap.add_argument('--errors-out', default=None,
                    help='per-run error/summary JSON path (default: <out>.errors.json next to --out)')
    ap.add_argument('--continue-on-error', action=argparse.BooleanOptionalAction, default=True,
                    help='record a failed page and continue with remaining pages (default: true; '
                         'use --no-continue-on-error to stop at the first failure)')
    ap.add_argument('--merge-existing', action=argparse.BooleanOptionalAction, default=True,
                    help='if --out already exists, keep its other page keys and replace only the '
                         'selected pages (default: true; use --no-merge-existing to start empty)')
    args = ap.parse_args()

    pages = parse_pages(args.pages)
    pages_dir = Path(args.pages_dir)
    out_path = Path(args.out)
    errors_path = Path(args.errors_out) if args.errors_out else out_path.with_suffix('.errors.json')
    if errors_path.resolve() == out_path.resolve():
        raise SystemExit('--errors-out must not be the same file as --out')
    # Never silently clobber the protected 8-11 cache with a non-default page selection.
    if out_path.resolve() == (HERE / 'debug' / '_prose_lines_ocr6.json').resolve() and tuple(pages) != (8, 9, 10, 11):
        raise SystemExit('refusing to overwrite protected debug/_prose_lines_ocr6.json with pages %r; '
                         'pass --out for a separate batch cache' % (pages,))

    out = {}
    if args.merge_existing and out_path.exists():
        try:
            loaded = json.load(open(out_path, encoding='utf-8'))
            if isinstance(loaded, dict):
                out = loaded
            else:
                print('warning: existing cache is not a JSON object; starting empty:', out_path, file=sys.stderr)
        except Exception as e:
            print('warning: could not read existing cache (%s); starting empty: %s' % (e, out_path), file=sys.stderr)

    eng = RapidOCR(params={"Global.use_det": False, "Global.use_cls": False, "Global.log_level": "error", "Global.text_score": 0.0})
    succeeded = []
    failed = []
    for n in pages:
        fn = 'pdf%d_printed%d.png' % (n + 47, n)
        try:
            g = np.array(Image.open(pages_dir / fn).convert('L'))
            cols = detect_columns(g); lines = detect_text_lines(g, cols)
            rec = {'source_render': fn, 'cols': {k: list(v) for k, v in cols.items()}, 'lines': lines}
            for col in ('L', 'R'):
                for i, l in enumerate(lines[col]):
                    crop = g[l['y0']:l['y1'] + 1, l['x0']:l['x1'] + 1]
                    up = cv2.copyMakeBorder(crop, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
                    up = cv2.resize(up, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
                    ro = eng(cv2.cvtColor(up, cv2.COLOR_GRAY2RGB))
                    l['line_id'] = '%s%02d' % (col, i + 1)
                    l['ocr_raw'] = ''.join(ro.txts or ())
                    l['ocr_conf'] = round(float(max(ro.scores or [0.0])), 4)
                    l['left_delta'] = int(l['x0'] - l['cx0'])
            out[str(n)] = rec
            # Persist immediately after each page; a later failure cannot lose earlier recognized pages.
            _atomic_json_dump(out, out_path)
            succeeded.append(int(n))
            print('page', n, 'cols', cols, 'lines', len(lines['L']), len(lines['R']), flush=True)
        except Exception as e:
            tb = traceback.format_exc()
            failed.append({'page': int(n), 'source_render': fn, 'error_type': type(e).__name__,
                           'error': str(e), 'traceback': tb})
            print('ERROR page %d (%s: %s)' % (n, type(e).__name__, e), file=sys.stderr, flush=True)
            if not args.continue_on_error:
                break
    error_report = {
        'tool': 'probe_prose_lines_ocr',
        'requested_pages': [int(n) for n in pages],
        'pages_dir': str(pages_dir),
        'out': str(out_path),
        'succeeded_pages': succeeded,
        'failed_pages': [x['page'] for x in failed],
        'errors': failed,
        'cached_pages_after_run': sorted(int(k) for k in out if str(k).isdigit()),
    }
    _atomic_json_dump(error_report, errors_path)
    print('summary: saved pages=%s failed pages=%s cached pages=%s | errors: %s'
          % (succeeded, error_report['failed_pages'], error_report['cached_pages_after_run'], errors_path), flush=True)
    if failed:
        print('failed pages:', error_report['failed_pages'], file=sys.stderr, flush=True)
        raise SystemExit(1)
    print('wrote', out_path)


if __name__ == '__main__':
    main()
