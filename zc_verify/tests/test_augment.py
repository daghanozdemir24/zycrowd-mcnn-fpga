"""Artirim (zc_ml/data/augment.py) ve hizli yogunluk yolu (density_fast) testleri -- torch gerektirmez."""
from __future__ import annotations

import numpy as np
import pytest

from zc_ml.config import OUT_STRIDE
from zc_ml.data.augment import AugCfg, sample_view
from zc_ml.data.density import density_fast, density_map, downsample_sum, point_sigmas
from zc_ml.data.transforms import to_gray_resized


def _scene(n: int, wh, seed: int = 0):
    rng = np.random.default_rng(seed)
    pts = (rng.random((n, 2)) * np.array(wh)).astype(np.float32)
    gray = rng.integers(0, 256, (wh[1], wh[0]), dtype=np.uint8)
    return gray, pts


@pytest.mark.parametrize("mode,wh,n", [("fixed", (1024, 768), 250), ("adaptive", (1024, 768), 1500),
                                       ("adaptive", (640, 480), 2)])
def test_density_fast_matches_density_map(mode, wh, n):
    _, pts = _scene(n, wh, seed=3)
    ref = density_map(pts, wh, (160, 120), mode)
    sx = 160 / wh[0]
    got = density_fast(pts * np.float32(sx), point_sigmas(pts, wh[0], mode) * np.float32(sx), (160, 120))
    assert abs(float(got.sum()) - n) < 1e-2
    assert float(np.abs(got - ref).max()) <= 2e-3 * max(float(ref.max()), 1e-6)


def test_full_view_equals_eval_path():
    """p_full=1, artirimsiz: girdi ve hedef, test/kart veri yoluyla (ShanghaiTechGray) ayni olmali."""
    gray, pts = _scene(180, (1024, 768), seed=5)
    aug = AugCfg(p_full=1.0, hflip=False, photometric=False)
    g, d = sample_view(gray, pts, point_sigmas(pts, 1024, "fixed"), (160, 120), aug, np.random.default_rng(0))
    assert np.array_equal(g, to_gray_resized(gray, 160, 120))
    ref = downsample_sum(density_map(pts, (1024, 768), (160, 120), "fixed"), OUT_STRIDE)
    assert d.shape == ref.shape == (30, 40)
    assert float(np.abs(d - ref).max()) < 1e-3


@pytest.mark.parametrize("wh", [(1024, 768), (900, 400), (500, 800)])
def test_crop_count_conservation(wh):
    """Kirpmadaki yogunluk toplami = kutuya dusen nokta sayisi; cikis sekli/tipi sabit."""
    gray, pts = _scene(400, wh, seed=7)
    sig = point_sigmas(pts, wh[0], "adaptive")
    aug = AugCfg(p_full=0.0, scale_min=0.3, scale_max=1.0)
    rng = np.random.default_rng(11)
    totals = []
    for _ in range(25):
        g, d = sample_view(gray, pts, sig, (160, 120), aug, rng)
        assert g.shape == (120, 160) and g.dtype == np.uint8
        assert d.shape == (30, 40) and d.dtype == np.float32
        assert np.isfinite(d).all() and (d >= 0).all()
        totals.append(float(d.sum()))
    # tam sayiya yakin olmali (her nokta tam bir kisi katkisi verir)
    assert all(abs(t - round(t)) < 1e-2 for t in totals)
    assert max(totals) <= 400 + 1e-2 and min(totals) < 400   # kirpma gercekten nokta disarida birakiyor


def test_empty_points():
    gray, _ = _scene(0, (640, 480))
    g, d = sample_view(gray, np.zeros((0, 2), np.float32), np.zeros(0, np.float32), (160, 120),
                       AugCfg(), np.random.default_rng(0))
    assert d.sum() == 0 and g.shape == (120, 160)


def test_density_spatially_aligned_with_image():
    """Kirpma/cevirme sonrasi yogunluk tepeleri goruntudeki kisilerin (beyaz noktalar) ustunde olmali."""
    import cv2
    rng = np.random.default_rng(21)
    wh = (1024, 768)
    pts = (rng.random((60, 2)) * np.array(wh)).astype(np.float32)
    gray = np.zeros((wh[1], wh[0]), np.uint8)
    for x, y in pts:
        cv2.circle(gray, (int(x), int(y)), 10, 255, -1)
    aug = AugCfg(p_full=0.0, scale_min=0.4, scale_max=0.8, hflip=True, photometric=False)
    sig = point_sigmas(pts, wh[0], "fixed")
    for _ in range(10):
        g, d = sample_view(gray, pts, sig, (160, 120), aug, rng)
        if d.sum() < 3:
            continue
        g4 = cv2.resize(g.astype(np.float32), (40, 30), interpolation=cv2.INTER_AREA)
        c = np.corrcoef(g4.ravel(), d.ravel())[0, 1]
        c_flip = np.corrcoef(g4[:, ::-1].ravel(), d.ravel())[0, 1]
        assert c > 0.6 and c > c_flip + 0.2, (c, c_flip)
