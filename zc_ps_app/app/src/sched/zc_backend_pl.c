/* zc_ps_app/app/src/sched/zc_backend_pl.c -- yazmac + cache kurallari + profil/CRC */
#include <stdint.h>
#include "zc_backend_pl.h"
#include "zc_conv_drv.h"
#include "zc_cache.h"
#include "zc_crc32.h"
#include "zc_fuse.h"
#include "zc_log.h"
#include "zc_prof.h"

uint32_t zc_desc_out_bytes(const zc_layer_desc_t *d)
{
    uint32_t h_out = (d->flags & ZC_FLAG_POOL) ? (uint32_t)d->h / 2u : d->h;  /* Gorevi: cikis yuksekligi */
    return (d->cout_pad / ZC_TM) * (h_out + 2u * d->pad_out) * d->out_stride * 8u;
}

static int pl_run(void *vctx, const zc_layer_desc_t *d, uint32_t in_a, uint32_t w_a, uint32_t q_a, uint32_t out_a)
{
    zc_pl_ctx_t *c = (zc_pl_ctx_t *)vctx;
    uint32_t n = zc_desc_out_bytes(d);                 /* Gorevi: PL'nin yazacagi bayt | Birim: bayt */
    zc_cache_invalidate(out_a, n);                     /* Kural 2: PL yazmadan once */
    zc_prof_layer_begin(d->index);
    zc_conv_start(d, in_a, w_a, q_a, out_a);
    if (zc_conv_wait(c->use_irq, ZC_CONV_TIMEOUT_US) != 0) { c->last_error = -1; return ZC_ERR_BACKEND; }
    zc_prof_layer_end(d->index);
    zc_cache_invalidate(out_a, n);                     /* Kural 3: PS okumadan once */
    return ZC_OK;
}

static float ps_fuse(void *vctx, const zc_layer_desc_t *d, const uint32_t col[3], uint32_t w_a, uint32_t q_a)
{
    zc_pl_ctx_t *c = (zc_pl_ctx_t *)vctx;
    float cnt;
    zc_prof_layer_begin(d->index);
    cnt = zc_fuse_run(c->model, d, col, w_a, q_a, (float *)0);
    zc_prof_layer_end(d->index);
    return cnt;
}

static void on_done(void *vctx, uint32_t layer, const zc_layer_desc_t *d, uint32_t out_a)
{
    zc_pl_ctx_t *c = (zc_pl_ctx_t *)vctx;
    if (!c->log_crc || (d->flags & ZC_FLAG_PSONLY)) return;
    zc_log_crc(c->frame_id, layer, zc_crc32(0u, (const uint8_t *)(uintptr_t)out_a, zc_desc_out_bytes(d)));
}

void zc_backend_pl_init(zc_backend_t *be, zc_pl_ctx_t *ctx)
{
    be->run_pl_layer  = pl_run;
    be->run_ps_fuse   = ps_fuse;
    be->on_layer_done = on_done;
    be->ctx           = ctx;
}
