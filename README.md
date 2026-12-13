# ZyCrowd (`zycrowd-mcnn-fpga`)

**Real-time crowd counting on a resource-constrained Xilinx Zynq-7010 (`XC7Z010`) SoC FPGA using an INT8 Multi-Column CNN (MCNN), a custom 80-DSP Vitis HLS accelerator, and an AXI VDMA HDMI-in video pipeline.**

[![Target](https://img.shields.io/badge/FPGA-Zynq--7010%20(XC7Z010)-blue)]()
[![Board](https://img.shields.io/badge/Board-Digilent%20ZYBO%20Rev.%20B-green)]()
[![Tools](https://img.shields.io/badge/Tools-Vivado%20%7C%20Vitis%20HLS%20%7C%20Vitis%202024.1-orange)]()
[![Throughput](https://img.shields.io/badge/Measured%20FPS-12.08%20FPS%20(82.80%20ms)-brightgreen)]()
[![Timing](https://img.shields.io/badge/Timing-WNS%20%2B0.870%20ns%20%7C%200%2F27902%20Failing-success)]()

---

## Executive Summary & Verified Results

ZyCrowd implements a hardware-accelerated, INT8-quantized adaptation of the Multi-Column CNN (MCNN) — 12 convolution layers on the PL plus a 1x1 fusion layer on the PS (13 layer descriptors in `model.bin`) — on the smallest Zynq-7000 device (`XC7Z010`: 17,600 LUTs, 60 BRAM36 tiles, 80 DSP48E1 slices). Every claim below links directly to raw tool reports or on-board captures under [`docs/evidence/`](docs/evidence/).

| Metric | Target | Verified Measurement | Verification Evidence |
| :--- | :--- | :--- | :--- |
| **On-Board Throughput** | >= 10.0 FPS | **12.08 FPS** (`82.80 ms/frame`) | [UART Profiling Log](docs/evidence/uart_phase7_profiling.txt) |
| **Hardware-Golden Match** | Bit-exact (`CRC32`) | **12 / 12 layers bit-exact** (HLS C-sim, Co-sim, Zybo PL) | [Pytest & Contract Suite](docs/evidence/pytest_results.txt); full HLS C-sim/Co-sim logs are collected with `make evidence` |
| **INT8 PTQ Accuracy (Part B)** | MAE <= 37.56 (<= 1.05x FP32) | **MAE 35.22 / MSE 57.30** (`160x120` FP32: 35.77 / 58.62) | [Phase 1-2 Results](docs/PHASE1_2_RESULTS.md) |
| **Post-Route Timing (Phase 7)** | WNS/WHS/WPWS >= 0 @ 100 MHz | **WNS +0.868 ns / WHS +0.018 ns / WPWS +0.264 ns** (`0/27,902` failing) | [Vivado Timing Report](docs/evidence/vivado_timing_full.rpt) |
| **XC7Z010 Fabric (Phase 7)** | Fit in 17.6K LUT / 60 BRAM / 80 DSP | **44.38% LUT / 45.83% BRAM / 100% DSP** | [Vivado Utilization Report](docs/evidence/vivado_utilization_full.rpt) |
| **HLS Pipeline Initiation** | `II <= 2`, Clock <= 10.0 ns | **Compute & Load loops `II = 1`**, est. `7.248-7.300 ns` | [Vitis HLS Synthesis Report](docs/evidence/hls_csynth_summary.txt) |

---

## Dataset Origin, Attribution & Comparison with Original MCNN

This project is derived from the crowd counting dataset and Multi-Column CNN formulation introduced in:

* **Dataset Repository:** [desenzhou/ShanghaiTechDataset](https://github.com/desenzhou/ShanghaiTechDataset) (BSD-2-Clause License)
* **Original Paper:** Yingying Zhang, Desen Zhou, Siqin Chen, Shenghua Gao, and Yi Ma, *"Single-Image Crowd Counting via Multi-Column Convolutional Neural Network,"* IEEE/CVF CVPR **2016**, pp. 589-597, DOI: `10.1109/CVPR.2016.70`.

While `desenzhou/ShanghaiTechDataset` provides the ShanghaiTech Part A/B ground-truth dataset and the CVPR 2016 paper defines the 3-column FP32 MCNN architecture, **all PyTorch training/PTQ code, hardware-aware requantization, shared C scheduling contract, Vitis HLS RTL engine, Vivado HDMI/VDMA block design, and Cortex-A9 bare-metal firmware in ZyCrowd are implemented from scratch for edge FPGA execution.**

### Original CVPR 2016 Baseline vs. ZyCrowd Edge FPGA Adaptation (ShanghaiTech Part B)

| Aspect | Original MCNN (Zhang et al., CVPR 2016) | ZyCrowd (`XC7Z010` Edge FPGA) |
| :--- | :--- | :--- |
| **Compute Platform** | Desktop GPU (FP32) | Zynq-7010 SoC FPGA (80 DSP48E1 @ 100 MHz + Cortex-A9) |
| **Input Representation** | Full-resolution RGB (`1024x768`) | Grayscale `160x120` (6x6 block average of the centre `960x720` crop of `1280x720` HDMI) |
| **Precision** | 32-bit Floating Point | **INT8 weights & activations** (`model.bin`: 146,240 B) |
| **ShanghaiTech Part B MAE** | 26.4 (full-resolution FP32) | **35.22** (`160x120` INT8 PTQ; beats `160x120` FP32 at 35.77) |
| **Real-Time Target** | Offline / GPU benchmark | **12.08 FPS** (`82.80 ms/frame`) standalone on ZYBO Rev. B |

> **Engineering trade-off:** Reducing the input to `160x120` grayscale cuts input pixel volume by ~38x so all 12 layers plus the HDMI-in VDMA path fit inside 45.83% of XC7Z010 BRAMs at 12.08 FPS. A `240x180` experiment lowered FP32 MAE to `31.86` (-11.9%), but increased compute latency by `2.25x` and line-buffer BRAM by `1.50x`, violating the >= 10 FPS budget ([details](docs/PHASE1_2_RESULTS.md)).

---

## System Architecture

* **Programmable Logic (PL @ 100 MHz):**
  * **`conv_engine` (Vitis HLS IP):** Parametric INT8 tiled 2D convolution + ReLU + requantization + 2x2 max-pool engine with an 8x8 MAC array (`m_axi_gmem0` -> `HP0`, `m_axi_gmem1` -> `HP1`, 64-bit bursts). All primary compute and fetch loops synthesize at `II = 1` (`<= 7.300 ns`).
  * **Phase 7 HDMI-In Pipeline:** `digilentinc.com:ip:dvi2rgb:2.0` (200 MHz `RefClk`, `kClkRange=2` for 1280x720@60 Hz — the preferred mode of the bundled `dgl_720p_cea` EDID, `kDebug=false`) -> `v_vid_in_axi4s:5.0` -> `axi_vdma:6.3` (S2MM 3-frame ring buffer -> `HP2`).
  * **Interrupt Routing (`xlconcat_0` -> `IRQ_F2P`):** `In0` = `conv_engine_0/interrupt` (GIC ID 61), `In1` = `axi_vdma_0/s2mm_introut` (GIC ID 62).
* **Processing System (PS, Cortex-A9 Bare-Metal, SDT + CMake):** Shared C layer scheduler (`zc_contract/src/layer_scheduler.c`), GIC IRQ dispatch (`ZC_USE_IRQ=1`), explicit L1/L2 cache control (`zc_cache.c`), 720p centre-crop + 6x6 RGB-to-gray downsampling with the VDMA parked off the frame being read (`zc_src_hdmi.c`), and final 1x1 float density fusion with per-pixel ReLU (`zc_fuse.c`).

### DDR3 Physical Memory Map (`zc_memmap.h`)

Standalone MMU maps virtual addresses 1:1 to physical DDR3 so Cortex-A9 and PL HP0/HP1/HP2 share identical 64-byte aligned addresses:

| Region | Address Range | Size | Owner / Purpose |
| :--- | :--- | :---: | :--- |
| **Application & Stack** | `0x0010_0000 - 0x17FF_FFFF` | 383 MB | Bare-metal ELF (`lscript.ld`), heap, stack |
| **`MODEL_BASE`** | `0x1800_0000 - 0x1803_FFFF` | 256 KB | Packed `model.bin` (`146,240 B`, `v0x0100`, `CRC32=0xEB413EE4`) |
| **`FM_SLOT(0..7)`** | `0x1810_0000 - 0x184F_FFFF` | 8 x 512 KB | Intermediate INT8 feature-map ping-pong slots |
| **`FRAME_ADDR(0..2)`** | `0x1900_0000 - 0x19BF_FFFF` | 3 x 4 MB | Phase 7 VDMA S2MM circular RGB buffers (`1280x720x3`) |

---

## Measured Performance & Resource Analysis

### 1. On-Board Layer-by-Layer Latency (`160x120`, 100 MHz, `ZC_USE_IRQ=1`)

Captured on ZYBO Rev. B with the Phase 7 HDMI/VDMA bitstream (`ZC_ENABLE_HDMI=1`, `ZC_IMAGE_SOURCE=1`) ([raw UART log](docs/evidence/uart_phase7_profiling.txt)):

| Stage / Branch | Layer Breakdown (us) | Branch Subtotal (ms) | Share |
| :--- | :--- | :---: | :---: |
| **Large Column (9x9 -> 7x7)** | `L1: 7,597` / `L2: 19,227` / `L3: 4,926` / `L4: 1,272` | **33.02 ms** | 39.9% |
| **Medium Column (7x7 -> 5x5)** | `M1: 4,782` / `M2: 18,482` / `M3: 4,754` / `M4: 1,942` | **29.96 ms** | 36.2% |
| **Small Column (5x5 -> 3x3)** | `S1: 3,562` / `S2: 8,213` / `S3: 2,166` / `S4: 769` | **14.71 ms** | 17.8% |
| **PS 1x1 Float Fusion** | `F: 1,043` | **1.04 ms** | 1.3% |
| **Input Prep, Cache & IRQ** | Frame grab + cache flush/invalidate + dispatch | **4.06 ms** | 4.9% |
| **Total End-to-End Frame** | **`ZC_PROF FRAME 82799`** | **82.80 ms** | **12.08 FPS** |

* **Bottleneck:** `L2` (`19.23 ms`) and `M2` (`18.48 ms`) represent **45.5%** of frame latency.
* **Zero Phase 7 regression:** Adding `dvi2rgb`, `v_vid_in_axi4s`, `axi_vdma`, and `xlconcat` kept throughput identical to Phase 6 (`82.80 ms` / `12.08 FPS`).

### 2. XC7Z010 Utilization & Timing Closure (`xc7z010clg400-1`)

| Resource / Metric | Limit | Phase 0-6 (CNN) | Phase 7 (CNN + HDMI/VDMA) | Delta |
| :--- | :---: | :---: | :---: | :---: |
| **Slice LUTs** | 17,600 | 5,400 (30.68%) | **7,811 (44.38%)** | +2,411 (+13.70%) |
| **Block RAM Tiles** | 60 | 22.5 (37.50%) | **27.5 (45.83%)** | +5.0 (+8.33%) |
| **DSP48E1 Slices** | 80 | 80 (100.00%) | **80 (100.00%)** | 0 (Video = 0 DSP) |
| **Setup (WNS / TNS)** | >= 0 ns | Closed | **+0.870 ns / 0.000 ns** (`0/27,902`) | Clean |
| **Hold (WHS / THS)** | >= 0 ns | Closed | **+0.020 ns / 0.000 ns** (`0/27,882`) | Clean |
| **Pulse Width (WPWS)** | >= 0 ns | Closed | **+0.264 ns / 0.000 ns** (`0/9,841`) | Clean |

### 3. Hardware-Aware INT8 Calibration (`zc_quant/calibrate.py`)

* Calibrated on 200 ShanghaiTech Part B images (`act_percentile = 99.99`), enforcing `s_w_min` on 5 low-amplitude `L3` channels (`[1, 3, 4, 7, 9]`) to guarantee `255 / M < 2^24` and `sh in [23, 30]` (hardware range `[1, 47]`).
* Achieves **MAE 35.48 / MSE 56.89** across 316 test images without QAT.

---

## Repository Structure

| Directory | Environment | Responsibility |
| :--- | :--- | :--- |
| `zc_ml/` | Python / PyTorch | ShanghaiTech Part B loader, density maps, FP32 MCNN training & evaluation |
| `zc_quant/` | Python | INT8 PTQ calibration, hardware requantization, `model.bin` export, golden model |
| `zc_contract/` | Shared C | Single source of truth (`model_format.h`, `zc_crc32.c`, `layer_scheduler.c`) for HLS TB & PS |
| `zc_hls_conv/` | Vitis HLS 2024.1 | `conv_engine` C++ RTL source, C-sim, RTL Co-sim, IP packaging |
| `zc_vivado_bd/` | Vivado 2024.1 | Reproducible Tcl block design (`bd_zycrowd.tcl`, `build.tcl`) & ZYBO HDMI XDC |
| `zc_ps_app/` | Vitis Unified 2024.1 | Bare-metal Cortex-A9 firmware (HAL, GIC IRQ, cache, VDMA HDMI driver, SD, profiler) |
| `zc_verify/` | Python / Pytest | Contract tests, bit-exact UART dump checker (`compare_dump.py`), benchmarks |
| `docs/` | Docs & Evidence | [Architecture](docs/ARCHITECTURE.md), [Binary Format](docs/MODEL_FORMAT.md), [Phases](docs/PHASES.md), [Evidence](docs/evidence/) |

---

## Reproducibility & Verification Commands

### Prerequisites (Ubuntu 22.04 LTS)

* Vivado, Vitis HLS, and Vitis Unified IDE **2024.1**
* Digilent board files (`~/vivado-boards`) and IP library (`~/vivado-library/ip/dvi2rgb`; the default `kClkRange` options are sufficient for 720p, no `component.xml` patch needed)
* Python 3.10 venv (`bash scripts/zc_setup.sh`) and dataset from [desenzhou/ShanghaiTechDataset](https://github.com/desenzhou/ShanghaiTechDataset) in `data/shanghaitech/` (only for re-running Phase 1-2)

### Build & Verification Matrix

```bash
# 1) Software contract, requantization, fuse-ReLU & golden tests
env -u PYTHONPATH .venv/bin/pytest -p no:launch_testing zc_verify/tests -v

# 2) HLS C-sim, synthesis & IP packaging -> build/hls/ip_repo/conv_engine
source /home/$USER/Xilinx/Vitis/2024.1/settings64.sh
make hls

# 3) Model + vectors for the embedded build (a fresh clone has no generated/model_params.h)
make export-random vectors sync          # or: make calib export eval-int8 vectors sync

# 4) Vivado bitstream/XSA and Vitis workspace -- ONE switch drives both (default 0 = no HDMI)
make vivado vitis ZC_ENABLE_HDMI=1       # add ZC_IMAGE_SOURCE=2 for the live HDMI source

# 5) JTAG deployment
stty -F /dev/ttyUSB1 115200 cs8 -cstopb -parenb raw -echo && cat /dev/ttyUSB1   # Terminal 2
xsdb zc_ps_app/scripts/run_jtag.tcl                                             # Terminal 1

# 6) Collect full, untrimmed evidence (HLS logs/reports, Vivado reports, pytest) into docs/evidence
make evidence
```

### Compile-Time Runtime Flags (`zc_ps_app/app/UserConfig.cmake`)

| Flag | Values | Behavior |
| :--- | :---: | :--- |
| `ZC_IMAGE_SOURCE` | `0` / `1` / `2` | `0`: SD Card `.PGM` / `1`: Built-in pattern / `2`: Live HDMI VDMA (`1280x720` centre `960x720` -> `160x120`; needs `ZC_ENABLE_HDMI=1`, else the build stops with `#error`) |
| `ZC_USE_EMBEDDED_MODEL` | `0` / `1` | `0`: Load `MODEL.BIN` from SD / `1`: Use compiled-in `model_params.h` |
| `ZC_USE_IRQ` | `0` / `1` | `0`: Polling / `1`: GIC `IRQ_F2P[0]` interrupt-driven PL sync |
| `ZC_ENABLE_HDMI` | `0` / `1` | Enables `xaxivdma` driver in `zc_src_hdmi.c` (requires Phase 7 XSA). Set via `make ... ZC_ENABLE_HDMI=1` so Vivado and Vitis always agree |
| `ZC_LOG_LAYER_CRC` | `0` / `1` | Prints per-layer `ZC_CRC` checksums over UART for `zc_verify.compare_dump` |

---

## Project Status & Pending Hardware Field Tests

* [x] **Phases 0-4:** Tooling bring-up, ShanghaiTech Part B training, INT8 PTQ (`MAE 35.48`), HLS `conv_engine` C-sim & RTL Co-sim bit-exact verification.
* [x] **Phases 5-6 (`v0.6.0`):** On-board ZYBO Rev. B bring-up, 12/12 layer bit-exact verification, GIC IRQ workflow, steady **12.08 FPS** (`82.80 ms/frame`).
* [x] **Phase 7 (Hardware & Driver):** `dvi2rgb` + `v_vid_in_axi4s` + `AXI VDMA` (`WNS +0.870 ns`, `44.38% LUT`, `45.83% BRAM`), Vitis SDT BSP, `zc_src_hdmi.c` driver, and `12.08 FPS` regression test.
* [ ] **Phase 7 Field Test (Pending HDMI Cable):** Live 1280x720@60 Hz HDMI lock (`ZC_IMAGE_SOURCE=2`), RGB byte-order check and FPS with the HDMI conversion included (figures above use the pattern source).
* [x] **Re-validate after review fixes:** the fusion layer now applies a per-pixel ReLU like the original MCNN (`model.fuse_relu`, `ZC_FLAG_RELU` on descriptor F), which removes negative counts. Retrain/recalibrate, then refresh MAE (`make eval eval-int8`) and the on-board numbers. Older `model.bin` files without the flag behave exactly as before.
* [x] **Standalone SD Deployment (`v0.8.1`):** `make boot` -> `BOOT.BIN` (FSBL + bitstream + app), JP5 = SD; boots without JTAG, 316-image SD run bit-exact vs. golden. Fix: `.note.gnu.build-id` discarded in `lscript.ld` (36 B LOAD segment at 0x0 overwrote the running FSBL).

---

## Citation & License

```bibtex
@inproceedings{zhang2016single,
  title     = {Single-Image Crowd Counting via Multi-Column Convolutional Neural Network},
  author    = {Zhang, Yingying and Zhou, Desen and Chen, Siqin and Gao, Shenghua and Ma, Yi},
  booktitle = {Proceedings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR)},
  pages     = {589--597},
  year      = {2016}
}
```

* ZyCrowd repository code is licensed under the [MIT License](LICENSE).
* The ShanghaiTech Crowd Counting Dataset ([desenzhou/ShanghaiTechDataset](https://github.com/desenzhou/ShanghaiTechDataset)) is distributed under its BSD-2-Clause license and is not bundled in this repository.
