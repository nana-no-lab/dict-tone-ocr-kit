# -*- coding: utf-8 -*-
"""Run downstream stages for one page chunk of the full book (structure->tokens->trim->probe->decode->headwords).
Entries must already have been built for the WHOLE range (cross-page continuation).
Usage: python fullbook_chunk_pipeline.py --name c1 --first 8 --last 90 [--resume]
"""
from __future__ import annotations
import argparse, os, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / "batches" / "fullbook"
SUM = ROOT / "prose_entries_summary.json"
LINES = ROOT / "_prose_lines_ocr6.json"
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True); ap.add_argument("--first", type=int, required=True); ap.add_argument("--last", type=int, required=True)
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    cdir = ROOT / "_chunks" / a.name; cdir.mkdir(parents=True, exist_ok=True)
    logdir = ROOT / "logs"; logdir.mkdir(parents=True, exist_ok=True)
    tokens = cdir / "prose_headline_tokens.json"; trim = cdir / "prose_tail_trim.json"; probe = cdir / "probe_ipa_round6.json"; ipa = cdir / "prose_ipa_tokens_round6.json"
    pages = "%d-%d" % (a.first, a.last)
    def run(label, cmd, outputs):
        if a.resume and all(Path(x).exists() and Path(x).stat().st_size > 0 for x in outputs):
            print("[%s] %s skip (exists)" % (a.name, label), flush=True); return
        t0 = time.time(); print("[%s] start %s" % (a.name, label), flush=True)
        with open(logdir / ("chunk_%s_%s.log" % (a.name, label)), "ab") as lf:
            lf.write(("\n===== %s %s =====\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), label)).encode("utf-8"))
            lf.flush()
            rc = subprocess.run([sys.executable] + cmd, cwd=str(HERE), stdout=lf, stderr=subprocess.STDOUT, env=ENV).returncode
        print("[%s] %s exit=%d %.1fs" % (a.name, label, rc, time.time() - t0), flush=True)
        if rc != 0:
            raise SystemExit("chunk %s stage %s failed rc=%d" % (a.name, label, rc))
    run("structure", ["prose_structure.py", "--pages", pages, "--summary", str(SUM), "--lines-cache", str(LINES), "--out-dir", str(cdir)],
        [cdir / "prose_headline_structure.json", cdir / "prose_headline_structure.csv"])
    run("tokens", ["prose_headline_tokens.py", "--pages", pages, "--summary", str(SUM), "--lines-cache", str(LINES), "--structure", str(cdir / "prose_headline_structure.json"), "--out-dir", str(cdir)],
        [tokens, cdir / "prose_headline_tokens.csv"])
    run("trim", ["prose_tail_trim.py", "--tokens", str(tokens), "--entries", str(SUM), "--out", str(trim), "--debug-out", str(cdir / "_trim_debug.json"), "--image-out", str(cdir / "trim_before_after.png")],
        [trim])
    run("probe", ["probe_prose_ipa_ocr6_round6.py", "--tokens", str(tokens), "--trim", str(trim), "--entries", str(SUM), "--out", str(probe)],
        [probe])
    run("decode", ["run_prose_ipa_round6.py", "--tokens", str(tokens), "--trim", str(trim), "--probe", str(probe), "--entries", str(SUM), "--csv-out", str(cdir / "prose_ipa_tokens_round6.csv"), "--json-out", str(ipa)],
        [ipa, cdir / "prose_ipa_tokens_round6.csv"])
    hwprefix = "bh_fullbook_" + a.name
    hwout = HERE / "output" / (hwprefix + ".json")
    holds = HERE / "output" / "prose_headwords_visual_holds.json"
    hwcmd = ["prose_headwords.py", "--summary", str(SUM), "--bounds", str(tokens), "--pages", pages, "--prefix", hwprefix, "--quiet"]
    if holds.exists():
        hwcmd += ["--holds", str(holds)]
    run("headwords", hwcmd, [hwout])
    print("[%s] ALL DONE" % a.name, flush=True)

if __name__ == "__main__":
    main()
