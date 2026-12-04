"""zc_quant/vectors.py -- golden test vektorleri (HLS testbench ve kart icin).

Cikti: artifacts/vectors/<img>/{x8.bin, L1.bin..S4.bin, F.bin, count.txt, input.pgm}
  * x8.bin    : slot 0 icerigi (tek duzlem, (H+8) x (W+8) word)
  * <ad>.bin  : katmanin cikis slotuna yazdigi baytlar (dolgulu NCHW8c, LayerDesc.out_bytes)
  * F.bin     : PS fuse yogunluk haritasi float32 [H/4, W/4]
  * count.txt : kisi sayisi (%.6f)
  * input.pgm : P5 gri goruntu (SD kartta IMG0001.PGM ... olur)
Kullanim:
    python -m zc_quant.vectors --model artifacts/model/model.bin --synthetic 4
    python -m zc_quant.vectors --model artifacts/model/model.bin --images "data/test/*.jpg"
"""
from __future__ import annotations

import argparse
import glob
from pathlib import Path
from typing import List, Optional

import numpy as np

from zc_ml.config import IMG_H, IMG_W
from .fmt import LAYER_NAMES
from .golden import GoldenModel

DEFAULT_VEC_DIR: str = "artifacts/vectors"   # Gorevi: vektor koku | Bagimlilik: zc_sync.sh VEC_DIR, tb_conv_engine.cpp
PGM_MAXVAL: int = 255                        # Gorevi: PGM P5 maksimum gri | Birim: UINT8


def synthetic_gray(seed: int, w: int = IMG_W, h: int = IMG_H, n_heads: int = 25) -> np.ndarray:
    """Gorevi: Gauss lekeli sentetik gri sahne (gercek veri olmadan bring-up). Donus: uint8 [h, w]."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    img = 60 + 20 * rng.random((h, w), dtype=np.float32)
    for _ in range(n_heads):
        cx, cy, r = rng.uniform(0, w), rng.uniform(0, h), rng.uniform(2, 6)
        img += 150 * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r))
    return np.clip(img, 0, 255).astype(np.uint8)


def write_pgm(path: Path, gray: np.ndarray) -> None:
    """Gorevi: P5 PGM yazar (PS cam/zc_src_sdfile.c bu bicimi okur)."""
    h, w = gray.shape
    path.write_bytes(f"P5\n{w} {h}\n{PGM_MAXVAL}\n".encode("ascii") + gray.astype(np.uint8).tobytes())


def load_gray(path: str) -> np.ndarray:
    """Gorevi: goruntuyu zc_ml.data.transforms.to_gray_resized ile ayni sekilde gri + IMG boyutuna getirir."""
    import cv2
    from zc_ml.data.transforms import to_gray_resized
    img = cv2.imread(path, cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(path)
    return to_gray_resized(img, IMG_W, IMG_H)


def make_vectors(model: Path, grays: List[np.ndarray], names: List[str], out_dir: Path) -> None:
    """Gorevi: her goruntu icin golden calistirir ve dosyalari yazar."""
    for gray, name in zip(grays, names):
        gm = GoldenModel(model)
        res = gm.run(gray)
        d = out_dir / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "x8.bin").write_bytes(res["x8"])
        for ln in LAYER_NAMES[:-1]:
            (d / f"{ln}.bin").write_bytes(res[ln])
        (d / "F.bin").write_bytes(res["F"])
        (d / "count.txt").write_text(f"{res['count']:.6f}\n", encoding="utf-8")
        write_pgm(d / "input.pgm", gray)
        print(f"[zc_quant.vectors] {d}: count={res['count']:.4f}")


def main(argv: Optional[List[str]] = None) -> None:
    ap = argparse.ArgumentParser(description="ZyCrowd golden test vektorleri")
    ap.add_argument("--model", type=Path, default=Path("artifacts/model/model.bin"))
    ap.add_argument("--images", help="glob deseni (jpg/png)")
    ap.add_argument("--synthetic", type=int, default=0, help="sentetik goruntu sayisi")
    ap.add_argument("--out", type=Path, default=Path(DEFAULT_VEC_DIR))
    a = ap.parse_args(argv)
    grays, names = [], []
    if a.images:
        for p in sorted(glob.glob(a.images)):
            grays.append(load_gray(p))
            names.append(Path(p).stem)
    for i in range(a.synthetic):
        grays.append(synthetic_gray(100 + i))
        names.append(f"syn{i:03d}")
    if not grays:
        ap.error("--images veya --synthetic verin")
    make_vectors(a.model, grays, names, a.out)


if __name__ == "__main__":
    main()
