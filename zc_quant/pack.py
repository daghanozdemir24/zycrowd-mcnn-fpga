"""zc_quant/pack.py -- agirlik, requant ve oznitelik haritasi paketleme (64-bit word duzeni).

Duzenler (docs/MODEL_FORMAT.md):
  * Agirlik: W[Cout,Cin,K,K] -> 8'e pad -> (G,Tm,Hc,Tn,Ky,Kx) -> (G,Ky,Kx,Hc,Tm,Tn) -> flatten.
    HLS'te kelime i -> lane (i % 8), adres (i // 8) = g*taps + t.
  * x8 katman agirligi: W'[co][j][ky][kxi] = W[co][0][ky][8*kxi + j] (8*kxi+j >= K ise 0), Hc=1.
  * q blogu: int32 bias[cout_pad] + uint32 mq[cout_pad].
  * Oznitelik haritasi: duzlemsel NCHW8c, her 8 kanal bir duzlem, her piksel bir 64-bit word,
    kanal 0 en dusuk bayt; her duzlem (rows, stride) boyutunda ve sifir dolgulu.
"""
from __future__ import annotations

import numpy as np

from .fmt import ZC_TM, ZC_TN, ZC_X8_PAD

WORD_BYTES: int = 8   # Gorevi: 64-bit word bayt sayisi | Birim: bayt | Bagimlilik: conv_engine.h word_t


def ceil_to(x: int, a: int) -> int:
    """Gorevi: x'i a'nin katina yukari yuvarlar."""
    return (x + a - 1) // a * a


def pack_weights(wq: np.ndarray) -> bytes:
    """Gorevi: normal katman agirliklarini HLS okuma sirasina paketler.

    wq: int8 [Cout, Cin, K, K] (dolgusuz). Donus: bytes, uzunluk = cout_pad/8 * K*K*Hc * 64.
    """
    cout, cin, k, k2 = wq.shape
    assert k == k2
    cp, ip = ceil_to(cout, ZC_TM), ceil_to(cin, ZC_TN)
    w = np.zeros((cp, ip, k, k), dtype=np.int8)
    w[:cout, :cin] = wq
    g, hc = cp // ZC_TM, ip // ZC_TN
    w = w.reshape(g, ZC_TM, hc, ZC_TN, k, k).transpose(0, 4, 5, 2, 1, 3)  # (G,Ky,Kx,Hc,Tm,Tn)
    return np.ascontiguousarray(w).tobytes()


def x8_weights(wq: np.ndarray) -> np.ndarray:
    """Gorevi: ilk katman agirligini x8 bicimine donusturur.

    wq: int8 [Cout, 1, K, K]. Donus: int8 [Cout, 8, K, ceil(K/8)] (Cin=8 kanal = j, Kx = kxi).
    """
    cout, cin, k, _ = wq.shape
    assert cin == 1
    kx_taps = (k + 7) // 8
    out = np.zeros((cout, ZC_TN, k, kx_taps), dtype=np.int8)
    for kxi in range(kx_taps):
        for j in range(ZC_TN):
            kx = 8 * kxi + j
            if kx < k:
                out[:, j, :, kxi] = wq[:, 0, :, kx]
    return out


def pack_weights_x8(wq: np.ndarray) -> bytes:
    """Gorevi: x8 katman agirliklarini paketler (Hc = 1, Kx = ceil(K/8))."""
    w8 = x8_weights(wq)                          # [Cout, 8, K, Kx]
    cout, _, k, kx = w8.shape
    cp = ceil_to(cout, ZC_TM)
    w = np.zeros((cp, ZC_TN, k, kx), dtype=np.int8)
    w[:cout] = w8
    g = cp // ZC_TM
    w = w.reshape(g, ZC_TM, 1, ZC_TN, k, kx).transpose(0, 4, 5, 2, 1, 3)
    return np.ascontiguousarray(w).tobytes()


def unpack_wbuf(blob: bytes, cout_pad: int, taps: int) -> np.ndarray:
    """Gorevi: paketlenmis blogu HLS wbuf gorunumune acar: int8 [G, taps, Tm, Tn]."""
    g = cout_pad // ZC_TM
    return np.frombuffer(blob, dtype=np.int8).reshape(g, taps, ZC_TM, ZC_TN)


def pack_q(bias_q: np.ndarray, mq: np.ndarray, cout_pad: int) -> bytes:
    """Gorevi: int32 bias[cout_pad] + uint32 mq[cout_pad] blogu (dolgu kanallarinda bias=0, mq=1<<16|M_MIN)."""
    b = np.zeros(cout_pad, dtype="<i4")
    q = np.full(cout_pad, (1 << 16) | (1 << 14), dtype="<u4")   # dolgu kanali: gecerli ama etkisiz
    b[: len(bias_q)] = bias_q
    q[: len(mq)] = mq
    return b.tobytes() + q.tobytes()


def to_nchw8c(fm_hwc: np.ndarray, pad: int, c_pad: int | None = None) -> bytes:
    """Gorevi: HWC uint8 haritayi dolgulu duzlemsel NCHW8c bayt dizisine cevirir.

    fm_hwc: uint8 [H, W, C]; pad: her kenara sifir; c_pad: 8'e dolgulu kanal (varsayilan ceil8(C)).
    Donus uzunlugu = (c_pad/8) * (H+2p) * (W+2p) * 8.
    """
    h, w, c = fm_hwc.shape
    cp = c_pad or ceil_to(c, ZC_TN)
    out = np.zeros((cp // ZC_TN, h + 2 * pad, w + 2 * pad, ZC_TN), dtype=np.uint8)
    full = np.zeros((h, w, cp), dtype=np.uint8)
    full[:, :, :c] = fm_hwc
    out[:, pad:pad + h, pad:pad + w, :] = full.reshape(h, w, cp // ZC_TN, ZC_TN).transpose(2, 0, 1, 3)
    return out.tobytes()


def from_nchw8c(buf: bytes, c_pad: int, rows: int, stride: int) -> np.ndarray:
    """Gorevi: NCHW8c baytlarini [G, rows, stride, 8] uint8 dizisine acar (dolgu dahil)."""
    return np.frombuffer(buf, dtype=np.uint8, count=(c_pad // ZC_TN) * rows * stride * ZC_TN).reshape(
        c_pad // ZC_TN, rows, stride, ZC_TN)


def make_x8(gray: np.ndarray, pad: int = ZC_X8_PAD) -> bytes:
    """Gorevi: gri goruntuden x8 tamponu uretir: x8[Y][X][j] = gp[Y][X+j] (gp = pad'li gri, sagda +7 sifir).

    gray: uint8 [H, W]. Donus: tek duzlem, (H+2p) x (W+2p) word, PS cam/zc_x8.c ile bayt bayt ayni.
    """
    h, w = gray.shape
    gp = np.zeros((h + 2 * pad, w + 2 * pad + ZC_TN - 1), dtype=np.uint8)
    gp[pad:pad + h, pad:pad + w] = gray
    stride = w + 2 * pad
    x8 = np.stack([gp[:, j:j + stride] for j in range(ZC_TN)], axis=-1)   # [H+2p, W+2p, 8]
    return np.ascontiguousarray(x8).tobytes()
