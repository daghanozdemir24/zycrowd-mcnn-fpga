"""zc_quant/export.py -- model.bin ve model_params.h uretimi (TEK ikili sozlesme).

Girdi: qparams.npz (calibrate.py veya qat.py uretir) ya da --random (donanim bring-up icin
rastgele ama gercekci dagilimli INT8 model). Cikti:
    artifacts/model/model.bin        -- SD karttaki 0:/ZYCROWD/MODEL.BIN ile ayni
    artifacts/model/model_params.h   -- ayni baytlar, C dizisi (zc_ps_app/app/src/generated/)
Kullanim:
    python -m zc_quant.export --qparams artifacts/model/qparams.npz
    python -m zc_quant.export --random --seed 1
"""
from __future__ import annotations

import argparse
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np

from zc_ml.config import IMG_H, IMG_W, LayerSpec, layer_specs
from . import fmt
from .fmt import (FLAG_POOL, FLAG_PSONLY, FLAG_RELU, FLAG_X8IN, ZC_ALIGN, ZC_BLOB_OFF, ZC_FUSE_CH,
                  ZC_FUSE_W_LEN, ZC_TM, ZC_TN, ZC_X8_PAD, LayerDesc, ModelHeader, align_up)
from .golden import conv_direct_int, pool2x2
from .pack import ceil_to, pack_q, pack_weights, pack_weights_x8
from .requant import compute_mq, pack_mq, requant

DEFAULT_OUT_DIR: str = "artifacts/model"     # Gorevi: cikti klasoru | Birim: yol | Bagimlilik: scripts/zc_sync.sh MODEL
MODEL_BIN_NAME: str = "model.bin"            # Gorevi: dosya adi | Bagimlilik: zc_sync.sh, tb_conv_engine.cpp TB_MODEL_FILE
PARAMS_H_NAME: str = "model_params.h"        # Gorevi: gomulu C dizisi dosyasi | Bagimlilik: zc_ps_app main.c ZC_USE_EMBEDDED_MODEL
PARAMS_ARRAY: str = "zc_model_bin"           # Gorevi: C dizi adi | Bagimlilik: zc_ps_app/app/src/storage/zc_sd.c
RANDOM_TARGET_P: float = 99.5                # Gorevi: rastgele modelde M secimi icin birikim yuzdeligi | Birim: yuzde
RANDOM_TARGET_Y: float = 200.0               # Gorevi: o yuzdelikteki birikimin eslenecegi UINT8 degeri | Birim: UINT8


@dataclass
class QuantLayer:
    name: str               # Gorevi: katman adi (L1..S4) | Bagimlilik: zc_ml.config.MCNN_LAYERS
    wq: np.ndarray          # Gorevi: int8 [Cout, Cin, K, K], [-127, 127] | Birim: INT8
    bias_q: np.ndarray      # Gorevi: int32 [Cout] = round(b / (s_in*s_w)) | Birim: INT32
    m: np.ndarray           # Gorevi: requant carpani [Cout] | Birim: uint15
    sh: np.ndarray          # Gorevi: requant kaydirmasi [Cout] | Birim: bit
    s_in: float = 1.0       # Gorevi: girdi olcegi (debug) | Birim: float
    s_out: float = 1.0      # Gorevi: cikis olcegi | Birim: float


@dataclass
class QuantFuse:
    w_eff: np.ndarray       # Gorevi: float32 [30] = w_fuse[c] * s_out(sutun(c)) | Birim: float32
    bias: float             # Gorevi: fuse bias (yogunluk*DENSITY_SCALE biriminde) | Birim: float32
    relu: bool = True       # Gorevi: fuse ciktisina piksel basina ReLU | Bagimlilik: F tanimlayicisi ZC_FLAG_RELU


