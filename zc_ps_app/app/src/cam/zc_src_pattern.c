/* zc_ps_app/app/src/cam/zc_src_pattern.c -- deterministik sentetik desen (SD'siz duman testi) */
#include "zc_src.h"

#define ZC_PAT_BG        64u   /* Gorevi: arka plan gri seviyesi | Birim: UINT8 */
#define ZC_PAT_BLOBS     12u   /* Gorevi: "kafa" lekesi sayisi | Birim: adet */
#define ZC_PAT_RADIUS    4     /* Gorevi: leke yaricapi | Birim: piksel */
#define ZC_PAT_PEAK      180u  /* Gorevi: leke tepe artisi | Birim: UINT8 */

static uint32_t g_frame = 0u;  /* Gorevi: kare sayaci */
static uint32_t g_lcg = 1u;    /* Gorevi: dogrusal esli ureteci durumu */

static uint32_t lcg(void) { g_lcg = g_lcg * 1103515245u + 12345u; return g_lcg >> 8; }

static int pat_init(void) { g_frame = 0u; return 0; }

static int pat_grab(uint8_t *gray, uint32_t *frame_id)
{
    uint32_t i, b;
    for (i = 0; i < ZC_GRAY_BYTES; i++) gray[i] = (uint8_t)ZC_PAT_BG;
    g_lcg = 12345u;                                   /* her karede ayni yerlesim, kayan ofset */
    for (b = 0; b < ZC_PAT_BLOBS; b++) {
        int cx = (int)((lcg() + g_frame) % ZC_IMG_W), cy = (int)(lcg() % ZC_IMG_H);
        int dx, dy;
        for (dy = -ZC_PAT_RADIUS; dy <= ZC_PAT_RADIUS; dy++)
            for (dx = -ZC_PAT_RADIUS; dx <= ZC_PAT_RADIUS; dx++) {
                int x = cx + dx, y = cy + dy, r2 = dx * dx + dy * dy;
                if (x < 0 || y < 0 || x >= (int)ZC_IMG_W || y >= (int)ZC_IMG_H || r2 > ZC_PAT_RADIUS * ZC_PAT_RADIUS) continue;
                uint32_t v = gray[y * ZC_IMG_W + x] + ZC_PAT_PEAK * (uint32_t)(ZC_PAT_RADIUS * ZC_PAT_RADIUS - r2)
                             / (uint32_t)(ZC_PAT_RADIUS * ZC_PAT_RADIUS);
                gray[y * ZC_IMG_W + x] = (uint8_t)(v > 255u ? 255u : v);
            }
    }
    *frame_id = g_frame++;
    return 0;
}

static void pat_close(void) { }

const zc_src_ops_t zc_src_pattern = { "pattern", pat_init, pat_grab, pat_close };
