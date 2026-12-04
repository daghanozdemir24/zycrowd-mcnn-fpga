/* =============================================================================
 * zc_ps_app/app/src/sched/zc_backend_pl.h -- zc_backend_t'nin PS uygulamasi
 * (zc_contract/layer_scheduler.c bu backend'i cagirir; HLS TB'deki backend'in kart ikizi)
 * ===========================================================================*/
#ifndef ZC_BACKEND_PL_H
#define ZC_BACKEND_PL_H

#include <stdint.h>
#include "layer_scheduler.h"

typedef struct {
    const uint8_t *model;     /* Gorevi: MODEL_BASE'teki model.bin (tanimlayicilar icin) */
    uint32_t frame_id;        /* Gorevi: UART loglarinda goruntu numarasi | Bagimlilik: zc_verify/compare_dump.py */
    int      use_irq;         /* Gorevi: 0 = yoklama (Faz 5), 1 = kesme (Faz 6) */
    int      log_crc;         /* Gorevi: her katmanda CRC32 dokumu (ZC_CRC satiri) */
    int      last_error;      /* Gorevi: son hata kodu (0 = yok) */
} zc_pl_ctx_t;

/* Gorevi: backend yapisini doldurur. */
void zc_backend_pl_init(zc_backend_t *be, zc_pl_ctx_t *ctx);
/* Gorevi: dolgulu cikis duzlemlerinin toplam bayt sayisi (golden LayerDesc.out_bytes ile ayni). */
uint32_t zc_desc_out_bytes(const zc_layer_desc_t *d);

#endif /* ZC_BACKEND_PL_H */
