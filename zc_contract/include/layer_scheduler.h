/* =============================================================================
 * zc_contract/include/layer_scheduler.h -- ortak katman zamanlayicisi
 * Ayni C kodu iki hedefte derlenir; yalniz backend degisir:
 *   - HLS TB backend  : zc_hls_conv/tb/tb_conv_engine.cpp (sim_ddr dizisi)
 *   - PS backend      : zc_ps_app/app/src/sched/zc_backend_pl.c (AXI-Lite + cache)
 * Zamanlayici yalniz 32-bit cihaz adresleri hesaplar (Zynq-7000 HP portlari
 * 32-bit; HLS'te syn.interface.m_axi_addr64=false).
 * ===========================================================================*/
#ifndef ZC_LAYER_SCHEDULER_H
#define ZC_LAYER_SCHEDULER_H

#include <stdint.h>
#include "model_format.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Donus kodlari (Gorevi: hata siniflandirmasi | Birim: int | Bagimlilik: util/zc_log.c mesajlari) */
#define ZC_OK               0
#define ZC_ERR_SIZE        -1   /* dosya header'dan kisa veya ZC_MODEL_MAX_BYTES'tan buyuk */
#define ZC_ERR_MAGIC       -2   /* magic uyusmuyor */
#define ZC_ERR_VERSION     -3   /* surum uyusmuyor */
#define ZC_ERR_CRC         -4   /* CRC32 uyusmuyor */
#define ZC_ERR_LAYOUT      -5   /* n_layers / ofset / hizalama / tn,tm tutarsiz */
#define ZC_ERR_BACKEND     -6   /* backend katmani calistiramadi (zaman asimi vb.) */

typedef struct {
    /* Gorevi: bir PL katmanini calistirir ve bitmesini bekler.
     * ctx      -> backend'e ozel durum (TB: sim_ddr; PS: XConv_engine*)
     * d        -> katman tanimlayicisi (model.bin icinde, salt okunur)
     * in_addr  -> girdi ilk okunacak word'un 32-bit cihaz adresi (x8 ofseti uygulanmis), 8 B hizali
     * w_addr   -> agirlik blogu adresi (model_addr + d->w_off), 64 B hizali
     * q_addr   -> bias+mq blogu adresi (model_addr + d->q_off), 64 B hizali
     * out_addr -> cikis slotunun taban adresi, 64 B hizali
     * Donus: ZC_OK veya ZC_ERR_BACKEND */
    int  (*run_pl_layer)(void *ctx, const zc_layer_desc_t *d,
                         uint32_t in_addr, uint32_t w_addr, uint32_t q_addr, uint32_t out_addr);
    /* Gorevi: F katmanini (1x1 fuse + toplam) PS/host'ta float calistirir.
     * col_out_addr[3] -> L4, M4, S4 cikis slotlarinin adresleri
     * w_addr -> float32[ZC_FUSE_W_LEN], q_addr -> float32 bias
     * Donus: kisi sayisi (density_scale'e bolunmus) */
    float (*run_ps_fuse)(void *ctx, const zc_layer_desc_t *d,
                         const uint32_t col_out_addr[3], uint32_t w_addr, uint32_t q_addr);
    /* Gorevi: katman bitince cagrilir (profil / CRC dokumu); NULL olabilir.
     * layer -> zc_layer_e indeksi, out_addr -> katmanin cikis slot adresi */
    void (*on_layer_done)(void *ctx, uint32_t layer, const zc_layer_desc_t *d, uint32_t out_addr);
    void *ctx;  /* Gorevi: backend durum isaretcisi | Birim: isaretci */
} zc_backend_t;

/* Gorevi: blob = model.bin'in bellekteki kopyasi; magic/surum/CRC/yerlesim kontrolu.
 * len -> blob uzunlugu (bayt). Donus: ZC_OK veya ZC_ERR_* */
int zc_model_validate(const uint8_t *blob, uint32_t len);

/* Gorevi: blob icindeki i. tanimlayiciyi dondurur (validate edilmis blob varsayilir). */
const zc_layer_desc_t *zc_model_desc(const uint8_t *blob, uint32_t i);

/* Gorevi: x8 ortak tamponundan kucuk dolgulu katmanin okuma baslangic ofseti.
 * Donus: bayt ofseti = ((ZC_X8_PAD - pad_in) * in_stride + (ZC_X8_PAD - pad_in)) * 8 */
uint32_t zc_x8_offset_bytes(const zc_layer_desc_t *d);

/* Gorevi: 13 katmani L1..L4, M1..M4, S1..S4, F sirasiyla calistirir.
 * model      -> CPU'nun okudugu model.bin kopyasi (tanimlayicilar buradan okunur)
 * model_addr -> ayni kopyanin PL'nin gordugu 32-bit adresi (bare-metal: 1:1 = (uint32_t)model)
 * slot_addr  -> ZC_FM_SLOTS adet slot taban adresi (64 B hizali)
 * be         -> backend
 * count_out  -> F katmaninin dondurdugu kisi sayisi (NULL olabilir)
 * Donus: ZC_OK veya ZC_ERR_* */
int zc_sched_run(const uint8_t *model, uint32_t model_addr,
                 const uint32_t slot_addr[ZC_FM_SLOTS], const zc_backend_t *be,
                 float *count_out);

#ifdef __cplusplus
}
#endif

#endif /* ZC_LAYER_SCHEDULER_H */
