#include "xil_io.h"
/* zc_ps_app/app/src/util/zc_prof.c */
#include "xiltimer.h"
#include "xtimer_config.h"
#include "zc_prof.h"

uint32_t zc_prof_us[ZC_PROF_SLOTS];        /* Gorevi: sureler | Birim: us */
static uint64_t g_t0[ZC_PROF_SLOTS];       /* Gorevi: baslangic tikleri */

void zc_prof_timer_enable(void)
{
    uint32_t c = Xil_In32(ZC_GTIMER_CTRL);
    if ((c & ZC_GTIMER_CTRL_EN) == 0u) Xil_Out32(ZC_GTIMER_CTRL, c | ZC_GTIMER_CTRL_EN);
}

uint64_t zc_prof_now(void) { XTime t; zc_prof_timer_enable(); XTime_GetTime(&t); return (uint64_t)t; }

uint32_t zc_prof_ticks_to_us(uint64_t ticks) { return (uint32_t)(ticks / (COUNTS_PER_SECOND / 1000000u)); }

void zc_prof_layer_begin(uint32_t idx) { if (idx < ZC_PROF_SLOTS) g_t0[idx] = zc_prof_now(); }

void zc_prof_layer_end(uint32_t idx)
{
    if (idx < ZC_PROF_SLOTS) zc_prof_us[idx] = zc_prof_ticks_to_us(zc_prof_now() - g_t0[idx]);
}
