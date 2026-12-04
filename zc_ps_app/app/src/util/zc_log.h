/* =============================================================================
 * zc_ps_app/app/src/util/zc_log.h -- UART1 (115200 8N1) satir protokolu
 * Satirlar zc_verify/compare_dump.py ve bench_uart.py tarafindan ayristirilir:
 *   ZC_CRC <img> <katman> <crc32 hex8>
 *   ZC_CNT <img> <sayim*1000>        (xil_printf %f desteklemez -> tamsayi)
 *   ZC_PROF <katman|FRAME> <us>
 * ===========================================================================*/
#ifndef ZC_LOG_H
#define ZC_LOG_H

#include <stdint.h>

#define ZC_LOG_TAG_CRC   "ZC_CRC"    /* Gorevi: katman CRC etiketi | Bagimlilik: compare_dump.py TAG_CRC */
#define ZC_LOG_TAG_CNT   "ZC_CNT"    /* Gorevi: sayim etiketi | Bagimlilik: compare_dump.py TAG_CNT */
#define ZC_LOG_TAG_PROF  "ZC_PROF"   /* Gorevi: profil etiketi | Bagimlilik: bench_uart.py TAG_PROF */
#define ZC_LOG_TAG_ERR   "ZC_ERR"    /* Gorevi: hata etiketi */
#define ZC_COUNT_MILLI   1000.0f     /* Gorevi: sayim olcegi | Birim: milikisi */

const char *zc_layer_name(uint32_t idx);                       /* Gorevi: zc_layer_e -> "L1".."F", "FRAME" */
void zc_log_crc(uint32_t img, uint32_t layer, uint32_t crc);
void zc_log_count(uint32_t img, float count);
void zc_log_prof(uint32_t idx, uint32_t us);
void zc_log_err(const char *where, int code);

#endif /* ZC_LOG_H */
