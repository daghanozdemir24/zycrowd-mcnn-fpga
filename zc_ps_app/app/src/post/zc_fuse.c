/* zc_ps_app/app/src/post/zc_fuse.c -- PS'te float 1x1 fuse */
#include <stdint.h>
#include "zc_fuse.h"
#include "layer_scheduler.h"

float zc_fuse_run(const uint8_t *model, const zc_layer_desc_t *F, const uint32_t col[3],
                  uint32_t w_addr, uint32_t q_addr, float *dmap)
{
    const float *w = (const float *)(uintptr_t)w_addr;                 /* Gorevi: w_eff[32] (olcek katlanmis) */
    const float bias = *(const float *)(uintptr_t)q_addr;              /* Gorevi: fuse bias */
    const uint32_t need[3] = {ZC_FUSE_N_L, ZC_FUSE_N_M, ZC_FUSE_N_S};
    const zc_layer_desc_t *src[3] = {zc_model_desc(model, ZC_L4), zc_model_desc(model, ZC_M4), zc_model_desc(model, ZC_S4)};
    const zc_model_header_t *h = (const zc_model_header_t *)model;
    const int relu = (F->flags & ZC_FLAG_RELU) != 0;        /* Gorevi: piksel basina ReLU (orijinal MCNN); eski model.bin'de 0 */
    double sum = 0.0;                                       /* Gorevi: harita toplami | Birim: yogunluk*scale */
    uint32_t x, y, s, ch;
    for (y = 0; y < F->h; y++)
        for (x = 0; x < F->w; x++) {
            float acc = bias;                               /* Gorevi: piksel birikimi (float32) */
            uint32_t c = 0;                                 /* Gorevi: fuse kanal indeksi 0..29 */
            for (s = 0; s < 3u; s++) {
                const zc_layer_desc_t *L = src[s];
                const uint32_t rows = L->h + 2u * L->pad_out;   /* L4/M4/S4 pool'suz: h_out = h */
                const uint8_t *base = (const uint8_t *)(uintptr_t)col[s];
                for (ch = 0; ch < need[s]; ch++, c++) {
                    const uint8_t q = base[(((ch / 8u) * rows + (y + L->pad_out)) * L->out_stride + x + L->pad_out) * 8u + ch % 8u];
                    acc += w[c] * (float)q;
                }
            }
            if (relu && acc < 0.0f) acc = 0.0f;             /* negatif yogunluk sayimi asagi cekmesin */
            if (dmap) dmap[y * F->w + x] = acc;
            sum += acc;
        }
    return (float)(sum / (double)h->density_scale);
}
