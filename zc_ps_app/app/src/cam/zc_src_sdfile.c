/* zc_ps_app/app/src/cam/zc_src_sdfile.c -- SD karttan P5 PGM okuma (zc_quant/vectors.py write_pgm bicimi) */
#include <stdio.h>
#include <string.h>
#include "zc_src.h"
#include "zc_sd.h"

#define ZC_PGM_MAX_BYTES  (ZC_GRAY_BYTES + 64u)   /* Gorevi: PGM dosya tamponu (baslik dahil) | Birim: bayt */

static uint8_t  g_pgm[ZC_PGM_MAX_BYTES] __attribute__((aligned(64)));  /* Gorevi: dosya okuma tamponu */
static uint32_t g_next = 1u;                                            /* Gorevi: siradaki IMG numarasi (1..) */

static int parse_pgm(const uint8_t *b, uint32_t n, uint8_t *gray)
{
    unsigned w = 0, h = 0, mx = 0;   /* Gorevi: PGM genislik/yukseklik/maks gri */
    int off = 0;                     /* Gorevi: piksel verisi ofseti | Birim: bayt */
    if (n < 16u || sscanf((const char *)b, "P5 %u %u %u%n", &w, &h, &mx, &off) != 3) return -1;
    off += 1;                        /* tek bosluk karakteri */
    if (w != ZC_IMG_W || h != ZC_IMG_H || mx != 255u || (uint32_t)off + ZC_GRAY_BYTES > n) return -2;
    memcpy(gray, b + off, ZC_GRAY_BYTES);
    return 0;
}

static int sd_init(void) { g_next = 1u; return zc_sd_mount(); }

static int sd_grab(uint8_t *gray, uint32_t *frame_id)
{
    char path[ZC_SD_PATH_MAX];       /* Gorevi: dosya yolu */
    uint32_t len = 0;
    snprintf(path, sizeof path, ZC_SD_IMG_FMT, (unsigned)g_next);
    if (zc_sd_read_file(path, g_pgm, ZC_PGM_MAX_BYTES - 1u, &len) != 0) {
        if (g_next == 1u) return -1;           /* hic goruntu yok */
        g_next = 1u;                           /* basa sar */
        snprintf(path, sizeof path, ZC_SD_IMG_FMT, (unsigned)g_next);
        if (zc_sd_read_file(path, g_pgm, ZC_PGM_MAX_BYTES - 1u, &len) != 0) return -1;
    }
    g_pgm[len] = 0;
    *frame_id = g_next - 1u;                   /* compare_dump.py: 0 tabanli vektor indeksi */
    g_next++;
    return parse_pgm(g_pgm, len, gray);
}

static void sd_close(void) { }

const zc_src_ops_t zc_src_sdfile = { "sdfile", sd_init, sd_grab, sd_close };
