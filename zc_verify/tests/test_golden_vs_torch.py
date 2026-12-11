"""Golden INT8 sayimi ile PyTorch float sayimi yakin olmali (PTQ zinciri dogrulamasi). torch yoksa atlanir."""
from __future__ import annotations

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from zc_ml.config import DENSITY_SCALE, PIXEL_SCALE, layer_specs   # noqa: E402
from zc_ml.models.mcnn import MCNN                                  # noqa: E402
from zc_quant.calibrate import build_qparams                        # noqa: E402
from zc_quant.export import QuantFuse, QuantLayer, assemble         # noqa: E402
from zc_quant.golden import GoldenModel                             # noqa: E402
from zc_quant.vectors import synthetic_gray                         # noqa: E402

REL_TOL = 0.15   # Gorevi: egitimsiz rastgele agda float/INT8 sayim farki toleransi | Birim: oran


def test_ptq_chain(tmp_path):
    torch.manual_seed(0)
    model = MCNN("mcnn").eval()
    for p in model.parameters():          # pozitif bias: olu ReLU'lari azalt
        if p.ndim == 1:
            p.data.abs_()
    grays = [synthetic_gray(200 + i) for i in range(4)]
    acts = {}
    hooks = [b.register_forward_hook(lambda m, i, o, n=n: acts.setdefault(n, []).append(o.detach().numpy()))
             for n, b in model.blocks.items()]
    with torch.no_grad():
        outs = [float(model(torch.from_numpy(g[None, None] / PIXEL_SCALE).float()).sum()) / DENSITY_SCALE
                for g in grays]
    for h in hooks:
        h.remove()
    act_p = {n: float(np.percentile(np.concatenate([a.ravel() for a in v]), 99.99)) for n, v in acts.items()}
    qp = build_qparams(model.export_state(), act_p, "mcnn")
    layers = [QuantLayer(s.name, qp[f"{s.name}_wq"], qp[f"{s.name}_bias"], qp[f"{s.name}_m"], qp[f"{s.name}_sh"])
              for s in layer_specs("mcnn") if s.name != "F"]
    blob = assemble(layers, QuantFuse(qp["F_w"], float(qp["F_b"]), bool(qp["F_relu"])), layer_specs("mcnn"))
    gm = GoldenModel(blob)
    for g, ref in zip(grays, outs):
        c = gm.run(g)["count"]
        assert abs(c - ref) <= REL_TOL * max(abs(ref), 1.0), (c, ref)
