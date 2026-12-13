"""zc_ml/config.py -- ZyCrowd Python tarafinin TEK konfigurasyon kaynagi.

Icerik:
  1) Mimari sabitler (IMG_W, IMG_H, DENSITY_SCALE, ...): C tarafindaki ZC_* makrolarla
     birebir ayni olmak zorundadir (zc_contract/include/model_format.h). Kontrol:
     zc_verify/tests/test_contract_layout.py.
  2) MCNN katman tablosu (MCNN_LAYERS): PyTorch modeli (models/mcnn.py), export
     (zc_quant/export.py) ve golden model (zc_quant/golden.py) bu tablodan uretilir.
  3) YAML -> dataclass yukleyici (configs/mcnn_gray_160x120.yaml).

Bu modul torch import ETMEZ; boylece zc_quant ve zc_verify GPU'suz makinede de calisir.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Dict, List, Literal, Optional

import yaml

# ---------------------------------------------------------------------------
# 1) Mimari sabitler
# ---------------------------------------------------------------------------
IMG_W: int = 160              # Gorevi: ag giris genisligi (gri) | Birim: piksel, 4'un kati | Bagimlilik: model_format.h ZC_IMG_W, yaml data.in_w
IMG_H: int = 120              # Gorevi: ag giris yuksekligi | Birim: piksel, 4'un kati | Bagimlilik: model_format.h ZC_IMG_H, yaml data.in_h
OUT_STRIDE: int = 4           # Gorevi: MCNN cikisinin giris cozunurlugune orani (2 x 2x2 pool) | Birim: piksel | Bagimlilik: density.downsample_sum f
DENSITY_SCALE: float = 100.0  # Gorevi: egitim hedefi = yogunluk * bu carpan; sayim = toplam / carpan | Birim: carpan | Bagimlilik: model_format.h ZC_DENSITY_SCALE, post/zc_fuse.c
PIXEL_SCALE: float = 255.0    # Gorevi: giris normalizasyonu x = piksel / 255 (q_in = piksel, s_in = 1/255) | Birim: - | Bagimlilik: zc_quant/calibrate.py S_IN0
GAUSS_BETA: float = 0.3       # Gorevi: geometri-uyarlamali sigma = beta * ortalama k-NN mesafesi (MCNN makalesi) | Birim: - | Bagimlilik: density.py
GAUSS_K: int = 3              # Gorevi: sigma icin komsu sayisi | Birim: adet | Bagimlilik: density.py
GAUSS_SIGMA_PART_B: float = 15.0   # Gorevi: Part B sabit sigma, 1024x768 kaynak cozunurlukte | Birim: piksel | Bagimlilik: density.py (hedef cozunurluge olceklenir)
GAUSS_SIGMA_FALLBACK: float = 4.0  # Gorevi: komsu sayisi yetersizken sigma (hedef cozunurlukte) | Birim: piksel | Bagimlilik: density.py
FUSE_CH: int = 30             # Gorevi: fuse giris kanali (8 + 10 + 12) | Birim: kanal | Bagimlilik: model_format.h ZC_FUSE_CH
TN: int = 8                   # Gorevi: giris kanal paketleme genisligi | Birim: kanal | Bagimlilik: model_format.h ZC_TN
TM: int = 8                   # Gorevi: cikis kanal paketleme genisligi | Birim: kanal | Bagimlilik: model_format.h ZC_TM

COL_L, COL_M, COL_S, COL_FUSE = 0, 1, 2, 3   # Gorevi: sutun kimlikleri | Birim: enum | Bagimlilik: model_format.h zc_column_e


@dataclass(frozen=True)
class LayerSpec:
    """Bir MCNN konvolusyon katmaninin degismez tanimi."""
    name: str      # Gorevi: katman adi (L1..S4, F) | Bagimlilik: model_format.h zc_layer_e, vectors/<img>/<name>.bin
    column: int    # Gorevi: sutun (COL_*) | Birim: enum
    index: int     # Gorevi: calisma sirasi = tanimlayici indeksi | Birim: 0..12
    cin: int       # Gorevi: gercek giris kanal sayisi (dolgusuz) | Birim: kanal
    cout: int      # Gorevi: gercek cikis kanal sayisi (dolgusuz) | Birim: kanal
    k: int         # Gorevi: cekirdek boyutu | Birim: piksel (1,3,5,7,9)
    pool: bool     # Gorevi: konvolusyon sonrasi 2x2 max-pool | Birim: bool
    level: int     # Gorevi: sutun icindeki sira (0..3) -> cozunurluk = IMG / 2^min(level,2) | Birim: -


# Gorevi: orijinal gri MCNN (CVPR 2016 Sekil 3, 1 giris kanali) | Bagimlilik: models/mcnn.py, zc_quant/export.py
MCNN_LAYERS: List[LayerSpec] = [
    LayerSpec("L1", COL_L, 0, 1, 16, 9, True, 0),
    LayerSpec("L2", COL_L, 1, 16, 32, 7, True, 1),
    LayerSpec("L3", COL_L, 2, 32, 16, 7, False, 2),
    LayerSpec("L4", COL_L, 3, 16, 8, 7, False, 3),
    LayerSpec("M1", COL_M, 4, 1, 20, 7, True, 0),
    LayerSpec("M2", COL_M, 5, 20, 40, 5, True, 1),
    LayerSpec("M3", COL_M, 6, 40, 20, 5, False, 2),
    LayerSpec("M4", COL_M, 7, 20, 10, 5, False, 3),
    LayerSpec("S1", COL_S, 8, 1, 24, 5, True, 0),
    LayerSpec("S2", COL_S, 9, 24, 48, 3, True, 1),
    LayerSpec("S3", COL_S, 10, 48, 24, 3, False, 2),
    LayerSpec("S4", COL_S, 11, 24, 12, 3, False, 3),
    LayerSpec("F", COL_FUSE, 12, 30, 1, 1, False, 3),
]

LAYER_ORDER: List[str] = [s.name for s in MCNN_LAYERS]  # Gorevi: calisma sirasi | Bagimlilik: zc_quant/fmt.py LAYER_NAMES


def layer_specs(variant: str = "mcnn") -> List[LayerSpec]:
    """Gorevi: model varyantina gore katman tablosu dondurur.

    variant: "mcnn" (127.953 parametre) veya "mcnn_half" (ara kanallar yariya, 36.279 parametre).
    MCNN-1/2'de son katman cikislari (8/10/12) korunur; boylece fuse 30 kanal kalir.
    """
    if variant == "mcnn":
        return list(MCNN_LAYERS)
    if variant != "mcnn_half":
        raise ValueError(f"bilinmeyen varyant: {variant}")
    out: List[LayerSpec] = []
    for s in MCNN_LAYERS:
        if s.name == "F":
            out.append(s)
            continue
        cin = s.cin if s.level == 0 else max(1, s.cin // 2)
        cout = s.cout if s.level == 3 else max(1, s.cout // 2)
        out.append(LayerSpec(s.name, s.column, s.index, cin, cout, s.k, s.pool, s.level))
    return out


# ---------------------------------------------------------------------------
# 2) YAML -> dataclass
# ---------------------------------------------------------------------------
@dataclass
class DataCfg:
    root: str = "data/shanghaitech"     # Gorevi: ShanghaiTech kok klasoru (git disi) | Birim: yol
    part: Literal["A", "B"] = "B"       # Gorevi: veri seti parcasi (seyrek sahne icin B) | Birim: -
    in_w: int = IMG_W                   # Gorevi: egitim giris genisligi | Birim: piksel | Bagimlilik: IMG_W
    in_h: int = IMG_H                   # Gorevi: egitim giris yuksekligi | Birim: piksel | Bagimlilik: IMG_H
    density_scale: float = DENSITY_SCALE  # Gorevi: hedef carpani | Bagimlilik: DENSITY_SCALE
    sigma_mode: Literal["fixed", "adaptive"] = "fixed"  # Gorevi: Part B sabit, Part A uyarlamali | Birim: -
    cache_dir: str = "data/cache"       # Gorevi: .npy yogunluk onbellegi | Birim: yol
    val_split: float = 0.1              # Gorevi: train icinden ayrilan dogrulama orani | Birim: oran 0..1
    # --- v2 egitim artirimi (varsayilanlar eski davranisi korur: aug=false, yalniz 'part') ---
    train_parts: Optional[Dict[str, int]] = None  # Gorevi: egitim parcalari ve epoch basina tekrar, or. {B: 2, A: 1}; None = {part: 1} | Birim: adet
    aug: bool = False                   # Gorevi: cok olcekli kirpma + fotometrik artirim (zc_ml/data/augment.py) | Birim: bool
    p_full: float = 0.3                 # Gorevi: artirimda tam kare olasiligi (test/kart protokolu) | Birim: 0..1
    scale_min: float = 0.4              # Gorevi: en kucuk kirpma olcegi | Birim: oran
    scale_max: float = 1.0              # Gorevi: en buyuk kirpma olcegi | Birim: oran
    photometric: bool = True            # Gorevi: kontrast/parlaklik/gama/bulaniklik/gurultu | Birim: bool


@dataclass
class ModelCfg:
    variant: Literal["mcnn", "mcnn_half"] = "mcnn"  # Gorevi: model varyanti | Bagimlilik: layer_specs()
    fuse_relu: bool = True       # Gorevi: fuse ciktisina piksel basina ReLU (orijinal MCNN gibi; negatif sayimi onler) | Bagimlilik: F tanimlayicisi ZC_FLAG_RELU, post/zc_fuse.c


@dataclass
class TrainCfg:
    epochs: int = 400            # Gorevi: epoch sayisi | Birim: adet
    batch: int = 8               # Gorevi: mini-batch | Birim: goruntu
    lr: float = 1e-4             # Gorevi: AdamW ogrenme orani | Birim: -
    weight_decay: float = 1e-4   # Gorevi: AdamW agirlik cezasi | Birim: -
    seed: int = 1234             # Gorevi: tekrarlanabilirlik tohumu | Birim: -
    num_workers: int = 4         # Gorevi: DataLoader is parcacigi | Birim: adet
    amp: bool = True             # Gorevi: RTX 4050'de karisik hassasiyet | Birim: bool
    ckpt_dir: str = "artifacts/ckpt"        # Gorevi: checkpoint klasoru | Birim: yol
    report_dir: str = "artifacts/reports"   # Gorevi: CSV rapor klasoru | Birim: yol
    # --- v2 egitim dongusu (varsayilanlar eski davranisi korur) ---
    sched: Literal["const", "cosine"] = "const"  # Gorevi: ogrenme orani plani | Birim: -
    warmup_epochs: int = 0       # Gorevi: cosine oncesi dogrusal isinma | Birim: epoch
    lr_min_ratio: float = 0.01   # Gorevi: cosine sonunda lr / lr_baslangic | Birim: oran
    ema: float = 0.0             # Gorevi: agirliklarin ussel hareketli ortalamasi (0 = kapali; or. 0.999) | Birim: -
    count_loss_w: float = 0.0    # Gorevi: kayba eklenen |tahmin - gercek| sayim terimi agirligi | Birim: 1/kisi
    eval_every: int = 5          # Gorevi: dogrulama araligi | Birim: epoch


@dataclass
class ZcConfig:
    data: DataCfg = field(default_factory=DataCfg)
    model: ModelCfg = field(default_factory=ModelCfg)
    train: TrainCfg = field(default_factory=TrainCfg)


def _fill(dc_type, raw: dict):
    """Gorevi: dict'i dataclass'a doldurur; bilinmeyen anahtarda hata verir (yazim hatalarini yakalar)."""
    names = {f.name for f in fields(dc_type)}
    unknown = set(raw) - names
    if unknown:
        raise KeyError(f"{dc_type.__name__}: bilinmeyen anahtar(lar) {sorted(unknown)}")
    return dc_type(**raw)


def load_config(path: str | Path) -> ZcConfig:
    """Gorevi: configs/*.yaml dosyasini ZcConfig'e cevirir ve mimari sabitlerle tutarliligini dener."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    unknown = set(raw) - {"data", "model", "train"}
    if unknown:
        raise KeyError(f"ZcConfig: bilinmeyen bolum(ler) {sorted(unknown)}")
    cfg = ZcConfig(
        data=_fill(DataCfg, raw.get("data", {})),
        model=_fill(ModelCfg, raw.get("model", {})),
        train=_fill(TrainCfg, raw.get("train", {})),
    )
    if cfg.data.in_w % OUT_STRIDE or cfg.data.in_h % OUT_STRIDE:
        raise ValueError("in_w ve in_h 4'un kati olmali (iki 2x2 pool)")
    if cfg.data.in_w != IMG_W or cfg.data.in_h != IMG_H:
        # Cozunurluk deneyi (Faz 1) icin izinli; donanima gidecek model IMG_W x IMG_H olmali.
        print(f"[zc_ml.config] UYARI: {cfg.data.in_w}x{cfg.data.in_h} != ZC_IMG {IMG_W}x{IMG_H} (yalniz deney)")
    tp = cfg.data.train_parts
    if tp is not None and (not tp or any(k not in ("A", "B") or int(v) < 1 for k, v in tp.items())):
        raise ValueError("data.train_parts: anahtarlar A/B, tekrar >= 1 olmali (or. {B: 2, A: 1})")
    if not 0.0 < cfg.data.scale_min <= cfg.data.scale_max <= 1.0:
        raise ValueError("0 < data.scale_min <= data.scale_max <= 1 olmali")
    if cfg.data.density_scale != DENSITY_SCALE:
        raise ValueError("density_scale model_format.h ZC_DENSITY_SCALE ile ayni olmali")
    return cfg
