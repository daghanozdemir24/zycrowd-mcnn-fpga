"""Sozlesme tutarliligi: model_format.h <-> zc_quant/fmt.py <-> zc_ml/config.py <-> HLS/PS sabitleri.

1) model_format.h'deki her ZC_* sayisal #define, fmt.py'deki ayni adli sabite esit olmali.
2) gcc ile derlenen C programinin sizeof/offsetof ciktisi, Python struct ofsetleriyle ayni olmali.
3) zc_contract C kodu (CRC + zc_model_validate) Python'un urettigi model.bin'i kabul etmeli.
4) HLS ve PS'teki kopya sabitler (MAX_W, FM_SLOT_BYTES, ...) sozlesmeyle ayni olmali.
"""
from __future__ import annotations

import re
import struct
import subprocess

import pytest

from zc_ml import config as mlcfg
from zc_quant import fmt
from .conftest import CONTRACT_INC, CONTRACT_SRC, ROOT

DEFINE_RE = re.compile(r"^#define\s+(ZC_[A-Z0-9_]+)\s+\(?\s*(0x[0-9A-Fa-f]+|\d+)u?\s*\)?\s*(?:/\*.*)?$")


def c_defines(path):
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = DEFINE_RE.match(line.strip())
        if m:
            out[m[1]] = int(m[2], 0)
    return out


def test_defines_match_python():
    d = c_defines(CONTRACT_INC / "model_format.h")
    checked = 0
    for name, val in d.items():
        if hasattr(fmt, name):
            assert getattr(fmt, name) == val, name
            checked += 1
    assert checked >= 25, f"yalniz {checked} sabit kontrol edildi"
    assert fmt.FLAG_POOL == 1 and fmt.FLAG_RELU == 2 and fmt.FLAG_X8IN == 4 and fmt.FLAG_PSONLY == 8


def test_ml_config_matches_contract():
    assert (mlcfg.IMG_W, mlcfg.IMG_H) == (fmt.ZC_IMG_W, fmt.ZC_IMG_H)
    assert mlcfg.DENSITY_SCALE == fmt.ZC_DENSITY_SCALE
    assert (mlcfg.TN, mlcfg.TM, mlcfg.FUSE_CH) == (fmt.ZC_TN, fmt.ZC_TM, fmt.ZC_FUSE_CH)
    assert mlcfg.LAYER_ORDER == fmt.LAYER_NAMES


def _py_offsets(fmt_str, names):
    """struct format dizgisinden alan ofsetleri (dizi alanlari tek ad)."""
    offs, pos = {}, 0
    toks = re.findall(r"(\d*)([BHIf])", fmt_str[1:])
    expanded = []
    for cnt, ch in toks:
        expanded += [ch] * int(cnt or 1)
    sizes = {"B": 1, "H": 2, "I": 4, "f": 4}
    i = 0
    for n in names:
        offs[n] = pos
        if n == "reserved":
            break
        pos += sizes[expanded[i]]
        i += 1
    return offs


def test_struct_layout_matches_gcc(gcc, tmp_path):
    lines = ['#include <stdio.h>', '#include <stddef.h>', '#include "model_format.h"', "int main(void){",
             'printf("H %zu\\n", sizeof(zc_model_header_t));', 'printf("D %zu\\n", sizeof(zc_layer_desc_t));']
    for n in fmt.HDR_FIELDS:
        lines.append(f'printf("h.{n} %zu\\n", offsetof(zc_model_header_t, {n}));')
    for n in fmt.DESC_FIELDS:
        lines.append(f'printf("d.{n} %zu\\n", offsetof(zc_layer_desc_t, {n}));')
    lines.append("return 0;}")
    src = tmp_path / "layout.c"
    src.write_text("\n".join(lines))
    exe = tmp_path / "layout"
    subprocess.run([gcc, "-std=c11", f"-I{CONTRACT_INC}", str(src), "-o", str(exe)], check=True)
    out = dict(l.split() for l in subprocess.run([str(exe)], capture_output=True, text=True).stdout.splitlines())
    assert int(out["H"]) == struct.calcsize(fmt.HDR_FMT) == 64
    assert int(out["D"]) == struct.calcsize(fmt.DESC_FMT) == 64
    for n, o in _py_offsets(fmt.HDR_FMT, fmt.HDR_FIELDS).items():
        assert int(out[f"h.{n}"]) == o, n
    for n, o in _py_offsets(fmt.DESC_FMT, fmt.DESC_FIELDS).items():
        assert int(out[f"d.{n}"]) == o, n


