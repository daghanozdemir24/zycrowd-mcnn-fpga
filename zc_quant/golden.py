"""zc_quant/golden.py -- NumPy int64 ALTIN MODEL (conv_engine ile bayt bayt ayni cikti).

Ilke: Altin model agirliklari model.bin'in KENDISINDEN okur ve DDR slotlarini taklit eder.
Boylece export / paketleme hatalari da yakalanir. Zincir:
    PyTorch float -> fake-quant -> GoldenModel (bu dosya) == HLS C-sim == Co-sim == kart
Slot davranisi conv_engine ile ayni: motor cikis duzlemlerinin TAMAMINI (sifir dolgu dahil)
yazar; bu yuzden slot yeniden kullanimi guvenlidir.
"""
from __future__ import annotations

import struct
import zlib
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from . import fmt
from .fmt import (FLAG_POOL, FLAG_PSONLY, FLAG_RELU, FLAG_X8IN, LAYER_NAMES, ZC_FM_SLOT_BYTES, ZC_FM_SLOTS,
                  ZC_FUSE_CH, ZC_FUSE_W_LEN, ZC_TM, ZC_TN, ZC_X8_PAD, LayerDesc, ModelHeader)
from .pack import from_nchw8c, make_x8, unpack_wbuf
from .requant import requant, unpack_mq


class ModelFormatError(ValueError):
    """model.bin sozlesmeye uymuyor (magic / surum / CRC / yerlesim)."""


def check_blob(blob: bytes) -> Tuple[ModelHeader, List[LayerDesc]]:
    """Gorevi: layer_scheduler.c zc_model_validate() ile ayni kontrolleri Python'da yapar."""
    if len(blob) < fmt.ZC_BLOB_OFF or len(blob) > fmt.ZC_MODEL_MAX_BYTES:
        raise ModelFormatError(f"boyut {len(blob)} gecersiz")
    h = ModelHeader.unpack(blob)
    if h.magic != fmt.ZC_MAGIC:
        raise ModelFormatError(f"magic 0x{h.magic:08X}")
    if h.version != fmt.ZC_FORMAT_VERSION:
        raise ModelFormatError(f"surum 0x{h.version:04X}")
    if (h.n_layers, h.desc_off, h.blob_off, h.tn, h.tm) != (fmt.ZC_N_LAYERS, fmt.ZC_DESC_OFF, fmt.ZC_BLOB_OFF,
                                                              ZC_TN, ZC_TM) or h.blob_bytes % fmt.ZC_ALIGN:
        raise ModelFormatError("yerlesim alanlari tutarsiz")
    end = h.blob_off + h.blob_bytes
    if end > len(blob):
        raise ModelFormatError("blob dosya sonunu asiyor")
    crc = zlib.crc32(blob[h.desc_off:end]) & 0xFFFFFFFF
    if crc != h.crc32:
        raise ModelFormatError(f"CRC 0x{crc:08X} != 0x{h.crc32:08X}")
    descs = [LayerDesc.unpack(blob[h.desc_off + i * fmt.ZC_DESC_BYTES:]) for i in range(h.n_layers)]
    for i, d in enumerate(descs):
        pl = i < fmt.ZC_N_PL_LAYERS
        if d.index != i or d.w_off % fmt.ZC_ALIGN or d.q_off % fmt.ZC_ALIGN:
            raise ModelFormatError(f"tanimlayici {i} hizalama/indeks hatasi")
        if d.w_off + d.w_bytes > end or d.q_off + (d.cout_pad * 8 if pl else 4) > end:
            raise ModelFormatError(f"tanimlayici {i} agirlik/bias blogu dosya disina tasiyor")
        if pl and (d.flags & FLAG_PSONLY or d.cin_pad % ZC_TN or d.cout_pad % ZC_TM or d.h % 2
                   or d.w > fmt.ZC_MAX_W or d.k > fmt.ZC_MAX_K
                   or d.in_slot >= fmt.ZC_FM_SLOTS or d.out_slot >= fmt.ZC_FM_SLOTS):
            raise ModelFormatError(f"tanimlayici {i} PL kurallarina uymuyor")
        if not pl and not d.flags & FLAG_PSONLY:
            raise ModelFormatError(f"tanimlayici {i} PS katmani olmali")
    return h, descs


def conv_direct_int(x_hwc: np.ndarray, wq: np.ndarray, bias_q: np.ndarray, pad: int) -> np.ndarray:
    """Gorevi: paketlemeden BAGIMSIZ referans konvolusyon (testler ve rastgele model kalibrasyonu icin).

    x_hwc: uint8 [H, W, Cin]; wq: int8 [Cout, Cin, K, K]; bias_q: int32 [Cout]; pad: K//2.
    Donus: int64 [H, W, Cout] birikim (ReLU/requant oncesi).
    """
    k = wq.shape[2]
    xp = np.pad(x_hwc.astype(np.int64), ((pad, pad), (pad, pad), (0, 0)))
    win = sliding_window_view(xp, (k, k), axis=(0, 1))              # [H, W, Cin, K, K]
    return np.einsum("hwckl,ockl->hwo", win, wq.astype(np.int64)) + bias_q.astype(np.int64)


