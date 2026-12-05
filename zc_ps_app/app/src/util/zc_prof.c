#include "xil_io.h"
/* zc_ps_app/app/src/util/zc_prof.c */
#include "xiltimer.h"
#include "xtimer_config.h"
#include "zc_prof.h"

uint32_t zc_prof_us[ZC_PROF_SLOTS];        /* Gorevi: sureler | Birim: us */
static uint64_t g_t0[ZC_PROF_SLOTS];       /* Gorevi: baslangic tikleri */

uint64_t zc_prof_now(void) { if ((Xil_In32(0xF8F00208U) & 1U) == 0U) Xil_Out32(0xF8F00208U, 1U); XTime t; XTime_GetTime(&t); return (uint64_t)t; }

uint32_t zc_prof_ticks_to_us(uint64_t ticks) { return (uint32_t)(ticks / (COUNTS_PER_SECOND / 1000000u)); }

void zc_prof_layer_begin(uint32_t idx) { if (idx < ZC_PROF_SLOTS) g_t0[idx] = zc_prof_now(); }

void zc_prof_layer_end(uint32_t idx)
{
    if (idx < ZC_PROF_SLOTS) zc_prof_us[idx] = zc_prof_ticks_to_us(zc_prof_now() - g_t0[idx]);
}
