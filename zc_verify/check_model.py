"""zc_verify/check_model.py -- model.bin sozlesme kontrolu (magic / surum / CRC32 / hizalama).

scripts/zc_sync.sh her kopyalamadan once cagirir; hata -> cikis kodu 1.
Kullanim:  python -m zc_verify.check_model artifacts/model/model.bin
"""
from __future__ import annotations

import sys
from pathlib import Path

from zc_quant.fmt import LAYER_NAMES
from zc_quant.golden import ModelFormatError, check_blob


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    path = Path(argv[0] if argv else "artifacts/model/model.bin")
    blob = path.read_bytes()
    try:
        h, descs = check_blob(blob)
    except ModelFormatError as e:
        print(f"[check_model] HATA {path}: {e}")
        return 1
    print(f"[check_model] {path}: {len(blob)} B, v0x{h.version:04X}, {h.in_w}x{h.in_h}, CRC32=0x{h.crc32:08X} OK")
    print(" ad  k flags cin cout   w   h istr ostr pin pout slot  taps  w_bytes")
    for n, d in zip(LAYER_NAMES, descs):
        print(f" {n:3s} {d.k} 0x{d.flags:02X} {d.cin_pad:4d} {d.cout_pad:4d} {d.w:3d} {d.h:3d} {d.in_stride:4d} "
              f"{d.out_stride:4d} {d.pad_in:3d} {d.pad_out:4d} {d.in_slot}->{d.out_slot} {d.taps:5d} {d.w_bytes:8d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
