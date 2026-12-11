/* =============================================================================
 * zc_ps_app/app/src/mem/zc_memmap.h -- ZyCrowd bare-metal DDR3 bellek haritasi
 * Standalone BSP MMU'yu sanal = fiziksel (1:1) kurar; bu adresler hem CPU hem HP0/HP1
 * (PL) icin aynidir. Tum adresler 32-bit (Zynq-7000) ve 64 B hizalidir.
 *   0x0010_0000 - 0x17FF_FFFF : kod/veri/stack/heap (lscript.ld ps7_ddr_0)
 *   0x1800_0000               : MODEL_BASE  (model.bin, 256 KB)
 *   0x1810_0000               : FM_SLOT(0..7) (8 x 512 KB)
 *   0x1900_0000               : FRAME_ADDR(0..2) (Faz 7: VDMA kareleri, 3 x 4 MB, 1280x720x3)
 * ===========================================================================*/
#ifndef ZC_MEMMAP_H
#define ZC_MEMMAP_H

#include <stdint.h>
#include "model_format.h"

#define LINKER_DDR_BASE   0x00100000u  /* Gorevi: lscript.ld ps7_ddr_0 ORIGIN | Birim: adres | Bagimlilik: app/lscript.ld */
#define LINKER_DDR_LEN    0x17F00000u  /* Gorevi: lscript.ld ps7_ddr_0 LENGTH | Birim: bayt | Bagimlilik: app/lscript.ld */
#define LINKER_DDR_END    (LINKER_DDR_BASE + LINKER_DDR_LEN)  /* Gorevi: baglayicinin kullanmadigi ilk adres (0x1800_0000) */
#define MODEL_BASE        0x18000000u  /* Gorevi: model.bin kopyasi (CPU + PL ayni adres) | Birim: adres, 64 hizali | Bagimlilik: layer_scheduler zc_sched_run model_addr */
#define MODEL_MAX_BYTES   ZC_MODEL_MAX_BYTES /* Gorevi: model alani (256 KB) | Birim: bayt | Bagimlilik: model_format.h */
#define FM_BASE           0x18100000u  /* Gorevi: oznitelik haritasi slot 0 | Birim: adres, 64 hizali */
#define FM_SLOT_BYTES     ZC_FM_SLOT_BYTES   /* Gorevi: slot boyutu (512 KB) | Birim: bayt | Bagimlilik: model_format.h ZC_FM_SLOT_BYTES */
#define FM_SLOT(i)        (FM_BASE + (uint32_t)(i) * FM_SLOT_BYTES) /* Gorevi: i. slot adresi | Birim: adres */
#define FM_END            FM_SLOT(ZC_FM_SLOTS)  /* Gorevi: slot alaninin sonu (0x1850_0000) */
#define FRAME_BASE        0x19000000u  /* Gorevi: kamera kare tamponlari (Faz 7) | Birim: adres */
#define FRAME_BYTES       0x00400000u  /* Gorevi: kare basina alan (1280x720x3 = 2,64 MB, 4 MB'a yuvarli) | Birim: bayt */
#define FRAME_COUNT       3u           /* Gorevi: VDMA halka tampon sayisi | Birim: adet | Bagimlilik: cam/zc_src_hdmi.c */
#define FRAME_ADDR(i)     (FRAME_BASE + (uint32_t)(i) * FRAME_BYTES) /* Gorevi: i. kare adresi */
#define CACHE_LINE_BYTES  32u          /* Gorevi: Cortex-A9 L1/L2 cache satiri | Birim: bayt | Bagimlilik: mem/zc_cache.c */
#define ZC_BUF_ALIGN      ZC_ALIGN     /* Gorevi: tampon hizalamasi (64 B) | Birim: bayt | Bagimlilik: model_format.h ZC_ALIGN */

_Static_assert(MODEL_BASE >= LINKER_DDR_END, "MODEL_BASE baglayici bolgesiyle cakisiyor");
_Static_assert(MODEL_BASE + MODEL_MAX_BYTES <= FM_BASE, "model alani slotlarla cakisiyor");
_Static_assert(FM_END <= FRAME_BASE, "slot alani kare tamponlariyla cakisiyor");
_Static_assert((FM_BASE % ZC_BUF_ALIGN) == 0 && (FM_SLOT_BYTES % ZC_BUF_ALIGN) == 0, "slot hizalamasi");
_Static_assert(FRAME_ADDR(FRAME_COUNT) <= 0x20000000u, "512 MB DDR siniri asildi");

#endif /* ZC_MEMMAP_H */
