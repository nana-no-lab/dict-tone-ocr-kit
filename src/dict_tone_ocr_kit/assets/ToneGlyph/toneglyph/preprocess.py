"""把一张原页调符小块转成训练时使用的规范 32×32 灰度图。

训练数据约定（marks_new.npz 格式）：
  - 32×32 灰度、深色背景、亮色笔画；
  - 源区域先按墨迹阈值二值化，紧裁掉空白，再双线性缩放到 32×32，
    最后取反（因而是“黑底白字”，边缘有少量抗锯齿灰阶）。

外部输入通常是一张“白纸黑字”的小块裁剪图，因此提供 prepare_glyph()：
  白纸黑字 → 阈值取墨 → 紧裁 → bilinear 32×32 → 取反 → float/255。
如果输入已经是 marks_new.npz 那种规范小块，请走 predict_canonical / predict_tiles，
不要重复做这一步。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

GLYPH_SIZE = 32
DEFAULT_INK_THRESHOLD = 160


def _to_gray(image: Any) -> np.ndarray:
    """PIL / 路径 / numpy 灰度（H,W）→ uint8（H,W）。"""
    if isinstance(image, (str, Path)):
        with Image.open(image) as im:
            return np.asarray(im.convert("L"), dtype=np.uint8)
    if isinstance(image, Image.Image):
        return np.asarray(image.convert("L"), dtype=np.uint8)
    arr = np.asarray(image)
    if arr.ndim == 3:
        if arr.shape[2] >= 3:
            # RGB/RGBA → luminance；调符是灰度印刷，不必依赖色彩
            rgb = arr[..., :3].astype(np.float32)
            gray = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
        else:
            gray = arr[..., 0].astype(np.float32)
        arr = gray
    if arr.ndim != 2:
        raise ValueError(f"期望二维灰度小块，收到 shape={arr.shape}")
    if np.issubdtype(arr.dtype, np.floating):
        if arr.max() <= 1.0:
            arr = arr * 255.0
        arr = np.clip(arr, 0, 255)
    return arr.astype(np.uint8)


def prepare_glyph(
    crop: Any,
    ink_threshold: int = DEFAULT_INK_THRESHOLD,
) -> np.ndarray:
    """普通源页裁剪（白底黑墨）→ 规范 32×32 uint8（黑底白墨）。

    参数
    ----
    crop : 路径 / PIL.Image / numpy array
        一张含调符的小块裁剪图；可以是白纸黑字的灰度图或 RGB 图。
    ink_threshold : 0–255
        灰度小于该值视为墨迹。默认 160（对当前低清扫描校准）。

    返回
    ----
    np.ndarray, shape=(32,32), dtype=uint8，可直接送 ToneGlyph.predict_canonical。
    空白图 / 阈值后无墨迹时抛 ValueError，调用方应把它当作需复核输入。
    """
    gray = _to_gray(crop)
    if gray.size == 0:
        raise ValueError("空图像，无法归一化")
    mask = gray < int(ink_threshold)
    rows = np.nonzero(mask.any(axis=1))[0]
    cols = np.nonzero(mask.any(axis=0))[0]
    if not len(rows) or not len(cols):
        raise ValueError("阈值后没有找到墨迹（可能阈值过高或块里没有调符）")
    tight = mask[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
    # 注意用 mode="L" + Pillow BILINEAR 保持与训练归一化一致
    im = Image.fromarray((tight.astype(np.uint8) * 255), mode="L")
    im = im.resize((GLYPH_SIZE, GLYPH_SIZE), Image.Resampling.BILINEAR)
    return (255 - np.asarray(im, dtype=np.uint8)).astype(np.uint8)
