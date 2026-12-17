"""Command line interface: dictocr doctor | run | export | verify."""
from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys
from collections import Counter

from .config import (
    ProjectConfig, REQUIRED_SCRIPTS, bundled_docs_dir, bundled_engine_dir,
    bundled_skill_path, load_config, quick_config,
)
from .status import (
    CLEAN_COLUMNS, PENDING, build_syllable_index, classify_review_priority,
    first_tone, summarize_statuses, tone_sort_key,
)
from .workbook import write_notes, write_table


def _print_doctor(cfg: ProjectConfig) -> int:
    import platform
    ok = True
    print("os:", platform.platform(), "| python:", sys.version.split()[0], "| tested: Windows + Python 3.13")
    print("engine_dir:", cfg.engine_dir)
    if not cfg.engine_dir.is_dir():
        print("  FAIL: engine_dir not found"); ok = False
    else:
        missing = [s for s in REQUIRED_SCRIPTS if not (cfg.engine_dir / s).is_file()]
        print("  scripts:", "OK" if not missing else "MISSING " + ", ".join(missing))
        ok = ok and not missing
    pdf_ok = bool(cfg.pdf and cfg.pdf.is_file())
    renders = []
    if cfg.pages_dir and cfg.pages_dir.is_dir():
        renders = list(cfg.pages_dir.glob("pdf*_printed*.png"))
    if cfg.pdf is None:
        print("pdf: not configured")
    else:
        print(f"pdf: {cfg.pdf} [{'OK' if pdf_ok else 'MISSING'}]")
    if cfg.pages_dir is None:
        print("pages_dir: not configured")
    else:
        print(f"pages_dir: {cfg.pages_dir} [{'OK' if cfg.pages_dir.is_dir() else 'MISSING'}; renders={len(renders)}]")
    if not pdf_ok and not renders:
        print("  FAIL: need an existing pdf or rendered `pdf*_printed*.png` pages in pages_dir")
        ok = False
    print("python:", cfg.python or sys.executable)
    missing_mods = []
    for mod in ("numpy", "PIL", "cv2", "fitz", "yaml", "rapidocr_onnxruntime", "torch", "openpyxl"):
        try:
            __import__(mod); print(f"  {mod}: OK")
        except Exception:
            print(f"  {mod}: MISSING"); ok = False; missing_mods.append(mod)
    if missing_mods:
        print("  hint: python -m pip install -r requirements.txt; if Python version differs from 3.13, create a matching virtualenv first")
    print("RESULT:", "OK" if ok else "FAIL")
    return 0 if ok else 1


def _run(cfg: ProjectConfig, args: argparse.Namespace) -> int:
    if not cfg.engine_dir.is_dir():
        print("engine_dir not found:", cfg.engine_dir); return 2
    name = args.name or ("p" + args.pages.replace(" ", "").replace(",", "_").replace("-", "-"))
    out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else cfg.output_dir / name
    cmd = [cfg.python or sys.executable, "prose_batch_run.py", "--pages", args.pages, "--name", name, "--out-dir", str(out_dir)]
    if args.resume: cmd.append("--resume")
    if args.from_stage: cmd += ["--from-stage", args.from_stage]
    if args.to_stage: cmd += ["--to-stage", args.to_stage]
    if args.no_overlay: cmd.append("--no-overlay")
    print("command:", " ".join(cmd))
    if args.dry_run:
        return 0
    env = dict(**__import__("os").environ)
    if cfg.pdf: env["DICTOCR_PDF"] = str(cfg.pdf)
    if cfg.pages_dir: env["DICTOCR_PAGES_DIR"] = str(cfg.pages_dir)
    env["DICTOCR_HEADWORD_OUT"] = str(out_dir / "headword_outputs")
    env["DICTOCR_WORK_DEBUG"] = str(out_dir / "debug")
    p = subprocess.run(cmd, cwd=str(cfg.engine_dir), env=env)
    if p.returncode == 0:
        print("draft:", out_dir / f"{name}_draft.csv")
    return p.returncode


def _cfg_from_args(args: argparse.Namespace) -> ProjectConfig:
    cfg_path = getattr(args, "config", None)
    if cfg_path:
        return load_config(cfg_path)
    return quick_config(pdf=getattr(args, "pdf", None), pages_dir=getattr(args, "pages_dir", None),
                        output_dir=getattr(args, "output_dir", None), python=getattr(args, "python", None))


