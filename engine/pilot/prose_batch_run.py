# -*- coding: utf-8 -*-
"""Unified batch runner for prose dictionary pages (upstream -> downstream -> draft -> QA).

Example:
  python prose_batch_run.py --pages 16-20 --name p16-20
  python prose_batch_run.py --pages 16-20 --name p16-20 --resume
  python prose_batch_run.py --pages 12-15 --name p12-15-v2 --out-dir batches/p12-15-v2

Default output dir: <pilot>/batches/<name>/ ; renders go to 独立词条试核/pages/ (shared cache).
All downstream intermediates stay inside the batch dir, except Chinese-headword outputs which
prose_headwords.py writes to output/<prefix>* (unique prefix per batch: bh_<name>).
Never touches the protected pages8-11 default outputs. Does not change thresholds/prototypes.
Each stage is logged under <out-dir>/logs/ and tracked in <out-dir>/manifest.json for --resume.
"""
from __future__ import annotations
import argparse, json, os, subprocess, sys, time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def run_logged(cmd, log_path, verbose=True):
    t0 = time.time()
    with open(log_path, "w", encoding="utf-8", errors="replace") as lf:
        p = subprocess.run([PY] + cmd, cwd=str(HERE), stdout=lf, stderr=subprocess.STDOUT, env=ENV)
    dt = time.time() - t0
    if verbose:
        print("  [%s] %s -> exit %d in %.1fs (log %s)" % (now(), " ".join(cmd[:2]), p.returncode, dt, log_path.name), flush=True)
    if p.returncode != 0:
        tail = ""
        try:
            tail = "\n".join(Path(log_path).read_text(encoding="utf-8", errors="replace").splitlines()[-25:])
        except Exception:
            pass
        raise RuntimeError("step failed: %s\n--- tail of log ---\n%s" % (" ".join(cmd), tail))
    return dt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", required=True, help="page range/list e.g. 16-20 or 16,17,18")
    ap.add_argument("--name", default=None, help="batch name (default from pages: p<first>-<last>)")
    ap.add_argument("--out-dir", default=None, help="batch output dir; default batches/<name>")
    ap.add_argument("--resume", action="store_true", help="skip stages whose output files already exist")
    ap.add_argument("--from-stage", default="render", choices=["render", "lines", "entries", "structure", "tokens", "trim", "probe", "decode", "headwords", "assemble", "qa"])
    ap.add_argument("--to-stage", default="qa", choices=["render", "lines", "entries", "structure", "tokens", "trim", "probe", "decode", "headwords", "assemble", "qa"])
    ap.add_argument("--headwords-prefix", default=None)
    ap.add_argument("--no-overlay", action="store_true", help="skip token overlay images (faster)")
    a = ap.parse_args()
    pages = a.pages.replace(" ", "")
    if a.name is None:
        parts = pages.split(",")
        a.name = ("p" + parts[0].split("-")[0] + "-" + parts[-1].split("-")[-1]) if parts else "batch"
    out_dir = (Path(a.out_dir) if a.out_dir else HERE / "batches" / a.name)
    if not out_dir.is_absolute():
        out_dir = (HERE / out_dir).resolve()
    out_dir = out_dir.resolve()
    tag = out_dir.name.replace(" ", "_")
    hw_prefix = a.headwords_prefix or ("bh_" + tag)
    out_dir.mkdir(parents=True, exist_ok=True)
    logs = out_dir / "logs"; logs.mkdir(exist_ok=True)
    mf_path = out_dir / "manifest.json"
    mf = {"batch": a.name, "pages": pages, "out_dir": str(out_dir), "headwords_prefix": hw_prefix,
          "created": now(), "updated": now(), "stages": {}}
    if mf_path.exists():
        try:
            old = json.load(open(mf_path, encoding="utf-8"))
            if old.get("pages") == pages and old.get("out_dir") == str(out_dir):
                mf["stages"] = old.get("stages", {}); mf["created"] = old.get("created", mf["created"])
        except Exception:
            pass

    lines_cache = out_dir / "_prose_lines_ocr6.json"
    entries = out_dir / "prose_entries_summary.json"
    structure = out_dir / "prose_headline_structure.json"
    tokens = out_dir / "prose_headline_tokens.json"
    trim = out_dir / "prose_tail_trim.json"
    probe = out_dir / "probe_ipa_round6.json"
    ipa = out_dir / "prose_ipa_tokens_round6.json"
    ipa_csv = out_dir / "prose_ipa_tokens_round6.csv"
    draft_prefix = tag + "_draft"
    hw_out_root = Path(os.environ.get("DICTOCR_HEADWORD_OUT") or (HERE / "output"))
    hw_prefix_dir_file = hw_out_root / (hw_prefix + ".json")
    hw_prefix_csv = hw_out_root / (hw_prefix + ".csv")

    # Build ordered stage specs: name, expected output files, command builder
    def page_list(pstr):
        out = []
        for part in pstr.split(","):
            if "-" in part:
                x, y = part.split("-", 1); out.extend(range(int(x), int(y) + 1))
            elif part:
                out.append(int(part))
        return out
    plist = page_list(pages)

    # expected pages rendered: check each
    stage_specs = []
    pages_root = Path(os.environ.get("DICTOCR_PAGES_DIR") or (HERE.parent / "pages"))
    stage_specs.append(("render", [pages_root / ("pdf%d_printed%d.png" % (n + 47, n)) for n in plist],
                        ["render_prose_pages.py", "--pages", pages]))
    stage_specs.append(("lines", [lines_cache],
                        ["probe_prose_lines_ocr.py", "--pages", pages, "--out", str(lines_cache)]))
    stage_specs.append(("entries", [entries, entries.with_suffix(".csv")],
                        ["prose_entries.py", "--pages", pages, "--lines-cache", str(lines_cache), "--out-dir", str(out_dir), "--entries-subdir", "entries"]))
    stage_specs.append(("structure", [structure],
                        ["prose_structure.py", "--pages", pages, "--summary", str(entries), "--lines-cache", str(lines_cache), "--out-dir", str(out_dir)]))
    tok_cmd = ["prose_headline_tokens.py", "--pages", pages, "--summary", str(entries), "--lines-cache", str(lines_cache), "--structure", str(structure), "--out-dir", str(out_dir)]
    if not a.no_overlay:
        tok_cmd.append("--overlay")
    stage_specs.append(("tokens", [tokens, tokens.with_suffix(".csv")], tok_cmd))
    stage_specs.append(("trim", [trim],
                        ["prose_tail_trim.py", "--tokens", str(tokens), "--entries", str(entries), "--out", str(trim), "--debug-out", str(out_dir / "_prose_tail_trim_debug.json"), "--image-out", str(out_dir / "prose_tail_trim_before_after.png")]))
    stage_specs.append(("probe", [probe],
                        ["probe_prose_ipa_ocr6_round6.py", "--tokens", str(tokens), "--trim", str(trim), "--entries", str(entries), "--out", str(probe)]))
    stage_specs.append(("decode", [ipa, ipa_csv],
                        ["run_prose_ipa_round6.py", "--tokens", str(tokens), "--trim", str(trim), "--probe", str(probe), "--entries", str(entries), "--csv-out", str(ipa_csv), "--json-out", str(ipa)]))
    stage_specs.append(("headwords", [hw_prefix_dir_file, hw_prefix_csv],
                        ["prose_headwords.py", "--summary", str(entries), "--bounds", str(tokens), "--pages", ",".join(str(x) for x in plist), "--prefix", hw_prefix, "--quiet"]))
    stage_specs.append(("assemble", [out_dir / (draft_prefix + ".csv"), out_dir / (draft_prefix + ".json")],
                        ["assemble_prose_fields.py", "--summary", str(entries), "--tokens", str(tokens), "--trim", str(trim), "--ipa", str(ipa), "--headwords", str(hw_prefix_dir_file), "--pages", pages, "--prefix", draft_prefix, "--out-dir", str(out_dir)]))
    stage_specs.append(("qa", [out_dir / (draft_prefix + "_qa_summary.json"), out_dir / (draft_prefix + "_qa_summary.md")],
                        ["prose_qa_summary.py", "--draft-json", str(out_dir / (draft_prefix + ".json")), "--tokens", str(tokens), "--ipa", str(ipa), "--headwords", str(hw_prefix_dir_file), "--trim", str(trim), "--out-dir", str(out_dir), "--prefix", draft_prefix + "_qa"]))

    order = [s[0] for s in stage_specs]
    i0, i1 = order.index(a.from_stage), order.index(a.to_stage)
    print("batch", a.name, "pages", pages, "out", out_dir, "headwords prefix", hw_prefix, "stages", order[i0:i1 + 1], flush=True)
    for stage, expected, cmd in stage_specs[i0:i1 + 1]:
        present = all(Path(x).exists() and Path(x).stat().st_size > 0 for x in expected)
        if a.resume and present and mf["stages"].get(stage, {}).get("status") == "ok":
            print("[%s] skip %s (already ok)" % (now(), stage), flush=True); continue
        if stage == "render" and present:
            print("[%s] skip render (all %d page renders exist)" % (now(), len(plist)), flush=True)
            mf["stages"]["render"] = {"status": "ok", "skipped_existing": True, "finished": now()}
            mf["updated"] = now(); json.dump(mf, open(mf_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            continue
        log_path = logs / ("%02d_%s.log" % (order.index(stage) + 1, stage))
        print("[%s] start %s" % (now(), stage), flush=True)
        mf["stages"][stage] = {"status": "running", "started": now(), "cmd": " ".join(cmd), "log": str(log_path)}
        mf["updated"] = now(); json.dump(mf, open(mf_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        try:
            dt = run_logged(cmd, log_path)
        except Exception as e:
            mf["stages"][stage].update(status="failed", finished=now(), error=str(e)[:2000])
            mf["updated"] = now(); json.dump(mf, open(mf_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print("[%s] FAILED at %s: %s" % (now(), stage, str(e)[:800]), flush=True)
            raise SystemExit(2)
        missing = [str(x) for x in expected if not (Path(x).exists() and Path(x).stat().st_size > 0)]
        if missing:
            mf["stages"][stage].update(status="failed", finished=now(), error="missing outputs: %s" % missing[:5])
            mf["updated"] = now(); json.dump(mf, open(mf_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print("[%s] FAILED %s: missing outputs %s" % (now(), stage, missing[:5]), flush=True)
            raise SystemExit(2)
        mf["stages"][stage].update(status="ok", finished=now(), seconds=round(dt, 1))
        mf["updated"] = now(); json.dump(mf, open(mf_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    mf["finished"] = now(); mf["updated"] = now(); json.dump(mf, open(mf_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("[%s] done. draft -> %s" % (now(), out_dir / (draft_prefix + ".csv")), flush=True)


if __name__ == "__main__":
    main()
