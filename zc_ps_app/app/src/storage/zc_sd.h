/* =============================================================================
 * zc_ps_app/app/src/storage/zc_sd.h -- xilffs (FAT32) SD kart erisimi: model ve goruntu dosyalari
 * SD duzeni (scripts/zc_sync.sh hazirlar, 8.3 adlar): 0:/ZYCROWD/MODEL.BIN, 0:/ZYCROWD/IMG0001.PGM ...
 * ===========================================================================*/
#ifndef ZC_SD_H
#define ZC_SD_H

#include <stdint.h>

#define ZC_SD_DRIVE        "0:/"                    /* Gorevi: SD0 mantiksal surucu | Bagimlilik: xilffs */
#define ZC_SD_MODEL_PATH   "0:/ZYCROWD/MODEL.BIN"   /* Gorevi: model dosyasi | Bagimlilik: scripts/zc_sync.sh SD_STAGE */
#define ZC_SD_IMG_FMT      "0:/ZYCROWD/IMG%04u.PGM" /* Gorevi: test goruntusu adi (1'den baslar) | Bagimlilik: zc_sync.sh IMG%04d.PGM */
#define ZC_SD_PATH_MAX     40u                      /* Gorevi: yol tamponu | Birim: karakter */

/* Gorevi: SD'yi baglar. Donus: 0 = basari, <0 FatFs hatasi. */
int zc_sd_mount(void);
/* Gorevi: dosyayi dst'ye okur. max -> tampon boyutu; *len -> okunan bayt. Donus: 0 / <0. */
int zc_sd_read_file(const char *path, uint8_t *dst, uint32_t max, uint32_t *len);
/* Gorevi: MODEL.BIN'i MODEL_BASE'e yukler, zc_model_validate ile kontrol eder ve flush eder. */
int zc_sd_load_model(uint32_t *len);

#endif /* ZC_SD_H */
