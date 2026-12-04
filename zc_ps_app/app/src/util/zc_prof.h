/* =============================================================================
 * zc_ps_app/app/src/util/zc_prof.h -- XTime tabanli katman / kare profili
 * Global timer COUNTS_PER_SECOND = CPU/2 = 325 MHz (650 MHz CPU).
 * ===========================================================================*/
#ifndef ZC_PROF_H
#define ZC_PROF_H

#include <stdint.h>
#include "model_format.h"

#define ZC_PROF_SLOTS   (ZC_N_LAYERS + 1u)   /* Gorevi: 13 katman + kare toplami | Birim: adet */
#define ZC_PROF_FRAME   ZC_N_LAYERS           /* Gorevi: kare suresi indeksi */

extern uint32_t zc_prof_us[ZC_PROF_SLOTS];    /* Gorevi: son olculen sure | Birim: us | Bagimlilik: zc_verify/bench_uart.py */

uint64_t zc_prof_now(void);                   /* Gorevi: global timer tik */
uint32_t zc_prof_ticks_to_us(uint64_t ticks); /* Gorevi: tik -> us */
void     zc_prof_layer_begin(uint32_t idx);   /* Gorevi: idx (zc_layer_e veya ZC_PROF_FRAME) olcumu basla */
void     zc_prof_layer_end(uint32_t idx);     /* Gorevi: olcumu bitir, zc_prof_us[idx]'e yaz */

#endif /* ZC_PROF_H */
