/* =============================================================================
 * zc_ps_app/app/src/post/zc_fuse.h -- F katmani: 1x1 fuse (30 -> 1, float) + toplam -> kisi sayisi
 * D(p) = bias + sum_c w_eff[c] * q_c(p) ; sayim = sum_p D(p) / density_scale
 * zc_quant/golden.py GoldenModel.fuse ile ayni (float32 carpim, double toplam).
 * ===========================================================================*/
#ifndef ZC_FUSE_H
#define ZC_FUSE_H

#include <stdint.h>
#include "model_format.h"

#define ZC_FUSE_N_L   8u    /* Gorevi: L4'ten kullanilan kanal | Bagimlilik: zc_quant/calibrate.py FUSE_COL_CH */
#define ZC_FUSE_N_M   10u   /* Gorevi: M4'ten kullanilan kanal */
#define ZC_FUSE_N_S   12u   /* Gorevi: S4'ten kullanilan kanal */
#define ZC_DMAP_W     (ZC_IMG_W / 4u)   /* Gorevi: yogunluk haritasi genisligi (40) | Birim: piksel */
#define ZC_DMAP_H     (ZC_IMG_H / 4u)   /* Gorevi: yogunluk haritasi yuksekligi (30) | Birim: piksel */

/* Gorevi: F katmanini hesaplar. col[3] -> L4/M4/S4 slot adresleri; dmap -> [ZC_DMAP_H*ZC_DMAP_W] (NULL olabilir).
 * Donus: kisi sayisi. */
float zc_fuse_run(const uint8_t *model, const zc_layer_desc_t *F, const uint32_t col[3],
                  uint32_t w_addr, uint32_t q_addr, float *dmap);

#endif /* ZC_FUSE_H */
