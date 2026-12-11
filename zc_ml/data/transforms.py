"""zc_ml/data/transforms.py -- gri donusum ve olcekleme (kartla AYNI on isleme).

Kural: Kartta (zc_ps_app cam/*) kullanilacak olcekleme yontemi ile burada egitimde kullanilan
ayni olmalidir. Karar: OpenCV INTER_AREA (alan ortalamasi). Kart tarafi HDMI 1280x720 karesinin
ortadaki 960x720 (4:3) bolgesini 6x6 blok ortalamasiyla 160x120'ye indirir; tam kat oranlarda
INTER_AREA ile esdegerdir.
Gri formul: OpenCV BGR2GRAY (0.299 R + 0.587 G + 0.114 B); kart: zc_src_hdmi.c ZC_GRAY_* katsayilari.
"""
from __future__ import annotations

import cv2
import numpy as np

GRAY_R_Q8: int = 77    # Gorevi: kartta kullanilan gri katsayisi R (0.299*256) | Birim: Q8 | Bagimlilik: cam/zc_src_hdmi.c ZC_GRAY_R_Q8
GRAY_G_Q8: int = 150   # Gorevi: G katsayisi (0.587*256) | Birim: Q8 | Bagimlilik: ZC_GRAY_G_Q8
GRAY_B_Q8: int = 29    # Gorevi: B katsayisi (0.114*256) | Birim: Q8 | Bagimlilik: ZC_GRAY_B_Q8


def to_gray_resized(img_bgr: np.ndarray, w: int, h: int) -> np.ndarray:
    """Gorevi: BGR uint8 -> gri uint8 [h, w] (INTER_AREA)."""
    g = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY) if img_bgr.ndim == 3 else img_bgr
    return cv2.resize(g, (w, h), interpolation=cv2.INTER_AREA)


def to_gray_q8(img_bgr: np.ndarray) -> np.ndarray:
    """Gorevi: kartin tamsayi gri formulunun Python ikizi ((77R + 150G + 29B) >> 8)."""
    b, g, r = (img_bgr[..., i].astype(np.uint32) for i in range(3))
    return ((GRAY_R_Q8 * r + GRAY_G_Q8 * g + GRAY_B_Q8 * b) >> 8).astype(np.uint8)


def block_mean(gray: np.ndarray, f: int) -> np.ndarray:
    """Gorevi: kartin f x f blok ortalamasi (tamsayi, asagi yuvarlama) -- zc_src_hdmi.c ile ayni."""
    h, w = gray.shape
    s = gray[:h // f * f, :w // f * f].reshape(h // f, f, w // f, f).astype(np.uint32).sum(axis=(1, 3))
    return (s // (f * f)).astype(np.uint8)


def resize_density(d: np.ndarray, w_out: int, h_out: int) -> np.ndarray:
    """Gorevi: yogunluk haritasini toplam koruyarak yeniden boyutlar."""
    s = float(d.sum())
    r = cv2.resize(d, (w_out, h_out), interpolation=cv2.INTER_AREA)
    rs = float(r.sum())
    return r * (s / rs) if rs > 0 else r
