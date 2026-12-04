/* =============================================================================
 * zc_ps_app/app/src/mem/zc_cache.h -- L1/L2 veri onbellegi bakimi (HP portlari coherent DEGIL)
 * Kurallar (tek karar: onbellekli DDR + acik bakim, NORM_NONCACHE kullanilmaz):
 *   1) PS yazar -> PL okur : zc_cache_flush()   (model.bin bir kez, x8 her kare)
 *   2) PL yazacak tampon   : zc_cache_invalidate() PL BASLAMADAN ONCE (kirli satir tahliyesi PL verisini ezmesin)
 *   3) PL yazdi -> PS okur : zc_cache_invalidate() ap_done SONRASI
 * ===========================================================================*/
#ifndef ZC_CACHE_H
#define ZC_CACHE_H

#include <stdint.h>

/* Gorevi: [addr, addr+len) araligini DDR'ye yazar. addr 32 B hizali olmali; len 32'ye yukari yuvarlanir. */
void zc_cache_flush(uint32_t addr, uint32_t len);
/* Gorevi: [addr, addr+len) satirlarini gecersiz kilar. addr ve len 32 B hizali olmali (aksi: komsu veri bozulur). */
void zc_cache_invalidate(uint32_t addr, uint32_t len);
/* Gorevi: hizalama ihlali sayaci (hata ayiklama; 0 olmali) */
extern volatile uint32_t zc_cache_align_errors;

#endif /* ZC_CACHE_H */
