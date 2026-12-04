"""zc_ml/data/shanghaitech.py -- ShanghaiTech Part A/B gri veri seti (onbellekli yogunluk haritasi).

Beklenen klasor (data/ git disidir):
  data/shanghaitech/part_B/train_data/images/IMG_*.jpg
  data/shanghaitech/part_B/train_data/ground-truth/GT_IMG_*.mat
  data/shanghaitech/part_B/test_data/...
Ornek: x = gri/255 [1, H, W] float32, y = yogunluk*DENSITY_SCALE [1, H/4, W/4] float32.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np
import torch
from torch.utils.data import DataLoader, Dataset, Subset

from zc_ml.config import OUT_STRIDE, PIXEL_SCALE, ZcConfig
from .density import density_map, downsample_sum, load_points
from .transforms import to_gray_resized


class ShanghaiTechGray(Dataset):
    """ShanghaiTech'in gri, sabit cozunurluklu surumu."""

    def __init__(self, root: str, part: str, split: str, in_w: int, in_h: int,
                 density_scale: float, sigma_mode: str, cache_dir: str, hflip: bool = False):
        self.img_dir = Path(root) / f"part_{part}" / f"{split}_data" / "images"   # Gorevi: goruntu klasoru
        self.gt_dir = Path(root) / f"part_{part}" / f"{split}_data" / "ground-truth"  # Gorevi: .mat klasoru
        self.files: List[Path] = sorted(self.img_dir.glob("*.jpg"))              # Gorevi: ornek listesi
        self.in_w, self.in_h = in_w, in_h                                       # Gorevi: hedef cozunurluk | Birim: piksel
        self.scale = density_scale                                              # Gorevi: hedef carpani
        self.sigma_mode = sigma_mode                                            # Gorevi: fixed | adaptive
        self.cache = Path(cache_dir) / f"part_{part}_{split}_{in_w}x{in_h}_{sigma_mode}"  # Gorevi: .npy onbellek klasoru
        self.cache.mkdir(parents=True, exist_ok=True)
        self.hflip = hflip                                                      # Gorevi: yatay cevirme artirimi
        if not self.files:
            raise FileNotFoundError(f"goruntu bulunamadi: {self.img_dir}")

    def __len__(self) -> int:
        return len(self.files)

    def _density(self, f: Path, src_wh: Tuple[int, int]) -> np.ndarray:
        c = self.cache / f"{f.stem}.npy"
        if c.exists():
            return np.load(c)
        pts = load_points(str(self.gt_dir / f"GT_{f.stem}.mat"))
        d = downsample_sum(density_map(pts, src_wh, (self.in_w, self.in_h), self.sigma_mode), OUT_STRIDE)
        np.save(c, d.astype(np.float32))
        return d

    def __getitem__(self, i: int):
        f = self.files[i]
        bgr = cv2.imread(str(f), cv2.IMREAD_COLOR)
        src_wh = (bgr.shape[1], bgr.shape[0])
        g = to_gray_resized(bgr, self.in_w, self.in_h)
        d = self._density(f, src_wh)
        if self.hflip and np.random.rand() < 0.5:
            g, d = g[:, ::-1], d[:, ::-1]
        x = torch.from_numpy(np.ascontiguousarray(g, np.float32) / PIXEL_SCALE)[None]
        y = torch.from_numpy(np.ascontiguousarray(d, np.float32) * self.scale)[None]
        return x, y


def make_loaders(cfg: ZcConfig) -> Dict[str, DataLoader]:
    """Gorevi: train / val / test DataLoader'lari (val = train'in son val_split kismi, sabit tohum)."""
    dc, tc = cfg.data, cfg.train
    common = dict(root=dc.root, part=dc.part, in_w=dc.in_w, in_h=dc.in_h, density_scale=dc.density_scale,
                  sigma_mode=dc.sigma_mode, cache_dir=dc.cache_dir)
    full = ShanghaiTechGray(split="train", hflip=True, **common)
    full_eval = ShanghaiTechGray(split="train", hflip=False, **common)
    n_val = max(1, int(len(full) * dc.val_split))
    idx = np.random.default_rng(tc.seed).permutation(len(full))
    tr, va = Subset(full, idx[n_val:].tolist()), Subset(full_eval, idx[:n_val].tolist())
    te = ShanghaiTechGray(split="test", hflip=False, **common)
    kw = dict(num_workers=tc.num_workers, pin_memory=True)
    return {"train": DataLoader(tr, batch_size=tc.batch, shuffle=True, drop_last=True, **kw),
            "val": DataLoader(va, batch_size=1, **kw),
            "test": DataLoader(te, batch_size=1, **kw)}
