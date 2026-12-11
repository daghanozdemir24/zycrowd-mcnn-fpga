"""zc_verify/bench_uart.py -- UART1'den profil satirlarini okuyup FPS / katman suresi raporlar.

Satir bicimi (util/zc_log.h, util/zc_prof.c):
    ZC_PROF <katman|GRAB|FRAME> <mikrosaniye>   (GRAB: goruntu alma + x8 + flush)
Kullanim:  python -m zc_verify.bench_uart --port /dev/ttyUSB1 --frames 100
"""
from __future__ import annotations

import argparse
import csv
import statistics
from collections import defaultdict
from pathlib import Path

UART_BAUD: int = 115200          # Gorevi: ZYBO UART1 hizi | Birim: baud | Bagimlilik: zc_ps_app BSP stdout (ps7_uart_1)
DEFAULT_PORT: str = "/dev/ttyUSB1"  # Gorevi: FT2232 UART kanali (ttyUSB0 = JTAG) | Birim: aygit yolu
TAG_PROF: str = "ZC_PROF"        # Gorevi: profil satir etiketi | Bagimlilik: util/zc_log.h ZC_LOG_TAG_PROF
EXPECTED_CYCLES_M = {            # Gorevi: Bolum 1.1 analitik cevrim tahmini (160x120, 8x8) | Birim: milyon cevrim | Bagimlilik: docs/ARCHITECTURE.md
    "L1": 0.69, "L2": 1.88, "L3": 0.47, "L4": 0.12, "M1": 0.40, "M2": 1.80, "M3": 0.45, "M4": 0.18,
    "S1": 0.29, "S2": 0.78, "S3": 0.19, "S4": 0.06}
FCLK_MHZ: float = 100.0          # Gorevi: PL saati | Birim: MHz | Bagimlilik: zc_vivado_bd/tcl/bd_zycrowd.tcl FCLK0_MHZ


def main(argv=None) -> int:
    import serial  # pyserial
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default=DEFAULT_PORT)
    ap.add_argument("--frames", type=int, default=100)
    ap.add_argument("--out", type=Path, default=Path("artifacts/reports/bench_uart.csv"))
    a = ap.parse_args(argv)
    samples = defaultdict(list)
    with serial.Serial(a.port, UART_BAUD, timeout=5) as s:
        while len(samples["FRAME"]) < a.frames:
            line = s.readline().decode(errors="replace").strip()
            parts = line.split()
            if len(parts) == 3 and parts[0] == TAG_PROF:
                samples[parts[1]].append(int(parts[2]))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["item", "median_us", "expected_us", "ratio"])
        for k, v in samples.items():
            med = statistics.median(v)
            exp = EXPECTED_CYCLES_M.get(k, 0) * 1e6 / FCLK_MHZ if k in EXPECTED_CYCLES_M else 0
            w.writerow([k, med, exp, med / exp if exp else ""])
    fps = 1e6 / statistics.median(samples["FRAME"])
    if samples.get("GRAB"):
        print(f"[bench_uart] medyan GRAB (goruntu + x8) = {statistics.median(samples['GRAB']) / 1000:.2f} ms")
    print(f"[bench_uart] medyan FPS = {fps:.2f} -> {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
