"""zc_verify/compare_dump.py -- kartin UART'tan gonderdigi katman CRC32'lerini golden vektorlerle karsilastirir.

Kart tam tampon yerine katman basina CRC32 gonderir (115200 baud'da 90 KB'lik L1 ~8 s surerdi).
UART satir bicimi (zc_ps_app/app/src/util/zc_log.h ile ayni):
    ZC_CRC <img> <katman> <crc32 hex 8>       ornek: ZC_CRC 0 L1 1A2B3C4D
    ZC_CNT <img> <sayim*1000 tamsayi>        ornek: ZC_CNT 0 11305
Kullanim:  python -m zc_verify.compare_dump --log uart.log --vectors artifacts/vectors
"""
from __future__ import annotations

import argparse
import re
import zlib
from pathlib import Path

from zc_quant.fmt import LAYER_NAMES

TAG_CRC: str = "ZC_CRC"     # Gorevi: katman CRC satir etiketi | Bagimlilik: util/zc_log.h ZC_LOG_TAG_CRC
TAG_CNT: str = "ZC_CNT"     # Gorevi: sayim satir etiketi | Bagimlilik: util/zc_log.h ZC_LOG_TAG_CNT
COUNT_TOL: float = 0.01     # Gorevi: kart ve golden sayim farki toleransi (float toplam sirasi farki) | Birim: kisi


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--vectors", type=Path, default=Path("artifacts/vectors"))
    a = ap.parse_args(argv)
    imgs = sorted(p for p in a.vectors.iterdir() if p.is_dir())
    bad = 0
    for line in a.log.read_text(errors="replace").splitlines():
        m = re.match(rf"{TAG_CRC} (\d+) (\w+) ([0-9A-Fa-f]{{8}})", line)
        if m:
            i, layer, crc = int(m[1]), m[2], int(m[3], 16)
            exp = zlib.crc32((imgs[i] / f"{layer}.bin").read_bytes()) & 0xFFFFFFFF
            ok = crc == exp
            bad += not ok
            print(f"{imgs[i].name} {layer}: kart=0x{crc:08X} golden=0x{exp:08X} {'OK' if ok else 'FARKLI'}")
            continue
        m = re.match(rf"{TAG_CNT} (\d+) (-?\d+)", line)
        if m:
            i, cnt = int(m[1]), int(m[2]) / 1000.0
            exp = float((imgs[i] / "count.txt").read_text())
            ok = abs(cnt - exp) <= COUNT_TOL
            bad += not ok
            print(f"{imgs[i].name} sayim: kart={cnt:.3f} golden={exp:.3f} {'OK' if ok else 'FARKLI'}")
    print(f"[compare_dump] {'BASARILI' if bad == 0 else f'{bad} FARK'} ({len(LAYER_NAMES) - 1} PL katmani/goruntu)")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
