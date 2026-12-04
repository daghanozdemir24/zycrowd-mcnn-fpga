#!/usr/bin/env bash
# =============================================================================
# scripts/zc_sync.sh -- ZyCrowd sozlesme / vektor senkronizasyonu (make sync)
#   1) model.bin dogrulama (magic / surum / CRC32) -> hata varsa DUR
#   2) zc_hls_conv/tb/tb_data/          <- model.bin + vectors/ + vectors/list.txt
#   3) zc_ps_app/app/src/generated/     <- model_params.h
#   4) artifacts/sdcard/ZYCROWD/        <- MODEL.BIN + IMG0001.PGM ... (8.3 adlar, xilffs)
#   5) $ZC_SD_MOUNT/ZYCROWD/ (bagliysa) <- rsync
#   6) artifacts/manifest.sha256
# =============================================================================
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"   # Gorevi: repo koku
cd "$ROOT"
PY="${PY:-$( [[ -x .venv/bin/python ]] && echo .venv/bin/python || echo python3 )}"  # Gorevi: Python yorumlayicisi

MODEL="artifacts/model/model.bin"            # Gorevi: tek ikili sozlesme | Bagimlilik: zc_quant/export.py MODEL_BIN_NAME
PARAMS_H="artifacts/model/model_params.h"    # Gorevi: gomulu C dizisi | Bagimlilik: export.py PARAMS_H_NAME
VEC_DIR="artifacts/vectors"                  # Gorevi: golden vektorler | Bagimlilik: zc_quant/vectors.py DEFAULT_VEC_DIR
HLS_TB="zc_hls_conv/tb/tb_data"              # Gorevi: HLS testbench verisi | Bagimlilik: run_hls.sh ZC_TB_DATA
PS_GEN="zc_ps_app/app/src/generated"         # Gorevi: PS gomulu model | Bagimlilik: main.c ZC_USE_EMBEDDED_MODEL
SD_STAGE="artifacts/sdcard/ZYCROWD"          # Gorevi: SD kart hazirlik klasoru | Bagimlilik: storage/zc_sd.h ZC_SD_MODEL_PATH

for f in "$MODEL" "$PARAMS_H"; do
  [[ -f "$f" ]] || { echo "[zc_sync] HATA: $f yok. Once 'make export' veya 'make export-random'."; exit 1; }
done
[[ -d "$VEC_DIR" ]] && compgen -G "$VEC_DIR/*/x8.bin" > /dev/null || { echo "[zc_sync] HATA: $VEC_DIR bos. Once 'make vectors'."; exit 1; }

echo "[zc_sync] model.bin dogrulaniyor (magic/version/CRC32)..."
"$PY" -m zc_verify.check_model "$MODEL"

echo "[zc_sync] HLS testbench verisi -> $HLS_TB"
find "$HLS_TB" -mindepth 1 ! -name .gitkeep -exec rm -rf {} + 2>/dev/null || true
mkdir -p "$HLS_TB/vectors"
cp "$MODEL" "$HLS_TB/model.bin"
: > "$HLS_TB/vectors/list.txt"
for d in "$VEC_DIR"/*/; do
  n="$(basename "$d")"
  [[ -f "$d/x8.bin" ]] || continue
  cp -r "$d" "$HLS_TB/vectors/$n"
  echo "$n" >> "$HLS_TB/vectors/list.txt"
done

echo "[zc_sync] PS gomulu model -> $PS_GEN"
mkdir -p "$PS_GEN"
cp "$PARAMS_H" "$PS_GEN/model_params.h"

echo "[zc_sync] SD kart hazirligi -> $SD_STAGE (8.3 dosya adlari)"
rm -rf "$SD_STAGE"; mkdir -p "$SD_STAGE"
cp "$MODEL" "$SD_STAGE/MODEL.BIN"
i=1
while read -r n; do
  printf -v name "IMG%04d.PGM" "$i"
  cp "$VEC_DIR/$n/input.pgm" "$SD_STAGE/$name"
  i=$((i+1))
done < "$HLS_TB/vectors/list.txt"

if [[ -n "${ZC_SD_MOUNT:-}" ]]; then
  if mountpoint -q "$ZC_SD_MOUNT"; then
    echo "[zc_sync] SD karta kopyalaniyor: $ZC_SD_MOUNT/ZYCROWD"
    mkdir -p "$ZC_SD_MOUNT/ZYCROWD"
    rsync -a --delete "$SD_STAGE/" "$ZC_SD_MOUNT/ZYCROWD/"
    sync
  else
    echo "[zc_sync] UYARI: ZC_SD_MOUNT=$ZC_SD_MOUNT bagli degil, atlandi."
  fi
fi

( cd artifacts && find model sdcard -type f -print0 | sort -z | xargs -0 sha256sum ) > artifacts/manifest.sha256
echo "[zc_sync] Tamam. Vektor: $(wc -l < "$HLS_TB/vectors/list.txt"), manifest: artifacts/manifest.sha256"
