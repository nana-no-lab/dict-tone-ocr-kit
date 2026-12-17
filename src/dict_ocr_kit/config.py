"""Load a project configuration for the dictionary OCR pipeline."""
from __future__ import annotations
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

REQUIRED_SCRIPTS = (
    "render_prose_pages.py",
    "prose_batch_run.py",
    "probe_prose_lines_ocr.py",
    "prose_entries.py",
    "prose_structure.py",
    "prose_headline_tokens.py",
    "prose_tail_trim.py",
    "probe_prose_ipa_ocr6_round6.py",
    "run_prose_ipa_round6.py",
    "prose_headwords.py",
    "assemble_prose_fields.py",
    "prose_qa_summary.py",
)


@dataclass
class ProjectConfig:
    engine_dir: Path
    output_dir: Path
    pdf: Path | None = None
    pages_dir: Path | None = None
    python: str | None = None

    def out_dir_for(self, name: str) -> Path:
        p = self.output_dir / name
        return p if p.is_absolute() else (self.output_dir / p).resolve()


def _resolve(base: Path, value: str | None) -> Path | None:
    if not value:
        return None
    p = Path(value).expanduser()
    return p if p.is_absolute() else (base / p).resolve()


def load_config(path: str | Path) -> ProjectConfig:
    cfg_path = Path(path).expanduser().resolve()
    raw = cfg_path.read_text(encoding="utf-8")
    if cfg_path.suffix.lower() == ".json":
        data: dict[str, Any] = json.loads(raw)
    else:
        try:
            import yaml  # type: ignore
        except ImportError as exc:
            raise RuntimeError("PyYAML is required for YAML config; pip install 'dict-ocr-kit[cli]'") from exc
        data = yaml.safe_load(raw) or {}
    if not isinstance(data, dict):
        raise ValueError("config root must be a mapping")
    engine = _resolve(cfg_path.parent, data.get("engine_dir"))
    if engine is None:
        raise ValueError("config requires engine_dir")
    output = _resolve(cfg_path.parent, data.get("output_dir") or "runs")
    return ProjectConfig(
        engine_dir=engine,
        output_dir=output or (cfg_path.parent / "runs").resolve(),
        pdf=_resolve(cfg_path.parent, data.get("pdf")),
        pages_dir=_resolve(cfg_path.parent, data.get("pages_dir")),
        python=data.get("python"),
    )
