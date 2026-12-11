"""zc_ml/train.py -- float MCNN egitimi (RTX 4050, AMP).

Kullanim:  python -m zc_ml.train --config configs/mcnn_gray_160x120.yaml
Cikti:     artifacts/ckpt/mcnn_float.pt (en iyi val MAE), artifacts/reports/train_log.csv
"""
from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path

import numpy as np
import torch

from zc_ml.config import load_config
from zc_ml.data.shanghaitech import make_loaders
from zc_ml.evaluate import evaluate
from zc_ml.models.mcnn import MCNN, count_params

CKPT_NAME: str = "mcnn_float.pt"     # Gorevi: en iyi float checkpoint | Bagimlilik: configs/quant_int8.yaml float_ckpt
LOG_NAME: str = "train_log.csv"      # Gorevi: epoch log dosyasi | Bagimlilik: zc_verify/report.py
EVAL_EVERY: int = 5                  # Gorevi: val degerlendirme araligi | Birim: epoch


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="ZyCrowd float MCNN egitimi")
    ap.add_argument("--config", type=Path, default=Path("configs/mcnn_gray_160x120.yaml"))
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    set_seed(cfg.train.seed)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    loaders = make_loaders(cfg)
    model = MCNN(cfg.model.variant, cfg.model.fuse_relu).to(dev)
    print(f"[zc_ml.train] {cfg.model.variant}: {count_params(model)} parametre, cihaz={dev}")
    opt = torch.optim.AdamW(model.parameters(), lr=cfg.train.lr, weight_decay=cfg.train.weight_decay)
    scaler = torch.amp.GradScaler("cuda", enabled=cfg.train.amp and dev.type == "cuda")
    ckpt_dir, rep_dir = Path(cfg.train.ckpt_dir), Path(cfg.train.report_dir)
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    rep_dir.mkdir(parents=True, exist_ok=True)
    best_mae = float("inf")                      # Gorevi: en iyi val MAE | Birim: kisi
    with open(rep_dir / LOG_NAME, "w", newline="", encoding="utf-8") as fh:
        log = csv.writer(fh)
        log.writerow(["epoch", "train_loss", "val_mae", "val_mse"])
        for ep in range(1, cfg.train.epochs + 1):
            model.train()
            tot, n = 0.0, 0
            for x, y in loaders["train"]:
                x, y = x.to(dev, non_blocking=True), y.to(dev, non_blocking=True)
                with torch.autocast(device_type=dev.type, enabled=scaler.is_enabled()):
                    loss = torch.nn.functional.mse_loss(model(x), y, reduction="sum") / x.shape[0]
                opt.zero_grad(set_to_none=True)
                scaler.scale(loss).backward()
                scaler.step(opt)
                scaler.update()
                tot, n = tot + float(loss), n + 1
            mae = mse = float("nan")
            if ep % EVAL_EVERY == 0 or ep == cfg.train.epochs:
                mae, mse = evaluate(model, loaders["val"], cfg.data.density_scale, dev)
                if mae < best_mae:
                    best_mae = mae
                    torch.save({"model": model.state_dict(), "variant": cfg.model.variant, "epoch": ep,
                                "val_mae": mae}, ckpt_dir / CKPT_NAME)
            log.writerow([ep, tot / max(n, 1), mae, mse])
            fh.flush()
            print(f"[zc_ml.train] ep {ep}: loss={tot / max(n, 1):.4f} val_mae={mae:.2f} best={best_mae:.2f}")


if __name__ == "__main__":
    main()
