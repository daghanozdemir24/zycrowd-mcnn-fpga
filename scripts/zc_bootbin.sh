#!/usr/bin/env bash
# scripts/zc_bootbin.sh -- SD karttan bagimsiz acilis icin BOOT.BIN (FSBL + bitstream + uygulama)
#   source ~/Xilinx/Vitis/2024.1/settings64.sh ; make boot [ZC_SD_MOUNT=/media/$USER/XXXX-XXXX]
# Kartta: JP5 en soldaki iki pin (SD), guc kapat-ac. Uygulama ELF'inde 0x0'a yuklenen bir segment
# varsa FSBL kendini ezer ve takilir; bu betik .note.gnu.build-id'yi ayiklar ve bunu dogrular.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; cd "$ROOT"
OUT="build/boot"
FSBL="build/vitis_ws/zc_platform/export/zc_platform/sw/boot/fsbl.elf"
BIT="build/vivado/zycrowd.bit"
ELF="build/vitis_ws/zc_ps_app/build/zc_ps_app.elf"
for t in bootgen arm-none-eabi-objcopy; do
  command -v "$t" >/dev/null || { echo "[zc_bootbin] HATA: $t yok -> source ~/Xilinx/Vitis/2024.1/settings64.sh"; exit 1; }
done
[[ -f "$FSBL" ]] || FSBL="build/vitis_ws/zc_platform/zynq_fsbl/build/fsbl.elf"
for f in "$FSBL" "$BIT" "$ELF"; do [[ -f "$f" ]] || { echo "[zc_bootbin] HATA: $f yok (make vivado vitis)"; exit 1; }; done
mkdir -p "$OUT"
arm-none-eabi-objcopy --remove-section=.note.gnu.build-id "$ELF" "$OUT/zc_ps_app_boot.elf" 2>/dev/null
cat > "$OUT/boot.bif" <<BIF
the_ROM_image:
{
  [bootloader] $ROOT/$FSBL
  $ROOT/$BIT
  $ROOT/$OUT/zc_ps_app_boot.elf
}
BIF
( cd "$OUT" && bootgen -arch zynq -image boot.bif -o BOOT.BIN -w on >/dev/null )
bad=$(bootgen -arch zynq -read "$OUT/BOOT.BIN" 2>&1 | awk '
  /PARTITION HEADER TABLE \(zc_ps_app/ {app=1; next} /PARTITION HEADER TABLE/ {app=0}
  app && /load_addr/ {for(i=1;i<=NF;i++) if($i ~ /^0x/) last=$i; if (last ~ /^0x000[012]/) print last}')
if [[ -n "$bad" ]]; then echo "[zc_bootbin] HATA: uygulama bolumu OCM'ye yukleniyor ($bad); FSBL kendini ezer"; exit 1; fi
echo "[zc_bootbin] $OUT/BOOT.BIN hazir ($(stat -c %s "$OUT/BOOT.BIN") B); uygulama 0x00100000'a yukleniyor"
if [[ -n "${ZC_SD_MOUNT:-}" ]]; then
  mountpoint -q "$ZC_SD_MOUNT" || { echo "[zc_bootbin] HATA: $ZC_SD_MOUNT bagli degil"; exit 1; }
  cp "$OUT/BOOT.BIN" "$ZC_SD_MOUNT/BOOT.BIN" && sync
  echo "[zc_bootbin] SD karta kopyalandi: $ZC_SD_MOUNT/BOOT.BIN (JP5=SD, guc kapat-ac)"
fi
