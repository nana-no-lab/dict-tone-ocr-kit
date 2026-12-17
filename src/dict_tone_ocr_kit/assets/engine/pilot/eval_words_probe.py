# -*- coding: utf-8 -*-
"""Compare probe OCR candidates against independent visual reading of body5 word boxes."""
import json, re
from collections import Counter
from layout_lib import HERE

# Independent hand-read from body5 only (word_sheet_1..4, uncertain_a/b, char zooms).
GOLD = {
 1:"打河", 2:"打荷", 3:"打荷包", 4:"打思肔", 5:"打斧頭", 6:"打鼓趁興", 7:"打鼓邊", 8:"打預",
 9:"打敗仗", 10:"打大翻", 11:"打齋", 12:"打晒色", 13:"打低", 14:"打仔", 15:"打雞",
 16:"打地氣", 17:"打理", 18:"打戲釘", 19:"打背語", 20:"打包踭", 21:"打飽□", 22:"打交",
 23:"打交叉", 24:"打抽", 25:"打武仔", 26:"打倒椗", 27:"打尿震", 28:"打對臺", 29:"打探",
}
# Rows whose rare/variant glyph identity is itself not fully certain from pixels
UNCERTAIN = {4, 11, 26}

def norm(s):
    return re.sub(r"[^\u4e00-\u9fff□]", "", s)

rows = json.load(open(HERE / "debug" / "_probe_words2.json", encoding="utf-8"))
print("no gold          | plain s3 / s4 / s5 / s6 | allow s4")
for tag in ("plain", "allow"):
    for s in (3, 4, 5, 6):
        ok = 0; ok_strict = 0; total = 0
        for r in rows:
            if r["no"] in UNCERTAIN:
                continue
            pred = norm(r["%s_s%d" % (tag, s)][0])
            total += 1
            ok += (pred == GOLD[r["no"]])
        print("%s s%d exact(non-uncertain %d): %d/%d" % (tag, s, total, ok, total))
# majority vote plain
ok = 0; total = 0
print("\nvote details (plain):")
for r in rows:
    no = r["no"]
    preds = [norm(r["plain_s%d" % s][0]) for s in (3, 4, 5, 6)]
    confs = [r["plain_s%d" % s][1] for s in (3, 4, 5, 6)]
    c = Counter(preds)
    top, n = c.most_common(1)[0]
    vote_conf = sum(cf for p, cf in zip(preds, confs) if p == top) / n
    agree = n / len(preds)
    isok = (top == GOLD[no])
    if no not in UNCERTAIN:
        total += 1; ok += isok
    print("%02d %s %s | %s | vote=%s conf=%.2f agree=%.2f %s" % (no, GOLD[no], "U" if no in UNCERTAIN else " ", " / ".join(f"{p}({c:.2f})" for p, c in zip(preds, confs)), top, vote_conf, agree, "OK" if isok else "ERR"))
print("vote exact(non-uncertain): %d/%d" % (ok, total))
