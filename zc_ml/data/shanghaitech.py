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
from .augment import AugCfg, sample_view
from .density import density_map, downsample_sum, load_points, point_sigmas
from .transforms import to_gray_resized

STD_SIGMA = {"A": "adaptive", "B": "fixed"}   # Gorevi: parcanin standart sigma modu (MCNN makalesi) | Bagimlilik: DataCfg.sigma_mode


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


class CrowdTrainSet(Dataset):
    """v2 egitim seti: bir veya iki parca (A/B), her ornekte anlik artirim (zc_ml/data/augment.py).

    entries: (goruntu yolu, gt yolu, sigma modu, tekrar). Noktalar ve kaynak sigma'lar bir kez yuklenir;
    goruntu her ornekte diskten okunur (bellek tasarrufu). __len__ = sum(tekrar).
    """

    def __init__(self, entries: List[Tuple[Path, Path, str, int]], in_w: int, in_h: int,
                 density_scale: float, aug: AugCfg):
        self.in_wh = (in_w, in_h)                       # Gorevi: ag girisi | Birim: piksel
        self.scale = density_scale                      # Gorevi: hedef carpani
        self.aug = aug                                  # Gorevi: artirim ayarlari
        self.items: List[Tuple[Path, np.ndarray, np.ndarray]] = []   # Gorevi: (yol, noktalar, sigma)
        self.index: List[int] = []                      # Gorevi: ornek -> items indeksi (tekrar acilmis)
        for img, gt, mode, rep in entries:
            pts = load_points(str(gt))
            w = cv2.imread(str(img), cv2.IMREAD_COLOR).shape[1] if mode == "fixed" else 0
            self.items.append((img, pts, point_sigmas(pts, w, mode)))
            self.index += [len(self.items) - 1] * int(rep)

    def __len__(self) -> int:
        return len(self.index)

    def __getitem__(self, i: int):
        img, pts, sig = self.items[self.index[i]]
        rng = np.random.default_rng(int(torch.randint(0, 2 ** 62, (1,)).item()))  # is parcacigi/epoch basina farkli
        bgr = cv2.imread(str(img), cv2.IMREAD_COLOR)
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)    # to_gray_resized ile ayni gri formul
        g, d = sample_view(gray, pts, sig, self.in_wh, self.aug, rng)
        x = torch.from_numpy(g.astype(np.float32) / PIXEL_SCALE)[None]
        y = torch.from_numpy(d * np.float32(self.scale))[None]
        return x, y


def _split(n: int, val_split: float, seed: int) -> Tuple[List[int], List[int]]:
    """Gorevi: (train, val) indeksleri -- eski make_loaders ile ayni permutasyon (val ayni goruntuler)."""
    n_val = max(1, int(n * val_split))
    idx = np.random.default_rng(seed).permutation(n)
    return idx[n_val:].tolist(), idx[:n_val].tolist()


def make_loaders(cfg: ZcConfig) -> Dict[str, DataLoader]:
    """Gorevi: train / val / test DataLoader'lari (val = train'in son val_split kismi, sabit tohum).

    data.aug=false ve train_parts yoksa eski davranis birebir korunur. v2'de ek parcalar icin
    "val_<P>" yukleyicileri de dondurulur (or. val_A); secim yine "val" (ana parca) uzerinden yapilir.
    """
    dc, tc = cfg.data, cfg.train
    common = dict(root=dc.root, in_w=dc.in_w, in_h=dc.in_h, density_scale=dc.density_scale,
                  cache_dir=dc.cache_dir)
    parts = dict(dc.train_parts) if dc.train_parts else {dc.part: 1}
    kw = dict(num_workers=tc.num_workers, pin_memory=True)
    out: Dict[str, DataLoader] = {}
    entries: List[Tuple[Path, Path, str, int]] = []
    legacy_train = None
    for p in sorted(parts, key=lambda q: q != dc.part):           # ana parca once
        mode = dc.sigma_mode if p == dc.part else STD_SIGMA[p]
        full_eval = ShanghaiTechGray(part=p, split="train", hflip=False, sigma_mode=mode, **common)
        tr, va = _split(len(full_eval), dc.val_split, tc.seed)
        out["val" if p == dc.part else f"val_{p}"] = DataLoader(Subset(full_eval, va), batch_size=1, **kw)
        if dc.aug:
            entries += [(full_eval.files[i], full_eval.gt_dir / f"GT_{full_eval.files[i].stem}.mat", mode,
                         int(parts[p])) for i in tr]
        elif p == dc.part:
            legacy_train = Subset(ShanghaiTechGray(part=p, split="train", hflip=True, sigma_mode=mode, **common), tr)
        else:
            raise ValueError("train_parts ile birden fazla parca icin data.aug: true gerekir")
    if dc.aug:
        aug = AugCfg(p_full=dc.p_full, scale_min=dc.scale_min, scale_max=dc.scale_max, hflip=True,
                     photometric=dc.photometric)
        train_set = CrowdTrainSet(entries, dc.in_w, dc.in_h, dc.density_scale, aug)
    else:
        train_set = legacy_train
    out["train"] = DataLoader(train_set, batch_size=tc.batch, shuffle=True, drop_last=True,
                              persistent_workers=tc.num_workers > 0, **kw)
    out["test"] = DataLoader(ShanghaiTechGray(part=dc.part, split="test", hflip=False, sigma_mode=dc.sigma_mode,
                                              **common), batch_size=1, **kw)
    return out
