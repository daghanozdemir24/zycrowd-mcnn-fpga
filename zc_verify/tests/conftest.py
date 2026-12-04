"""Ortak pytest fiksturleri: repo koku, gcc varligi, rastgele model.bin."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]          # Gorevi: repo koku (zycrowd-mcnn-fpga/)
CONTRACT_INC = ROOT / "zc_contract" / "include"      # Gorevi: C sozlesme basliklari
CONTRACT_SRC = ROOT / "zc_contract" / "src"          # Gorevi: C sozlesme kaynaklari


@pytest.fixture(scope="session")
def gcc():
    path = shutil.which("gcc")
    if not path:
        pytest.skip("gcc yok")
    return path


@pytest.fixture(scope="session")
def random_model(tmp_path_factory):
    """Gorevi: rastgele INT8 model.bin (bring-up modeli) ve onun katman listesi."""
    from zc_ml.config import layer_specs
    from zc_quant.export import assemble, make_random_qmodel
    layers, fuse = make_random_qmodel("mcnn", seed=7)
    blob = assemble(layers, fuse, layer_specs("mcnn"))
    p = tmp_path_factory.mktemp("model") / "model.bin"
    p.write_bytes(blob)
    return p, layers, fuse
