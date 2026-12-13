"""zc_ml/evaluate.py -- MAE / MSE (MCNN makalesi tanimi: MSE = karekok(ortalama kare hata)).

Kullanim:  python -m zc_ml.evaluate --config configs/mcnn_gray_160x120.yaml --ckpt artifacts/ckpt/mcnn_float.pt
Cikti:     artifacts/reports/float_eval.csv (goruntu, gt, tahmin)
"""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path
from typing import Tuple

import torch

from zc_ml.config import load_config

REPORT_NAME: str = "float_eval.csv"   # Gorevi: test raporu | Bagimlilik: zc_verify/report.py FLOAT_CSV


@torch.no_grad()
def evaluate(model, loader, density_scale: float, dev) -> Tuple[float, float]:
    """Gorevi: (MAE, MSE) kisi cinsinden. Tahmin = cikis toplami / density_scale."""
    model.eval()
    ae, se, n = 0.0, 0.0, 0
    for x, y in loader:
        pred = float(model(x.to(dev)).sum()) / density_scale
        gt = float(y.sum()) / density_scale
        ae += abs(pred - gt)
        se += (pred - gt) ** 2
        n += 1
    return ae / max(n, 1), math.sqrt(se / max(n, 1))


def main(argv=None) -> None:
    from zc_ml.data.shanghaitech import make_loaders
    from zc_ml.models.mcnn import MCNN
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=Path("configs/mcnn_gray_160x120.yaml"))
    ap.add_argument("--ckpt", type=Path, default=Path("artifacts/ckpt/mcnn_float.pt"))
    ap.add_argument("--out", type=Path, default=None, help="CSV yolu (varsayilan <report_dir>/float_eval.csv)")
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = MCNN(cfg.model.variant, cfg.model.fuse_relu).to(dev)
    model.load_state_dict(torch.load(a.ckpt, map_location=dev)["model"])
    loader = make_loaders(cfg)["test"]
    out = a.out or Path(cfg.train.report_dir) / REPORT_NAME
    out.parent.mkdir(parents=True, exist_ok=True)
    model.eval()
    with open(out, "w", newline="", encoding="utf-8") as fh, torch.no_grad():
        w = csv.writer(fh)
        w.writerow(["index", "gt", "pred"])
        for i, (x, y) in enumerate(loader):
            w.writerow([i, float(y.sum()) / cfg.data.density_scale,
                        float(model(x.to(dev)).sum()) / cfg.data.density_scale])
    mae, mse = evaluate(model, loader, cfg.data.density_scale, dev)
    print(f"[zc_ml.evaluate] test MAE={mae:.2f} MSE={mse:.2f} -> {out}")


if __name__ == "__main__":
    main()