def pool2x2(y: np.ndarray) -> np.ndarray:
    """Gorevi: [H, W, C] uint8 icin 2x2 max-pool (H, W cift)."""
    h, w, c = y.shape
    return y.reshape(h // 2, 2, w // 2, 2, c).max(axis=(1, 3))


class GoldenModel:
    """model.bin okuyup conv_engine + PS fuse davranisini birebir taklit eden model."""

    def __init__(self, src: str | Path | bytes):
        self.blob: bytes = Path(src).read_bytes() if not isinstance(src, (bytes, bytearray)) else bytes(src)
        self.hdr, self.descs = check_blob(self.blob)        # Gorevi: dogrulanmis header + 13 tanimlayici
        self.slots: List[bytearray] = [bytearray(ZC_FM_SLOT_BYTES) for _ in range(ZC_FM_SLOTS)]  # Gorevi: DDR slot taklidi

    # --- blob erisimi ---
    def wbuf(self, d: LayerDesc) -> np.ndarray:
        """Gorevi: HLS wbuf gorunumu int8 [G, taps, Tm, Tn]."""
        return unpack_wbuf(self.blob[d.w_off:d.w_off + d.w_bytes], d.cout_pad, d.taps)

    def qparams(self, d: LayerDesc) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Gorevi: (bias int32[cout_pad], m[cout_pad], sh[cout_pad])."""
        n = d.cout_pad
        bias = np.frombuffer(self.blob, dtype="<i4", count=n, offset=d.q_off).astype(np.int64)
        mq = np.frombuffer(self.blob, dtype="<u4", count=n, offset=d.q_off + 4 * n)
        m, sh = unpack_mq(mq.astype(np.int64))
        return bias, m, sh

    # --- tek PL katmani ---
    def run_pl_layer(self, d: LayerDesc) -> bytes:
        """Gorevi: conv_engine'in yaptigini yapar; cikis slotuna yazar ve yazilan baytlari dondurur."""
        x8 = bool(d.flags & FLAG_X8IN)
        cin_g = d.cin_g
        dp = (ZC_X8_PAD - d.pad_in) if x8 else 0           # Gorevi: x8 ortak tamponundaki fazla dolgu | Birim: piksel
        rows = d.in_rows
        inp = from_nchw8c(bytes(self.slots[d.in_slot]), cin_g * ZC_TN, rows, d.in_stride).astype(np.int64)
        wb = self.wbuf(d).astype(np.int64)                   # [G, taps, Tm, Tn]
        bias, m, sh = self.qparams(d)
        acc = np.broadcast_to(bias, (d.h, d.w, d.cout_pad)).copy()
        for ky in range(d.k):
            for kxi in range(d.kx_taps):
                x0 = dp + kxi * d.kx_step
                for hc in range(cin_g):
                    t = (ky * d.kx_taps + kxi) * cin_g + hc  # compute_tile sayac sirasi: hc en icte
                    xs = inp[hc, dp + ky:dp + ky + d.h, x0:x0 + d.w, :]          # [h, w, Tn]
                    wt = wb[:, t].reshape(d.cout_pad, ZC_TN)                     # [cout_pad, Tn]
                    acc += xs @ wt.T
        y = requant(acc, m, sh)                              # ReLU + doyurma + yuvarlama dahil
        if d.flags & FLAG_POOL:
            y = pool2x2(y)
        out = np.zeros((d.cout_g, d.out_rows, d.out_stride, ZC_TM), dtype=np.uint8)
        ho, wo = y.shape[:2]
        out[:, d.pad_out:d.pad_out + ho, d.pad_out:d.pad_out + wo, :] = \
            y.reshape(ho, wo, d.cout_g, ZC_TM).transpose(2, 0, 1, 3)
        b = out.tobytes()
        self.slots[d.out_slot][:len(b)] = b
        return b

    # --- PS fuse ---
    def fuse(self, d: LayerDesc) -> Tuple[np.ndarray, float]:
        """Gorevi: post/zc_fuse.c ile ayni float32 hesap. Donus: (D [h,w] float32, sayim)."""
        w_eff = np.frombuffer(self.blob, dtype="<f4", count=ZC_FUSE_W_LEN, offset=d.w_off)[:ZC_FUSE_CH]
        bias = struct.unpack_from("<f", self.blob, d.q_off)[0]
        chans = []
        for name, need in (("L4", 8), ("M4", 10), ("S4", 12)):
            dl = self.descs[LAYER_NAMES.index(name)]
            a = from_nchw8c(bytes(self.slots[dl.out_slot]), dl.cout_pad, dl.out_rows, dl.out_stride)
            hwc = a[:, dl.pad_out:dl.pad_out + dl.h_out, dl.pad_out:dl.pad_out + dl.w_out, :] \
                .transpose(1, 2, 0, 3).reshape(dl.h_out, dl.w_out, dl.cout_pad)
            chans.append(hwc[:, :, :need])
        q = np.concatenate(chans, axis=2).astype(np.float32)   # [h, w, 30]
        D = (q @ w_eff.astype(np.float32) + np.float32(bias)).astype(np.float32)
        if d.flags & FLAG_RELU:                 # Gorevi: orijinal MCNN gibi piksel basina ReLU (negatif sayim olmaz)
            D = np.maximum(D, np.float32(0.0))
        count = float(D.sum(dtype=np.float64)) / float(self.hdr.density_scale)
        return D, count

    # --- tum ag ---
    def run(self, gray: np.ndarray) -> Dict[str, object]:
        """Gorevi: gri goruntu [IMG_H, IMG_W] uint8 -> {"x8": bytes, "L1".."S4": bytes, "F": float32 bytes, "count": float}."""
        assert gray.dtype == np.uint8 and gray.shape == (self.hdr.in_h, self.hdr.in_w)
        res: Dict[str, object] = {}
        x8 = make_x8(gray)
        self.slots[fmt.ZC_SLOT_X8][:len(x8)] = x8
        res["x8"] = x8
        for i, d in enumerate(self.descs):
            if d.flags & FLAG_PSONLY:
                D, count = self.fuse(d)
                res["F"] = D.tobytes()
                res["count"] = count
            else:
                res[LAYER_NAMES[i]] = self.run_pl_layer(d)
        return res
