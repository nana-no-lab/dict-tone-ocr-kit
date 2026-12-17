# -*- coding: utf-8 -*-
"""示例词典正文第5页 · 脚本化词条级 OCR 原型（单页闭环）

Input : 独立词条试核/pages/body5.png (only this page render) + ToneGlyph library + cv2/PIL + local PP-OCRv6 (RapidOCR)
Output: 独立词条试核/pilot/output/ 下 CSV / JSON / 标注图 / 逐条复核卡

Rules honoured:
  * no old OCR / old v1/v2 tables / old outputs are read;
  * compound tone clusters are kept together, joined by '-', e.g. 21-35;
  * every uncertain item carries an explicit status instead of being silently confirmed.
  * USER POLICY (round3): 词语中文保留原书印刷繁体/异体原形，不做规范化转写，不生成简体列。
    OCR候选原样写入；置信不足只标记待核/拒识，不因繁简差异改字或扣成错字。
"""
from __future__ import annotations
import base64
import csv
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "ToneGlyph"))
sys.path.insert(0, str(HERE))
from layout_lib import load_page, detect_heads, clean_body, find_bands, INK_T, HERE as LAY_HERE  # noqa: E402
from reading_labels import VISUAL_WORD, VISUAL_WORD_UNCERTAIN, VISUAL_BASE, USER_CONFIRMED, USER_CONFIRMED_TONES  # noqa: E402

CHINESE_POLICY = "保留原书印刷繁体/异体原形；不生成规范化简体列；OCR置信不足仅标待核/拒识，不因繁简改字"
from template_lib import ink_patch, match, save_template_bank, PATCH_W, PATCH_H  # noqa: E402
from toneglyph import ToneGlyph  # noqa: E402

OUT = HERE / "output"
REVIEW = OUT / "review"
TEMPLATES = OUT / "templates"
for d in (OUT, REVIEW, TEMPLATES):
    d.mkdir(parents=True, exist_ok=True)

PAGE_PRINTED = 5          # rendered body5 = printed page 5 (header read back below)
INK_T = INK_T
GAP_SPLIT = 12            # x-projection gaps >=12 px delimit IPA syllable tokens
TONE_MIN_CONF = 0.90
TONE_AREA_RANGE = (40, 90)
TONE_DENSITY_MAX = 0.55
FONT_PATH = r"C:\Windows\Fonts\msyh.ttc"
LATIN_FONT_PATH = r"C:\Windows\Fonts\segoeui.ttf"  # covers IPA ɐ ɔ œ ŋ


# ----------------------------------------------------------------------------- IPA tokenization
def tokenize(im, a, b, x0, x1, gap_split=GAP_SPLIT):
    ink = (im[a:b + 1, x0:x1] < INK_T)
    col = ink.any(axis=0)
    xs = np.where(col)[0]
    runs = []
    for x in xs:
        if runs and x <= runs[-1][1] + 1:
            runs[-1][1] = x
        else:
            runs.append([int(x), int(x)])
    toks = []
    for u, v in runs:
        if toks and (u - toks[-1][1] - 1) < gap_split:
            toks[-1][1] = v
        else:
            toks.append([u, v])
    return [(int(x0 + u), int(x0 + v)) for u, v in toks]


def is_tone_atom(c, pr):
    x, y, w, h, a = c
    dens = a / float(w * h)
    return (pr.label != "噪声" and pr.confidence >= TONE_MIN_CONF
            and TONE_AREA_RANGE[0] <= a <= TONE_AREA_RANGE[1]
            and 10 <= w <= 14 and 12 <= h <= 16 and dens <= TONE_DENSITY_MAX)


# ----------------------------------------------------------------------------- artwork helpers
def pil_font(size):
    return ImageFont.truetype(FONT_PATH, size)


def draw_mixed_text(draw, xy, text, size, fill):
    """Draw CJK with Microsoft YaHei and Latin/IPA with Segoe UI so ɐ/ɔ etc. never become tofu."""
    f_cn = ImageFont.truetype(FONT_PATH, size)
    f_ip = ImageFont.truetype(LATIN_FONT_PATH, size)
    x, y = xy
    for ch in text:
        use_cn = (ord(ch) >= 0x2E80) or ch == "□"
        f = f_cn if use_cn else f_ip
        draw.text((x, y), ch, fill=fill, font=f)
        x += draw.textlength(ch, font=f)


