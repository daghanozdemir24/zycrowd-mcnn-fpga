"""zc_quant/requant.py -- tamsayi requantization (donanimla BIT-EXACT).

Formul (conv_engine.cpp requant() ile ayni):
    y = clamp(((min(max(acc, 0), ACC_MAX) * m + 2**(sh-1)) >> sh), 0, 255)
Gercek carpan M = s_in * s_w[c] / s_out  ~=  m * 2**-sh,  m in [2^14, 2^15).
Uyari: np.round "banker's rounding" yapar; burada asla float yuvarlama kullanilmaz.
"""
from __future__ import annotations

from typing import Tuple

import numpy as np

ACC_MAX: int = (1 << 24) - 1   # Gorevi: carpim oncesi doyurma | Birim: INT | Bagimlilik: model_format.h ZC_REQ_ACC_MAX
M_MIN: int = 1 << 14           # Gorevi: m alt siniri | Birim: uint15 | Bagimlilik: ZC_REQ_M_MIN
M_MAX: int = (1 << 15) - 1     # Gorevi: m ust siniri | Birim: uint15 | Bagimlilik: ZC_REQ_M_MAX
SH_MIN: int = 1                # Gorevi: sh alt siniri | Birim: bit | Bagimlilik: ZC_REQ_SH_MIN
SH_MAX: int = 47               # Gorevi: sh ust siniri | Birim: bit | Bagimlilik: ZC_REQ_SH_MAX
M_FRAC_BITS: int = 15          # Gorevi: m'nin kesir bit sayisi (M_norm in [0.5,1) -> m = M_norm * 2^15) | Birim: bit
UINT8_MAX: int = 255           # Gorevi: aktivasyon ust siniri | Birim: UINT8


def compute_mq(M: float) -> Tuple[int, int]:
    """Gorevi: gercek carpan M'yi (m, sh) ikilisine cevirir.

    M: 0 < M < 1 olmali (s_in*s_w/s_out). Donus: (m, sh) ve M ~= m * 2**-sh.
    Ayrica 255/M < 2^24 kontrolu yapilir: aksi halde ACC_MAX doyurmasi sonucu degistirir.
    """
    if not (0.0 < M < 1.0):
        raise ValueError(f"requant carpani 0<M<1 olmali, M={M}")
    if UINT8_MAX / M >= ACC_MAX + 1:
        raise ValueError(f"255/M={UINT8_MAX / M:.3e} >= 2^24: s_out cok kucuk, ACC_MAX doyurmasi sonucu bozar")
    sh0 = 0                   # Gorevi: normalizasyon kaydirmasi | Birim: bit
    Mn = float(M)             # Gorevi: [0.5, 1) araligina normalize edilen M
    while Mn < 0.5:
        Mn *= 2.0
        sh0 += 1
    m = int(Mn * (1 << M_FRAC_BITS) + 0.5)   # half-up (pozitif sayida float+0.5 dogru)
    if m == (1 << M_FRAC_BITS):
        m >>= 1
        sh0 -= 1
    sh = sh0 + M_FRAC_BITS
    if not (M_MIN <= m <= M_MAX and SH_MIN <= sh <= SH_MAX):
        raise ValueError(f"(m={m}, sh={sh}) aralik disi")
    return m, sh


def pack_mq(m: int, sh: int) -> int:
    """Gorevi: mq = (sh << 16) | m (model_format.h ZC_MQ_PACK ile ayni)."""
    return ((sh & 0x3F) << 16) | (m & 0x7FFF)


def unpack_mq(mq: int) -> Tuple[int, int]:
    """Gorevi: mq'dan (m, sh) cikarir (conv_engine requant() ile ayni bit alanlari)."""
    return mq & 0x7FFF, (mq >> 16) & 0x3F


def requant(acc: np.ndarray, m: np.ndarray, sh: np.ndarray) -> np.ndarray:
    """Gorevi: INT32/INT64 birikimi UINT8'e cevirir (son eksen = kanal, m/sh kanal basina).

    acc: [..., C] tamsayi; m, sh: [C]. Donus: [..., C] uint8.
    """
    a = np.clip(acc.astype(np.int64), 0, ACC_MAX)
    m64 = np.asarray(m, dtype=np.int64)
    sh64 = np.asarray(sh, dtype=np.int64)
    r = (a * m64 + (np.int64(1) << (sh64 - 1))) >> sh64
    return np.minimum(r, UINT8_MAX).astype(np.uint8)