def build_descs(specs: List[LayerSpec], img_w: int = IMG_W, img_h: int = IMG_H,
                fuse_relu: bool = True) -> List[LayerDesc]:
    """Gorevi: katman tablosundan ofsetsiz tanimlayicilari uretir (slot ve dolgu kurallari burada)."""
    out: List[LayerDesc] = []
    by_col = {}
    for s in specs:
        by_col.setdefault(s.column, []).append(s)
    for s in specs:
        if s.name == "F":
            out.append(LayerDesc(column=fmt.COL_FUSE, index=s.index, k=1,
                                 flags=FLAG_PSONLY | (FLAG_RELU if fuse_relu else 0), kx_step=1, kx_taps=1,
                                 cin_pad=ZC_FUSE_W_LEN, cout_pad=1, w=img_w // 4, h=img_h // 4,
                                 s_out=1.0 / fmt.ZC_DENSITY_SCALE))
            continue
        col = by_col[s.column]
        nxt = col[s.level + 1] if s.level + 1 < len(col) else None
        x8 = s.level == 0
        div = 1 << min(s.level, 2)
        w, h = img_w // div, img_h // div
        pad_in = s.k // 2
        pad_out = nxt.k // 2 if nxt else 0
        w_out = w // 2 if s.pool else w
        in_slot = [fmt.ZC_SLOT_X8, fmt.ZC_SLOT_TMP_A, fmt.ZC_SLOT_TMP_B, fmt.ZC_SLOT_TMP_A][s.level]
        out_slot = [fmt.ZC_SLOT_TMP_A, fmt.ZC_SLOT_TMP_B, fmt.ZC_SLOT_TMP_A,
                    [fmt.ZC_SLOT_OUT_L, fmt.ZC_SLOT_OUT_M, fmt.ZC_SLOT_OUT_S][s.column]][s.level]
        out.append(LayerDesc(
            column=s.column, index=s.index, k=s.k,
            flags=FLAG_RELU | (FLAG_POOL if s.pool else 0) | (FLAG_X8IN if x8 else 0),
            kx_step=8 if x8 else 1, kx_taps=(s.k + 7) // 8 if x8 else s.k,
            pad_in=pad_in, pad_out=pad_out,
            cin_pad=ZC_TN if x8 else ceil_to(s.cin, ZC_TN), cout_pad=ceil_to(s.cout, ZC_TM),
            w=w, h=h,
            in_stride=(w + 2 * ZC_X8_PAD) if x8 else (w + 2 * pad_in),
            out_stride=w_out + 2 * pad_out,
            in_slot=in_slot, out_slot=out_slot))
    return out


def assemble(layers: List[QuantLayer], fuse: QuantFuse, specs: List[LayerSpec]) -> bytes:
    """Gorevi: header + 13 tanimlayici + 64 B hizali blob birlestirir ve CRC32 yazar."""
    descs = build_descs(specs, fuse_relu=fuse.relu)
    blob = bytearray(ZC_BLOB_OFF)
    for d, ql, s in zip(descs[:-1], layers, specs[:-1]):
        assert ql.name == s.name
        wbytes = pack_weights_x8(ql.wq) if d.flags & FLAG_X8IN else pack_weights(ql.wq)
        d.w_off, d.w_bytes = len(blob), len(wbytes)
        assert d.w_bytes == d.cout_g * d.taps * 64, (s.name, d.w_bytes, d.taps)
        blob += wbytes
        blob += bytes(align_up(len(blob)) - len(blob))
        d.q_off = len(blob)
        mq = np.array([pack_mq(int(m), int(sh)) for m, sh in zip(ql.m, ql.sh)], dtype=np.uint32)
        blob += pack_q(ql.bias_q.astype(np.int32), mq, d.cout_pad)
        blob += bytes(align_up(len(blob)) - len(blob))
        d.s_in, d.s_out = float(ql.s_in), float(ql.s_out)
    F = descs[-1]
    fw = np.zeros(ZC_FUSE_W_LEN, dtype="<f4")
    fw[:ZC_FUSE_CH] = fuse.w_eff
    F.w_off, F.w_bytes = len(blob), fw.nbytes
    blob += fw.tobytes()
    blob += bytes(align_up(len(blob)) - len(blob))
    F.q_off = len(blob)
    blob += struct.pack("<f", float(fuse.bias)) + bytes(ZC_ALIGN - 4)
    for d in descs:
        o = fmt.ZC_DESC_OFF + d.index * fmt.ZC_DESC_BYTES
        blob[o:o + fmt.ZC_DESC_BYTES] = d.pack()
    hdr = ModelHeader(blob_bytes=len(blob) - ZC_BLOB_OFF)
    hdr.crc32 = zlib.crc32(bytes(blob[fmt.ZC_DESC_OFF:])) & 0xFFFFFFFF
    blob[0:fmt.ZC_HDR_BYTES] = hdr.pack()
    if len(blob) > fmt.ZC_MODEL_MAX_BYTES:
        raise ValueError(f"model.bin {len(blob)} B > ZC_MODEL_MAX_BYTES")
    return bytes(blob)