def draw_annotated_page(im, heads, records_by_no, path):
    """Full page with detected boxes, token tones and entry numbers (1.5x)."""
    S = 1.5
    canvas = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    canvas = cv2.resize(canvas, None, fx=S, fy=S, interpolation=cv2.INTER_CUBIC)

    def rect(x0, y0, x1, y1, color, thick=1):
        cv2.rectangle(canvas, (int(round(x0 * S)), int(round(y0 * S))), (int(round(x1 * S)), int(round(y1 * S))), color, thick)

    # legend in top margin
    font = pil_font(20)
    pil = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB))
    d = ImageDraw.Draw(pil)
    d.text((20, 14), "词目框(绿)  IPA区(蓝)  调符框(红=调值)  编号=词条序号", fill=(20, 20, 20), font=font)
    canvas = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
    for r in heads:
        rec = records_by_no[r["no"]]
        wx0, wy0, wx1, wy1 = r["word_box"]
        rect(wx0, wy0, wx1, wy1, (0, 150, 0), 2)
        rect(r["ipa_region"][0], r["y0"], max(r["ipa_region"][0] + 1, r["def_x"] - 2), r["y1"], (210, 90, 0), 1)
        # entry number in outer margin
        cv2.putText(canvas, "%02d" % r["no"], (int((wx0 - 38) * S), int((r["y0"] + 22) * S)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 0, 200), 1, cv2.LINE_AA)
        for tok in rec["tokens"]:
            for t in tok["tone_atoms"]:
                rect(t["x"] - 1, t["y"] - 1, t["x"] + t["w"], t["y"] + t["h"], (0, 0, 230), 1)
                # label above atom
                tx = int((t["x"] - 1) * S)
                ty = int((t["y"] - 3) * S)
                cv2.putText(canvas, t["label"], (tx, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (0, 0, 220), 1, cv2.LINE_AA)
    cv2.imencode(".png", canvas)[1].tofile(str(path))


def draw_review_card(im, r, rec, path):
    """One readable review card per entry: header text + 2x crop with boxes."""
    S = 2.0
    a, b = r["y0"], r["y1"]
    x0 = max(0, r["word_box"][0] - 6)
    x1 = min(im.shape[1], max(r["def_x"] + 110, r["ipa_region"][1] + 40))
    crop = im[a - 4:b + 5, x0:x1]
    up = cv2.resize(crop, None, fx=S, fy=S, interpolation=cv2.INTER_CUBIC)
    up_bgr = cv2.cvtColor(up, cv2.COLOR_GRAY2BGR)

    def rect(xa, ya, xb, yb, color, thick=2):
        cv2.rectangle(up_bgr, (int(round((xa - x0) * S)), int(round((ya - (a - 4)) * S))),
                      (int(round((xb - x0) * S)), int(round((yb - (a - 4)) * S))), color, thick)

    wx0, wy0, wx1, wy1 = r["word_box"]
    rect(wx0, wy0 - 1, wx1, wy1, (0, 140, 0), 2)
    rect(r["ipa_region"][0], a, r["def_x"] - 2, b, (210, 90, 0), 1)
    for tok in rec["tokens"]:
        for t in tok["tone_atoms"]:
            rect(t["x"] - 1, t["y"] - 1, t["x"] + t["w"], t["y"] + t["h"], (0, 0, 230), 2)
            cv2.putText(up_bgr, t["label"], (int(round((t["x"] - 2 - x0) * S)), int(round((t["y"] - 4 - (a - 4)) * S))),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 0, 220), 1, cv2.LINE_AA)
    W = max(1200, up_bgr.shape[1] + 24)
    H = 52 + up_bgr.shape[0] + 18
    canvas = np.full((H, W, 3), 255, np.uint8)
    canvas[48:48 + up_bgr.shape[0], 12:12 + up_bgr.shape[1]] = up_bgr
    rgb = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB))
    d = ImageDraw.Draw(rgb)
    font = pil_font(25)
    ok_word = rec["word_status"] in ("用户确权", "自动通过")
    ok_ipa = rec["ipa_status"] in ("用户确权", "自动通过")
    title = "%02d  词目OCR: %s【%s】   IPA: %s【%s】" % (r["no"], rec["word"], rec["word_status"], rec["ipa"], rec["ipa_status"])
    draw_mixed_text(d, (14, 9), title, 25, (20, 20, 20) if (ok_word and ok_ipa) else (190, 70, 0))
    rgb.save(path)


