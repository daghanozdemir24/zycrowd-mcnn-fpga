/* =============================================================================
 * zc_ps_app/app/src/cam/zc_x8.h -- gri goruntu -> x8 tamponu (ilk katman dokunus paketlemesi)
 * x8[Y][X][j] = gp[Y][X + j], gp = ZC_X8_PAD dolgulu gri (sagda +7 sifir).
 * Boyut: (ZC_IMG_H + 2*ZC_X8_PAD) x (ZC_IMG_W + 2*ZC_X8_PAD) word = 128 x 168 x 8 = 172.032 B.
 * zc_quant/pack.py make_x8() ile bayt bayt ayni olmak zorundadir.
 * ===========================================================================*/
#ifndef ZC_X8_H
#define ZC_X8_H

#include <stdint.h>
#include "model_format.h"

#define ZC_X8_STRIDE  (ZC_IMG_W + 2u * ZC_X8_PAD)              /* Gorevi: x8 satir uzunlugu (168) | Birim: word | Bagimlilik: L1/M1/S1 in_stride */
#define ZC_X8_ROWS    (ZC_IMG_H + 2u * ZC_X8_PAD)              /* Gorevi: x8 satir sayisi (128) | Birim: satir */
#define ZC_X8_BYTES   (ZC_X8_ROWS * ZC_X8_STRIDE * 8u)         /* Gorevi: x8 boyutu (172.032) | Birim: bayt | Bagimlilik: vectors/<img>/x8.bin */

/* Gorevi: gray [ZC_IMG_H][ZC_IMG_W] -> x8 (dst 64 B hizali, ZC_X8_BYTES). */
void zc_x8_build(const uint8_t *gray, uint8_t *x8);

#endif /* ZC_X8_H */
