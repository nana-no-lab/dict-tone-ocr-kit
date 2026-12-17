# -*- coding: utf-8 -*-
"""Copy runtime assets and docs/skills into the installable package.

Run after editing engine/, ToneGlyph/toneglyph/, docs/ or skills/, then rebuild the wheel.
The copied assets make `pip install` / one-line install sufficient to run the OCR pipeline;
no separate source checkout is required at runtime.
"""
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "src" / "dict_tone_ocr_kit" / "assets"

def copy_tree(src, dst):
    if dst.exists():
        shutil.rmtree(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))

def main():
    if ASSETS.exists():
        shutil.rmtree(ASSETS)
    # engine scripts + derived templates only
    pilot_dst = ASSETS / "engine" / "pilot"
    pilot_dst.mkdir(parents=True)
    for py in (ROOT / "engine" / "pilot").glob("*.py"):
        shutil.copy2(py, pilot_dst / py.name)
    copy_tree(ROOT / "engine" / "pilot" / "output" / "templates", pilot_dst / "output" / "templates")
    # tone-glyph classifier package + weight
    copy_tree(ROOT / "ToneGlyph" / "toneglyph", ASSETS / "ToneGlyph" / "toneglyph")
    # example profile lexicon
    copy_tree(ROOT / "音节表识别" / "output", ASSETS / "音节表识别" / "output")
    # skill + docs for installed access (`dictocr skill --print`)
    copy_tree(ROOT / "skills", ASSETS / "skills")
    copy_tree(ROOT / "docs", ASSETS / "docs")
    n = sum(1 for p in ASSETS.rglob("*") if p.is_file())
    print("synced assets:", n, "files,", round(sum(p.stat().st_size for p in ASSETS.rglob("*") if p.is_file()) / 1024, 1), "KB")

if __name__ == "__main__":
    main()
