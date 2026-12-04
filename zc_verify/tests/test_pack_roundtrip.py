"""Paketleme testleri: golden (model.bin'den, HLS indeksleme ile) == paketlemeden bagimsiz dogrudan konvolusyon."""
from __future__ import annotations

import numpy as np

from zc_ml.config import layer_specs
from zc_quant.fmt import LAYER_NAMES, ZC_X8_PAD
from zc_quant.golden import GoldenModel, conv_direct_int, pool2x2
from zc_quant.pack import from_nchw8c, make_x8, to_nchw8c
from zc_quant.requant import requant
from zc_quant.vectors import synthetic_gray


def test_nchw8c_roundtrip():
    rng = np.random.default_rng(1)
    fm = rng.integers(0, 256, (30, 40, 20), dtype=np.uint8)
    b = to_nchw8c(fm, pad=2)
    a = from_nchw8c(b, 24, 34, 44)
    back = a[:, 2:32, 2:42, :].transpose(1, 2, 0, 3).reshape(30, 40, 24)[:, :, :20]
    assert np.array_equal(back, fm)
    assert a[:, :2].sum() == 0 and a[:, :, :2].sum() == 0


def test_x8_layout():
    g = synthetic_gray(3)
    x8 = np.frombuffer(make_x8(g), np.uint8).reshape(120 + 2 * ZC_X8_PAD, 160 + 2 * ZC_X8_PAD, 8)
    assert x8[ZC_X8_PAD, ZC_X8_PAD, 0] == g[0, 0]
    assert x8[ZC_X8_PAD + 5, ZC_X8_PAD + 10, 3] == g[5, 13]
    assert x8[ZC_X8_PAD, 160 + ZC_X8_PAD - 1, 1] == 0      # sag kenar disi = 0


def test_golden_equals_direct(random_model):
    path, layers, fuse = random_model
    gm = GoldenModel(path)
    gray = synthetic_gray(11)
    res = gm.run(gray)
    by_name = {q.name: q for q in layers}
    for col in "LMS":
        x = gray[:, :, None]
        names = [s.name for s in layer_specs("mcnn") if s.name.startswith(col)]
        for n in names:
            q = by_name[n]
            spec = next(s for s in layer_specs("mcnn") if s.name == n)
            y = requant(conv_direct_int(x, q.wq, q.bias_q, spec.k // 2), q.m, q.sh)
            x = pool2x2(y) if spec.pool else y
            d = gm.descs[LAYER_NAMES.index(n)]
            exp = to_nchw8c(x, d.pad_out, d.cout_pad)
            assert res[n] == exp, f"{n} uyusmuyor"
    assert np.isfinite(res["count"])


def test_x8_c_matches_python(gcc, tmp_path):
    """PS cam/zc_x8.c ciktisi zc_quant.pack.make_x8 ile bayt bayt ayni olmali."""
    import subprocess
    from .conftest import CONTRACT_INC, ROOT
    cam = ROOT / "zc_ps_app" / "app" / "src" / "cam"
    g = synthetic_gray(21)
    (tmp_path / "g.bin").write_bytes(g.tobytes())
    h = tmp_path / "h.c"
    h.write_text('#include <stdio.h>\n#include "zc_x8.h"\nint main(int c,char**v){static uint8_t g[ZC_IMG_W*ZC_IMG_H],'
                 'x[ZC_X8_BYTES];FILE*f=fopen(v[1],"rb");if(fread(g,1,sizeof g,f)!=sizeof g)return 2;fclose(f);'
                 'zc_x8_build(g,x);fwrite(x,1,sizeof x,stdout);return 0;}\n')
    exe = tmp_path / "x8"
    subprocess.run([gcc, "-std=c11", f"-I{CONTRACT_INC}", f"-I{cam}", str(h), str(cam / "zc_x8.c"), "-o", str(exe)],
                   check=True)
    out = subprocess.run([str(exe), str(tmp_path / "g.bin")], capture_output=True, check=True).stdout
    assert out == make_x8(g)
