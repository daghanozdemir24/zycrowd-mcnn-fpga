"""zc_verify/report.py -- float / INT8 golden / kart MAE-MSE karsilastirma raporu.

Girdi CSV'leri (sutunlar: index, gt, pred):
    artifacts/reports/float_eval.csv   (zc_ml/evaluate.py)
    artifacts/reports/int8_eval.csv    (golden ile; TODO: zc_quant.golden + ShanghaiTech test)
    artifacts/reports/board_eval.csv   (kart; compare_dump/bench ciktilarindan)
Cikti: artifacts/reports/summary.csv ve konsol tablosu.
"""
from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

REPORT_DIR = Path("artifacts/reports")   # Gorevi: rapor klasoru | Bagimlilik: configs/mcnn_gray_160x120.yaml train.report_dir
FLOAT_CSV = "float_eval.csv"             # Gorevi: float sonuclari | Bagimlilik: zc_ml/evaluate.py REPORT_NAME
INT8_CSV = "int8_eval.csv"               # Gorevi: INT8 golden sonuclari
BOARD_CSV = "board_eval.csv"             # Gorevi: kart sonuclari
MAX_INT8_DEGRADATION = 0.05              # Gorevi: Faz 2 bitti kriteri (MAE en fazla %5 kotu) | Bagimlilik: configs/quant_int8.yaml


def mae_mse(df: pd.DataFrame) -> tuple[float, float]:
    e = df["pred"] - df["gt"]
    return float(e.abs().mean()), math.sqrt(float((e ** 2).mean()))


def main() -> int:
    rows = []
    for name in (FLOAT_CSV, INT8_CSV, BOARD_CSV):
        p = REPORT_DIR / name
        if p.exists():
            mae, mse = mae_mse(pd.read_csv(p))
            rows.append({"kaynak": name, "MAE": mae, "MSE": mse})
    if not rows:
        print("[report] CSV bulunamadi")
        return 1
    df = pd.DataFrame(rows)
    df.to_csv(REPORT_DIR / "summary.csv", index=False)
    print(df.to_string(index=False))
    by = {r["kaynak"]: r for r in rows}           # Gorevi: kaynak adina gore sonuclar (eksik dosya karismasin)
    ref = by.get(FLOAT_CSV)
    for name, what in ((INT8_CSV, "INT8 altin model"), (BOARD_CSV, "kart")):
        if ref and name in by and by[name]["MAE"] > ref["MAE"] * (1 + MAX_INT8_DEGRADATION):
            print(f"[report] UYARI: {what} MAE'si float'tan %{MAX_INT8_DEGRADATION * 100:.0f}'ten fazla kotu "
                  f"({by[name]['MAE']:.2f} > {ref['MAE']:.2f}) -> QAT (zc_quant/qat.py)")
    if INT8_CSV not in by:
        print("[report] Not: int8_eval.csv yok -> 'make eval-int8'")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