def write_params_h(blob: bytes, path: Path) -> None:
    """Gorevi: ayni baytlari C dizisi olarak yazar (SD karttan once ve birim testlerinde)."""
    lines = ["/* OTOMATIK URETILDI: zc_quant/export.py -- ELLE DUZENLEMEYIN */",
             "#ifndef ZC_MODEL_PARAMS_H", "#define ZC_MODEL_PARAMS_H", "#include <stdint.h>",
             f"#define ZC_MODEL_BIN_BYTES {len(blob)}u  /* Gorevi: gomulu model boyutu | Birim: bayt */",
             f"static const uint8_t {PARAMS_ARRAY}[ZC_MODEL_BIN_BYTES] __attribute__((aligned(64))) = {{"]
    for i in range(0, len(blob), 16):
        lines.append("  " + ", ".join(f"0x{b:02X}" for b in blob[i:i + 16]) + ",")
    lines += ["};", "#endif /* ZC_MODEL_PARAMS_H */", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def make_random_qmodel(variant: str = "mcnn", seed: int = 1,
                       gray: Optional[np.ndarray] = None) -> Tuple[List[QuantLayer], QuantFuse]:
    """Gorevi: egitimsiz, ama doymayan dagilimli rastgele INT8 model (Faz 3-5 donanim bring-up).

    M her kanal icin, kalibrasyon goruntusundeki birikimin RANDOM_TARGET_P yuzdeligi
    RANDOM_TARGET_Y'ye eslenecek sekilde secilir; boylece cikislar 0..255'e yayilir.
    """
    rng = np.random.default_rng(seed)
    specs = layer_specs(variant)
    if gray is None:
        from .vectors import synthetic_gray
        gray = synthetic_gray(seed)
    layers: List[QuantLayer] = []
    for col in (fmt.COL_L, fmt.COL_M, fmt.COL_S):
        x = gray[:, :, None]
        for s in [s for s in specs if s.column == col]:
            wq = np.clip(rng.normal(0, 40, (s.cout, s.cin, s.k, s.k)), -127, 127).astype(np.int8)
            bias = rng.integers(-500, 500, s.cout).astype(np.int32)
            acc = conv_direct_int(x, wq, bias, s.k // 2)
            ms, shs = [], []
            for c in range(s.cout):
                p = float(np.percentile(np.maximum(acc[..., c], 0), RANDOM_TARGET_P))
                M = min(0.5, max(RANDOM_TARGET_Y / max(p, 1.0), 2e-5))
                m, sh = compute_mq(M)
                ms.append(m)
                shs.append(sh)
            m_arr, sh_arr = np.array(ms), np.array(shs)
            y = requant(acc, m_arr, sh_arr)
            x = pool2x2(y) if s.pool else y
            layers.append(QuantLayer(s.name, wq, bias, m_arr, sh_arr))
    layers.sort(key=lambda q: [s.name for s in specs].index(q.name))
    fuse = QuantFuse(w_eff=rng.normal(0, 0.05, ZC_FUSE_CH).astype(np.float32), bias=0.0)
    return layers, fuse


def load_qparams(path: Path, variant: str) -> Tuple[List[QuantLayer], QuantFuse]:
    """Gorevi: calibrate.py/qat.py'nin yazdigi qparams.npz'yi okur.
    Anahtarlar: <ad>_wq, <ad>_bias, <ad>_m, <ad>_sh, <ad>_s_in, <ad>_s_out, F_w, F_b, F_relu.
    F_relu yoksa (eski npz, ReLU'suz egitilmis model) False kabul edilir; boylece eski davranis korunur."""
    z = np.load(path)
    layers = [QuantLayer(s.name, z[f"{s.name}_wq"], z[f"{s.name}_bias"], z[f"{s.name}_m"], z[f"{s.name}_sh"],
                         float(z[f"{s.name}_s_in"]), float(z[f"{s.name}_s_out"]))
              for s in layer_specs(variant) if s.name != "F"]
    relu = bool(z["F_relu"]) if "F_relu" in z.files else False
    return layers, QuantFuse(z["F_w"].astype(np.float32), float(z["F_b"]), relu)


def main(argv: Optional[List[str]] = None) -> None:
    ap = argparse.ArgumentParser(description="ZyCrowd model.bin export")
    ap.add_argument("--qparams", type=Path, help="calibrate.py / qat.py ciktisi (npz)")
    ap.add_argument("--random", action="store_true", help="bring-up icin rastgele INT8 model")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--variant", default="mcnn", choices=["mcnn", "mcnn_half"])
    ap.add_argument("--out", type=Path, default=Path(DEFAULT_OUT_DIR))
    a = ap.parse_args(argv)
    if bool(a.qparams) == bool(a.random):
        ap.error("--qparams veya --random'dan tam olarak biri verilmeli")
    layers, fuse = make_random_qmodel(a.variant, a.seed) if a.random else load_qparams(a.qparams, a.variant)
    blob = assemble(layers, fuse, layer_specs(a.variant))
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / MODEL_BIN_NAME).write_bytes(blob)
    write_params_h(blob, a.out / PARAMS_H_NAME)
    print(f"[zc_quant.export] {a.out / MODEL_BIN_NAME}: {len(blob)} B, CRC32=0x{ModelHeader.unpack(blob).crc32:08X}")


if __name__ == "__main__":
    main()
