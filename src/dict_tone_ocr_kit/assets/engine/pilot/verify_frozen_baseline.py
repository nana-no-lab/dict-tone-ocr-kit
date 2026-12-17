# -*- coding: utf-8 -*-
"""P0 guard: verify frozen pages8-11 outputs / renders / ToneGlyph weights against the 2026-12-17 baseline.

Usage: python verify_frozen_baseline.py [--json]
Exit code 1 if any protected file differs or is missing.
"""
import argparse, hashlib, json
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE / "debug" / "REGRESSION_baseline_20261217.json"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", default=str(BASE))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    base = json.load(open(a.baseline, encoding="utf-8"))
    changed = []; missing = []
    for it in base["files"]:
        p = ROOT / it["path"]
        if not p.exists():
            missing.append(it["path"]); continue
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        if h != it["sha256"]:
            changed.append({"path": it["path"], "baseline": it["sha256"][:16], "now": h[:16], "size": p.stat().st_size})
    result = {"checked": len(base["files"]), "ok": not changed and not missing, "changed": changed, "missing": missing}
    if a.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        print("checked", len(base["files"]), "protected files;", "OK (all identical)" if result["ok"] else "DIFFERENCES FOUND")
        for x in changed: print("  CHANGED", x["path"], "baseline", x["baseline"], "now", x["now"], "size", x["size"])
        for x in missing: print("  MISSING", x)
    raise SystemExit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
