/* =============================================================================
 * zc_contract/include/zc_crc32.h -- model.bin CRC32 (zlib.crc32 ile ayni sonuc)
 * Tuketiciler: layer_scheduler.c (zc_model_validate), HLS testbench, PS zc_sd.c
 * ===========================================================================*/
#ifndef ZC_CRC32_H
#define ZC_CRC32_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define ZC_CRC32_POLY_REFLECTED 0xEDB88320u /* Gorevi: IEEE 802.3 polinomu (yansitilmis) | Birim: uint32 | Bagimlilik: Python zlib.crc32 */
#define ZC_CRC32_INIT           0xFFFFFFFFu /* Gorevi: baslangic degeri | Birim: uint32 | Bagimlilik: zlib */
#define ZC_CRC32_XOROUT         0xFFFFFFFFu /* Gorevi: son XOR | Birim: uint32 | Bagimlilik: zlib */

/* Gorevi: data[0..len) icin CRC32 hesaplar; prev = onceki sonuc (ilk cagri 0).
 * Parametreler: prev -> zincirleme icin onceki CRC (uint32), data -> bayt dizisi,
 * len -> bayt sayisi. Donus: zlib.crc32(data, prev) ile ayni deger. */
uint32_t zc_crc32(uint32_t prev, const uint8_t *data, uint32_t len);

#ifdef __cplusplus
}
#endif

#endif /* ZC_CRC32_H */
