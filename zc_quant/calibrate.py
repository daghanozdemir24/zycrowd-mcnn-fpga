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
from .requant import ACC_MAX, UINT8_MAX, compute_mq

S_IN0: float = 1.0 / PIXEL_SCALE        # Gorevi: ilk katman girdi olcegi (q_in = piksel) | Birim: float | Bagimlilik: zc_ml.config.PIXEL_SCALE
W_QMAX: int = 127                       # Gorevi: simetrik INT8 ust sinir ([-127, 127], -128 kullanilmaz) | Birim: INT8
A_QMAX: int = 255                       # Gorevi: UINT8 aktivasyon ust siniri | Birim: UINT8
ACT_PERCENTILE: float = 99.99           # Gorevi: s_out icin aktivasyon yuzdeligi (aykiri degerleri kirpar) | Birim: yuzde
N_CALIB: int = 200                      # Gorevi: kalibrasyon goruntu sayisi | Birim: adet
FUSE_COL_CH = {"L4": (0, 8), "M4": (8, 18), "S4": (18, 30)}  # Gorevi: fuse kanal araligi (sutun bazli) | Bagimlilik: model_format.h ZC_FUSE_CH, golden.fuse


def round_half_away(x: np.ndarray) -> np.ndarray:
    """Gorevi: sifirdan uzaga yuvarlama (np.round banker's rounding yapar, kullanilmaz)."""
    return np.sign(x) * np.floor(np.abs(x) + 0.5)


def quantize_weights(w: np.ndarray, s_w_min: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """Gorevi: float [Cout,Cin,K,K] -> (int8 wq, float s_w[Cout]) kanal basina simetrik."""
    amax = np.abs(w).reshape(w.shape[0], -1).max(axis=1)
    s_w = np.maximum(np.maximum(amax, 1e-12) / W_QMAX, s_w_min)
    wq = np.clip(round_half_away(w / s_w[:, None, None, None]), -W_QMAX, W_QMAX).astype(np.int8)
    return wq, s_w


def collect_activations(
    model,
    loader,
    n_images: int,
    percentile: float = ACT_PERCENTILE,
    seed: int = 0,
    max_per_img: int = 20_000,
) -> Dict[str, float]:
    """Gorevi: her PL katmaninin (ReLU + pool sonrasi) cikis degerlerinden yuzdelik hesaplar."""
    import torch

    model.eval()
    dev = next(model.parameters()).device
    rng = np.random.default_rng(seed)
    buf: Dict[str, List[np.ndarray]] = {name: [] for name in model.blocks}
    handles = []

    def _make_hook(layer_name: str):
        def _hook(_mod, _inp, out):
            arr = out.detach().abs().cpu().numpy()
            for i in range(arr.shape[0]):
                flat = arr[i].reshape(-1)
                if flat.size > max_per_img:
                    idx = rng.integers(0, flat.size, size=max_per_img)
                    flat = flat[idx]
                buf[layer_name].append(flat.astype(np.float32, copy=False))
        return _hook

    for name, block in model.blocks.items():
        handles.append(block.register_forward_hook(_make_hook(name)))

    seen = 0
    try:
        with torch.no_grad():
            for x, _ in loader:
                rem = n_images - seen
                if rem <= 0:
                    break
                if x.shape[0] > rem:
                    x = x[:rem]
                model(x.to(dev, non_blocking=True))
                seen += x.shape[0]
    finally:
        for h in handles:
            h.remove()

    if seen == 0:
        raise RuntimeError("Kalibrasyon icin hic goruntu okunamadi.")

    return {
        name: float(np.percentile(np.concatenate(buf[name]), percentile))
        for name in model.blocks
    }


def build_qparams(state: Dict[str, np.ndarray], act_p: Dict[str, float], variant: str,
                  fuse_relu: bool = True) -> Dict[str, np.ndarray]:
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
        s_w_min = (UINT8_MAX / ACC_MAX) * 1.02 * s_out / s_in
        wq, s_w = quantize_weights(state[f"{s.name}.weight"], s_w_min=s_w_min)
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
    out["F_relu"] = np.bool_(fuse_relu)   # Gorevi: export.py F tanimlayicisina ZC_FLAG_RELU koyar mi
    return out


def main(argv: List[str] | None = None) -> None:
    import torch
    from zc_ml.config import load_config
    from zc_ml.data.shanghaitech import make_loaders
    from zc_ml.models.mcnn import MCNN

    ap = argparse.ArgumentParser(description="ZyCrowd PTQ kalibrasyonu")
    ap.add_argument("--config", type=Path, default=Path("configs/quant_int8.yaml"))
    a = ap.parse_args(argv)
    q = yaml.safe_load(a.config.read_text(encoding="utf-8"))

    train_cfg = load_config(q["train_config"])
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = MCNN(q["variant"], train_cfg.model.fuse_relu).to(dev)
    ckpt = torch.load(q["float_ckpt"], map_location=dev)
    model.load_state_dict(ckpt["model"] if isinstance(ckpt, dict) and "model" in ckpt else ckpt)

    loader = make_loaders(train_cfg)["train"]
    n_calib = int(q.get("n_calib", N_CALIB))
    pct = float(q.get("act_percentile", ACT_PERCENTILE))

    act_p = collect_activations(model, loader, n_calib, percentile=pct, seed=train_cfg.train.seed)
    qparams = build_qparams(model.export_state(), act_p, q["variant"], train_cfg.model.fuse_relu)

    out_path = Path(q["qparams_out"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(out_path, **qparams)

    sh_all = np.concatenate([qparams[f"{s.name}_sh"] for s in layer_specs(q["variant"]) if s.name != "F"])
    print(f"[zc_quant.calibrate] {n_calib} goruntu, p={pct}, sh=[{int(sh_all.min())}, {int(sh_all.max())}] -> {out_path}")


if __name__ == "__main__":
    main()
