"""ToneGlyph 推理入口。"""
from __future__ import annotations

from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path
from typing import Any, Iterable, Sequence

import numpy as np
import torch
import torch.nn.functional as F

from .model import ToneNet
from .preprocess import GLYPH_SIZE, _to_gray, prepare_glyph

LABELS = ("55", "53", "35", "33", "21", "23", "22", "噪声")
NOISE_LABEL = "噪声"


@dataclass
class Prediction:
    """单个小块的预测。probabilities 为 8 类 softmax 概率。"""
    label: str
    confidence: float
    probabilities: dict[str, float] = field(default_factory=dict)

    @property
    def second_label(self) -> str:
        items = sorted(self.probabilities.items(), key=lambda kv: kv[1], reverse=True)
        return items[1][0] if len(items) > 1 else ""

    @property
    def second_probability(self) -> float:
        items = sorted(self.probabilities.values(), reverse=True)
        return float(items[1]) if len(items) > 1 else 0.0

    def is_confident(self, threshold: float = 0.8) -> bool:
        return self.confidence >= threshold

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "confidence": round(self.confidence, 6),
            "second_label": self.second_label,
            "second_probability": round(self.second_probability, 6),
            "probabilities": {k: round(v, 6) for k, v in self.probabilities.items()},
        }


def _to_canonical_tensor(tiles: Any) -> torch.Tensor:
    """把规范小块转成 (N,1,32,32) float tensor。

    接受：
      - numpy (32,32)、(N,32,32)，uint8（0..255 黑底白字）或 float（0..1）。
      - PIL.Image / 路径列表（已是训练约定的规范小块，不再阈值/反色）。
    注意：这不是处理“白纸黑字原页裁剪”的入口；后者用 predict_crop。
    """
    if isinstance(tiles, (str, Path)):
        arr = _to_gray(tiles)[None, ...]
    elif hasattr(tiles, "mode") or hasattr(tiles, "convert"):  # PIL Image
        arr = _to_gray(tiles)[None, ...]
    elif isinstance(tiles, (list, tuple)) and tiles and all(isinstance(t, (str, Path)) for t in tiles):
        arr = np.stack([_to_gray(t) for t in tiles])
    else:
        arr = np.asarray(tiles)
    if arr.ndim == 2:
        arr = arr[None, ...]
    if arr.ndim != 3:
        raise ValueError(f"规范小块应为 (32,32) 或 (N,32,32)，收到 shape={arr.shape}")
    if arr.shape[1:] != (GLYPH_SIZE, GLYPH_SIZE):
        raise ValueError(f"规范小块尺寸必须为 32×32，收到 {arr.shape[1:]}")
    if arr.dtype == np.uint8:
        x = arr.astype(np.float32) / 255.0
    else:
        x = arr.astype(np.float32)
        if x.size and x.max() > 1.0:
            x = x / 255.0
        x = np.clip(x, 0.0, 1.0)
    t = torch.from_numpy(x).unsqueeze(1)  # N,1,32,32
    return t


class ToneGlyph:
    """加载打包权重并做小块分类。

    示例
    ----
    >>> from toneglyph import ToneGlyph
    >>> tg = ToneGlyph()
    >>> preds = tg.predict_canonical("tile.png")     # 规范小块（黑底白字）
    >>> preds = tg.predict_crops(["page_crop.png"])  # 普通原页裁剪（白底黑字）
    """

    def __init__(
        self,
        model_path: str | Path | None = None,
        device: str = "cpu",
        threshold: float = 0.8,
    ) -> None:
        if not 0.0 <= threshold <= 1.0:
            raise ValueError("threshold 必须在 [0,1]")
        self.device = torch.device(device)
        self.threshold = float(threshold)
        self.model_path = Path(model_path) if model_path else self._bundled_path()
        self.model = ToneNet(nclass=len(LABELS))
        state = torch.load(self.model_path, map_location="cpu", weights_only=True)
        self.model.load_state_dict(state, strict=True)
        self.model.to(self.device).eval()
        self.labels = LABELS

    @staticmethod
    def _bundled_path() -> Path:
        p = files("toneglyph").joinpath("models/tone_glyph.pt")
        # 在 zip import 场景不可直接 open，打包 wheel 时会解压为真实文件
        try:
            return Path(str(p))
        except TypeError as exc:
            raise RuntimeError("找不到打包权重 tone_glyph_v1.pt") from exc

    @classmethod
    def from_pretrained(cls, **kwargs: Any) -> "ToneGlyph":
        return cls(**kwargs)

    def predict_canonical(self, tiles: Any, batch_size: int = 256) -> list[Prediction]:
        """规范 32×32 小块直接预测（不重复预处理）。"""
        x = _to_canonical_tensor(tiles)
        out: list[Prediction] = []
        with torch.inference_mode():
            for i in range(0, len(x), batch_size):
                xb = x[i:i + batch_size].to(self.device)
                probs = F.softmax(self.model(xb), dim=1).cpu().numpy()
                for row in probs:
                    k = int(row.argmax())
                    out.append(Prediction(
                        label=LABELS[k],
                        confidence=float(row[k]),
                        probabilities={lab: float(row[j]) for j, lab in enumerate(LABELS)},
                    ))
        return out

    predict_tiles = predict_canonical

    def predict_crops(
        self,
        crops: Iterable[Any] | Any,
        ink_threshold: int = 160,
        batch_size: int = 256,
    ) -> list[Prediction]:
        """普通源页裁剪（白底黑字）→ 自动归一化 → 预测。

        单张路径/PIL/ndarray 也可；会统一按批处理。空图会抛 ValueError。
        """
        if isinstance(crops, (str, Path)) or hasattr(crops, "convert") or isinstance(crops, np.ndarray):
            seq = [crops]
        else:
            seq = list(crops)
        tiles = np.stack([prepare_glyph(c, ink_threshold=ink_threshold) for c in seq])
        return self.predict_canonical(tiles, batch_size=batch_size)

    def predict_one(self, tile: Any) -> Prediction:
        """单张规范小块，返回一个 Prediction。"""
        return self.predict_canonical(tile)[0]

    def __repr__(self) -> str:
        return f"ToneGlyph(weights={self.model_path.name}, labels={len(LABELS)}, threshold={self.threshold})"
