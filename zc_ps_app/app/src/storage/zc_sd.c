/* zc_ps_app/app/src/storage/zc_sd.c -- xilffs: f_mount / f_open / f_read */
#include <string.h>
#include "ff.h"
#include "zc_sd.h"
#include "zc_memmap.h"
#include "zc_cache.h"
#include "layer_scheduler.h"

static FATFS g_fs;            /* Gorevi: FatFs calisma alani | Bagimlilik: xilffs */

int zc_sd_mount(void)
{
    FRESULT r = f_mount(&g_fs, ZC_SD_DRIVE, 1);
    return (r == FR_OK) ? 0 : -(int)r;
}

int zc_sd_read_file(const char *path, uint8_t *dst, uint32_t max, uint32_t *len)
{
    FIL f;                    /* Gorevi: dosya tanimlayicisi */
    UINT br = 0;              /* Gorevi: okunan bayt | Birim: bayt */
    FRESULT r = f_open(&f, path, FA_READ);
    if (r != FR_OK) return -(int)r;
    if ((uint32_t)f_size(&f) > max) { f_close(&f); return -100; }
    r = f_read(&f, dst, (UINT)f_size(&f), &br);
    f_close(&f);
    if (r != FR_OK) return -(int)r;
    *len = (uint32_t)br;
    return 0;
}

int zc_sd_load_model(uint32_t *len)
{
    uint8_t *dst = (uint8_t *)MODEL_BASE;   /* Gorevi: model hedefi (1:1 adres) */
    int r = zc_sd_read_file(ZC_SD_MODEL_PATH, dst, MODEL_MAX_BYTES, len);
    if (r != 0) return r;
    r = zc_model_validate(dst, *len);
    if (r != ZC_OK) return r;
    zc_cache_flush(MODEL_BASE, *len);       /* Kural 1: PS yazdi -> PL okuyacak */
    return 0;
}
