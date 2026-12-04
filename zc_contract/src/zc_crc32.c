/* =============================================================================
 * zc_contract/src/zc_crc32.c -- tablosuz bit-bit CRC32 (256 KB model icin yeterli;
 * Cortex-A9 @650 MHz'de ~10 ms). Tablo yok: hem HLS TB hem bare-metal'de .bss
 * kullanmaz ve hizalama sorunu cikarmaz.
 * ===========================================================================*/
#include "zc_crc32.h"

uint32_t zc_crc32(uint32_t prev, const uint8_t *data, uint32_t len)
{
    uint32_t crc = prev ^ ZC_CRC32_XOROUT;     /* Gorevi: calisan CRC (zlib uyumlu zincirleme) | Birim: uint32 */
    uint32_t i;                                /* Gorevi: bayt sayaci | Birim: bayt */
    for (i = 0; i < len; i++) {
        uint32_t b;                            /* Gorevi: bit sayaci | Birim: bit */
        crc ^= (uint32_t)data[i];
        for (b = 0; b < 8u; b++) {
            uint32_t mask = (uint32_t)(-(int32_t)(crc & 1u)); /* Gorevi: en dusuk bit 1 ise 0xFFFFFFFF | Birim: maske */
            crc = (crc >> 1) ^ (ZC_CRC32_POLY_REFLECTED & mask);
        }
    }
    return crc ^ ZC_CRC32_XOROUT;
}
