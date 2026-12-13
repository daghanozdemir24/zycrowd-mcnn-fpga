"""zc_verify/exp_summary.py -- artifacts/exp/<deney>/reports/*.csv dosyalarindan karsilastirma tablosu.

Her deney klasorunde (varsa) float_B.csv, int8_B.csv, float_A.csv, int8_A.csv beklenir
(index, gt, pred satirlari; zc_ml.evaluate / zc_quant.evaluate_int8 --out ciktisi).
Ek olarak Part B test setinde sayim araligina gore MAE (0-100, 100-250, 250+) verilir: yogun sahne
etkisi ve "tavan" sorunu buradan izlenir.

Kullanim:  python -m zc_verify.exp_summary [--root artifacts/exp]
Cikti:     ekrana tablo + <root>/summary.csv
"""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

BINS: List[Tuple[float, float]] = [(0, 100), (100, 250), (250, 1e9)]   # Gorevi: Part B sayim araliklari | Birim: kisi


def read(p: Path) -> Optional[List[Tuple[float, float]]]:
    """Gorevi: CSV -> [(gt, pred)]; dosya yoksa None."""
    if not p.exists():
        return None
    with open(p, encoding="utf-8") as fh:
        return [(float(r["gt"]), float(r["pred"])) for r in csv.DictReader(fh)]


def metrics(rows: Optional[List[Tuple[float, float]]]) -> Dict[str, float]:
    """Gorevi: MAE, RMSE ('MSE' makale tanimi), korelasyon r ve aralik bazli MAE."""
    nan = float("nan")
    if not rows:
        return {"mae": nan, "rmse": nan, "r": nan, **{f"mae_{a:g}_{'' if b > 1e8 else f'{b:g}'}": nan for a, b in BINS}}
    n = len(rows)
    g = [r[0] for r in rows]
    p = [r[1] for r in rows]
    mae = sum(abs(a - b) for a, b in rows) / n
    rmse = math.sqrt(sum((a - b) ** 2 for a, b in rows) / n)
    mg, mp = sum(g) / n, sum(p) / n
    cov = sum((a - mg) * (b - mp) for a, b in rows)
    den = math.sqrt(sum((a - mg) ** 2 for a in g) * sum((b - mp) ** 2 for b in p))
    out = {"mae": mae, "rmse": rmse, "r": cov / den if den > 0 else nan}
    for a, b in BINS:
        sel = [abs(x - y) for x, y in rows if a <= x < b]
        out[f"mae_{a:g}_{'' if b > 1e8 else f'{b:g}'}"] = sum(sel) / len(sel) if sel else nan
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="ZyCrowd deney karsilastirma tablosu")
    ap.add_argument("--root", type=Path, default=Path("artifacts/exp"))
    a = ap.parse_args(argv)
    exps = sorted(d for d in a.root.iterdir() if (d / "reports").is_dir()) if a.root.is_dir() else []
    if not exps:
        raise SystemExit(f"{a.root}: deney yok")
    table = []
    for d in exps:
        r = {"deney": d.name}
        for key in ("float_B", "int8_B", "float_A", "int8_A"):
            m = metrics(read(d / "reports" / f"{key}.csv"))
            for k, v in m.items():
                r[f"{key}_{k}"] = v
        table.append(r)

    def f(v: float, w: int = 7) -> str:
        return f"{v:{w}.2f}" if v == v else f"{'-':>{w}s}"

    print("\nPart B test: MAE / RMSE / r  -- INT8 = kartin verecegi sonuc")
    print(f"{'deney':34s}{'fB MAE':>8s}{'iB MAE':>8s}{'iB RMSE':>8s}{'iB r':>7s}"
          f"{'0-100':>8s}{'100-250':>8s}{'250+':>8s}{'fA MAE':>8s}{'iA MAE':>8s}")
    for r in table:
        print(f"{r['deney'][:34]:34s}{f(r['float_B_mae'], 8)}{f(r['int8_B_mae'], 8)}{f(r['int8_B_rmse'], 8)}"
              f"{f(r['int8_B_r'], 7)}{f(r['int8_B_mae_0_100'], 8)}{f(r['int8_B_mae_100_250'], 8)}"
              f"{f(r['int8_B_mae_250_'], 8)}{f(r['float_A_mae'], 8)}{f(r['int8_A_mae'], 8)}")
    out = a.root / "summary.csv"
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(table[0]))
        w.writeheader()
        for r in table:
            w.writerow({k: (f"{v:.4f}" if isinstance(v, float) else v) for k, v in r.items()})
    print(f"\n(0-100 / 100-250 / 250+: Part B INT8 MAE, gercek sayim araligina gore) -> {out}")


if __name__ == "__main__":
    main()