# ----------------------------------------------------------------------------- main
def main():
    t_all = time.time()
    OUT.mkdir(exist_ok=True)
    print("[1/6] layout ...", flush=True)
    im = load_page()
    H, W = im.shape
    heads, bands = detect_heads(im)
    n_tokens_total = 0
    print("  detected head lines:", len(heads), "(L=%d, R=%d)" % (sum(r["col"] == "L" for r in heads), sum(r["col"] == "R" for r in heads)))

    tg = ToneGlyph()
    print("[2/6] ToneGlyph loaded:", tg)

    # --- tone + token structures
    print("[3/6] IPA tokenization + tone atoms ...", flush=True)
    records_by_no = {}
    all_tokens = []
    for r in heads:
        a, b = r["y0"], r["y1"]
        x0, x1 = r["ipa_region"]
        toks = tokenize(im, a, b, x0, x1)
        cs = [c for c in r["comps"] if x0 - 2 <= c[0] < x1]
        rtoks = []
        for ti, (tx0, tx1) in enumerate(toks):
            tcs = [c for c in cs if tx0 - 1 <= c[0] + c[2] / 2 <= tx1 + 1]
            preds = []
            for c in tcs:
                cx, cy, cw, ch, ca = c
                pr = tg.predict_crops([Image.fromarray(im[cy:cy + ch, cx:cx + cw], "L")])[0]
                preds.append(pr)
            # right-to-left contiguous tone atoms
            tone_atoms = []
            for c, pr in zip(reversed(tcs), reversed(preds)):
                if is_tone_atom(c, pr):
                    tone_atoms.append((c, pr))
                else:
                    break
            tone_atoms = list(reversed(tone_atoms))
            method = "单独连通域"
            tone_status = "未检出"
            slice_info = None
            if tone_atoms:
                tone_status = "自动通过" if min(p.confidence for _, p in tone_atoms) >= TONE_MIN_CONF else "低置信待核"
                base_x1 = tone_atoms[0][0][0] - 1
            else:
                # case A: low-confidence separate atom
                if tcs:
                    c = tcs[-1]; pr = preds[-1]
                    dens = c[4] / float(c[2] * c[3])
                    if (pr.label != "噪声" and 0.45 <= pr.confidence < 0.90 and 40 <= c[4] <= 90
                            and 9 <= c[2] <= 13 and 9 <= c[3] <= 16 and dens <= 0.6):
                        tone_atoms = [(c, pr)]
                        method = "低置信单原子"
                        tone_status = "低置信待核"
                        base_x1 = c[0] - 1
                    elif c[2] >= 20 and c[4] >= 100:
                        # case B: tone merged with preceding base glyph -> rightmost-k slices
                        votes = []
                        for k in range(9, 15):
                            arr = im[a:b + 1, tx1 - k + 1:tx1 + 1]
                            p = tg.predict_crops([Image.fromarray(arr, "L")])[0]
                            votes.append({"k": k, "label": p.label, "conf": round(float(p.confidence), 4)})
                        labels = [v["label"] for v in votes]
                        good = [v for v in votes if v["label"] != "噪声"]
                        if len(good) == len(votes) and len(set(labels)) == 1 and min(v["conf"] for v in votes) >= 0.90:
                            lab = labels[0]
                            conf = float(np.median([v["conf"] for v in votes]))
                            K = 12
                            c = (tx1 - K + 1, a + 8, K, b - a - 15, int(round(K * (b - a - 15) * 0.42)))
                            # pseudo atom carrying merged component true bbox for review artwork
                            real_c = tcs[-1]
                            tone_atoms = [(real_c, None)]
                            method = "粘连切片一致(k=9..14)"
                            tone_status = "自动通过"
                            slice_info = {"votes": votes, "label": lab, "conf_median": conf, "base_cut_k": K}
                            base_x1 = tx1 - K
                        else:
                            base_x1 = tx1
                    else:
                        base_x1 = tx1
                else:
                    base_x1 = tx1
            # build tone atoms representation
            tlist = []
            if slice_info:
                tlist = [{"x": int(tx1 - 12 + 1), "y": int(tcs[-1][1]), "w": 12, "h": int(tcs[-1][3]),
                          "label": slice_info["label"], "conf": float(slice_info["conf_median"]),
                          "method": "rightmost-k slice k=9..14 all agree", "probs": {}, "votes": slice_info["votes"]}]
                tone_str = slice_info["label"]
                tone_conf = float(min(v["conf"] for v in slice_info["votes"]))
            else:
                for c, pr in tone_atoms:
                    tlist.append({"x": int(c[0]), "y": int(c[1]), "w": int(c[2]), "h": int(c[3]),
                                  "label": pr.label, "conf": float(round(pr.confidence, 4)),
                                  "method": "single connected component",
                                  "probs": {k: round(float(v), 4) for k, v in pr.probabilities.items()}})
                tone_str = "-".join(t["label"] for t in tlist)
                tone_conf = float(min(t["conf"] for t in tlist)) if tlist else 0.0
            # user-confirmed tone reading by actual printed glyph: accepted, not a model error
            if (r["no"], ti + 1) in USER_CONFIRMED_TONES and tone_str == USER_CONFIRMED_TONES[(r["no"], ti + 1)] and tone_status == "低置信待核":
                tone_status = "按原页收录（印刷偏糊）"
            tok = {"no": r["no"], "col": r["col"], "band": r["band"], "tok": ti + 1, "a": int(a), "b": int(b),
                   "tx0": int(tx0), "tx1": int(tx1), "base_x0": int(tx0), "base_x1": int(base_x1),
                   "n_atoms": len(tcs), "tone_atoms": tlist, "tone_str": tone_str, "tone_conf": tone_conf,
                   "tone_status": tone_status, "tone_method": method,
                   "tone_probs": [t["probs"] for t in tlist]}
            rtoks.append(tok); all_tokens.append(tok); n_tokens_total += 1
        records_by_no[r["no"]] = {"tokens": rtoks}

    # --- base template bank (prototypes = first occurrence of each base label)
    print("[4/6] building page-local base template bank ...", flush=True)
    templates = {}
    for tok, lab in zip(all_tokens, VISUAL_BASE):
        tok["base_patch"] = ink_patch(im, tok["base_x0"], tok["base_x1"], tok["a"], tok["b"])
        if lab not in templates:
            templates[lab] = {"patch": tok["base_patch"], "prototype": "%02d.%d" % (tok["no"], tok["tok"]),
                              "bbox": [tok["base_x0"], tok["a"], tok["base_x1"], tok["b"]],
                              "width": tok["base_x1"] - tok["base_x0"] + 1, "height": tok["b"] - tok["a"] + 1}
    for r in heads:
        for tok in records_by_no[r["no"]]["tokens"]:
            scores = match(tok["base_patch"], templates)
            top, s1 = scores[0]; sec, s2 = scores[1]
            margin = s1 - s2
            tok["base_pred"] = top
            tok["base_sim"] = round(float(s1), 4); tok["base_second"] = sec; tok["base_second_sim"] = round(float(s2), 4)
            tok["base_margin"] = round(float(margin), 4)
            if s1 >= 0.80 and margin >= 0.06:
                tok["base_status"] = "高"
            elif s1 >= 0.65 and margin >= 0.06:
                tok["base_status"] = "中"
            else:
                tok["base_status"] = "低待核"
    save_template_bank(TEMPLATES / "ipa_base_templates.json", templates)
    print("  unique base templates:", len(templates), "| tokens:", len(all_tokens))

    # base self-check against independent visual reading
    base_ok = sum(1 for tok, lab in zip(all_tokens, VISUAL_BASE) if tok["base_pred"] == lab)
    proto_ids = {t["prototype"] for t in templates.values()}
    nonproto = [(tok, lab) for tok, lab in zip(all_tokens, VISUAL_BASE) if "%02d.%d" % (tok["no"], tok["tok"]) not in proto_ids]
    nonproto_ok = sum(1 for tok, lab in nonproto if tok["base_pred"] == lab)
    print("  base template self-check: %d/%d (prototype tokens %d; non-prototype matched %d/%d)" % (base_ok, len(all_tokens), len(proto_ids), nonproto_ok, len(nonproto)))

    # --- Chinese headword OCR: PP-OCRv6 (RapidOCR 3.x, local ONNX, rec-only) + multi-input vote
    print("[5/6] PP-OCRv6 headword candidates (6 preprocessing variants) ...", flush=True)
    from rapidocr import RapidOCR
    rr_eng = RapidOCR(params={"Global.use_det": False, "Global.use_cls": False, "Global.log_level": "error", "Global.text_score": 0.0})
    # header read-back for printed page: keep EasyOCR ch_sim+en (already cached) for the digits
    import easyocr
    reader = easyocr.Reader(["ch_sim", "en"], gpu=False, verbose=False)
    hdr = im[92:148, 820:1105]
    hdr_up = cv2.resize(hdr, None, fx=2.5, fy=2.5, interpolation=cv2.INTER_CUBIC)
    hdr_up = cv2.copyMakeBorder(hdr_up, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    hdr_out = reader.readtext(cv2.cvtColor(hdr_up, cv2.COLOR_GRAY2RGB), detail=1, paragraph=False)
    hdr_text = " | ".join(str(o[1]) for o in hdr_out)
    hdr_conf = max([float(o[2]) for o in hdr_out], default=0.0)
    digits = re.findall(r"\d+", hdr_text)
    header_page = int(digits[-1]) if digits and digits[-1].endswith("5") else None
    print("  header OCR:", repr(hdr_text), "conf=%.2f" % hdr_conf, "-> detected page", header_page)

    def keep_cn(s):
        return re.sub(r"[^\u4e00-\u9fff□]", "", s)

    # six preprocessing variants for PP-OCRv6 rec-only: (tag, scale, white pad)
    WORD_VARIANTS = [("s2_p0", 2, 0), ("s3_p0", 3, 0), ("s4_p0", 4, 0), ("s2_p6", 2, 6), ("s3_p6", 3, 6), ("s2_p10", 2, 10)]
    entries = []
    for r in heads:
        no = r["no"]; rtoks = records_by_no[no]["tokens"]
        a, b = r["y0"], r["y1"]
        ix0, iy0, ix1, iy1 = r["inner_box"]
        inner = im[a - 1:b + 2, ix0:ix1]
        variants = []
        for tag, fx, pad in WORD_VARIANTS:
            c = cv2.copyMakeBorder(inner, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255) if pad else inner
            c = cv2.resize(c, None, fx=fx, fy=fx, interpolation=cv2.INTER_CUBIC)
            out = rr_eng(cv2.cvtColor(c, cv2.COLOR_GRAY2RGB))
            raw = "|".join(out.txts or ())
            conf = max([float(x) for x in (out.scores or ())], default=0.0)
            variants.append({"variant": tag, "raw": raw, "norm": keep_cn(raw), "conf": round(conf, 4)})
        cnt = Counter(v["norm"] for v in variants if v["norm"])
        if cnt:
            cand, support = cnt.most_common(1)[0]
            # if a minority variant is a strict extension (dropped-glyph failure), keep the longer reading as candidate, low support
            if any(v["norm"].startswith(cand) and len(v["norm"]) > len(cand) for v in variants):
                cand = max([v["norm"] for v in variants if v["norm"].startswith(cand)], key=len)
                support = sum(1 for v in variants if v["norm"] == cand)
            matching = [v["conf"] for v in variants if v["norm"] == cand]
            mean_conf = round(float(np.mean(matching)), 4)
        else:
            cand, support, mean_conf = "", 0, 0.0
        min_conf = round(float(min([v["conf"] for v in variants if v["norm"] == cand], default=0.0)), 4)
        # three-state (+ user-confirmed override)
        user_word, user_ipa = USER_CONFIRMED.get(no, (None, None))
        if user_word is not None and cand == user_word:
            word_status = "用户确权"; word_note = "OCR六变体候选等于用户给定示例；原始置信仅供参考"
        elif support == len(variants) and mean_conf >= 0.93:
            word_status = "自动通过"; word_note = "六变体文字完全一致且平均置信>=0.93"
        elif support >= 5 and mean_conf >= 0.85:
            word_status = "待核-中置信"; word_note = "六变体中%d个一致，平均置信%.2f（0.85-0.93）" % (support, mean_conf)
        else:
            word_status = "拒识-低置信/不一致"; word_note = "拒识待逐字核：支持%d/6，平均置信%.2f，最低%.2f" % (support, mean_conf, min_conf)
        if no in VISUAL_WORD_UNCERTAIN and word_status != "用户确权":
            word_note += "；含生僻/异体字形，需逐字核原图"
        word_note += "；" + CHINESE_POLICY
        # IPA string
        ipa_str = " ".join("%s%s" % (t["base_pred"], t["tone_str"]) for t in rtoks)
        first_syllable = rtoks[0]["base_pred"] if rtoks else ""
        tone_ok = all(t["tone_status"] in ("自动通过", "按原页收录（印刷偏糊）") for t in rtoks)
        base_ok_all = all(t["base_status"] == "高" for t in rtoks)
        if user_ipa is not None and ipa_str == user_ipa:
            ipa_status = "用户确权"
        elif tone_ok and base_ok_all:
            ipa_status = "自动通过"
        else:
            ipa_status = "待核"
        notes = []
        for t in rtoks:
            if t["tone_status"] == "按原页收录（印刷偏糊）":
                notes.append("第%d音节%s调符=%s经用户确认按原页收录（印刷偏糊），不计模型错误" % (t["tok"], t["base_pred"], t["tone_str"]))
            elif t["tone_status"] != "自动通过":
                notes.append("第%d音节%s调符=%s（%s，置信%.2f）" % (t["tok"], t["base_pred"], t["tone_str"] or "未检出", t["tone_status"], t["tone_conf"]))
            if t["base_status"] != "高":
                notes.append("第%d音节基字模板%s（相似度%.3f/次优%.3f，%s）" % (t["tok"], t["base_pred"], t["base_sim"], t["base_second_sim"], t["base_status"]))
        if word_status in ("待核-中置信", "拒识-低置信/不一致"):
            notes.insert(0, "词目OCR为%s候选，不可当已确认" % word_status)
        elif word_status == "用户确权":
            notes.append("词目/音标与用户交接示例一致")
        overall = "可审阅" if (word_status in ("用户确权", "自动通过") and ipa_status in ("用户确权", "自动通过")) else "待核"
        rec = {"no": no, "page": PAGE_PRINTED, "first": first_syllable, "ipa": ipa_str, "word": cand,
               "col": r["col"], "band": r["band"], "y0": r["y0"], "y1": r["y1"],
               "word_box": [int(v) for v in r["word_box"]], "ipa_x0": int(r["ipa_region"][0]), "def_x": int(r["def_x"]),
               "word_ocr": cand, "word_status": word_status, "word_conf": mean_conf, "word_min_conf": min_conf, "word_support": "%d/%d" % (support, len(variants)),
               "word_note": word_note, "variants": variants,
               "ipa_status": ipa_status, "ipa_min_tone_conf": round(float(min(t["tone_conf"] for t in rtoks)), 4),
               "ipa_min_base_sim": round(float(min(t["base_sim"] for t in rtoks)), 4),
               "overall": overall, "notes": "；".join(notes),
               "tokens": rtoks}
        entries.append(rec)

    # --- write CSV
    print("[6/6] writing outputs ...", flush=True)
    entries_csv = OUT / "body5_entries.csv"
    fields = ["序号", "页数", "首字音节", "词语音标", "词语中文",
              "词目中文状态", "词目OCR平均置信", "词目OCR最低置信", "词目OCR支持", "音标状态", "最低调符置信", "最低基字相似度", "整条状态", "备注",
              "列", "头行y0", "头行y1", "词目框x0", "词目框y0", "词目框x1", "词目框y1", "IPA区x0", "释义起始x", "词目OCR六变体原文"]
    with open(entries_csv, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(fields)
        for e in entries:
            w.writerow([e["no"], e["page"], e["first"], e["ipa"], e["word"], e["word_status"], "%.3f" % e["word_conf"], "%.3f" % e["word_min_conf"], e["word_support"],
                        e["ipa_status"], "%.3f" % e["ipa_min_tone_conf"], "%.3f" % e["ipa_min_base_sim"], e["overall"], e["notes"],
                        e["col"], e["y0"], e["y1"], *e["word_box"], e["ipa_x0"], e["def_x"],
                        " || ".join("%s:%s(%.2f)" % (v["variant"], v["raw"], v["conf"]) for v in e["variants"])])
    tok_csv = OUT / "body5_tokens_debug.csv"
    with open(tok_csv, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["序号", "列", "音节序号", "x0", "x1", "基字x1", "带顶", "基字预测", "基字相似度", "次优基字", "次优相似度", "相似度间隔", "基字状态",
                    "调符簇", "调符最低置信", "调符状态", "调符方法", "视觉手读基字(自检参考)", "基字一致", "原型令牌"])
        for tok, lab in zip(all_tokens, VISUAL_BASE):
            w.writerow([tok["no"], tok["col"], tok["tok"], tok["tx0"], tok["tx1"], tok["base_x1"], tok["a"], tok["base_pred"],
                        "%.4f" % tok["base_sim"], tok["base_second"], "%.4f" % tok["base_second_sim"], "%.4f" % tok["base_margin"], tok["base_status"],
                        tok["tone_str"], "%.4f" % tok["tone_conf"], tok["tone_status"], tok["tone_method"], lab, "是" if tok["base_pred"] == lab else "否",
                        "是" if "%02d.%d" % (tok["no"], tok["tok"]) in proto_ids else "否"])
    # --- artwork
    draw_annotated_page(im, heads, records_by_no, OUT / "body5_annotated.png")
    for r in heads:
        draw_review_card(im, r, entries[r["no"] - 1], REVIEW / ("entry_%02d.png" % r["no"]))
    # --- token debug json (rounded patch excluded)
    tokens_json = []
    for tok, lab in zip(all_tokens, VISUAL_BASE):
        t = {k: v for k, v in tok.items() if k != "base_patch"}
        t["visual_base_check"] = lab
        t["base_match_ok"] = tok["base_pred"] == lab
        tokens_json.append(t)
    json.dump({"page_printed": PAGE_PRINTED, "header_ocr": {"text": hdr_text, "conf": round(hdr_conf, 4), "page_detected": header_page},
               "params": {"INK_T": INK_T, "GAP_SPLIT": GAP_SPLIT, "TONE_MIN_CONF": TONE_MIN_CONF, "TONE_AREA_RANGE": TONE_AREA_RANGE,
                          "TONE_DENSITY_MAX": TONE_DENSITY_MAX, "patch": [PATCH_H, PATCH_W], "word_scales": [3, 4, 5, 6]},
               "tokens": tokens_json}, open(OUT / "body5_tokens_debug.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # --- stats
    stats = {
        "chinese_policy": CHINESE_POLICY,
        "heads_detected": len(heads), "heads_L": sum(r["col"] == "L" for r in heads), "heads_R": sum(r["col"] == "R" for r in heads),
        "tokens": len(all_tokens), "base_templates": len(templates),
        "tone_auto_tokens": sum(t["tone_status"] == "自动通过" for t in all_tokens),
        "tone_user_confirmed_tokens": sum(t["tone_status"].startswith("按原页") for t in all_tokens),
        "tone_low_tokens": sum(t["tone_status"] == "低置信待核" for t in all_tokens),
        "tone_unresolved": sum(t["tone_status"] not in ("自动通过", "低置信待核", "按原页收录（印刷偏糊）") for t in all_tokens),
        "compound_tone_tokens": [(t["no"], t["tok"], t["base_pred"], t["tone_str"]) for t in all_tokens if "-" in t["tone_str"]],
        "tone_label_counts": dict(Counter(l for t in all_tokens for l in t["tone_str"].split("-") if l)),
        "base_matched": base_ok, "base_total": len(all_tokens), "nonproto_base_matched": nonproto_ok, "nonproto_base_total": len(nonproto),
        "base_status_counts": dict(Counter(t["base_status"] for t in all_tokens)),
        "word_status_counts": dict(Counter(e["word_status"] for e in entries)),
        "tone_user_accepted_tokens": [(t["no"], t["tok"], t["tone_str"], t["tone_status"]) for t in all_tokens if t["tone_status"].startswith("按原页")],
        "ipa_status_counts": dict(Counter(e["ipa_status"] for e in entries)),
        "overall_counts": dict(Counter(e["overall"] for e in entries)),
        "user_examples": {"1": entries[0]["ipa"], "3": entries[2]["ipa"]},
        "runtime_sec": round(time.time() - t_all, 1),
    }
    json.dump(stats, open(OUT / "run_meta.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    print("\nENTRIES:")
    for e in entries:
        print("%02d %s 词:%s[%s] IPA:%s[%s | 最低调符%.2f 最低基字相似度%.3f]" % (e["no"], e["col"], e["word"], e["word_status"], e["ipa"], e["ipa_status"], e["ipa_min_tone_conf"], e["ipa_min_base_sim"]))
    print("done in %.1fs" % (time.time() - t_all))


if __name__ == "__main__":
    main()
