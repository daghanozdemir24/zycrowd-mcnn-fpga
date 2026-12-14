"""zc_verify/density_maps.py -- rapor icin modellerin yogunluk haritalari (Part B test ornekleri)."""
from __future__ import annotations
import argparse, csv, glob
from pathlib import Path
import numpy as np
from zc_ml.config import load_config
from zc_quant.evaluate_int8 import to_uint8_gray
from zc_quant.golden import GoldenModel

EXP = "artifacts/exp/mcnn_gray_160x120_{}/model/model.bin"
EVID = "docs/evidence/v2_accuracy/{}/int8_B.csv"

def default_models() -> dict:
    m = {}
    bk = sorted(glob.glob("artifacts/exp/_yedek_*/model/model.bin"))
    if bk:
        m["v1"] = (bk[0], "baseline")
    for n in ["v2b", "v2b_cnt", "v2ab1", "v2ab"]:
        if Path(EXP.format(n)).exists():
            m[n] = (EXP.format(n), f"mcnn_gray_160x120_{n}")
    return m

def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=Path("configs/mcnn_gray_160x120.yaml"))
    ap.add_argument("--indices", type=int, nargs="+", default=[223, 96, 145, 289])
    ap.add_argument("--out", type=Path, default=Path("artifacts/reports/density_maps.npz"))
    a = ap.parse_args(argv)
    from zc_ml.data.shanghaitech import ShanghaiTechGray
    dc = load_config(a.config).data
    test = ShanghaiTechGray(root=dc.root, part="B", split="test", in_w=dc.in_w, in_h=dc.in_h,
                            density_scale=dc.density_scale, sigma_mode=dc.sigma_mode,
                            cache_dir=dc.cache_dir, hflip=False)
    models = default_models()
    if not models:
        raise SystemExit("model bulunamadi (artifacts/exp/...). Repo kokunden calistirin.")
    out = {"indices": np.array(a.indices), "files": np.array([test.files[i].name for i in a.indices])}
    grays, gts = [], []
    for i in a.indices:
        x, y = test[i]
        grays.append(to_uint8_gray(x)); gts.append(y.numpy()[0] / dc.density_scale)
    out["gray"], out["gt"] = np.stack(grays), np.stack(gts).astype(np.float32)
    print(f"{'model':8s} {'CRC32':10s} " + " ".join(f"{test.files[i].stem:>9s}" for i in a.indices) + "   CSV ile")
    print(f"{'gercek':8s} {'':10s} " + " ".join(f"{g.sum():9.2f}" for g in out["gt"]))
    for name, (path, evid) in models.items():
        gm = GoldenModel(Path(path).read_bytes())
        maps, cnts = [], []
        for g in grays:
            r = gm.run(g)
            maps.append(np.frombuffer(r["F"], np.float32).reshape(dc.in_h // 4, dc.in_w // 4) / dc.density_scale)
            cnts.append(r["count"])
        out[f"map_{name}"], out[f"count_{name}"] = np.stack(maps), np.array(cnts)
        ok = "-"
        if Path(EVID.format(evid)).exists():
            ref = {int(r["index"]): float(r["pred"]) for r in csv.DictReader(open(EVID.format(evid)))}
            ok = "ESLESIYOR" if all(abs(ref[i] - c) < 1e-3 for i, c in zip(a.indices, cnts)) else "FARKLI!"
        print(f"{name:8s} 0x{gm.hdr.crc32:08X} " + " ".join(f"{c:9.2f}" for c in cnts) + f"   {ok}")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out, **out)
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    names = ["gray", "gt"] + [f"map_{n}" for n in models]
    fig, ax = plt.subplots(len(a.indices), len(names), figsize=(1.6 * len(names), 1.3 * len(a.indices)))
    for r in range(len(a.indices)):
        vmax = max(out["gt"][r].max(), *(out[k][r].max() for k in names[2:]))
        for c, k in enumerate(names):
            ax[r, c].imshow(out[k][r], cmap="gray" if k == "gray" else "jet", vmin=0, vmax=None if k == "gray" else vmax)
            ax[r, c].set_xticks([]); ax[r, c].set_yticks([])
            if r == 0: ax[r, c].set_title(k.replace("map_", ""), fontsize=8)
    fig.tight_layout(); fig.savefig(a.out.with_suffix(".png"), dpi=110)
    print(f"-> {a.out}  (+ {a.out.with_suffix('.png')})")

if __name__ == "__main__":
    main()
