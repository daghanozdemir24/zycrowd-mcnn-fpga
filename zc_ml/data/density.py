"""zc_ml/data/density.py -- nokta etiketlerinden yogunluk haritasi (sayim korunumlu).

Kurallar:
  * Once noktalar hedef cozunurluge olceklenir, sonra Gauss uygulanir (tersi kafa boyutunu bozar).
  * Her cekirdek kendi toplamina normalize edilir (kenarda kirpilan cekirdek sayimi azaltmaz).
  * scipy.ndimage.gaussian_filter kullanilir (eski scipy.ndimage.filters ad alani degil).
"""
from __future__ import annotations

from typing import Tuple

import numpy as np
import scipy.io as sio
from scipy.ndimage import gaussian_filter
from scipy.spatial import KDTree

from zc_ml.config import GAUSS_BETA, GAUSS_K, GAUSS_SIGMA_FALLBACK, GAUSS_SIGMA_PART_B, OUT_STRIDE

PART_B_SRC_W: int = 1024        # Gorevi: Part B kaynak genisligi (sabit sigma bu cozunurlukte tanimli) | Birim: piksel
TRUNCATE: float = 3.0           # Gorevi: Gauss cekirdegi kesme yaricapi (sigma cinsinden) | Birim: sigma


def load_points(mat_path: str) -> np.ndarray:
    """Gorevi: ShanghaiTech GT_IMG_*.mat -> (N, 2) float32 [x, y] kaynak piksel koordinati."""
    m = sio.loadmat(mat_path)
    return m["image_info"][0, 0][0, 0][0].astype(np.float32)


def _stamp(d: np.ndarray, x: int, y: int, sigma: float) -> None:
    """Gorevi: (x, y) merkezli normalize Gauss'u d'ye ekler (yerel pencere, hizli)."""
    h, w = d.shape
    r = int(np.ceil(TRUNCATE * sigma))
    x0, x1, y0, y1 = max(0, x - r), min(w, x + r + 1), max(0, y - r), min(h, y + r + 1)
    one = np.zeros((y1 - y0, x1 - x0), np.float32)
    one[y - y0, x - x0] = 1.0
    g = gaussian_filter(one, sigma, mode="constant", truncate=TRUNCATE)
    s = g.sum()
    if s > 0:
        d[y0:y1, x0:x1] += g / s


def density_map(points: np.ndarray, src_wh: Tuple[int, int], dst_wh: Tuple[int, int],
                mode: str = "fixed", beta: float = GAUSS_BETA, k: int = GAUSS_K) -> np.ndarray:
    """Gorevi: hedef cozunurlukte (dst_wh) yogunluk haritasi; toplam = nokta sayisi (+-%0.1).

    points: (N,2) kaynak koordinat; src_wh, dst_wh: (W, H); mode: "fixed" (Part B) | "adaptive" (Part A).
    """
    sx, sy = dst_wh[0] / src_wh[0], dst_wh[1] / src_wh[1]
    pts = points * np.array([sx, sy], np.float32)
    W, H = dst_wh
    d = np.zeros((H, W), np.float32)
    if len(pts) == 0:
        return d
    tree = KDTree(pts) if (mode == "adaptive" and len(pts) > k) else None
    sigma_fixed = GAUSS_SIGMA_PART_B * dst_wh[0] / PART_B_SRC_W
    for p in pts:
        x, y = min(max(int(p[0]), 0), W - 1), min(max(int(p[1]), 0), H - 1)
        if mode == "adaptive":
            if tree is not None:
                dist, _ = tree.query(p, k=k + 1)
                sigma = max(beta * float(np.mean(dist[1:])), 0.5)
            else:
                sigma = GAUSS_SIGMA_FALLBACK
        else:
            sigma = max(sigma_fixed, 0.5)
        _stamp(d, x, y, sigma)
    return d


def downsample_sum(d: np.ndarray, f: int = OUT_STRIDE) -> np.ndarray:
    """Gorevi: MCNN cikis cozunurlugune (1/4) toplam koruyarak indirger."""
    h, w = d.shape
    return d[:h // f * f, :w // f * f].reshape(h // f, f, w // f, f).sum(axis=(1, 3))
