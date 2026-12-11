"""zc_quant/qat.py -- Brevitas ile QAT (PTQ ile MAE kaybi > %5 ise).

Model: float MCNN'in ayni katman adlariyla (L1..S4) Brevitas surumu.
  * QuantConv2d: weight_bit_width=8, kanal basina olcek, simetrik, narrow_range (=> [-127,127])
  * QuantReLU  : bit_width=8, isaretsiz (UINT8), katman cikis olcegi ogrenilir
  * fuse       : float nn.Conv2d (PS'te float calisir)
QAT sonrasi olcekler qparams.npz'ye yazilir; model.bin'i yine export.py uretir
(boylece PTQ ve QAT ayni export/golden yolunu kullanir).
Kullanim:
    python -m zc_quant.qat --config configs/quant_int8.yaml
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import List

import yaml

QAT_EPOCHS: int = 20          # Gorevi: QAT ince ayar epoch sayisi | Birim: adet | Bagimlilik: configs/quant_int8.yaml qat.epochs
QAT_LR: float = 1e-5          # Gorevi: QAT ogrenme orani | Birim: - | Bagimlilik: yaml qat.lr
W_BITS: int = 8               # Gorevi: agirlik bit genisligi | Birim: bit | Bagimlilik: model_format.h (INT8 paketleme)
A_BITS: int = 8               # Gorevi: aktivasyon bit genisligi | Birim: bit | Bagimlilik: conv_engine act_t


def build_qmodel(float_ckpt: str, variant: str, fuse_relu: bool = True):
    """Gorevi: float checkpoint'ten Brevitas MCNN kurar.

    TODO(uygulama):
      import torch, brevitas.nn as qnn
      from brevitas.quant import Int8WeightPerChannelFloat, Uint8ActPerTensorFloat
      from zc_ml.config import layer_specs
      Her LayerSpec (F haric) icin:
        conv = qnn.QuantConv2d(cin, cout, k, padding=k//2, bias=True,
                               weight_quant=Int8WeightPerChannelFloat, weight_narrow_range=True)
        act  = qnn.QuantReLU(act_quant=Uint8ActPerTensorFloat, return_quant_tensor=False)
        pool = nn.MaxPool2d(2) if spec.pool else nn.Identity()
      Ilk katmandan once giris olcegi sabit 1/255 kabul edilir (girdi zaten piksel/255).
      float agirliklari kopyala: q.L1.weight.data = f.L1.weight.data ...
      fuse: float nn.Conv2d(30, 1, 1); fuse_relu ise cikisina torch.relu (MCNN.forward ile ayni).
    """
    raise NotImplementedError("build_qmodel: TODO (Brevitas)")


def train_qat(qmodel, loaders, epochs: int, lr: float):
    """Gorevi: zc_ml.train ile ayni MSE kaybiyla QAT ince ayari.
    TODO: AdamW(lr), her epoch sonunda val MAE; en iyi durumu artifacts/ckpt/mcnn_qat.pt'ye kaydet."""
    raise NotImplementedError("train_qat: TODO")


def extract_qparams(qmodel, variant: str, fuse_relu: bool = True):
    """Gorevi: Brevitas olceklerini qparams.npz sozlugune cevirir (calibrate.build_qparams ile ayni anahtarlar).
    TODO: s_w = conv.quant_weight().scale (kanal basina), wq = conv.quant_weight().int(),
          s_out = act.act_quant.scale(), bias_q = round(b/(s_in*s_w)), (m, sh) = requant.compute_mq(...).
          out["F_relu"] = np.bool_(fuse_relu) yazilmali; yoksa export.load_qparams ReLU'suz (False) kabul eder.
          fuse_relu degeri egitim konfigurasyonundan gelir: load_config(q["train_config"]).model.fuse_relu."""
    raise NotImplementedError("extract_qparams: TODO")


def main(argv: List[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="ZyCrowd Brevitas QAT")
    ap.add_argument("--config", type=Path, default=Path("configs/quant_int8.yaml"))
    a = ap.parse_args(argv)
    q = yaml.safe_load(a.config.read_text(encoding="utf-8"))
    raise SystemExit(f"TODO: QAT akisi ({q.get('qat', {})}) -> {q['qparams_out']}")


if __name__ == "__main__":
    main()
