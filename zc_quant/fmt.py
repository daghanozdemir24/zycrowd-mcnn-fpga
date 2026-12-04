"""zc_quant/fmt.py -- model.bin sozlesmesinin Python aynasi.

zc_contract/include/model_format.h ile BIREBIR ayni olmak zorundadir. Tutarlilik testi:
zc_verify/tests/test_contract_layout.py (C header'daki #define degerlerini okur ve gcc ile
derlenen sizeof/offsetof ciktisini struct.calcsize ile karsilastirir).
"""
from __future__ import annotations

import struct
from dataclasses import astuple, dataclass, field
from typing import List

# --- 1) Kimlik ve surum ------------------------------------------------------
ZC_MAGIC: int = 0x4E4E434D          # Gorevi: "MCNN" kimligi | Birim: uint32 LE | Bagimlilik: model_format.h ZC_MAGIC
ZC_FORMAT_VERSION: int = 0x0100     # Gorevi: sozlesme surumu | Birim: uint16 | Bagimlilik: ZC_FORMAT_VERSION

# --- 2) Ag / donanim -----------------------------------------------------------
ZC_N_LAYERS: int = 13               # Gorevi: tanimlayici sayisi | Bagimlilik: ZC_N_LAYERS
ZC_N_PL_LAYERS: int = 12            # Gorevi: PL katman sayisi | Bagimlilik: ZC_N_PL_LAYERS
ZC_TN: int = 8                      # Gorevi: giris kanal paketleme | Birim: kanal | Bagimlilik: ZC_TN
ZC_TM: int = 8                      # Gorevi: cikis kanal paketleme | Birim: kanal | Bagimlilik: ZC_TM
ZC_IMG_W: int = 160                 # Gorevi: giris genisligi | Birim: piksel | Bagimlilik: ZC_IMG_W, zc_ml.config.IMG_W
ZC_IMG_H: int = 120                 # Gorevi: giris yuksekligi | Birim: piksel | Bagimlilik: ZC_IMG_H
ZC_MAX_W: int = 160                 # Gorevi: HLS maksimum katman genisligi | Birim: piksel | Bagimlilik: ZC_MAX_W, conv_engine.h MAX_W
ZC_MAX_K: int = 9                   # Gorevi: en buyuk cekirdek | Birim: piksel | Bagimlilik: ZC_MAX_K
ZC_X8_PAD: int = 4                  # Gorevi: x8 tamponu dolgusu | Birim: piksel | Bagimlilik: ZC_X8_PAD
ZC_DENSITY_SCALE: int = 100         # Gorevi: yogunluk carpani | Birim: tamsayi | Bagimlilik: ZC_DENSITY_SCALE
ZC_FUSE_CH: int = 30                # Gorevi: fuse giris kanali | Bagimlilik: ZC_FUSE_CH
ZC_FUSE_W_LEN: int = 32             # Gorevi: dosyadaki fuse agirlik sayisi | Birim: float32 | Bagimlilik: ZC_FUSE_W_LEN

# --- 3) Yerlesim ---------------------------------------------------------------
ZC_ALIGN: int = 64                  # Gorevi: bolum hizalamasi | Birim: bayt | Bagimlilik: ZC_ALIGN
ZC_HDR_BYTES: int = 64              # Gorevi: header boyutu | Birim: bayt | Bagimlilik: ZC_HDR_BYTES
ZC_DESC_BYTES: int = 64             # Gorevi: tanimlayici boyutu | Birim: bayt | Bagimlilik: ZC_DESC_BYTES
ZC_DESC_OFF: int = 64               # Gorevi: tanimlayici ofseti | Birim: bayt | Bagimlilik: ZC_DESC_OFF
ZC_BLOB_OFF: int = 896              # Gorevi: blob ofseti (64 + 13*64) | Birim: bayt | Bagimlilik: ZC_BLOB_OFF
ZC_MODEL_MAX_BYTES: int = 0x40000   # Gorevi: model.bin ust siniri (256 KB) | Birim: bayt | Bagimlilik: ZC_MODEL_MAX_BYTES, zc_memmap.h

