/* =============================================================================
 * zc_ps_app/app/src/main.c -- ZyCrowd bare-metal ana dongu (Cortex-A9 #0, standalone)
 * Akis: kaynak (SD/desen/HDMI) -> gri 160x120 -> x8 (slot 0) -> flush -> zc_sched_run
 *       (12 PL katmani + PS fuse) -> UART: ZC_CRC / ZC_CNT / ZC_PROF
 * Derleme bayraklari (UserConfig.cmake USER_COMPILE_DEFINITIONS):
 *   ZC_IMAGE_SOURCE, ZC_USE_EMBEDDED_MODEL, ZC_LOG_LAYER_CRC, ZC_USE_IRQ, ZC_MAX_FRAMES, ZC_ENABLE_HDMI
 * ===========================================================================*/
#include <stdint.h>
#include <string.h>
#include "xil_printf.h"
#include "model_format.h"
#include "layer_scheduler.h"
#include "zc_memmap.h"
#include "zc_cache.h"
#include "zc_conv_drv.h"
#include "zc_irq.h"
#include "zc_sd.h"
#include "zc_backend_pl.h"
#include "zc_src.h"
#include "zc_x8.h"
#include "zc_prof.h"
#include "zc_log.h"

#ifndef ZC_IMAGE_SOURCE
#define ZC_IMAGE_SOURCE        ZC_SRC_SDFILE   /* Gorevi: goruntu kaynagi (cam/zc_src.h) */
#endif
#ifndef ZC_USE_EMBEDDED_MODEL
#define ZC_USE_EMBEDDED_MODEL  0               /* Gorevi: 1 = generated/model_params.h, 0 = SD MODEL.BIN */
#endif
#ifndef ZC_LOG_LAYER_CRC
#define ZC_LOG_LAYER_CRC       1               /* Gorevi: her katmanda CRC32 dokumu (Faz 5 bit-exact) */
#endif
#ifndef ZC_USE_IRQ
#define ZC_USE_IRQ             0               /* Gorevi: 0 = yoklama (Faz 5), 1 = kesme (Faz 6) */
#endif
#ifndef ZC_ENABLE_HDMI
#define ZC_ENABLE_HDMI         0               /* Gorevi: 1 = VDMA/HDMI surucusu derlenir (Faz 7 XSA) */
#endif
#if (ZC_IMAGE_SOURCE == ZC_SRC_HDMI) && !ZC_ENABLE_HDMI
#error "ZC_IMAGE_SOURCE=2 (HDMI) icin ZC_ENABLE_HDMI=1 ve HDMI'li XSA gerekir"
#endif
#ifndef ZC_MAX_FRAMES
#define ZC_MAX_FRAMES          0u              /* Gorevi: 0 = sonsuz dongu, N = N kare sonra dur | Birim: kare */
#endif

#if ZC_USE_EMBEDDED_MODEL
#include "generated/model_params.h"            /* zc_model_bin[], ZC_MODEL_BIN_BYTES (zc_quant/export.py) */
#endif

static uint8_t g_gray[ZC_GRAY_BYTES] __attribute__((aligned(64)));   /* Gorevi: gri kare | Birim: 19.200 B */

static const zc_src_ops_t *select_source(void)
{
#if ZC_IMAGE_SOURCE == ZC_SRC_PATTERN
    return &zc_src_pattern;
#elif ZC_IMAGE_SOURCE == ZC_SRC_HDMI
    return &zc_src_hdmi;
#else
    return &zc_src_sdfile;
#endif
}

int main(void)
{
    uint32_t model_len = 0u;                   /* Gorevi: model.bin boyutu | Birim: bayt */
    uint32_t slots[ZC_FM_SLOTS];               /* Gorevi: slot adresleri | Bagimlilik: zc_memmap.h FM_SLOT */
    zc_backend_t be;                           /* Gorevi: scheduler backend'i */
    zc_pl_ctx_t ctx;                           /* Gorevi: backend durumu */
    const zc_src_ops_t *src = select_source(); /* Gorevi: aktif goruntu kaynagi */
    uint32_t frames = 0u;                      /* Gorevi: islenen kare sayaci */
    int r;
    uint32_t i;

    xil_printf("\r\nZyCrowd zc_ps_app (MCNN INT8, ZYBO rev.B) kaynak=%s\r\n", src->name);

#if ZC_USE_EMBEDDED_MODEL
    memcpy((void *)MODEL_BASE, zc_model_bin, ZC_MODEL_BIN_BYTES);
    model_len = ZC_MODEL_BIN_BYTES;
    r = zc_model_validate((const uint8_t *)MODEL_BASE, model_len);
    if (r != ZC_OK) { zc_log_err("model_validate", r); return r; }
    zc_cache_flush(MODEL_BASE, model_len);
    if (src == &zc_src_sdfile) (void)zc_sd_mount();
#else
    r = zc_sd_mount();
    if (r != 0) { zc_log_err("sd_mount", r); return r; }
    r = zc_sd_load_model(&model_len);
    if (r != 0) { zc_log_err("load_model", r); return r; }
#endif
    xil_printf("model.bin %d B dogrulandi\r\n", (int)model_len);

    for (i = 0; i < ZC_FM_SLOTS; i++) slots[i] = FM_SLOT(i);
    memset((void *)FM_BASE, 0, ZC_FM_SLOTS * FM_SLOT_BYTES);
    zc_cache_flush(FM_BASE, ZC_FM_SLOTS * FM_SLOT_BYTES);

    r = zc_conv_init();
    if (r != 0) { zc_log_err("conv_init", r); return r; }
#if ZC_USE_IRQ
    r = zc_irq_init();
    if (r != 0) { zc_log_err("irq_init", r); return r; }
#endif
    ctx.model = (const uint8_t *)MODEL_BASE;
    ctx.frame_id = 0u;
    ctx.use_irq = ZC_USE_IRQ;
    ctx.log_crc = ZC_LOG_LAYER_CRC;
    ctx.last_error = 0;
    zc_backend_pl_init(&be, &ctx);

    if (src->init != NULL && src->init() != 0 && src != &zc_src_sdfile) { zc_log_err("src_init", -1); return -1; }

    for (;;) {
        float count = 0.0f;                    /* Gorevi: kare sayimi | Birim: kisi */
        zc_prof_layer_begin(ZC_PROF_FRAME);
        zc_prof_layer_begin(ZC_PROF_GRAB);
        if (src->grab(g_gray, &ctx.frame_id) != 0) { zc_log_err("grab", -1); break; }
        zc_x8_build(g_gray, (uint8_t *)FM_SLOT(ZC_SLOT_X8));
        zc_cache_flush(FM_SLOT(ZC_SLOT_X8), ZC_X8_BYTES);          /* Kural 1 */
        zc_prof_layer_end(ZC_PROF_GRAB);                            /* HDMI'de donusum maliyeti burada gorunur */
        r = zc_sched_run((const uint8_t *)MODEL_BASE, MODEL_BASE, slots, &be, &count);
        zc_prof_layer_end(ZC_PROF_FRAME);
        if (r != ZC_OK) { zc_log_err("sched_run", r); break; }
        zc_log_count(ctx.frame_id, count);
        for (i = 0; i < ZC_PROF_SLOTS; i++) zc_log_prof(i, zc_prof_us[i]);
        frames++;
#if ZC_MAX_FRAMES
        if (frames >= ZC_MAX_FRAMES) break;
#endif
    }
    if (src->close != NULL) src->close();
    xil_printf("ZyCrowd bitti: %d kare, cache hizalama hatasi=%d\r\n", (int)frames, (int)zc_cache_align_errors);
    return 0;
}
