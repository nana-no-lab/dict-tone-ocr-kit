# -*- coding: utf-8 -*-
"""Integrate the v2 token-recovery fallback into the merged full-book outputs.

Only the tested-recovered entries (tiny-IPA fallback + leading-noise/widened-bracket recovery)
are replaced; all other tokens are identical to the previous outputs (verified by the lead).
Original merged files are backed up under batches/fullbook/_pre_recovery_v2/.
"""
from __future__ import annotations
import json
import shutil
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
FB = HERE / "batches/fullbook"
OUTS = [HERE / "debug/_recover_test_v2", HERE / "debug/_recover_test3", HERE / "debug/_recover_test4"]


def load(p):
    return json.load(open(p, encoding="utf-8"))


def dump(o, p):
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False)


def main():
    bak = FB / "_pre_recovery_v2"
    bak.mkdir(exist_ok=True)
    names = ["prose_headline_tokens.json", "prose_tail_trim.json", "prose_ipa_tokens_round6.json"]
    for n in names:
        if not (bak / n).exists():
            shutil.copy2(FB / n, bak / n)

    tokj = load(FB / "prose_headline_tokens.json")
    trimj = load(FB / "prose_tail_trim.json")
    ipaj = load(FB / "prose_ipa_tokens_round6.json")
    oldtok = {(x["no"], int(x["tok"])) for x in tokj["tokens"]}
    oldbound = {b["entry_id"]: b for b in tokj["bounds"]}
    # Targets: entries that previously had no tokens (all 32). The two remaining parse-error
    # entries are absent from the recovery outputs and stay untouched/pending.
    rec_ids = set(b["entry_id"] for b in tokj["bounds"]) - set(x["no"] for x in tokj["tokens"])
    new_tok, new_trim, new_ipa, new_bound = {}, {}, {}, {}
    for d in OUTS:
        tj = load(d / "prose_headline_tokens.json")
        tr = load(d / "prose_tail_trim.json")
        ip = load(d / "prose_ipa_tokens_round6.json")
        for b in tj["bounds"]:
            if b["entry_id"] in rec_ids:
                new_bound[b["entry_id"]] = b
        for t in tj["tokens"]:
            if t["no"] in rec_ids:
                new_tok[(t["no"], int(t["tok"]))] = t
        for t in tr["tokens"]:
            if t["entry_id"] in rec_ids:
                new_trim[(t["entry_id"], int(t["tok"]))] = t
        for r in ip:
            if r["entry_id"] in rec_ids:
                new_ipa[(r["entry_id"], int(r["tok"]))] = r
    assert len(new_bound) == len(rec_ids), (len(new_bound), len(rec_ids))
    assert set(new_tok) == set(new_trim) == set(new_ipa), (len(new_tok), len(new_trim), len(new_ipa))
    assert not (set(new_tok) & oldtok)

    # tokens / bounds
    tokj["bounds"] = [new_bound.get(b["entry_id"], b) for b in tokj["bounds"]]
    tokj["tokens"] = [t for t in tokj["tokens"] if t["no"] not in rec_ids] + sorted(new_tok.values(), key=lambda x: (x["page"], x["no"], int(x["tok"])))
    affected_pages = sorted(set(int(b["page"]) for b in new_bound.values()))
    for pg in affected_pages:
        tokj["pages"][str(pg)] = dict(Counter(t["tone_status"] for t in tokj["tokens"] if int(t["page"]) == pg))

    # trim
    trimj["tokens"] = [t for t in trimj["tokens"] if t["entry_id"] not in rec_ids] + sorted(new_trim.values(), key=lambda x: (int(x["printed_page"]), x["entry_id"], int(x["tok"])))

    # ipa
    ipaj = [r for r in ipaj if r["entry_id"] not in rec_ids] + sorted(new_ipa.values(), key=lambda x: (int(r_page(x)), x["entry_id"], int(x["tok"])))
    dump(tokj, FB / "prose_headline_tokens.json")
    dump(trimj, FB / "prose_tail_trim.json")
    dump(ipaj, FB / "prose_ipa_tokens_round6.json")
    summary = {"recovered_entries": len(rec_ids & set(new_bound)), "remaining_zero_token": sorted(rec_ids - set(new_bound)),
               "new_tokens": len(new_tok), "old_tokens": len(oldtok), "total_tokens": len(tokj["tokens"]),
               "ipa_rows": len(ipaj), "trim_rows": len(trimj["tokens"]),
               "bounds_with_fallback": sorted(e for e in new_bound if new_bound[e].get("ipa_fallback")),
               "boundary_nonpositive_recovered": [e for e in new_bound if oldbound[e]["parse_status"] != "ok" and new_bound[e]["parse_status"] == "ok"]}
    dump(summary, FB / "_recovery_v2_manifest.json")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


def r_page(r):
    return r.get("page") or r.get("printed_page") or int(r["entry_id"].split("_")[0][1:])


if __name__ == "__main__":
    main()
