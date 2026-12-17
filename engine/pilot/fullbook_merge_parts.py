# -*- coding: utf-8 -*-
"""Merge full-book parallel part outputs into whole-range files.

Usage:
  python fullbook_merge_parts.py lines --parts batches/fullbook/_parts --out batches/fullbook/_prose_lines_ocr6.json
  python fullbook_merge_parts.py downstream --chunks batches/fullbook/_chunks --out-dir batches/fullbook --head-prefix bh_fullbook
"""
from __future__ import annotations
import argparse, glob, json, os, sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent

def load(p):
    return json.load(open(p, encoding="utf-8"))

def dump(obj, p):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    json.dump(obj, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

def merge_lines(a):
    out = {}; errors = {}; files = sorted(glob.glob(os.path.join(a.parts, "lines_*.json")))
    files = [f for f in files if not f.endswith(".errors.json")]
    if not files:
        raise SystemExit("no part line caches")
    for f in files:
        d = load(f)
        for k, v in d.items():
            if k in out:
                raise SystemExit("duplicate page %s in %s" % (k, f))
            out[k] = v
        ef = Path(f).with_suffix(".errors.json")
        if ef.exists():
            e = load(ef)
            if e.get("failed_pages"):
                errors[os.path.basename(f)] = e["failed_pages"]
    pages = sorted(int(k) for k in out)
    want = list(range(a.first, a.last + 1))
    missing = sorted(set(want) - set(pages)); extra = sorted(set(pages) - set(want))
    print("merged line parts=%d pages=%d range=%s..%s missing=%s extra=%s errors=%s" % (
        len(files), len(pages), pages[0] if pages else None, pages[-1] if pages else None, missing, extra, errors), flush=True)
    low = []
    for k in sorted(out, key=int):
        v = out[k]; L = len(v["lines"]["L"]); R = len(v["lines"]["R"])
        if L + R < 20:
            low.append((int(k), L, R, v["cols"]))
    print("low-line pages (<20 lines):", low, flush=True)
    if a.allow_missing:
        bad = extra
    else:
        bad = missing or extra
    if bad:
        raise SystemExit("page coverage mismatch: missing=%s extra=%s" % (missing, extra))
    dump(out, a.out)
    if a.audit_json:
        dump({"parts": files, "pages": len(pages), "missing": missing, "extra": extra, "part_errors": errors,
              "low_line_pages": low}, a.audit_json)
    print("wrote", a.out, flush=True)

def merge_downstream(a):
    chunks = sorted(glob.glob(os.path.join(a.chunks, "c*")), key=lambda x: int(os.path.basename(x)[1:]))
    if not chunks:
        raise SystemExit("no chunks")
    tok0 = load(os.path.join(chunks[0], "prose_headline_tokens.json"))
    tokens = {"policy": tok0.get("policy", {}), "pages": {}, "bounds": [], "tokens": []}
    trim = {"policy": {}, "tokens": []}
    ipa = []; head = []
    per_chunk = []
    for c in chunks:
        name = os.path.basename(c)
        t = load(os.path.join(c, "prose_headline_tokens.json"))
        tokens["pages"].update(t.get("pages", {}))
        tokens["bounds"].extend(t["bounds"]); tokens["tokens"].extend(t["tokens"])
        tr = load(os.path.join(c, "prose_tail_trim.json"))
        if not trim["policy"]:
            trim["policy"] = tr.get("policy", {})
        trim["tokens"].extend(tr["tokens"])
        ip = load(os.path.join(c, "prose_ipa_tokens_round6.json")); ipa.extend(ip)
        hp = a.head_out_dir / (a.head_prefix + "_" + name + ".json")
        h = load(hp); head.extend(h)
        per_chunk.append({"chunk": name, "pages": sorted(int(k) for k in t.get("pages", {})),
                          "bounds": len(t["bounds"]), "tokens": len(t["tokens"]), "trim": len(tr["tokens"]),
                          "ipa": len(ip), "headwords": len(h)})
        print("merged", name, per_chunk[-1], flush=True)
    # sanity: unique entry ids and token keys
    tok_keys = [(x["no"], int(x["tok"])) for x in tokens["tokens"]]
    ipa_keys = [(x["entry_id"], int(x["tok"])) for x in ipa]
    bound_ids = [x["entry_id"] for x in tokens["bounds"]]
    hids = [x["entry_id"] for x in head]
    print("totals entries=%d tokens=%d ipa=%d headwords=%d trim_tokens=%d" % (
        len(tokens["bounds"]), len(tokens["tokens"]), len(ipa), len(head), len(trim["tokens"])), flush=True)
    for name, vals in [("bounds", bound_ids), ("headwords", hids)]:
        dup = [k for k, n in Counter(vals).items() if n > 1]
        if dup:
            raise SystemExit("duplicate %s ids: %s" % (name, dup[:10]))
    for name, vals in [("tokens", tok_keys), ("ipa", ipa_keys)]:
        dup = [k for k, n in Counter(vals).items() if n > 1]
        if dup:
            raise SystemExit("duplicate %s keys: %s" % (name, dup[:10]))
    if not set(bound_ids) == set(hids):
        raise SystemExit("bounds/headwords entry mismatch: %d vs %d" % (len(set(bound_ids) & set(hids)), len(bound_ids)))
    dump(tokens, a.out_dir / "prose_headline_tokens.json")
    dump(trim, a.out_dir / "prose_tail_trim.json")
    dump(ipa, a.out_dir / "prose_ipa_tokens_round6.json")
    dump(head, a.head_out_dir / (a.head_prefix + ".json"))
    dump({"chunks": per_chunk, "entries": len(bound_ids), "tokens": len(tok_keys), "ipa": len(ipa), "headwords": len(head)}, a.out_dir / "_merged_downstream_manifest.json")
    print("done", flush=True)

def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    l = sub.add_parser("lines")
    l.add_argument("--parts", required=True); l.add_argument("--out", required=True)
    l.add_argument("--audit-json", default=None); l.add_argument("--first", type=int, default=8); l.add_argument("--last", type=int, default=506)
    l.add_argument("--allow-missing", action="store_true")
    d = sub.add_parser("downstream")
    d.add_argument("--chunks", required=True); d.add_argument("--out-dir", required=True)
    d.add_argument("--head-out-dir", default=str(HERE / "output")); d.add_argument("--head-prefix", default="bh_fullbook")
    a = ap.parse_args()
    if a.cmd == "lines":
        merge_lines(a)
    else:
        a.out_dir = Path(a.out_dir); a.head_out_dir = Path(a.head_out_dir); merge_downstream(a)

if __name__ == "__main__":
    main()
