"""zc_ml/data/augment.py -- egitim artirimi: cok olcekli 4:3 kirpma + fotometrik + cevirme (torch'suz).

Neden: Eski egitimde her goruntu yalnizca TEK olcekte (tam kare -> 160x120) ve yalniz yatay cevirme ile
goruluyordu; 360 ornek icin bu cok az. Burada her ornekte:
  * p_full olasilikla tam kare (test/kart protokolu: tum kare 160x120'ye sikistirilir),
  * aksi halde rastgele 4:3 kirpma (olcek [scale_min, scale_max] x en buyuk 4:3 kutu) -> 160x120.
    Kucuk olcek = basler buyur; model hem farkli bas boyutlarini hem de parcali sayimi (yogun mod) ogrenir.
  * Yogunluk haritasi kirpmadaki noktalardan anlik uretilir (density_fast; toplam = kirpmadaki kisi sayisi).
  * Fotometrik: kontrast, parlaklik, gama, hafif bulaniklik ve gurultu (kamera/aydinlatma farklarina dayaniklilik).
On isleme kartla ayni kalir: gri + cv2.INTER_AREA (zc_ml/data/transforms.py).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

import cv2
import numpy as np

from zc_ml.config import OUT_STRIDE
from .density import density_fast, downsample_sum

ASPECT: float = 4.0 / 3.0       # Gorevi: kirpma en-boy orani (ag girisi 160x120) | Birim: oran


@dataclass
class AugCfg:
    """Artirim parametreleri (DataCfg'den doldurulur)."""
    p_full: float = 0.3          # Gorevi: tam kare ornek olasiligi | Birim: 0..1
    scale_min: float = 0.4       # Gorevi: en kucuk kirpma olcegi (en buyuk 4:3 kutuya gore) | Birim: oran
    scale_max: float = 1.0       # Gorevi: en buyuk kirpma olcegi | Birim: oran
    hflip: bool = True           # Gorevi: yatay cevirme | Birim: bool
    photometric: bool = True     # Gorevi: kontrast/parlaklik/gama/bulaniklik/gurultu | Birim: bool


def _crop_box(w: int, h: int, s: float, rng: np.random.Generator) -> Tuple[int, int, int, int]:
    """Gorevi: goruntu icinde rastgele konumlu 4:3 kutu (x0, y0, cw, ch), olcek s * en buyuk 4:3 kutu."""
    if w / h > ASPECT:
        bw, bh = h * ASPECT, float(h)
    else:
        bw, bh = float(w), w / ASPECT
    cw, ch = max(8, int(round(bw * s))), max(6, int(round(bh * s)))
    cw, ch = min(cw, w), min(ch, h)
    x0 = int(rng.integers(0, w - cw + 1))
    y0 = int(rng.integers(0, h - ch + 1))
    return x0, y0, cw, ch


def photometric(g: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Gorevi: uint8 gri goruntuye rastgele kontrast/parlaklik/gama (LUT), bulaniklik ve gurultu."""
    a = rng.uniform(0.7, 1.3)                    # kontrast
    b = rng.uniform(-25.0, 25.0)                 # parlaklik | Birim: gri seviye
    gam = np.exp(rng.uniform(np.log(0.7), np.log(1.4)))
    lut = np.arange(256, dtype=np.float32)
    lut = np.clip((lut - 128.0) * a + 128.0 + b, 0, 255) / 255.0
    lut = np.clip(255.0 * lut ** gam + 0.5, 0, 255).astype(np.uint8)
    g = cv2.LUT(g, lut)
    if rng.random() < 0.2:
        g = cv2.GaussianBlur(g, (3, 3), rng.uniform(0.3, 1.0))
    if rng.random() < 0.2:
        n = rng.normal(0.0, rng.uniform(1.0, 4.0), g.shape)
        g = np.clip(g.astype(np.float32) + n, 0, 255).astype(np.uint8)
    return g


def sample_view(gray: np.ndarray, pts: np.ndarray, sig: np.ndarray, out_wh: Tuple[int, int],
                aug: AugCfg, rng: np.random.Generator) -> Tuple[np.ndarray, np.ndarray]:
    """Gorevi: kaynak gri goruntu + noktalar -> (uint8 [H, W] girdi, float32 [H/4, W/4] yogunluk).

    gray: kaynak uint8 [h, w]; pts: (N,2) kaynak [x, y]; sig: (N,) kaynak piksel cinsinden sigma
    (density.point_sigmas; NaN = yedek sigma). Donus yogunluk toplami = kutudaki nokta sayisi.
    """
    h, w = gray.shape
    W, H = out_wh
    if rng.random() < aug.p_full:
        x0, y0, cw, ch = 0, 0, w, h               # tam kare: test ve kartla ayni sikistirma
    else:
        x0, y0, cw, ch = _crop_box(w, h, rng.uniform(aug.scale_min, aug.scale_max), rng)
    sx, sy = W / cw, H / ch
    g = cv2.resize(gray[y0:y0 + ch, x0:x0 + cw], (W, H), interpolation=cv2.INTER_AREA)
    if len(pts):
        m = (pts[:, 0] >= x0) & (pts[:, 0] < x0 + cw) & (pts[:, 1] >= y0) & (pts[:, 1] < y0 + ch)
        p = (pts[m] - np.array([x0, y0], np.float32)) * np.array([sx, sy], np.float32)
        s = sig[m] * np.float32((sx + sy) / 2.0)
    else:
        p, s = np.zeros((0, 2), np.float32), np.zeros(0, np.float32)
    d = downsample_sum(density_fast(p, s, (W, H)), OUT_STRIDE)
    if aug.hflip and rng.random() < 0.5:
        g, d = g[:, ::-1], d[:, ::-1]
    if aug.photometric:
        g = photometric(np.ascontiguousarray(g), rng)
    return np.ascontiguousarray(g), np.ascontiguousarray(d, dtype=np.float32)