def _skill(args: argparse.Namespace) -> int:
    src = bundled_skill_path()
    docs = bundled_docs_dir()
    if not src.exists():
        print("bundled skill missing; install the full dict-tone-ocr-kit wheel or use the source repository")
        return 2
    if getattr(args, "out", None):
        dest = Path(args.out).expanduser().resolve()
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest / "SKILL.md")
        if docs.is_dir():
            shutil.copytree(docs, dest / "docs", dirs_exist_ok=True)
        print("copied skill:", dest / "SKILL.md")
        print("copied docs:", dest / "docs")
    elif args.print:
        print(src.read_text(encoding="utf-8"))
    else:
        print("skill:", src)
        print("docs:", docs)
    return 0


def _first_tone_for_rows(rows: list[dict], tokens_path: str | None) -> dict[str, str]:
    tones: dict[str, str] = {}
    if tokens_path:
        tj = json.load(open(tokens_path, encoding="utf-8"))
        first = {}
        for t in tj.get("tokens", []):
            eid = t.get("no") or t.get("entry_id")
            if eid not in first or int(t.get("tok", 0)) < int(first[eid].get("tok", 0)):
                first[eid] = t
        for eid, t in first.items():
            tones[eid] = first_tone(t)
    for row in rows:
        eid = str(row.get("entry_id", ""))
        if eid in tones:
            continue
        base = str(row.get("首字音节", ""))
        first_part = str(row.get("词语音标", "?")).split(" ")[0] if row.get("词语音标") else "?"
        if base and first_part.startswith(base) and len(first_part) > len(base):
            tail = first_part[len(base):]
            if tail[0].isdigit():
                tones[eid] = tail
    return tones


def _export(args: argparse.Namespace) -> int:
    from openpyxl import Workbook
    draft_csv = Path(args.draft).expanduser().resolve()
    rows = list(csv.DictReader(open(draft_csv, encoding="utf-8-sig", newline="")))
    if not rows:
        print("draft is empty"); return 2
    missing = [c for c in CLEAN_COLUMNS if c not in rows[0]]
    if missing:
        print("draft missing columns:", missing); return 2
    for r in rows:
        r["entry_id"] = r.get("entry_id") or ("row" + str(r.get("序号", "")))
    tones = _first_tone_for_rows(rows, args.tokens)
    outdir = Path(args.outdir).expanduser().resolve() if args.outdir else draft_csv.parent
    outdir.mkdir(parents=True, exist_ok=True)
    # detailed draft workbook
    wb = Workbook(); ws = wb.active; ws.title = "草稿"
    headers = list(rows[0].keys())
    write_table(ws, headers, [[r.get(h, "") for h in headers] for r in rows])
    wb.save(outdir / "draft.xlsx")
    # clean workbook
    clean_rows = [[r[h] for h in CLEAN_COLUMNS] for r in rows]
    wb = Workbook(); ws = wb.active; ws.title = "纯净全表"
    write_table(ws, list(CLEAN_COLUMNS), clean_rows, widths={"序号": 7, "页数": 7, "首字音节": 12, "词语音标": 28, "词语中文": 18, "整条状态": 24})
    for r in rows:
        r["_tone"] = tones.get(r["entry_id"], PENDING)
    grouped: dict[str, list[dict]] = {}
    for r in rows:
        if r["_tone"] != PENDING:
            grouped.setdefault(r["_tone"], []).append(r)
    for tone in sorted(grouped, key=tone_sort_key):
        ws = wb.create_sheet(f"首调_{tone}"[:31])
        write_table(ws, list(CLEAN_COLUMNS), [[r[h] for h in CLEAN_COLUMNS] for r in grouped[tone]])
    ws = wb.create_sheet("首调_待核")
    pend = [r for r in rows if r["_tone"] == PENDING]
    write_table(ws, list(CLEAN_COLUMNS), [[r[h] for h in CLEAN_COLUMNS] for r in pend])
    ws = wb.create_sheet("音节表")
    syllable_rows = build_syllable_index(rows, tones)
    write_table(ws, ["首字音节", "首字调值", "页数"], [[s, t, "、".join(str(x) for x in pages)] for s, t, pages in syllable_rows])
    notes = wb.create_sheet("说明")
    st = summarize_statuses(r["整条状态"] for r in rows)
    write_notes(notes, [
        ("内容", "由草稿生成的纯净全表、按首字调值分类小表（首调未自动通过的单列待核）、音节表。"),
        ("口径", "✓表示自动门通过，不等于人工确认；✗表示仍有待核项，不等于错；?表示该处未自动通过。"),
        ("统计", "共%d条；状态分布：%s；首字调值分组%d组，首调待核%d条。" % (len(rows), "，".join(f"{k}:{v}" for k, v in st.items()), len(grouped), len(pend))),
    ])
    wb.save(outdir / "clean_tone.xlsx")
    # review workbook
    wb = Workbook(); notes = wb.active; notes.title = "复核说明"
    write_notes(notes, [("用途", "人工复核可选队列；优先从P1中挑一个小类，不必从头全核。"), ("口径", "✓自动门通过≠人工确认；✗≠错；P1首字待核/P2后续或中文待核/P3可选抽查。")])
    buckets: dict[str, list[list]] = {"P1": [], "P2": [], "P3": []}
    for r in rows:
        base_ok = bool(r["首字音节"])
        code, focus = classify_review_priority(base_ok, r["_tone"], r["整条状态"])
        buckets[code].append([code, focus] + [r[h] for h in CLEAN_COLUMNS] + [r.get("备注", "")])
    header = ["优先级", "复核重点"] + list(CLEAN_COLUMNS) + ["备注"]
    for code, title in (("P1", "P1_首字待核"), ("P2", "P2_后续或中文待核"), ("P3", "P3_可选抽查_全自动")):
        ws = wb.create_sheet(title)
        write_table(ws, header, buckets[code])
    wb.save(outdir / "review.xlsx")
    print("exported to", outdir, "rows", len(rows), "tones", len(grouped), "pending", len(pend), "syllable rows", len(syllable_rows))
    return 0


