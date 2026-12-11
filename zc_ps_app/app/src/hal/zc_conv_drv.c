#include "xil_io.h"
/* zc_ps_app/app/src/hal/zc_conv_drv.c -- XConv_engine sarmalayicisi (polling + opsiyonel kesme) */
#include <stddef.h>
#include "xconv_engine.h"
#include "xiltimer.h"
#include "xtimer_config.h"
#include "zc_conv_drv.h"
#include "zc_irq.h"
#include "zc_prof.h"

static XConv_engine g_cnn;               /* Gorevi: HLS surucu ornegi | Bagimlilik: xconv_engine.h */
static int g_ready = 0;                  /* Gorevi: zc_conv_init basarili mi */

int zc_conv_init(void)
{
    XConv_engine_Config *cfg = XConv_engine_LookupConfig(ZC_CONV_BASEADDR);   /* SDT: BaseAddress */
    if (cfg == NULL) return -1;
    if (XConv_engine_CfgInitialize(&g_cnn, cfg) != XST_SUCCESS) return -2;
    zc_prof_timer_enable();                  /* zc_conv_wait zaman asimi global timer'a dayanir */
    g_ready = 1;
    return 0;
}

void zc_conv_start(const zc_layer_desc_t *d, uint32_t in_addr, uint32_t w_addr, uint32_t q_addr, uint32_t out_addr)
{
    XConv_engine_Set_fm_in(&g_cnn, in_addr);
    XConv_engine_Set_wq(&g_cnn, w_addr);
    XConv_engine_Set_qp(&g_cnn, q_addr);
    XConv_engine_Set_fm_out(&g_cnn, out_addr);
    XConv_engine_Set_k(&g_cnn, d->k);
    XConv_engine_Set_flags(&g_cnn, d->flags);
    XConv_engine_Set_kx_step(&g_cnn, d->kx_step);
    XConv_engine_Set_kx_taps(&g_cnn, d->kx_taps);
    XConv_engine_Set_pad_in(&g_cnn, d->pad_in);
    XConv_engine_Set_pad_out(&g_cnn, d->pad_out);
    XConv_engine_Set_cin_pad(&g_cnn, d->cin_pad);
    XConv_engine_Set_cout_pad(&g_cnn, d->cout_pad);
    XConv_engine_Set_w(&g_cnn, d->w);
    XConv_engine_Set_h(&g_cnn, d->h);
    XConv_engine_Set_in_stride(&g_cnn, d->in_stride);
    XConv_engine_Set_out_stride(&g_cnn, d->out_stride);
    zc_irq_conv_done = 0u;
    XConv_engine_Start(&g_cnn);
}

int zc_conv_wait(int use_irq, uint32_t timeout_us)
{
    XTime t0, t;                                         /* Gorevi: zaman asimi olcumu | Birim: global timer tik */
    const XTime limit = (XTime)timeout_us * (COUNTS_PER_SECOND / 1000000u);  /* Gorevi: tik cinsinden sinir */
    XTime_GetTime(&t0);
    for (;;) {
        if (use_irq ? (zc_irq_conv_done != 0u) : (XConv_engine_IsDone(&g_cnn) != 0u)) return 0;
        XTime_GetTime(&t);
        if (t - t0 > limit) return -1;
    }
}

void zc_conv_enable_irq(void)
{
    XConv_engine_InterruptEnable(&g_cnn, ZC_CONV_AP_DONE_MASK);
    XConv_engine_InterruptGlobalEnable(&g_cnn);
}

void zc_conv_clear_irq(void)
{
    XConv_engine_InterruptClear(&g_cnn, ZC_CONV_AP_DONE_MASK);
}
