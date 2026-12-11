/* =============================================================================
 * zc_ps_app/app/src/util/zc_prof.h -- XTime tabanli katman / kare profili
 * Global timer COUNTS_PER_SECOND = CPU/2 = 325 MHz (650 MHz CPU).
 * ===========================================================================*/
#ifndef ZC_PROF_H
#define ZC_PROF_H

#include <stdint.h>
#include "model_format.h"

#define ZC_PROF_GRAB    ZC_N_LAYERS           /* Gorevi: goruntu alma + gri/olcekleme + x8 + flush suresi indeksi (HDMI maliyeti) */
#define ZC_PROF_FRAME   (ZC_N_LAYERS + 1u)    /* Gorevi: kare suresi indeksi */
#define ZC_PROF_SLOTS   (ZC_N_LAYERS + 2u)   /* Gorevi: 13 katman + GRAB + FRAME | Birim: adet */

/* Cortex-A9 MPCore global timer (Zynq TRM, ug585: SCU 0xF8F0_0200). Vitis 2024.1 standalone + xiltimer
 * bu sayaci kendiliginden baslatmadigi icin XTime_GetTime() 0 donebilir; zc_prof_timer_enable() acar. */
#define ZC_GTIMER_BASE        0xF8F00200u                 /* Gorevi: global timer taban adresi | Birim: adres */
#define ZC_GTIMER_CTRL        (ZC_GTIMER_BASE + 0x08u)    /* Gorevi: kontrol yazmaci (0xF8F0_0208) | Birim: adres */
#define ZC_GTIMER_CTRL_EN     0x1u                        /* Gorevi: bit0 = sayac acik | Birim: bit */

extern uint32_t zc_prof_us[ZC_PROF_SLOTS];    /* Gorevi: son olculen sure | Birim: us | Bagimlilik: zc_verify/bench_uart.py */

void     zc_prof_timer_enable(void);          /* Gorevi: global timer kapaliysa acar (zc_conv_init de cagirir) */
uint64_t zc_prof_now(void);                   /* Gorevi: global timer tik */
uint32_t zc_prof_ticks_to_us(uint64_t ticks); /* Gorevi: tik -> us */
void     zc_prof_layer_begin(uint32_t idx);   /* Gorevi: idx (zc_layer_e veya ZC_PROF_FRAME) olcumu basla */
void     zc_prof_layer_end(uint32_t idx);     /* Gorevi: olcumu bitir, zc_prof_us[idx]'e yaz */

#endif /* ZC_PROF_H */