# --- 4) Slotlar ----------------------------------------------------------------
ZC_FM_SLOTS: int = 8                # Gorevi: DDR slot sayisi | Bagimlilik: ZC_FM_SLOTS
ZC_FM_SLOT_BYTES: int = 0x80000     # Gorevi: slot boyutu 512 KB | Birim: bayt | Bagimlilik: ZC_FM_SLOT_BYTES
ZC_SLOT_X8: int = 0                 # Gorevi: x8 giris slotu | Bagimlilik: ZC_SLOT_X8
ZC_SLOT_TMP_A: int = 1              # Gorevi: ara harita A | Bagimlilik: ZC_SLOT_TMP_A
ZC_SLOT_TMP_B: int = 2              # Gorevi: ara harita B | Bagimlilik: ZC_SLOT_TMP_B
ZC_SLOT_X8_ALT: int = 3             # Gorevi: ikinci x8 (cift tampon) | Bagimlilik: ZC_SLOT_X8_ALT
ZC_SLOT_SPARE: int = 4              # Gorevi: yedek | Bagimlilik: ZC_SLOT_SPARE
ZC_SLOT_OUT_L: int = 5              # Gorevi: L4 cikisi | Bagimlilik: ZC_SLOT_OUT_L
ZC_SLOT_OUT_M: int = 6              # Gorevi: M4 cikisi | Bagimlilik: ZC_SLOT_OUT_M
ZC_SLOT_OUT_S: int = 7              # Gorevi: S4 cikisi | Bagimlilik: ZC_SLOT_OUT_S

# --- 5) Bayraklar --------------------------------------------------------------
FLAG_POOL: int = 1 << 0             # Gorevi: 2x2 max-pool | Bagimlilik: ZC_FLAG_POOL
FLAG_RELU: int = 1 << 1             # Gorevi: ReLU | Bagimlilik: ZC_FLAG_RELU
FLAG_X8IN: int = 1 << 2             # Gorevi: x8 girdisi | Bagimlilik: ZC_FLAG_X8IN
FLAG_PSONLY: int = 1 << 3           # Gorevi: yalniz PS (F) | Bagimlilik: ZC_FLAG_PSONLY

# --- 6) Sutun / katman adlari ---------------------------------------------------
COL_L, COL_M, COL_S, COL_FUSE = 0, 1, 2, 3   # Gorevi: zc_column_e | Bagimlilik: model_format.h
LAYER_NAMES: List[str] = ["L1", "L2", "L3", "L4", "M1", "M2", "M3", "M4",
                          "S1", "S2", "S3", "S4", "F"]  # Gorevi: zc_layer_e sirasi | Bagimlilik: model_format.h zc_layer_e

# --- 7) struct format dizgileri --------------------------------------------------
HDR_FMT: str = "<IHHHHBBHIIII8I"      # Gorevi: zc_model_header_t | Birim: 64 B | Bagimlilik: model_format.h zc_model_header_t
DESC_FMT: str = "<8B4H2I3I2BH2f4I"    # Gorevi: zc_layer_desc_t | Birim: 64 B | Bagimlilik: model_format.h zc_layer_desc_t
assert struct.calcsize(HDR_FMT) == ZC_HDR_BYTES
assert struct.calcsize(DESC_FMT) == ZC_DESC_BYTES

# C struct alan sirasi (offsetof testi icin): (ad, struct'taki ofset)
HDR_FIELDS = ["magic", "version", "n_layers", "in_w", "in_h", "tn", "tm", "density_scale",
              "desc_off", "blob_off", "blob_bytes", "crc32", "reserved"]
DESC_FIELDS = ["column", "index", "k", "flags", "kx_step", "kx_taps", "pad_in", "pad_out",
               "cin_pad", "cout_pad", "w", "h", "in_stride", "out_stride", "w_off", "w_bytes",
               "q_off", "in_slot", "out_slot", "reserved0", "s_in", "s_out", "reserved"]


@dataclass
class ModelHeader:
    magic: int = ZC_MAGIC                 # Gorevi: kimlik
    version: int = ZC_FORMAT_VERSION      # Gorevi: surum
    n_layers: int = ZC_N_LAYERS           # Gorevi: tanimlayici sayisi
    in_w: int = ZC_IMG_W                  # Gorevi: giris genisligi | Birim: piksel
    in_h: int = ZC_IMG_H                  # Gorevi: giris yuksekligi | Birim: piksel
    tn: int = ZC_TN                       # Gorevi: Tn
    tm: int = ZC_TM                       # Gorevi: Tm
    density_scale: int = ZC_DENSITY_SCALE # Gorevi: yogunluk carpani
    desc_off: int = ZC_DESC_OFF           # Gorevi: tanimlayici ofseti | Birim: bayt
    blob_off: int = ZC_BLOB_OFF           # Gorevi: blob ofseti | Birim: bayt
    blob_bytes: int = 0                   # Gorevi: blob uzunlugu | Birim: bayt
    crc32: int = 0                        # Gorevi: CRC32
    reserved: List[int] = field(default_factory=lambda: [0] * 8)  # Gorevi: ayrilmis

    def pack(self) -> bytes:
        v = list(astuple(self))
        return struct.pack(HDR_FMT, *v[:-1], *self.reserved)

    @classmethod
    def unpack(cls, b: bytes) -> "ModelHeader":
        t = struct.unpack(HDR_FMT, b[:ZC_HDR_BYTES])
        return cls(*t[:12], reserved=list(t[12:]))