def test_c_validates_python_model(gcc, tmp_path, random_model):
    path, _, _ = random_model
    harness = tmp_path / "val.c"
    harness.write_text(r'''
#include <stdio.h>
#include <stdlib.h>
#include "layer_scheduler.h"
#include "zc_crc32.h"
int main(int argc, char **argv) {
  static uint8_t buf[ZC_MODEL_MAX_BYTES] __attribute__((aligned(64)));
  FILE *f = fopen(argv[1], "rb"); size_t n = fread(buf, 1, sizeof buf, f); fclose(f);
  int r = zc_model_validate(buf, (uint32_t)n);
  buf[ZC_BLOB_OFF + 5] ^= 1;
  int r2 = zc_model_validate(buf, (uint32_t)n);
  printf("%d %d\n", r, r2); return 0; }''')
    exe = tmp_path / "val"
    subprocess.run([gcc, "-std=c11", f"-I{CONTRACT_INC}", str(harness), str(CONTRACT_SRC / "layer_scheduler.c"),
                    str(CONTRACT_SRC / "zc_crc32.c"), "-o", str(exe)], check=True)
    r, r2 = subprocess.run([str(exe), str(path)], capture_output=True, text=True).stdout.split()
    assert int(r) == 0          # ZC_OK
    assert int(r2) == -4        # ZC_ERR_CRC (bozulmus bayt)


@pytest.mark.parametrize("rel,name,expected", [
    ("zc_hls_conv/src/conv_engine.h", "MAX_W", fmt.ZC_MAX_W),
    ("zc_hls_conv/src/conv_engine.h", "MAX_K", fmt.ZC_MAX_K),
    ("zc_ps_app/app/src/mem/zc_memmap.h", "FM_SLOT_BYTES", fmt.ZC_FM_SLOT_BYTES),
    ("zc_ps_app/app/src/mem/zc_memmap.h", "MODEL_MAX_BYTES", fmt.ZC_MODEL_MAX_BYTES),
])
def test_copied_constants(rel, name, expected):
    text = (ROOT / rel).read_text(encoding="utf-8")
    m = re.search(rf"#define\s+{name}\s+\(?\s*(?:\(uint32_t\))?\s*(0x[0-9A-Fa-f]+|\d+|ZC_[A-Z_0-9]+)", text)
    assert m, f"{name} {rel} icinde yok"
    v = m[1]
    assert (getattr(fmt, v) if v.startswith("ZC_") else int(v.rstrip("u"), 0)) == expected



@pytest.mark.parametrize("case,expected", [
    ("q_end", -5),      # q blogu dosya sonunda baslar -> 8*cout_pad bayt disarida (ZC_ERR_LAYOUT)
    ("q_wrap", -5),     # q_off = 0xFFFFFFC0: 'q_off + 64' uint32'de 0'a tasardi
    ("w_wrap", -5),     # w_off = 0xFFFFFFC0: ayni tasma agirlik blogunda
    ("blob_wrap", -1),  # blob_bytes buyuk: 'blob_off + blob_bytes' tasip CRC sinir disini okurdu (ZC_ERR_SIZE)
])
def test_out_of_file_blocks_rejected(gcc, tmp_path, random_model, case, expected):
    """Dosya disina tasan (veya uint32'de tasan) ofsetler hem Python hem C dogrulayicisinda reddedilir."""
    import zlib
    from zc_quant.fmt import LayerDesc, ModelHeader
    from zc_quant.golden import ModelFormatError, check_blob
    path, _, _ = random_model
    blob = bytearray(path.read_bytes())
    h = ModelHeader.unpack(bytes(blob))
    if case == "blob_wrap":
        h.blob_bytes = (1 << 32) - h.blob_off               # 64'un kati, end = 0'a tasar
    else:
        o = fmt.ZC_DESC_OFF + 3 * fmt.ZC_DESC_BYTES          # L4
        d = LayerDesc.unpack(bytes(blob[o:o + fmt.ZC_DESC_BYTES]))
        if case == "q_end":
            d.q_off = h.blob_off + h.blob_bytes
        elif case == "q_wrap":
            d.q_off = 0xFFFFFFC0
        else:
            d.w_off = 0xFFFFFFC0
        blob[o:o + fmt.ZC_DESC_BYTES] = d.pack()
        h.crc32 = zlib.crc32(bytes(blob[fmt.ZC_DESC_OFF:h.blob_off + h.blob_bytes])) & 0xFFFFFFFF
    blob[0:fmt.ZC_HDR_BYTES] = h.pack()
    bad = tmp_path / "bad.bin"
    bad.write_bytes(bytes(blob))
    with pytest.raises(ModelFormatError):
        check_blob(bytes(blob))
    harness = tmp_path / "v.c"
    harness.write_text(r'''
#include <stdio.h>
#include "layer_scheduler.h"
int main(int argc, char **argv) {
  static uint8_t buf[ZC_MODEL_MAX_BYTES] __attribute__((aligned(64)));
  FILE *f = fopen(argv[1], "rb"); size_t n = fread(buf, 1, sizeof buf, f); fclose(f);
  printf("%d\n", zc_model_validate(buf, (uint32_t)n)); return 0; }''')
    exe = tmp_path / "v"
    subprocess.run([gcc, "-std=c11", "-fsanitize=address", f"-I{CONTRACT_INC}", str(harness),
                    str(CONTRACT_SRC / "layer_scheduler.c"), str(CONTRACT_SRC / "zc_crc32.c"), "-o", str(exe)],
                   check=True)
    out = subprocess.run([str(exe), str(bad)], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-400:]          # ASan: sinir disi okuma yok
    assert int(out.stdout) == expected
