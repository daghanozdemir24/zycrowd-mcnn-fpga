"""zc_ml/train.py -- float MCNN egitimi (RTX 4050).

Kullanim:  python -m zc_ml.train --config configs/mcnn_gray_160x120.yaml
Cikti:     <ckpt_dir>/mcnn_float.pt (en iyi val MAE), <report_dir>/train_log.csv

v2 secenekleri (configs/*_v2*.yaml; hepsinin varsayilani eski davranistir):
  * train.sched: cosine (+ warmup_epochs, lr_min_ratio) -- sabit lr yerine kosinus azalma
  * train.ema: or. 0.999 -- agirliklarin hareketli ortalamasi; dogrulama ve kayit EMA modeliyle yapilir
  * train.count_loss_w: piksel MSE'ye |tahmin - gercek| sayim terimi (kisi cinsinden) ekler
  * data.aug / data.train_parts: zc_ml/data/augment.py ve shanghaitech.CrowdTrainSet
Kaydedilen checkpoint'in "model" anahtari her zaman kartta kullanilacak agirliklardir (EMA aciksa EMA);
calibrate.py, evaluate.py ve ood_probe.py degisiklik gerektirmez.
"""
from __future__ import annotations

import argparse
import copy
import csv
import math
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


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def lr_factor(ep: int, epochs: int, sched: str, warmup: int, min_ratio: float) -> float:
    """Gorevi: epoch basina lr carpani (ep 1'den baslar). const: 1; cosine: isinma + kosinus azalma."""
    if sched != "cosine":
        return 1.0
    if warmup > 0 and ep <= warmup:
        return ep / warmup
    t = (ep - warmup) / max(1, epochs - warmup)
    return min_ratio + (1.0 - min_ratio) * 0.5 * (1.0 + math.cos(math.pi * min(t, 1.0)))


@torch.no_grad()
def ema_update(ema: torch.nn.Module, model: torch.nn.Module, decay: float, step: int) -> None:
    """Gorevi: ema <- d*ema + (1-d)*model; baslangicta d kucuk tutulur (ilk adimlarda EMA modeli takip etsin)."""
    d = min(decay, (1.0 + step) / (10.0 + step))
    for pe, p in zip(ema.parameters(), model.parameters()):
        pe.mul_(d).add_(p.detach(), alpha=1.0 - d)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="ZyCrowd float MCNN egitimi")
    ap.add_argument("--config", type=Path, default=Path("configs/mcnn_gray_160x120.yaml"))
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    tc = cfg.train
    set_seed(tc.seed)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    loaders = make_loaders(cfg)
    extra_val = sorted(k for k in loaders if k.startswith("val_"))      # or. val_A (yalniz kayit icin)
    model = MCNN(cfg.model.variant, cfg.model.fuse_relu).to(dev)
    ema = copy.deepcopy(model).eval() if tc.ema > 0 else None
    print(f"[zc_ml.train] {cfg.model.variant}: {count_params(model)} parametre, cihaz={dev}, "
          f"train={len(loaders['train'].dataset)} ornek/epoch, aug={cfg.data.aug}, sched={tc.sched}, "
          f"ema={tc.ema}, count_loss_w={tc.count_loss_w}")
    opt = torch.optim.AdamW(model.parameters(), lr=tc.lr, weight_decay=tc.weight_decay)
    scaler = torch.amp.GradScaler("cuda", enabled=tc.amp and dev.type == "cuda")
    ckpt_dir, rep_dir = Path(tc.ckpt_dir), Path(tc.report_dir)
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    rep_dir.mkdir(parents=True, exist_ok=True)
    scale = cfg.data.density_scale
    best_mae = float("inf")                      # Gorevi: en iyi val MAE | Birim: kisi
    step = 0
    with open(rep_dir / LOG_NAME, "w", newline="", encoding="utf-8") as fh:
        log = csv.writer(fh)
        log.writerow(["epoch", "lr", "train_loss", "train_cnt_mae", "val_mae", "val_mse"]
                     + [f"{k}_mae" for k in extra_val])
        for ep in range(1, tc.epochs + 1):
            lr = tc.lr * lr_factor(ep, tc.epochs, tc.sched, tc.warmup_epochs, tc.lr_min_ratio)
            for g in opt.param_groups:
                g["lr"] = lr
            model.train()
            tot = cnt_ae = 0.0
            n = m = 0
            for x, y in loaders["train"]:
                x, y = x.to(dev, non_blocking=True), y.to(dev, non_blocking=True)
                with torch.autocast(device_type=dev.type, enabled=scaler.is_enabled()):
                    pred = model(x)
                    loss = torch.nn.functional.mse_loss(pred, y, reduction="sum") / x.shape[0]
                    c_err = (pred.float().sum(dim=(1, 2, 3)) - y.sum(dim=(1, 2, 3))) / scale   # Birim: kisi
                    if tc.count_loss_w > 0:
                        loss = loss + tc.count_loss_w * c_err.abs().mean()
                opt.zero_grad(set_to_none=True)
                scaler.scale(loss).backward()
                scaler.step(opt)
                scaler.update()
                step += 1
                if ema is not None:
                    ema_update(ema, model, tc.ema, step)
                tot, n = tot + float(loss), n + 1
                cnt_ae, m = cnt_ae + float(c_err.detach().abs().sum()), m + x.shape[0]
            mae = mse = float("nan")
            extra = {k: float("nan") for k in extra_val}
            net = ema if ema is not None else model
            if ep % tc.eval_every == 0 or ep == tc.epochs:
                mae, mse = evaluate(net, loaders["val"], scale, dev)
                for k in extra_val:
                    extra[k], _ = evaluate(net, loaders[k], scale, dev)
                if mae < best_mae:
                    best_mae = mae
                    torch.save({"model": net.state_dict(), "variant": cfg.model.variant, "epoch": ep,
                                "val_mae": mae, "ema": tc.ema > 0, "config": str(a.config)},
                               ckpt_dir / CKPT_NAME)
            log.writerow([ep, lr, tot / max(n, 1), cnt_ae / max(m, 1), mae, mse] + [extra[k] for k in extra_val])
            fh.flush()
            xs = "".join(f" {k}={extra[k]:.2f}" for k in extra_val)
            print(f"[zc_ml.train] ep {ep}: lr={lr:.2e} loss={tot / max(n, 1):.4f} "
                  f"train_cnt_mae={cnt_ae / max(m, 1):.2f} val_mae={mae:.2f}{xs} best={best_mae:.2f}")


if __name__ == "__main__":
    main()
