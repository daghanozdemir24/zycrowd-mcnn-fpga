"""Fuse ReLU bayragi: F tanimlayicisinda ZC_FLAG_RELU varsa yogunluk haritasi negatif olamaz,
yoksa (eski model.bin) eski davranis aynen korunur."""
import numpy as np

from zc_ml.config import layer_specs
from zc_quant import fmt
from zc_quant.export import QuantFuse, assemble, make_random_qmodel
from zc_quant.golden import GoldenModel
from zc_quant.vectors import synthetic_gray


def _models():
    layers, fuse = make_random_qmodel("mcnn", seed=3)
    neg = QuantFuse(fuse.w_eff - 0.08, -50.0)            # toplami belirgin negatife iten fuse
    on = assemble(layers, QuantFuse(neg.w_eff, neg.bias, True), layer_specs("mcnn"))
    off = assemble(layers, QuantFuse(neg.w_eff, neg.bias, False), layer_specs("mcnn"))
    return on, off


def test_flag_written():
    on, off = _models()
    f_on, f_off = GoldenModel(on).descs[-1], GoldenModel(off).descs[-1]
    assert f_on.flags == fmt.FLAG_PSONLY | fmt.FLAG_RELU
    assert f_off.flags == fmt.FLAG_PSONLY


def test_relu_clamps_and_old_behaviour_kept():
    on, off = _models()
    g = synthetic_gray(11)
    r_on, r_off = GoldenModel(on).run(g), GoldenModel(off).run(g)
    d_on = np.frombuffer(r_on["F"], dtype=np.float32)
    d_off = np.frombuffer(r_off["F"], dtype=np.float32)
    assert d_off.min() < 0.0, "test modeli negatif piksel uretmeli"
    assert d_on.min() >= 0.0 and r_on["count"] >= 0.0
    np.testing.assert_array_equal(d_on, np.maximum(d_off, 0.0))
    for k in [n for n in fmt.LAYER_NAMES if n != "F"]:    # PL katmanlari bayraktan etkilenmez
        assert r_on[k] == r_off[k]
