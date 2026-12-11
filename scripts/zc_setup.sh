#!/usr/bin/env bash
# =============================================================================
# scripts/zc_setup.sh -- ZyCrowd ilk gun Python ortami (Ubuntu 22.04, Python 3.10, RTX 4050)
#   .venv olusturur, torch 2.5.1 + torchvision 0.20.1 (CUDA 12.1 wheel) kurar,
#   requirements.txt ve 'pip install -e .' calistirir, CUDA'yi ve testleri dener.
#   Digilent board dosyalari icin Vivado_init.tcl satirini (yoksa) ekler.
# =============================================================================
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"     # Gorevi: repo koku
PYTHON_BIN="${PYTHON_BIN:-python3.10}"                       # Gorevi: sanal ortam Python'u (3.10) | Bagimlilik: pyproject requires-python
TORCH_VER="2.5.1"                                            # Gorevi: PyTorch surumu (Brevitas <=2.8 destekler)
TV_VER="0.20.1"                                              # Gorevi: torch 2.5.1 ile eslesen torchvision
TORCH_INDEX="https://download.pytorch.org/whl/cu121"         # Gorevi: CUDA 12.1 wheel deposu (2.5.0+cu124 libcudart sorunu nedeniyle)
BOARDS_DIR="${BOARDS_DIR:-$HOME/vivado-boards}"              # Gorevi: Digilent vivado-boards klonu
VIVADO_INIT="$HOME/.Xilinx/Vivado/Vivado_init.tcl"           # Gorevi: Vivado acilis betigi (board.repoPaths)

cd "$ROOT"
command -v "$PYTHON_BIN" >/dev/null || { echo "[zc_setup] $PYTHON_BIN yok: sudo apt install python3.10-venv"; exit 1; }
[[ -d .venv ]] || "$PYTHON_BIN" -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install "torch==${TORCH_VER}" "torchvision==${TV_VER}" --index-url "$TORCH_INDEX"
pip install -r requirements.txt
pip install -e .
python -c "import torch; print('[zc_setup] torch', torch.__version__, 'cuda', torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else '-')"
env -u PYTHONPATH python -m pytest -p no:launch_testing -q zc_verify/tests || echo "[zc_setup] UYARI: testlerden biri basarisiz"

if [[ -d "$BOARDS_DIR/new/board_files" ]]; then
  mkdir -p "$(dirname "$VIVADO_INIT")"
  LINE="set_param board.repoPaths [list \"$BOARDS_DIR/new/board_files\"]"
  grep -qF "$LINE" "$VIVADO_INIT" 2>/dev/null || echo "$LINE" >> "$VIVADO_INIT"
  echo "[zc_setup] Vivado_init.tcl: $LINE"
else
  echo "[zc_setup] Not: git clone https://github.com/Digilent/vivado-boards $BOARDS_DIR ve bu betigi tekrar calistirin"
fi
echo "[zc_setup] Tamam. Sonraki adim: 'make export-random vectors sync test'"
