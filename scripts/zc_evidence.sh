#!/usr/bin/env bash
# =============================================================================
# scripts/zc_evidence.sh -- ZyCrowd kanit dosyalarini toplar (make evidence)
#   HLS : build/hls/zc_conv/logs/{csim,synth,cosim}.log + csynth.rpt + cosim raporu
#   Viv : build/vivado/{timing,util}.rpt (TAM hali; elle kirpilmaz)
#   PC  : pytest ciktisi
#   Kart: artifacts/reports/uart_*.txt ve compare_dump ciktisi varsa
# Bulunamayan dosya atlanir ve listelenir; betik hicbir dosyayi uydurmaz.
# Kullanim: bash scripts/zc_evidence.sh [hedef_klasor]   (varsayilan: docs/evidence)
# =============================================================================
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"   # Gorevi: repo koku
cd "$ROOT"
OUT="${1:-docs/evidence}"                                  # Gorevi: kanit klasoru
PY="${PY:-$( [[ -x .venv/bin/python ]] && echo .venv/bin/python || echo python3 )}"  # Gorevi: Python yorumlayicisi
HLS_WORK="build/hls/zc_conv"                               # Gorevi: HLS calisma dizini | Bagimlilik: run_hls.sh WORK
VIV_DIR="build/vivado"                                     # Gorevi: Vivado ciktilari | Bagimlilik: build.tcl ZC_BUILD_DIR
REPORTS="artifacts/reports"                                # Gorevi: kart/UART kayitlari | Bagimlilik: bench_uart.py
mkdir -p "$OUT"
missing=()                                                 # Gorevi: bulunamayan kanitlar

take() {  # take <kaynak> <hedef_ad>
  if [[ -f "$1" ]]; then cp "$1" "$OUT/$2"; echo "[zc_evidence] + $2  <- $1"; else missing+=("$2 ($1)"); fi
}
take_found() {  # take_found <dizin> <isim_deseni> <hedef_ad>
  local f=""
  [[ -d "$1" ]] && f="$(find "$1" -name "$2" -type f -printf '%T@ %p\n' 2>/dev/null | sort -nr | head -n1 | cut -d' ' -f2-)"
  if [[ -n "$f" ]]; then take "$f" "$3"; else missing+=("$3 ($1/**/$2)"); fi
}

take "$HLS_WORK/logs/csim.log"  hls_csim.log
take "$HLS_WORK/logs/synth.log" hls_synth.log
take "$HLS_WORK/logs/cosim.log" hls_cosim.log
take_found "$HLS_WORK" "csynth.rpt"     hls_csynth_full.rpt
take_found "$HLS_WORK" "*cosim.rpt"     hls_cosim.rpt
take "$VIV_DIR/timing.rpt" vivado_timing_full.rpt
take "$VIV_DIR/util.rpt"   vivado_utilization_full.rpt
for f in "$REPORTS"/uart_*.txt "$REPORTS"/compare_dump*.txt "$REPORTS"/bench_uart.csv \
         "$REPORTS"/float_eval.csv "$REPORTS"/int8_eval.csv "$REPORTS"/summary.csv; do
  [[ -f "$f" ]] && take "$f" "$(basename "$f")"
done

echo "[zc_evidence] pytest calisiyor..."
# ROS 2 (Humble) ortaminda PYTHONPATH'ten gelen launch_testing eklentisi pytest'i bozar: README ile ayni cagri
pytest_rc=0                                                # Gorevi: pytest cikis kodu (gizlenmez)
pytest_tmp="$(mktemp)"                                     # Gorevi: sonuc once buraya; yalniz basariliysa kanit olur
env -u PYTHONPATH "$PY" -m pytest -p no:launch_testing -q zc_verify/tests > "$pytest_tmp" 2>&1 || pytest_rc=$?
tail -n 1 "$pytest_tmp"
if ((${#missing[@]})); then
  echo "[zc_evidence] Bulunamayanlar (ilgili adimi calistirin):"
  printf '  - %s\n' "${missing[@]}"
fi
if ((pytest_rc != 0)); then
  # Basarisiz cikti kanit adiyla birakilmaz; eski MANIFEST de bu calismanin kopyalarina uymayacagi icin silinir
  mv "$pytest_tmp" "$OUT/pytest_results.FAILED.txt"
  rm -f "$OUT/pytest_results.txt" "$OUT/MANIFEST.sha256"
  echo "[zc_evidence] HATA: pytest basarisiz (cikis $pytest_rc) -> $OUT/pytest_results.FAILED.txt; MANIFEST yazilmadi"
  exit "$pytest_rc"
fi
mv "$pytest_tmp" "$OUT/pytest_results.txt"
rm -f "$OUT/pytest_results.FAILED.txt"
( cd "$OUT" && find . -maxdepth 1 -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum ) > "$OUT/MANIFEST.sha256"
echo "[zc_evidence] Tamam -> $OUT (MANIFEST.sha256 ile)"
