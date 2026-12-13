"""zc_verify/ood_probe.py -- dagilim disi (yogun kalabalik) goruntuler icin teshis.

Her goruntu icin su sorulara cevap verir:
  1) INT8 (altin model = kart) sayimi ne?            -> int8
  2) Ayni goruntude float model ne diyor?            -> float      (--ckpt verilirse)
     float >> int8 ise sorun INT8 kirpmasi; float ~ int8 ise egitim dagilimi / cozunurluk.
  3) Her PL katmaninda 255'e dayanan aktivasyon orani -> sat_L1..sat_S4 (%)
  4) Goruntuyu n x n parcaya bolup her parcayi 160x120'de sayip toplamak ne verir? -> int8_t2, int8_t3 ...

On isleme egitimle ayni: gri + INTER_AREA (zc_ml/data/transforms.py). --aspect crop, kartin HDMI
yolundaki gibi ortadan 4:3 kirpar; squash (varsayilan) SD karta yazilan goruntuler gibi tum kareyi sikistirir.

Kullanim:
    python -m zc_verify.ood_probe --images data/ood --model artifacts/model/model.bin \
        --ckpt artifacts/ckpt/mcnn_float.pt --tiles 1,2,3
Cikti: artifacts/reports/ood_probe.csv (+ ekrana tablo)
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Dict, List, Optional

import cv2
import numpy as np

from zc_quant.fmt import FLAG_PSONLY, LAYER_NAMES
from zc_quant.golden import GoldenModel
from zc_quant.pack import from_nchw8c

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".pgm", ".webp", ".tif", ".tiff"}  # Gorevi: okunacak uzantilar


def real_couts() -> Dict[str, int]:
    """Gorevi: katman adi -> dolgusuz cikis kanal sayisi (doygunluk oraninda dolgu kanallari sayilmaz)."""
    from zc_ml.config import layer_specs
    return {s.name: s.cout for s in layer_specs("mcnn")}


def crop_aspect(gray: np.ndarray, aspect: str, ar: float = 4 / 3) -> np.ndarray:
    """Gorevi: 'crop' ise ortadan 4:3 bolge keser; 'squash' ise dokunmaz."""
    if aspect != "crop":
        return gray
    h, w = gray.shape
    if w / h > ar:
        nw = int(round(h * ar))
        x0 = (w - nw) // 2
        return gray[:, x0:x0 + nw]
    nh = int(round(w / ar))
    y0 = (h - nh) // 2
    return gray[y0:y0 + nh, :]


def tiles(gray: np.ndarray, n: int) -> List[np.ndarray]:
    """Gorevi: goruntuyu n x n esit parcaya boler (kalan kenar pikselleri son parcaya eklenir)."""
    h, w = gray.shape
    ys = [h * i // n for i in range(n + 1)]
    xs = [w * i // n for i in range(n + 1)]
    return [gray[ys[r]:ys[r + 1], xs[c]:xs[c + 1]] for r in range(n) for c in range(n)]


def saturation(gm: GoldenModel, res: Dict[str, object], couts: Dict[str, int]) -> Dict[str, float]:
    """Gorevi: her PL katmaninin gecerli bolgesinde (dolgu haric) 255 olan aktivasyon yuzdesi."""
    out = {}
    for name, d in zip(LAYER_NAMES, gm.descs):
        if d.flags & FLAG_PSONLY:
            continue
        a = from_nchw8c(res[name], d.cout_pad, d.out_rows, d.out_stride)   # [cout_pad/8, rows, stride, 8]
        v = a[:, d.pad_out:d.pad_out + d.h_out, d.pad_out:d.pad_out + d.w_out, :]
        v = v.transpose(1, 2, 0, 3).reshape(d.h_out, d.w_out, d.cout_pad)[:, :, :couts[name]]
        out[name] = 100.0 * float((v == 255).mean())
    return out


class FloatModel:
    """Gorevi: float checkpoint ile ayni girdide sayim (torch yalniz --ckpt verilirse yuklenir)."""

    def __init__(self, ckpt: Path, config: Path):
        import torch
        from zc_ml.config import load_config
        from zc_ml.models.mcnn import MCNN
        self.torch = torch
        cfg = load_config(config)
        self.scale = cfg.data.density_scale
        self.m = MCNN(cfg.model.variant, cfg.model.fuse_relu)
        self.m.load_state_dict(torch.load(ckpt, map_location="cpu")["model"])
        self.m.eval()

    def count(self, g: np.ndarray) -> float:
        from zc_ml.config import PIXEL_SCALE
        x = self.torch.from_numpy(g.astype(np.float32) / PIXEL_SCALE)[None, None]
        with self.torch.no_grad():
            return float(self.m(x).sum()) / self.scale


def main(argv: Optional[List[str]] = None) -> None:
    ap = argparse.ArgumentParser(description="ZyCrowd dagilim disi goruntu teshisi")
    ap.add_argument("--images", type=Path, required=True, help="goruntu klasoru")
    ap.add_argument("--model", type=Path, default=Path("artifacts/model/model.bin"))
    ap.add_argument("--ckpt", type=Path, default=None, help="float checkpoint (verilmezse float sutunu bos)")
    ap.add_argument("--config", type=Path, default=Path("configs/mcnn_gray_160x120.yaml"))
    ap.add_argument("--tiles", default="1,2", help="parca sayilari, or. 1,2,3 (1 = tam goruntu)")
    ap.add_argument("--aspect", choices=["squash", "crop"], default="squash")
    ap.add_argument("--out", type=Path, default=Path("artifacts/reports/ood_probe.csv"))
    a = ap.parse_args(argv)

    gm = GoldenModel(a.model)
    W, H = gm.hdr.in_w, gm.hdr.in_h
    couts = real_couts()
    fm = FloatModel(a.ckpt, a.config) if a.ckpt else None
    ns = sorted({int(t) for t in a.tiles.split(",")} | {1})
    files = sorted(p for p in a.images.iterdir() if p.suffix.lower() in IMG_EXT)
    if not files:
        raise SystemExit(f"{a.images}: goruntu yok")

    pl = [n for n, d in zip(LAYER_NAMES, gm.descs) if not d.flags & FLAG_PSONLY]
    head = ["file", "src_w", "src_h", "int8", "float"] + [f"int8_t{n}" for n in ns if n > 1] \
        + ([f"float_t{n}" for n in ns if n > 1] if fm else []) + [f"sat_{n}" for n in pl]
    rows = []
    for f in files:
        img = cv2.imread(str(f), cv2.IMREAD_GRAYSCALE)
        if img is None:
            print(f"[ood_probe] okunamadi: {f}")
            continue
        src = crop_aspect(img, a.aspect)
        r = {"file": f.name, "src_w": img.shape[1], "src_h": img.shape[0]}
        for n in ns:
            ci = cf = 0.0
            for t in tiles(src, n):
                g = cv2.resize(t, (W, H), interpolation=cv2.INTER_AREA)
                res = gm.run(g)
                ci += float(res["count"])
                if fm:
                    cf += fm.count(g)
                if n == 1:
                    r.update({f"sat_{k}": v for k, v in saturation(gm, res, couts).items()})
            if n == 1:
                r["int8"], r["float"] = ci, (cf if fm else "")
            else:
                r[f"int8_t{n}"] = ci
                if fm:
                    r[f"float_t{n}"] = cf
        rows.append(r)

    a.out.parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=head)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.3f}" if isinstance(v, float) else v) for k, v in r.items()})

    # --- ekran ozeti ---
    cnt = [c for c in head[3:] if not c.startswith("sat_")]
    print("\nSAYIMLAR (kisi)")
    print(f"{'dosya':28s}" + "".join(f"{c:>11s}" for c in cnt))
    for r in rows:
        print(f"{r['file'][:28]:28s}" + "".join(
            f"{r[c]:11.1f}" if isinstance(r.get(c), float) else f"{'-':>11s}" for c in cnt))
    print("\nDOYGUNLUK (255'e dayanan aktivasyon, %)")
    print(f"{'dosya':28s}" + "".join(f"{n:>7s}" for n in pl))
    for r in rows:
        print(f"{r['file'][:28]:28s}" + "".join(f"{r[f'sat_{n}']:7.2f}" for n in pl))
    print(f"\n-> {a.out}")


if __name__ == "__main__":
    main()
