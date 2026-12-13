"""zc_quant/evaluate_int8.py -- model.bin'in test setindeki dogrulugu (INT8 altin model ile).

Kart ne hesapliyorsa altin model de onu hesaplar (bit-exact PL + float32 fuse); bu yuzden buradaki
MAE, kartin ayni goruntulerde verecegi MAE'dir. float_eval.csv (zc_ml/evaluate.py) ile ayni satir
duzenini yazar; zc_verify/report.py ikisini karsilastirir (Faz 2 bitti kriteri: en fazla %5 kayip).

Kullanim:
    python -m zc_quant.evaluate_int8 --config configs/mcnn_gray_160x120.yaml --model artifacts/model/model.bin
    python -m zc_quant.evaluate_int8 --limit 20      # hizli duman testi
Cikti: <train.report_dir>/int8_eval.csv (index, gt, pred)
"""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path
from typing import List, Optional

import numpy as np

from zc_ml.config import PIXEL_SCALE, load_config
from .golden import GoldenModel

REPORT_NAME: str = "int8_eval.csv"   # Gorevi: INT8 test raporu | Bagimlilik: zc_verify/report.py INT8_CSV


def to_uint8_gray(x) -> np.ndarray:
    """Gorevi: veri setinin [1,H,W] float (piksel/255) tensorunu kartin gordugu uint8 griye geri cevirir."""
    return np.rint(x.numpy()[0] * PIXEL_SCALE).clip(0, 255).astype(np.uint8)


def main(argv: Optional[List[str]] = None) -> None:
    from zc_ml.data.shanghaitech import ShanghaiTechGray

    ap = argparse.ArgumentParser(description="ZyCrowd INT8 (altin model) test degerlendirmesi")
    ap.add_argument("--config", type=Path, default=Path("configs/mcnn_gray_160x120.yaml"))
    ap.add_argument("--model", type=Path, default=Path("artifacts/model/model.bin"))
    ap.add_argument("--limit", type=int, default=0, help="0 = tum test seti")
    ap.add_argument("--out", type=Path, default=None, help="CSV yolu (varsayilan <report_dir>/int8_eval.csv)")
    a = ap.parse_args(argv)

    cfg = load_config(a.config)
    dc = cfg.data
    test = ShanghaiTechGray(root=dc.root, part=dc.part, split="test", in_w=dc.in_w, in_h=dc.in_h,
                            density_scale=dc.density_scale, sigma_mode=dc.sigma_mode,
                            cache_dir=dc.cache_dir, hflip=False)
    gm = GoldenModel(a.model.read_bytes())
    if (gm.hdr.in_w, gm.hdr.in_h) != (dc.in_w, dc.in_h):
        raise SystemExit(f"model.bin {gm.hdr.in_w}x{gm.hdr.in_h}, veri seti {dc.in_w}x{dc.in_h}: uyusmuyor")

    n = len(test) if a.limit <= 0 else min(a.limit, len(test))
    out = a.out or Path(cfg.train.report_dir) / REPORT_NAME
    out.parent.mkdir(parents=True, exist_ok=True)
    ae = se = 0.0
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["index", "gt", "pred"])
        for i in range(n):
            x, y = test[i]
            gt = float(y.sum()) / dc.density_scale
            pred = float(gm.run(to_uint8_gray(x))["count"])
            w.writerow([i, gt, pred])
            ae += abs(pred - gt)
            se += (pred - gt) ** 2
            if (i + 1) % 50 == 0:
                print(f"[zc_quant.evaluate_int8] {i + 1}/{n}")
    print(f"[zc_quant.evaluate_int8] {n} goruntu: MAE={ae / max(n, 1):.2f} "
          f"MSE={math.sqrt(se / max(n, 1)):.2f} -> {out}")


if __name__ == "__main__":
    main()
