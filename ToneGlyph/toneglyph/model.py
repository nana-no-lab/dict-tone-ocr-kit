"""与训练权重严格一致的 CNN 结构（3 个 Conv-BN-ReLU-MaxPool 块 + 线性头）。"""
from __future__ import annotations

import torch
import torch.nn as nn


class ToneNet(nn.Module):
    def __init__(self, nclass: int = 8):
        super().__init__()

        def block(cin: int, cout: int) -> nn.Sequential:
            return nn.Sequential(
                nn.Conv2d(cin, cout, 3, padding=1, bias=False),
                nn.BatchNorm2d(cout),
                nn.ReLU(inplace=True),
                nn.MaxPool2d(2),
            )

        self.features = nn.Sequential(block(1, 32), block(32, 64), block(64, 96))
        self.head = nn.Sequential(
            nn.Flatten(),
            nn.Dropout(0.25),
            nn.Linear(96 * 4 * 4, nclass),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.head(self.features(x))
