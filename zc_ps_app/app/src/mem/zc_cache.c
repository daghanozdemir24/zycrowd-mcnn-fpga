/* zc_ps_app/app/src/mem/zc_cache.c -- Xil_DCache* sarmalayicilari ve hizalama denetimi */
#include "xil_cache.h"
#include "zc_cache.h"
#include "zc_memmap.h"

volatile uint32_t zc_cache_align_errors = 0u;   /* Gorevi: hizasiz cagri sayaci | Birim: adet */

static uint32_t round_up_line(uint32_t len)     /* Gorevi: uzunlugu cache satirina yuvarlar | Birim: bayt */
{
    return (len + CACHE_LINE_BYTES - 1u) & ~(CACHE_LINE_BYTES - 1u);
}

void zc_cache_flush(uint32_t addr, uint32_t len)
{
    if (addr & (CACHE_LINE_BYTES - 1u)) zc_cache_align_errors++;
    Xil_DCacheFlushRange((INTPTR)addr, round_up_line(len));
}

void zc_cache_invalidate(uint32_t addr, uint32_t len)
{
    if ((addr | len) & (CACHE_LINE_BYTES - 1u)) zc_cache_align_errors++;
    Xil_DCacheInvalidateRange((INTPTR)addr, round_up_line(len));
}
