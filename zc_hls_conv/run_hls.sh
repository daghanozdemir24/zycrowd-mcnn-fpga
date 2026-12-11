#!/usr/bin/env bash
# zc_hls_conv/run_hls.sh -- conv_engine IP: C-sim -> C-sentez -> (Co-sim) -> paket -> build/hls/ip_repo
# Kullanim: bash run_hls.sh [csim|synth|cosim|package|all]   (varsayilan: all, cosim haric)
# On kosul: source /tools/Xilinx/Vitis/2024.1/settings64.sh ; scripts/zc_sync.sh calismis olmali.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"   # Gorevi: zc_hls_conv mutlak yolu
ROOT="$(cd "$HERE/.." && pwd)"                          # Gorevi: repo koku
WORK="$ROOT/build/hls/zc_conv"                          # Gorevi: HLS calisma dizini (git disi)
IP_REPO="$ROOT/build/hls/ip_repo"                       # Gorevi: Vivado ip_repo_paths | Bagimlilik: zc_vivado_bd/tcl/build.tcl ZC_IP_REPO
CFG="$HERE/hls_config.cfg"                              # Gorevi: HLS konfigurasyonu
export ZC_TB_DATA="$HERE/tb/tb_data"                    # Gorevi: testbench veri klasoru | Bagimlilik: tb_conv_engine.cpp TB_DATA_ENV
STEP="${1:-all}"                                        # Gorevi: calistirilacak adim
LOGS="$WORK/logs"                                       # Gorevi: adim cikti kayitlari | Bagimlilik: scripts/zc_evidence.sh

cd "$HERE"
mkdir -p "$WORK" "$IP_REPO" "$LOGS"
[[ -f "$ZC_TB_DATA/model.bin" ]] || { echo "[run_hls] tb_data bos: once 'make sync'"; exit 1; }

# Her adimin tam ciktisi $LOGS/<adim>.log'a da yazilir (kanit icin: make evidence)
run_logged() { local name="$1"; shift; "$@" 2>&1 | tee "$LOGS/$name.log"; return "${PIPESTATUS[0]}"; }
do_csim()    { run_logged csim  vitis-run --mode hls --csim  --config "$CFG" --work_dir "$WORK"
               grep -q -- "-> PASS" "$LOGS/csim.log" || { echo "[run_hls] C-sim PASS satiri yok"; exit 1; }; }
do_synth()   { run_logged synth v++ -c --mode hls            --config "$CFG" --work_dir "$WORK"; }
do_cosim()   { run_logged cosim vitis-run --mode hls --cosim --config "$CFG" --work_dir "$WORK"; }
do_package() {
  vitis-run --mode hls --package --config "$CFG" --work_dir "$WORK"
  ZIP="$(find "$WORK" -name '*conv_engine*.zip' -newer "$CFG" | head -n1)"
  [[ -n "$ZIP" ]] || ZIP="$(find "$WORK" -name '*.zip' | head -n1)"
  [[ -n "$ZIP" ]] || { echo "[run_hls] IP zip bulunamadi"; exit 1; }
  rm -rf "$IP_REPO/conv_engine" && mkdir -p "$IP_REPO/conv_engine"
  unzip -q "$ZIP" -d "$IP_REPO/conv_engine"
  echo "[run_hls] IP -> $IP_REPO/conv_engine ($(basename "$ZIP"))"
}

case "$STEP" in
  csim) do_csim ;;
  synth) do_synth ;;
  cosim) do_cosim ;;
  package) do_package ;;
  all) do_csim; do_synth; do_package ;;
  *) echo "kullanim: $0 [csim|synth|cosim|package|all]"; exit 2 ;;
esac