@dataclass
class LayerDesc:
    column: int = 0          # Gorevi: sutun (COL_*)
    index: int = 0           # Gorevi: zc_layer_e indeksi
    k: int = 0               # Gorevi: cekirdek | Birim: piksel
    flags: int = 0           # Gorevi: FLAG_* maskesi
    kx_step: int = 1         # Gorevi: yatay adim (x8: 8) | Birim: piksel
    kx_taps: int = 0         # Gorevi: yatay dokunus sayisi | Birim: adet
    pad_in: int = 0          # Gorevi: girdi dolgusu | Birim: piksel
    pad_out: int = 0         # Gorevi: cikis dolgusu | Birim: piksel
    cin_pad: int = 0         # Gorevi: dolgulu giris kanali | Birim: kanal
    cout_pad: int = 0        # Gorevi: dolgulu cikis kanali | Birim: kanal
    w: int = 0               # Gorevi: konv cikis genisligi | Birim: piksel
    h: int = 0               # Gorevi: konv cikis yuksekligi | Birim: piksel
    in_stride: int = 0       # Gorevi: girdi satir uzunlugu | Birim: 64-bit word
    out_stride: int = 0      # Gorevi: cikis satir uzunlugu | Birim: 64-bit word
    w_off: int = 0           # Gorevi: agirlik ofseti | Birim: bayt
    w_bytes: int = 0         # Gorevi: agirlik uzunlugu | Birim: bayt
    q_off: int = 0           # Gorevi: bias+mq ofseti | Birim: bayt
    in_slot: int = 0         # Gorevi: girdi slotu
    out_slot: int = 0        # Gorevi: cikis slotu
    reserved0: int = 0       # Gorevi: dolgu
    s_in: float = 0.0        # Gorevi: girdi olcegi (debug)
    s_out: float = 0.0       # Gorevi: cikis olcegi
    reserved: List[int] = field(default_factory=lambda: [0] * 4)  # Gorevi: ayrilmis

    def pack(self) -> bytes:
        v = list(astuple(self))
        return struct.pack(DESC_FMT, *v[:-1], *self.reserved)

    @classmethod
    def unpack(cls, b: bytes) -> "LayerDesc":
        t = struct.unpack(DESC_FMT, b[:ZC_DESC_BYTES])
        return cls(*t[:22], reserved=list(t[22:]))

    # --- turetilmis boyutlar (conv_engine ve golden ile ayni formuller) ---
    @property
    def cin_g(self) -> int:
        return (self.cin_pad + ZC_TN - 1) // ZC_TN if not (self.flags & FLAG_X8IN) else 1

    @property
    def cout_g(self) -> int:
        return self.cout_pad // ZC_TM

    @property
    def taps(self) -> int:
        """Lane basina dokunus sayisi Ky*Kx*Hc (model_format.h ZC_DESC_TAPS)."""
        return self.k * self.kx_taps * self.cin_g

    @property
    def w_out(self) -> int:
        return self.w // 2 if self.flags & FLAG_POOL else self.w

    @property
    def h_out(self) -> int:
        return self.h // 2 if self.flags & FLAG_POOL else self.h

    @property
    def out_rows(self) -> int:
        return self.h_out + 2 * self.pad_out

    @property
    def in_rows(self) -> int:
        return (self.h + 2 * ZC_X8_PAD) if self.flags & FLAG_X8IN else (self.h + 2 * self.pad_in)

    @property
    def out_bytes(self) -> int:
        """Cikis slotunda kullanilan bayt (tum duzlemler, dolgu dahil)."""
        return self.cout_g * self.out_rows * self.out_stride * 8


def align_up(x: int, a: int = ZC_ALIGN) -> int:
    """Gorevi: x'i a'nin katina yuvarlar | Birim: bayt."""
    return (x + a - 1) // a * a
