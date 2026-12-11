/* =============================================================================
 * zc_ps_app/app/src/cam/zc_src.h -- goruntu kaynagi arayuzu (ops tablosu)
 * Tum kaynaklar ZC_IMG_W x ZC_IMG_H gri UINT8 uretir (egitimle ayni on isleme).
 *   ZC_SRC_SDFILE  : 0:/ZYCROWD/IMG*.PGM (Faz 5-6, golden vektorleriyle karsilastirma)
 *   ZC_SRC_PATTERN : sentetik desen (SD'siz duman testi)
 *   ZC_SRC_HDMI    : dvi2rgb + VDMA, 1280x720 RGB -> orta 960x720 -> gri -> 6x6 blok ortalama (Faz 7)
 * ===========================================================================*/
#ifndef ZC_SRC_H
#define ZC_SRC_H

#include <stdint.h>
#include "model_format.h"

#define ZC_SRC_SDFILE   0   /* Gorevi: kaynak kimligi | Bagimlilik: main.c ZC_IMAGE_SOURCE */
#define ZC_SRC_PATTERN  1
#define ZC_SRC_HDMI     2
#define ZC_GRAY_BYTES   (ZC_IMG_W * ZC_IMG_H)   /* Gorevi: gri kare boyutu (19.200) | Birim: bayt */

typedef struct {
    const char *name;                                         /* Gorevi: kaynak adi (log) */
    int  (*init)(void);                                       /* Gorevi: kaynagi hazirlar; 0 = basari */
    int  (*grab)(uint8_t *gray, uint32_t *frame_id);          /* Gorevi: bir gri kare uretir; 0 = basari */
    void (*close)(void);                                      /* Gorevi: kaynagi kapatir */
} zc_src_ops_t;

extern const zc_src_ops_t zc_src_sdfile;   /* cam/zc_src_sdfile.c */
extern const zc_src_ops_t zc_src_pattern;  /* cam/zc_src_pattern.c */
extern const zc_src_ops_t zc_src_hdmi;     /* cam/zc_src_hdmi.c */

#endif /* ZC_SRC_H */
