/* zc_ps_app/app/src/cam/zc_x8.c -- x8 tamponu uretimi (her karede tamami yazilir, dolgu dahil) */
#include "zc_x8.h"

static inline uint8_t gp(const uint8_t *gray, int y, int x)   /* Gorevi: dolgulu gri okuma */
{
    y -= (int)ZC_X8_PAD;
    x -= (int)ZC_X8_PAD;
    return (y >= 0 && x >= 0 && y < (int)ZC_IMG_H && x < (int)ZC_IMG_W) ? gray[y * (int)ZC_IMG_W + x] : 0u;
}

void zc_x8_build(const uint8_t *gray, uint8_t *x8)
{
    uint32_t Y, X, j;   /* Gorevi: x8 satir / sutun / kanal sayaclari */
    for (Y = 0; Y < ZC_X8_ROWS; Y++)
        for (X = 0; X < ZC_X8_STRIDE; X++) {
            uint8_t *w = x8 + (Y * ZC_X8_STRIDE + X) * 8u;
            for (j = 0; j < 8u; j++) w[j] = gp(gray, (int)Y, (int)(X + j));
        }
}
