"""ToneGlyph 命令行：toneglyph predict ... / toneglyph info"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from .predictor import LABELS, ToneGlyph

IMG_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}


def _iter_images(paths: list[str]) -> list[Path]:
    out: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if not p.exists():
            raise SystemExit(f"输入不存在：{p}")
        if p.is_dir():
            out.extend(sorted(x for x in p.iterdir() if x.suffix.lower() in IMG_EXTS and x.is_file()))
        else:
            out.append(p)
    if not out:
        raise SystemExit("没有找到图片文件")
    return out


def cmd_info(_: argparse.Namespace) -> int:
    tg = ToneGlyph()
    info = {
        "name": "ToneGlyph",
        "version": "0.1.0",
        "labels": list(LABELS),
        "weights": tg.model_path.name,
        "input": "32x32 grayscale, dark background / light ink (or use --mode crop for source crops)",
        "note": "案例模型针对示例词典该类低清印刷字形；跨字形/跨词典需重新评估或微调。",
    }
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


def _pred_row(name: str, pr, threshold: float) -> dict:
    row = {
        "file": name,
        "predicted": pr.label,
        "confidence": f"{pr.confidence:.6f}",
        "second": pr.second_label,
        "second_prob": f"{pr.second_probability:.6f}",
        "review": "否" if pr.confidence >= threshold else "是",
        "is_noise": "是" if pr.label == "噪声" else "否",
        "error": "",
    }
    for lab in LABELS:
        row[f"p_{lab}"] = f"{pr.probabilities.get(lab, 0.0):.6f}"
    return row


def cmd_predict(args: argparse.Namespace) -> int:
    tg = ToneGlyph(model_path=args.model, device=args.device, threshold=args.threshold)
    paths = _iter_images(args.input)
    names = [str(p) for p in paths]
    errors: dict[str, str] = {}
    if args.mode == "canonical":
        try:
            preds = tg.predict_canonical(paths, batch_size=args.batch_size)
        except ValueError:
            # 目录里混入非规范尺寸/空图：逐张定位错误，不让整批崩掉
            preds = []
            for p in paths:
                try:
                    preds.extend(tg.predict_canonical(p, batch_size=args.batch_size))
                except ValueError as exc:
                    preds.append(None)
                    errors[str(p)] = str(exc)
                    print(f"[输入错误] {p}: {exc}", file=sys.stderr)
    else:
        # 源页裁剪默认可能含噪声/空白，逐张处理并把异常写明而不是中断整批
        preds = []
        for p in paths:
            try:
                preds.extend(tg.predict_crops([p], ink_threshold=args.ink_threshold, batch_size=args.batch_size))
            except ValueError as exc:
                preds.append(None)
                errors[str(p)] = str(exc)
                print(f"[输入错误] {p}: {exc}", file=sys.stderr)
    rows = []
    for name, pr in zip(names, preds):
        if pr is None:
            rows.append({"file": name, "predicted": "", "confidence": "", "second": "",
                         "second_prob": "", "review": "是(输入错误)", "is_noise": "",
                         "error": errors.get(name, "无法归一化"),
                         **{f"p_{lab}": "" for lab in LABELS}})
        else:
            rows.append(_pred_row(name, pr, args.threshold))
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    n_review = sum(str(r["review"]).startswith("是") for r in rows)
    print(f"已推理 {len(rows)} 张，待复核 {n_review} 张（阈值 {args.threshold}）→ {out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="toneglyph", description="ToneGlyph 调符小块分类（v0.1 案例模型）")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("info", help="显示模型与标签信息")
    s.set_defaults(func=cmd_info)
    s = sub.add_parser("predict", help="对图片目录/文件输出 CSV 预测与复核标记")
    s.add_argument("input", nargs="+", help="图片文件或目录")
    s.add_argument("-o", "--output", default="toneglyph_predictions.csv", help="输出 CSV")
    s.add_argument("--mode", choices=["canonical", "crop"], default="crop",
                   help="canonical=已归一化黑底白字小块；crop=普通白底黑字裁剪（默认）")
    s.add_argument("--threshold", type=float, default=0.8, help="低于此置信度标记待复核，默认 0.8")
    s.add_argument("--ink-threshold", type=int, default=160, help="crop 模式取墨灰度阈值，默认 160")
    s.add_argument("--model", default=None, help="可选：替换模型权重路径")
    s.add_argument("--device", default="cpu")
    s.add_argument("--batch-size", type=int, default=256)
    s.set_defaults(func=cmd_predict)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