def _verify(args: argparse.Namespace) -> int:
    rows = list(csv.DictReader(open(args.draft, encoding="utf-8-sig", newline="")))
    if not rows:
        print("empty draft"); return 2
    missing = [c for c in CLEAN_COLUMNS if c not in rows[0]]
    if missing:
        print("missing columns:", missing); return 2
    st = summarize_statuses(r["整条状态"] for r in rows)
    print(json.dumps({"rows": len(rows), "statuses": st, "empty_ipa": sum(1 for r in rows if r["词语音标"].strip() in ("", "?"))}, ensure_ascii=False, indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    # The workflow prints symbols such as ✓/?; on Windows the legacy console may default to GBK.
    for stream in (sys.stdout, sys.stderr):
        try:
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(prog="dictocr", description="调符识别驱动的词典 OCR 工具包命令行。")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("doctor", help="检查运行环境、自带引擎、模型/模板、页面或 PDF")
    p.add_argument("--config"); p.add_argument("--pdf"); p.add_argument("--pages-dir"); p.add_argument("--output-dir"); p.add_argument("--python")
    p = sub.add_parser("run", help="运行调符/IPA/中文词目识别流程（可不传配置，直接用内置引擎）")
    p.add_argument("--config"); p.add_argument("--pdf"); p.add_argument("--pages-dir"); p.add_argument("--output-dir"); p.add_argument("--python")
    p.add_argument("--pages", required=True)
    p.add_argument("--name"); p.add_argument("--out-dir"); p.add_argument("--resume", action="store_true")
    p.add_argument("--from-stage"); p.add_argument("--to-stage", default="qa"); p.add_argument("--no-overlay", action="store_true"); p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("skill", help="查看/复制已安装包内的操作 Skill 与文档")
    p.add_argument("--print", action="store_true"); p.add_argument("--out")
    p = sub.add_parser("export"); p.add_argument("--draft", required=True); p.add_argument("--tokens"); p.add_argument("--outdir")
    p = sub.add_parser("verify"); p.add_argument("--draft", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "doctor":
        return _print_doctor(_cfg_from_args(args))
    if args.cmd == "run":
        return _run(_cfg_from_args(args), args)
    if args.cmd == "skill":
        return _skill(args)
    if args.cmd == "export":
        return _export(args)
    return _verify(args)


if __name__ == "__main__":
    raise SystemExit(main())
