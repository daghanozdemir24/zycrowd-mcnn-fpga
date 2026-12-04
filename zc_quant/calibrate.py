"""zc_quant/calibrate.py -- PTQ kalibrasyonu: float MCNN -> qparams.npz (export.py girdisi).

Akis:
  1) artifacts/ckpt/mcnn_float.pt yuklenir (zc_ml.models.mcnn.MCNN).
  2) N_CALIB egitim goruntusunde her PL katmaninin ReLU (ve varsa pool) sonrasi cikisi toplanir.
  3) s_out = yuzdelik(ACT_PERCENTILE) / 255; ilk katman girdisi icin s_in = 1/255 (q_in = piksel).
  4) Agirlik: kanal basina simetrik, s_w[c] = max|w_c| / 127; wq = round_half_away(w / s_w).
  5) bias_q[c] = round(b[c] / (s_in * s_w[c])); M[c] = s_in*s_w[c]/s_out -> (m, sh) (requant.compute_mq).
  6) Fuse: w_eff[c] = w_fuse[c] * s_out(sutun(c)); bias float. -> qparams.npz
Kullanim:
    python -m zc_quant.calibrate --config configs/quant_int8.yaml
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, List

import numpy as np
import yaml

from zc_ml.config import FUSE_CH, PIXEL_SCALE, layer_specs
from .requant import compute_mq

S_IN0: float = 1.0 / PIXEL_SCALE     # Gorevi: ilk katman girdi olcegi (q_in = piksel) | Birim: float | Bagimlilik: zc_ml.config.PIXEL_SCALE
W_QMAX: int = 127                    # Gorevi: simetrik INT8 ust sinir ([-127, 127], -128 kullanilmaz) | Birim: INT8
A_QMAX: int = 255                    # Gorevi: UINT8 aktivasyon ust siniri | Birim: UINT8
ACT_PERCENTILE: float = 99.99        # Gorevi: s_out icin aktivasyon yuzdeligi (aykiri degerleri kirpar) | Birim: yuzde
N_CALIB: int = 200                   # Gorevi: kalibrasyon goruntu sayisi | Birim: adet
FUSE_COL_CH = {"L4": (0, 8), "M4": (8, 18), "S4": (18, 30)}  # Gorevi: fuse kanal araligi (sutun bazli) | Bagimlilik: model_format.h ZC_FUSE_CH, golden.fuse


def round_half_away(x: np.ndarray) -> np.ndarray:
    """Gorevi: sifirdan uzaga yuvarlama (np.round banker's rounding yapar, kullanilmaz)."""
    return np.sign(x) * np.floor(np.abs(x) + 0.5)


def quantize_weights(w: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Gorevi: float [Cout,Cin,K,K] -> (int8 wq, float s_w[Cout]) kanal basina simetrik."""
    amax = np.abs(w).reshape(w.shape[0], -1).max(axis=1)
    s_w = np.maximum(amax, 1e-12) / W_QMAX
    wq = np.clip(round_half_away(w / s_w[:, None, None, None]), -W_QMAX, W_QMAX).astype(np.int8)
    return wq, s_w


def collect_activations(model, loader, n_images: int) -> Dict[str, np.ndarray]:
    """Gorevi: her PL katmaninin (ReLU + pool sonrasi) cikis degerlerinden yuzdelik hesaplar.

    TODO(uygulama):
      1) model.eval(); torch.no_grad(); her katmana forward hook tak (MCNN.act_taps() isimleri L1..S4).
      2) Her batch'te hook ciktilarinin |x| degerlerini katman basina bir rezervuara ekle
         (bellek icin goruntu basina 20.000 rastgele ornek).
      3) n_images goruntuden sonra dur; {katman: np.percentile(rezervuar, ACT_PERCENTILE)} dondur.
    """
    raise NotImplementedError("collect_activations: TODO (torch hook'lari)")


def build_qparams(state: Dict[str, np.ndarray], act_p: Dict[str, float], variant: str) -> Dict[str, np.ndarray]:
    """Gorevi: float agirliklar + aktivasyon yuzdelikleri -> qparams.npz sozlugu.

    state: {"L1.weight": [Cout,Cin,K,K], "L1.bias": [Cout], ..., "fuse.weight": [1,30,1,1], "fuse.bias": [1]}
    act_p: {"L1": p, ..., "S4": p} (calibrate.collect_activations)
    """
    out: Dict[str, np.ndarray] = {}
    s_prev: Dict[int, float] = {}
    for s in layer_specs(variant):
        if s.name == "F":
            continue
        s_in = S_IN0 if s.level == 0 else s_prev[s.column]
        s_out = max(act_p[s.name], 1e-8) / A_QMAX
        wq, s_w = quantize_weights(state[f"{s.name}.weight"])
        bias_q = round_half_away(state[f"{s.name}.bias"] / (s_in * s_w)).astype(np.int32)
        mm, ss = zip(*[compute_mq(float(s_in * sw / s_out)) for sw in s_w])
        out.update({f"{s.name}_wq": wq, f"{s.name}_bias": bias_q, f"{s.name}_m": np.array(mm),
                    f"{s.name}_sh": np.array(ss), f"{s.name}_s_in": np.float32(s_in),
                    f"{s.name}_s_out": np.float32(s_out)})
        s_prev[s.column] = s_out
    wf = state["fuse.weight"].reshape(FUSE_CH)
    w_eff = np.zeros(FUSE_CH, np.float32)
    for name, (a, b) in FUSE_COL_CH.items():
        w_eff[a:b] = wf[a:b] * float(out[f"{name}_s_out"])
    out["F_w"], out["F_b"] = w_eff, np.float32(state["fuse.bias"].reshape(-1)[0])
    return out


def main(argv: List[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="ZyCrowd PTQ kalibrasyonu")
    ap.add_argument("--config", type=Path, default=Path("configs/quant_int8.yaml"))
    a = ap.parse_args(argv)
    q = yaml.safe_load(a.config.read_text(encoding="utf-8"))
    # TODO(uygulama):
    #   import torch; from zc_ml.models.mcnn import MCNN; from zc_ml.data.shanghaitech import make_loaders
    #   model = MCNN(q["variant"]); model.load_state_dict(torch.load(q["float_ckpt"])["model"])
    #   loader = make_loaders(load_config(q["train_config"]))["train"]
    #   act_p = collect_activations(model, loader, q["n_calib"])
    #   state = {k: v.cpu().numpy() for k, v in model.state_dict().items()}
    #   np.savez(q["qparams_out"], **build_qparams(state, act_p, q["variant"]))
    raise SystemExit(f"TODO: {a.config} ile kalibrasyon akisini tamamlayin (yukaridaki adimlar)")


if __name__ == "__main__":
    main()
