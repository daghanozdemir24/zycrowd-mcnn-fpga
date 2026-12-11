"""zc_ml/models/mcnn.py -- gri MCNN (CVPR 2016) ve MCNN-1/2, katman adlari sozlesmeyle ayni (L1..S4, fuse).

Not: Her konvolusyon 'same' dolgulu (padding = K//2), ardindan ReLU, gerekiyorsa 2x2 max-pool.
Donanimda sira: konv -> ReLU+requant -> pool (requant monoton oldugu icin pool ile yer degistirir).
"""
from __future__ import annotations

from typing import Dict, List

import torch
import torch.nn as nn

from zc_ml.config import COL_FUSE, FUSE_CH, LayerSpec, layer_specs


class ConvBlock(nn.Module):
    """Konv + ReLU (+ pool). Ad: LayerSpec.name (state_dict anahtari <ad>.weight / <ad>.bias)."""

    def __init__(self, s: LayerSpec):
        super().__init__()
        self.spec = s                                                     # Gorevi: katman tanimi
        self.conv = nn.Conv2d(s.cin, s.cout, s.k, padding=s.k // 2, bias=True)
        self.pool = nn.MaxPool2d(2) if s.pool else nn.Identity()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.pool(torch.relu(self.conv(x)))


class MCNN(nn.Module):
    """Uc sutunlu MCNN; giris [B,1,H,W] (piksel/255), cikis [B,1,H/4,W/4] (yogunluk*DENSITY_SCALE)."""

    def __init__(self, variant: str = "mcnn", fuse_relu: bool = True):
        super().__init__()
        self.fuse_relu = fuse_relu                                       # Gorevi: fuse ciktisina ReLU (orijinal MCNN) | Bagimlilik: ZC_FLAG_RELU
        self.specs: List[LayerSpec] = layer_specs(variant)              # Gorevi: katman tablosu
        self.blocks = nn.ModuleDict({s.name: ConvBlock(s) for s in self.specs if s.column != COL_FUSE})
        self.fuse = nn.Conv2d(FUSE_CH, 1, 1, bias=True)                  # Gorevi: 1x1 birlestirme (PS'te float)
        self.columns: Dict[int, List[str]] = {}
        for s in self.specs:
            if s.column != COL_FUSE:
                self.columns.setdefault(s.column, []).append(s.name)

        if self.fuse_relu:
            nn.init.normal_(self.fuse.weight, mean=0.01, std=0.01)
            nn.init.constant_(self.fuse.bias, 0.1)

    def column_outputs(self, x: torch.Tensor) -> List[torch.Tensor]:
        """Gorevi: L4, M4, S4 cikislarini dondurur (kalibrasyon ve fuse icin)."""
        outs = []
        for col in sorted(self.columns):
            y = x
            for name in self.columns[col]:
                y = self.blocks[name](y)
            outs.append(y)
        return outs

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        y = self.fuse(torch.cat(self.column_outputs(x), dim=1))
        return torch.relu(y) if self.fuse_relu else y

    def export_state(self) -> Dict[str, "np.ndarray"]:
        """Gorevi: calibrate.build_qparams'in bekledigi anahtarlarla numpy state ({ad}.weight, fuse.weight)."""
        st = {}
        for name, b in self.blocks.items():
            st[f"{name}.weight"] = b.conv.weight.detach().cpu().numpy()
            st[f"{name}.bias"] = b.conv.bias.detach().cpu().numpy()
        st["fuse.weight"] = self.fuse.weight.detach().cpu().numpy()
        st["fuse.bias"] = self.fuse.bias.detach().cpu().numpy()
        return st


def count_params(model: nn.Module) -> int:
    """Gorevi: parametre sayisi (gri MCNN: 127.953; MCNN-1/2: 36.279)."""
    return sum(p.numel() for p in model.parameters())
