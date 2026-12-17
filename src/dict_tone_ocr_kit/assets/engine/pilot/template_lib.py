# -*- coding: utf-8 -*-
"""Page-local IPA base template matcher.

The base part of a token (letters only, tone atoms removed) is converted into an
ink-intensity patch, tightly cropped, resized to a fixed grid and compared by cosine
similarity against prototypes built from manually labelled page-5 tokens.
"""
from __future__ import annotations
import base64
import json
from pathlib import Path
import cv2
import numpy as np

PATCH_W, PATCH_H = 64, 32
INK_T = 170


def ink_patch(gray: np.ndarray, x0: int, x1: int, y0: int, y1: int, thr: int = INK_T) -> np.ndarray:
    """gray: full page uint8; box inclusive coords. Returns normalized float32 (PATCH_H,PATCH_W)."""
    sub = gray[y0:y1 + 1, x0:x1 + 1].astype(np.float32)
    ink = np.clip(float(thr) - sub, 0.0, None)
    mask = ink > 0
    rows = np.nonzero(mask.any(axis=1))[0]
    cols = np.nonzero(mask.any(axis=0))[0]
    if not len(rows) or not len(cols):
        return np.zeros((PATCH_H, PATCH_W), np.float32)
    tight = ink[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
    patch = cv2.resize(tight, (PATCH_W, PATCH_H), interpolation=cv2.INTER_AREA)
    patch = patch.astype(np.float32)
    patch -= patch.mean()
    n = float(np.linalg.norm(patch))
    return patch / n if n > 1e-6 else patch


def save_template_bank(path: Path, templates: dict):
    """templates: label -> {"patch": ndarray, "prototype": token id, "bbox": [...], "n_variants": int}"""
    out = {}
    for lab, t in templates.items():
        p = t["patch"]
        out[lab] = {
            "prototype": t["prototype"], "bbox": t["bbox"],
            "width": t.get("width"), "height": t.get("height"),
            "n_variants": t.get("n_variants", 1),
            "patch_f32_base64": base64.b64encode(np.round(p, 4).astype(np.float32).tobytes()).decode("ascii"),
        }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"patch_shape": [PATCH_H, PATCH_W], "encoding": "float32 little-endian C-order base64",
                                "templates": out}, ensure_ascii=False, indent=1), encoding="utf-8")


def load_template_bank(path: Path):
    obj = json.loads(path.read_text(encoding="utf-8"))
    out = {}
    for lab, t in obj["templates"].items():
        arr = np.frombuffer(base64.b64decode(t["patch_f32_base64"]), dtype="<f4").reshape(PATCH_H, PATCH_W).copy()
        out[lab] = {"patch": arr, "prototype": t["prototype"], "bbox": t["bbox"]}
    return out


def match(patch: np.ndarray, templates: dict):
    """Return list of (label, cosine_similarity) sorted desc."""
    scores = []
    for lab, t in templates.items():
        scores.append((lab, float(np.sum(patch * t["patch"]))))
    scores.sort(key=lambda kv: -kv[1])
    return scores
