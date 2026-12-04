"""Requant birim testleri: compute_mq dogrulugu, sinirlar, C (uint64) ikiziyle bit-exact esitlik."""
from __future__ import annotations

import subprocess

import numpy as np
import pytest

from zc_quant.requant import ACC_MAX, M_MAX, M_MIN, SH_MAX, SH_MIN, compute_mq, pack_mq, requant, unpack_mq


@pytest.mark.parametrize("M", [0.9999, 0.5, 0.25, 1e-3, 3.3e-4, 2e-5])
def test_compute_mq_accuracy(M):
    m, sh = compute_mq(M)
    assert M_MIN <= m <= M_MAX and SH_MIN <= sh <= SH_MAX
    assert abs(m * 2.0 ** -sh - M) / M < 2 ** -14
    assert unpack_mq(pack_mq(m, sh)) == (m, sh)


def test_compute_mq_rejects():
    for bad in (0.0, 1.0, 1.5, -0.1, 1e-6):
        with pytest.raises(ValueError):
            compute_mq(bad)


def test_requant_edges():
    m, sh = np.array([M_MIN]), np.array([15])          # M = 0.5
    acc = np.array([[-5], [0], [1], [2], [3], [509], [511], [ACC_MAX + 100]])
    y = requant(acc, m, sh)[:, 0]
    assert list(y[:7]) == [0, 0, 1, 1, 2, 255, 255]    # half-up: 1*0.5 -> 1, 3*0.5=1.5 -> 2
    assert y[7] == 255


def test_requant_matches_c(gcc, tmp_path):
    rng = np.random.default_rng(0)
    acc = rng.integers(-(1 << 26), 1 << 26, 2000)
    Ms = rng.uniform(2e-5, 0.9, 2000)
    ms, shs = zip(*[compute_mq(float(x)) for x in Ms])
    py = np.array([requant(np.array([[a]]), np.array([m]), np.array([s]))[0, 0] for a, m, s in zip(acc, ms, shs)])
    src = tmp_path / "rq.c"
    src.write_text(r'''
#include <stdio.h>
#include <stdint.h>
int main(void){ long long a; unsigned m, sh;
 while (scanf("%lld %u %u", &a, &m, &sh) == 3) {
   uint64_t x = a < 0 ? 0 : (a > 0xFFFFFF ? 0xFFFFFF : (uint64_t)a);
   uint64_t r = (x * m + (1ull << (sh - 1))) >> sh;
   printf("%u\n", (unsigned)(r > 255 ? 255 : r)); } return 0; }''')
    exe = tmp_path / "rq"
    subprocess.run([gcc, "-O2", str(src), "-o", str(exe)], check=True)
    inp = "\n".join(f"{a} {m} {s}" for a, m, s in zip(acc, ms, shs))
    c = np.array(subprocess.run([str(exe)], input=inp, capture_output=True, text=True).stdout.split(), dtype=int)
    assert np.array_equal(c, py.astype(int))
