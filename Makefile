# =============================================================================
# Makefile -- ZyCrowd (zycrowd-mcnn-fpga) uctan uca hedefler. Repo kokunden calistirin.
# Python hedefleri .venv kullanir; Xilinx hedefleri icin once:
#   source /tools/Xilinx/Vivado/2024.1/settings64.sh && source /tools/Xilinx/Vitis/2024.1/settings64.sh
# =============================================================================
# Gorevi: Python yorumlayicisi (.venv varsa onu kullanir)
PY ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
# Gorevi: egitim konfigurasyonu | Bagimlilik: configs/mcnn_gray_160x120.yaml
TRAIN_CFG ?= configs/mcnn_gray_160x120.yaml
# Gorevi: kuantizasyon konfigurasyonu | Bagimlilik: configs/quant_int8.yaml
QUANT_CFG ?= configs/quant_int8.yaml
# Gorevi: model.bin klasoru | Bagimlilik: scripts/zc_sync.sh MODEL
MODEL_DIR ?= artifacts/model
# Gorevi: golden vektor klasoru | Bagimlilik: scripts/zc_sync.sh VEC_DIR
VEC_DIR ?= artifacts/vectors
# Gorevi: sentetik vektor sayisi | Bagimlilik: configs/quant_int8.yaml export.n_synthetic_vectors
N_SYN ?= 4
EXPS ?=
OOD_DIR ?= data/ood
# Gorevi: rastgele bring-up modeli tohumu
SEED ?= 1
# Gorevi: HDMI zinciri (Faz 7) -- TEK anahtar: Vivado (build.tcl) ve Vitis (create_ws.py) ayni degeri okur
# Kullanim: make vivado vitis ZC_ENABLE_HDMI=1   | Bagimlilik: build.tcl, create_ws.py, UserConfig.cmake
ZC_ENABLE_HDMI ?= 0
export ZC_ENABLE_HDMI
# Gorevi: goruntu kaynagi (bos = UserConfig.cmake varsayilani; 0 SD, 1 desen, 2 HDMI) | Bagimlilik: create_ws.py
ZC_IMAGE_SOURCE ?=
ifneq ($(ZC_IMAGE_SOURCE),)
export ZC_IMAGE_SOURCE
endif
# Gorevi: kanit dosyalarinin toplanacagi klasor | Bagimlilik: docs/evidence
EVIDENCE_DIR ?= docs/evidence

.PHONY: help setup train eval eval-int8 experiments exp-summary ood calib qat export export-random vectors sync test hls hls-csim hls-cosim vivado vitis boot evidence clean

help:
	@echo "setup | train | eval | eval-int8 | calib | qat | export | export-random | vectors | sync | test"
	@echo "hls | hls-csim | hls-cosim | vivado | vitis | evidence | clean   (HDMI: ZC_ENABLE_HDMI=1)"

setup:            ## venv + torch(cu121) + requirements + pip -e .
	bash scripts/zc_setup.sh

train:            ## Faz 1: float MCNN
	$(PY) -m zc_ml.train --config $(TRAIN_CFG)

eval:
	$(PY) -m zc_ml.evaluate --config $(TRAIN_CFG)

eval-int8:        ## Faz 2: model.bin'in test MAE'si (altin model = kart) -> int8_eval.csv
	$(PY) -m zc_quant.evaluate_int8 --config $(TRAIN_CFG) --model $(MODEL_DIR)/model.bin
experiments:      ## Dogruluk deneyleri: egitim+kalibrasyon+INT8 degerlendirme+ozet (EXPS="v2b v2ab" ile secilir)
	bash scripts/zc_experiments.sh run $(EXPS)

exp-summary:      ## Deney karsilastirma tablosu (artifacts/exp/summary.csv)
	bash scripts/zc_experiments.sh summary

ood:              ## Dagilim disi goruntu teshisi (OOD_DIR klasoru; float/INT8, doygunluk, parcali sayim)
	$(PY) -m zc_verify.ood_probe --images $(OOD_DIR) --model $(MODEL_DIR)/model.bin --ckpt artifacts/ckpt/mcnn_float.pt --tiles 1,2,3

calib:            ## Faz 2: PTQ -> qparams.npz
	$(PY) -m zc_quant.calibrate --config $(QUANT_CFG)

qat:              ## Faz 2 (gerekirse): Brevitas QAT -> qparams.npz
	$(PY) -m zc_quant.qat --config $(QUANT_CFG)

export:           ## qparams.npz -> model.bin + model_params.h
	$(PY) -m zc_quant.export --qparams $(MODEL_DIR)/qparams.npz --out $(MODEL_DIR)

export-random:    ## Faz 3-5 bring-up: egitimsiz rastgele INT8 model
	$(PY) -m zc_quant.export --random --seed $(SEED) --out $(MODEL_DIR)

vectors:          ## golden vektorler (sentetik; gercek goruntu icin IMAGES="glob")
	$(PY) -m zc_quant.vectors --model $(MODEL_DIR)/model.bin --synthetic $(N_SYN) --out $(VEC_DIR) $(if $(IMAGES),--images "$(IMAGES)")

sync:             ## model/vektor -> HLS tb_data, PS generated, SD hazirligi
	bash scripts/zc_sync.sh

test:
	env -u PYTHONPATH $(PY) -m pytest -p no:launch_testing -q zc_verify/tests   # ROS 2 eklentisi/PYTHONPATH karismasin

hls:              ## C-sim + C-sentez + paket -> build/hls/ip_repo
	cd zc_hls_conv && bash run_hls.sh all

hls-csim:
	cd zc_hls_conv && bash run_hls.sh csim

hls-cosim:
	cd zc_hls_conv && bash run_hls.sh cosim

vivado:           ## BD + bitstream + build/vivado/zycrowd.xsa
	vivado -mode batch -nojournal -nolog -source zc_vivado_bd/tcl/build.tcl

vitis:            ## build/vitis_ws: platform (xilffs) + zc_ps_app (gomulu model icin once 'make sync')
	vitis -s zc_ps_app/scripts/create_ws.py
boot:             ## SD acilisi icin build/boot/BOOT.BIN (FSBL+bit+elf); ZC_SD_MOUNT verilirse SD'ye kopyalar
	bash scripts/zc_bootbin.sh

evidence:         ## HLS/Vivado raporlarini ve log'lari docs/evidence altina tam haliyle kopyalar
	bash scripts/zc_evidence.sh $(EVIDENCE_DIR)

clean:            ## yalniz uretilen build ciktilarini siler (data/ ve artifacts/ckpt korunur)
	rm -rf build/hls/* build/vivado/* build/vitis_ws/* zc_hls_conv/tb/tb_data/* zc_ps_app/app/src/generated/*
	touch build/hls/.gitkeep build/vivado/.gitkeep build/vitis_ws/.gitkeep zc_hls_conv/tb/tb_data/.gitkeep zc_ps_app/app/src/generated/.gitkeep
