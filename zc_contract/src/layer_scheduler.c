/* =============================================================================
 * zc_contract/src/layer_scheduler.c -- ortak zamanlayici (HLS TB + Cortex-A9)
 * Not: Tanimlayicilar model.bin icinde 64 B hizali ve dogal hizali alanlardan
 * olustugu icin dogrudan isaretci dokumuyla okunur (memcpy gerekmez).
 * ===========================================================================*/
#include <stddef.h>
#include "layer_scheduler.h"
#include "zc_crc32.h"

const zc_layer_desc_t *zc_model_desc(const uint8_t *blob, uint32_t i)
{
    const zc_model_header_t *h = (const zc_model_header_t *)blob; /* Gorevi: header gorunumu | Birim: isaretci */
    return (const zc_layer_desc_t *)(blob + h->desc_off + i * ZC_DESC_BYTES);
}

int zc_model_validate(const uint8_t *blob, uint32_t len)
{
    const zc_model_header_t *h = (const zc_model_header_t *)blob; /* Gorevi: header | Birim: isaretci */
    uint32_t end;   /* Gorevi: CRC araliginin sonu (blob_off + blob_bytes) | Birim: bayt */
    uint32_t crc;   /* Gorevi: hesaplanan CRC32 | Birim: uint32 */
    uint32_t i;     /* Gorevi: katman sayaci | Birim: adet */
    uint32_t q_bytes; /* Gorevi: tanimlayicinin bias/mq blogu boyu | Birim: bayt */

    if (len < ZC_BLOB_OFF || len > ZC_MODEL_MAX_BYTES) return ZC_ERR_SIZE;
    if (h->magic != ZC_MAGIC) return ZC_ERR_MAGIC;
    if (h->version != ZC_FORMAT_VERSION) return ZC_ERR_VERSION;
    if (h->n_layers != ZC_N_LAYERS || h->desc_off != ZC_DESC_OFF || h->blob_off != ZC_BLOB_OFF ||
        h->tn != ZC_TN || h->tm != ZC_TM || (h->blob_bytes % ZC_ALIGN) != 0u) return ZC_ERR_LAYOUT;
    if (h->blob_bytes > len - h->blob_off) return ZC_ERR_SIZE;   /* toplama yerine: buyuk blob_bytes end'i tasirip CRC'yi sinir disina okutamaz */
    end = h->blob_off + h->blob_bytes;
    crc = zc_crc32(0u, blob + h->desc_off, end - h->desc_off);
    if (crc != h->crc32) return ZC_ERR_CRC;
    for (i = 0; i < ZC_N_LAYERS; i++) {
        const zc_layer_desc_t *d = zc_model_desc(blob, i);   /* Gorevi: kontrol edilen tanimlayici */
        if (d->index != i) return ZC_ERR_LAYOUT;
        if ((d->w_off % ZC_ALIGN) || (d->q_off % ZC_ALIGN)) return ZC_ERR_LAYOUT;
        /* Bloklar dosya icinde kalmali. 'off + boyut > end' yerine cikarma: dosyadan gelen buyuk bir
         * ofset uint32_t'de tasip kontrolu atlatamaz. q blogu: PL cout_pad x (int32 + uint32), F tek float. */
        q_bytes = (i < ZC_N_PL_LAYERS) ? (uint32_t)d->cout_pad * 8u : 4u;
        if (d->w_bytes > end || d->w_off > end - d->w_bytes) return ZC_ERR_LAYOUT;
        if (q_bytes > end || d->q_off > end - q_bytes) return ZC_ERR_LAYOUT;
        if (i < ZC_N_PL_LAYERS) {
            if ((d->flags & ZC_FLAG_PSONLY) || (d->cin_pad % ZC_TN) || (d->cout_pad % ZC_TM)) return ZC_ERR_LAYOUT;
            if (d->w > ZC_MAX_W || d->k > ZC_MAX_K || (d->h & 1u)) return ZC_ERR_LAYOUT;
            if (d->in_slot >= ZC_FM_SLOTS || d->out_slot >= ZC_FM_SLOTS) return ZC_ERR_LAYOUT;
        } else if (!(d->flags & ZC_FLAG_PSONLY)) {
            return ZC_ERR_LAYOUT;
        }
    }
    return ZC_OK;
}

uint32_t zc_x8_offset_bytes(const zc_layer_desc_t *d)
{
    uint32_t dp = ZC_X8_PAD - (uint32_t)d->pad_in;  /* Gorevi: x8 tamponunun fazla dolgusu | Birim: piksel (0..4) */
    return (dp * d->in_stride + dp) * 8u;           /* 8 = bir 64-bit word'un bayt sayisi */
}

int zc_sched_run(const uint8_t *model, uint32_t model_addr,
                 const uint32_t slot_addr[ZC_FM_SLOTS], const zc_backend_t *be,
                 float *count_out)
{
    uint32_t i;                 /* Gorevi: katman indeksi (zc_layer_e) | Birim: adet */
    uint32_t col_out[3];        /* Gorevi: L4/M4/S4 cikis slot adresleri (fuse girdisi) | Birim: 32-bit adres */
    float count = 0.0f;         /* Gorevi: F katmaninin sonucu | Birim: kisi */

    col_out[0] = slot_addr[ZC_SLOT_OUT_L];
    col_out[1] = slot_addr[ZC_SLOT_OUT_M];
    col_out[2] = slot_addr[ZC_SLOT_OUT_S];

    for (i = 0; i < ZC_N_LAYERS; i++) {
        const zc_layer_desc_t *d = zc_model_desc(model, i);  /* Gorevi: aktif tanimlayici */
        uint32_t w_addr = model_addr + d->w_off;             /* Gorevi: agirlik adresi | Birim: 32-bit adres */
        uint32_t q_addr = model_addr + d->q_off;             /* Gorevi: bias/mq adresi | Birim: 32-bit adres */
        if (d->flags & ZC_FLAG_PSONLY) {
            count = be->run_ps_fuse(be->ctx, d, col_out, w_addr, q_addr);
            if (be->on_layer_done) be->on_layer_done(be->ctx, i, d, 0u);
        } else {
            uint32_t in_addr = slot_addr[d->in_slot];        /* Gorevi: girdi okuma adresi | Birim: 32-bit adres */
            uint32_t out_addr = slot_addr[d->out_slot];      /* Gorevi: cikis slot adresi | Birim: 32-bit adres */
            if (d->flags & ZC_FLAG_X8IN) in_addr += zc_x8_offset_bytes(d);
            if (be->run_pl_layer(be->ctx, d, in_addr, w_addr, q_addr, out_addr) != ZC_OK) return ZC_ERR_BACKEND;
            if (be->on_layer_done) be->on_layer_done(be->ctx, i, d, out_addr);
        }
    }
    if (count_out) *count_out = count;
    return ZC_OK;
}
