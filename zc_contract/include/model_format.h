/* =============================================================================
 * zc_contract/include/model_format.h
 * ZyCrowd (zycrowd-mcnn-fpga) -- TEK IKILI SOZLESME: model.bin bicimi
 *
 * Bu dosyayi ucu birden derler:
 *   - zc_hls_conv/tb/tb_conv_engine.cpp   (Vitis HLS 2024.1 C-sim / Co-sim)
 *   - zc_ps_app/app/src/ (tum alt klasorler) (Vitis Unified 2024.1, Cortex-A9 bare-metal)
 *   - zc_verify/tests/test_contract_layout.py (gcc ile sizeof/offsetof kontrolu)
 * Python aynasi: zc_quant/fmt.py  (ZC_* sabitleri ve struct format dizgileri
 * BIREBIR ayni olmak zorundadir; test_contract_layout.py bunu otomatik dener).
 *
 * Dosya duzeni (little-endian, tum bolumler 64 bayta hizali):
 *   [0, 64)                     zc_model_header_t
 *   [64, 64 + 13*64 = 896)      zc_layer_desc_t[ZC_N_LAYERS]
 *   [896, 896 + blob_bytes)     blob: agirlik / requant / fuse bloklari
 * CRC32 (zlib ile ayni: poly 0xEDB88320, init 0xFFFFFFFF, xorout 0xFFFFFFFF)
 * [desc_off, blob_off + blob_bytes) araligi uzerinden hesaplanir.
 *
 * DEGISIKLIK KURALI: Bu dosyada bir alan/sabit degisirse ayni commit'te
 *   ZC_FORMAT_VERSION, zc_quant/fmt.py, docs/MODEL_FORMAT.md ve
 *   docs/VARIABLES_REFERENCE.md guncellenir.
 * ===========================================================================*/
#ifndef ZC_MODEL_FORMAT_H
#define ZC_MODEL_FORMAT_H

#include <stdint.h>

/* ---------------------------------------------------------------------------
 * 1) Kimlik ve surum
 * ------------------------------------------------------------------------- */
#define ZC_MAGIC            0x4E4E434Du /* Gorevi: model.bin kimligi ("MCNN" ASCII, LE okununca) | Birim: uint32 | Bagimlilik: zc_quant/fmt.py ZC_MAGIC */
#define ZC_FORMAT_VERSION   0x0100u     /* Gorevi: sozlesme surumu (ust bayt major, alt bayt minor) | Birim: uint16 | Bagimlilik: zc_quant/fmt.py ZC_FORMAT_VERSION */

/* ---------------------------------------------------------------------------
 * 2) Ag ve donanim boyutlari
 * ------------------------------------------------------------------------- */
#define ZC_N_LAYERS         13u   /* Gorevi: model.bin'deki tanimlayici sayisi (12 PL konv + 1 PS fuse) | Birim: adet | Bagimlilik: fmt.py ZC_N_LAYERS, zc_ml/models/mcnn.py LAYER_ORDER */
#define ZC_N_PL_LAYERS      12u   /* Gorevi: PL'de conv_engine ile calisan katman sayisi (L1..S4) | Birim: adet | Bagimlilik: fmt.py ZC_N_PL_LAYERS */
#define ZC_TN               8u    /* Gorevi: MAC dizisinin giris kanal paralelligi (64-bit word = 8 x INT8) | Birim: kanal | Bagimlilik: conv_engine.h TN, fmt.py ZC_TN */
#define ZC_TM               8u    /* Gorevi: MAC dizisinin cikis kanal paralelligi (8 lane) | Birim: kanal | Bagimlilik: conv_engine.h TM, fmt.py ZC_TM */
#define ZC_IMG_W            160u  /* Gorevi: ag giris genisligi (gri) | Birim: piksel, 4'un kati | Bagimlilik: configs/mcnn_gray_160x120.yaml data.in_w, zc_ml/config.py IMG_W */
#define ZC_IMG_H            120u  /* Gorevi: ag giris yuksekligi (gri) | Birim: piksel, 4'un kati | Bagimlilik: yaml data.in_h, zc_ml/config.py IMG_H */
#define ZC_MAX_W            160u  /* Gorevi: HLS tamponlarinin sentezlendigi maksimum katman genisligi | Birim: piksel | Bagimlilik: conv_engine.h MAX_W (240x180 secilirse ikisi birlikte 240 olur) */
#define ZC_MAX_K            9u    /* Gorevi: desteklenen en buyuk cekirdek (L1) | Birim: piksel | Bagimlilik: conv_engine.h MAX_K */
#define ZC_X8_PAD           4u    /* Gorevi: x8 giris tamponunun sifir dolgusu (= en buyuk ilk-katman K//2 = 9//2) | Birim: piksel | Bagimlilik: fmt.py ZC_X8_PAD, zc_ps_app cam/zc_x8.c, zc_quant/pack.py make_x8 */
#define ZC_DENSITY_SCALE    100u  /* Gorevi: egitimde yogunluk haritasi carpani; sayim = toplam / bu deger | Birim: tamsayi carpan | Bagimlilik: yaml data.density_scale, zc_ml/config.py DENSITY_SCALE, post/zc_fuse.c */
#define ZC_FUSE_CH          30u   /* Gorevi: 1x1 fuse giris kanali (L4:8 + M4:10 + S4:12) | Birim: kanal | Bagimlilik: zc_ml/models/mcnn.py fuse, post/zc_fuse.c */
#define ZC_FUSE_W_LEN       32u   /* Gorevi: fuse agirlik dizisinin dosyadaki uzunlugu (30 kullanilir, 2 dolgu) | Birim: float32 adet | Bagimlilik: fmt.py ZC_FUSE_W_LEN */

/* ---------------------------------------------------------------------------
 * 3) Dosya yerlesimi
 * ------------------------------------------------------------------------- */
#define ZC_ALIGN            64u   /* Gorevi: bolum ve blok hizalamasi (Cortex-A9 32 B cache satirinin 2 kati, m_axi burst dostu) | Birim: bayt | Bagimlilik: fmt.py ZC_ALIGN */
#define ZC_HDR_BYTES        64u   /* Gorevi: zc_model_header_t boyutu | Birim: bayt | Bagimlilik: fmt.py HDR_FMT (calcsize = 64) */
#define ZC_DESC_BYTES       64u   /* Gorevi: zc_layer_desc_t boyutu | Birim: bayt | Bagimlilik: fmt.py DESC_FMT (calcsize = 64) */
#define ZC_DESC_OFF         64u   /* Gorevi: ilk tanimlayicinin dosya ofseti | Birim: bayt | Bagimlilik: fmt.py ZC_DESC_OFF */
#define ZC_BLOB_OFF         896u  /* Gorevi: blob baslangici = 64 + 13*64 | Birim: bayt, 64 hizali | Bagimlilik: fmt.py ZC_BLOB_OFF */
#define ZC_MODEL_MAX_BYTES  0x40000u /* Gorevi: model.bin icin ayrilan en buyuk alan (256 KB) | Birim: bayt | Bagimlilik: zc_ps_app mem/zc_memmap.h MODEL_MAX_BYTES */

/* ---------------------------------------------------------------------------
 * 4) DDR oznitelik haritasi slotlari (fiziksel adresleri PS belirler)
 * ------------------------------------------------------------------------- */
#define ZC_FM_SLOTS         8u       /* Gorevi: oznitelik haritasi tampon slot sayisi | Birim: adet | Bagimlilik: mem/zc_memmap.h FM_SLOT(i), tb sim_ddr yerlesimi */
#define ZC_FM_SLOT_BYTES    0x80000u /* Gorevi: bir slotun boyutu (512 KB; en buyuk harita x8 = 168*128*8 = 172 KB) | Birim: bayt | Bagimlilik: mem/zc_memmap.h FM_SLOT_BYTES */
#define ZC_SLOT_X8          0u  /* Gorevi: x8 giris tamponu (L1/M1/S1 ortak girdisi) | Birim: slot indeksi | Bagimlilik: fmt.py ZC_SLOT_X8 */
#define ZC_SLOT_TMP_A       1u  /* Gorevi: sutun ici ara harita A (1., 3. katman cikisi) | Birim: slot | Bagimlilik: fmt.py ZC_SLOT_TMP_A */
#define ZC_SLOT_TMP_B       2u  /* Gorevi: sutun ici ara harita B (2. katman cikisi) | Birim: slot | Bagimlilik: fmt.py ZC_SLOT_TMP_B */
#define ZC_SLOT_X8_ALT      3u  /* Gorevi: performans fazinda ikinci x8 tamponu (cift tamponlama) | Birim: slot | Bagimlilik: main.c */
#define ZC_SLOT_SPARE       4u  /* Gorevi: yedek / hata ayiklama dokumu | Birim: slot | Bagimlilik: - */
#define ZC_SLOT_OUT_L       5u  /* Gorevi: L4 cikisi (fuse girdisi, kanal 0..7) | Birim: slot | Bagimlilik: fmt.py ZC_SLOT_OUT_L, post/zc_fuse.c */
#define ZC_SLOT_OUT_M       6u  /* Gorevi: M4 cikisi (fuse girdisi, kanal 8..17) | Birim: slot | Bagimlilik: fmt.py ZC_SLOT_OUT_M */
#define ZC_SLOT_OUT_S       7u  /* Gorevi: S4 cikisi (fuse girdisi, kanal 18..29) | Birim: slot | Bagimlilik: fmt.py ZC_SLOT_OUT_S */

/* ---------------------------------------------------------------------------
 * 5) Tanimlayici bayraklari (zc_layer_desc_t.flags)
 * ------------------------------------------------------------------------- */
#define ZC_FLAG_POOL        (1u << 0) /* Gorevi: cikista 2x2 max-pool uygula | Birim: bit | Bagimlilik: conv_engine store_tile, fmt.py FLAG_POOL */
#define ZC_FLAG_RELU        (1u << 1) /* Gorevi: ReLU. PL: requant oncesi acc<0 -> 0 (hep 1). F: fuse ciktisina piksel basina ReLU (post/zc_fuse.c) | Birim: bit | Bagimlilik: fmt.py FLAG_RELU */
#define ZC_FLAG_X8IN        (1u << 2) /* Gorevi: girdi x8 tamponu (kx_step=8, cin_pad=8, Hc=1) | Birim: bit | Bagimlilik: layer_scheduler.c ofset hesabi, fmt.py FLAG_X8IN */
#define ZC_FLAG_PSONLY      (1u << 3) /* Gorevi: katman PL'de degil PS'te float calisir (yalniz F) | Birim: bit | Bagimlilik: fmt.py FLAG_PSONLY */

/* ---------------------------------------------------------------------------
 * 6) Requant sinirlari: y = clamp(((min(max(acc,0),ACC_MAX)*m + 2^(sh-1)) >> sh), 0, 255)
 * ------------------------------------------------------------------------- */
#define ZC_REQ_ACC_MAX      0xFFFFFFu /* Gorevi: carpim oncesi birikim doyurma siniri (2^24-1) -> 24x15 tek DSP48E1 | Birim: INT32 deger | Bagimlilik: conv_engine.cpp requant(), zc_quant/requant.py ACC_MAX */
#define ZC_REQ_M_MIN        16384u    /* Gorevi: carpan m alt siniri (2^14) | Birim: uint15 | Bagimlilik: requant.py M_MIN */
#define ZC_REQ_M_MAX        32767u    /* Gorevi: carpan m ust siniri (2^15-1) | Birim: uint15 | Bagimlilik: requant.py M_MAX */
#define ZC_REQ_SH_MIN       1u        /* Gorevi: kaydirma alt siniri (yuvarlama terimi 2^(sh-1) gecerli olsun) | Birim: bit | Bagimlilik: requant.py SH_MIN */
#define ZC_REQ_SH_MAX       47u       /* Gorevi: kaydirma ust siniri (6-bit alan, 40-bit carpim) | Birim: bit | Bagimlilik: requant.py SH_MAX */
#define ZC_MQ_PACK(sh, m)   ((((uint32_t)(sh)) << 16) | ((uint32_t)(m) & 0x7FFFu)) /* Gorevi: mq = (sh<<16)|m paketleme | Birim: uint32 | Bagimlilik: requant.py pack_mq, conv_engine requant() */

/* ---------------------------------------------------------------------------
 * 7) Sutun ve katman numaralari
 * ------------------------------------------------------------------------- */
enum zc_column_e {        /* Gorevi: zc_layer_desc_t.column degerleri | Bagimlilik: fmt.py COL_* */
    ZC_COL_L    = 0,      /* buyuk alici alan sutunu (9/7/7/7) */
    ZC_COL_M    = 1,      /* orta sutun (7/5/5/5) */
    ZC_COL_S    = 2,      /* kucuk sutun (5/3/3/3) */
    ZC_COL_FUSE = 3       /* 1x1 birlestirme (PS) */
};

enum zc_layer_e {         /* Gorevi: tanimlayici dizisindeki indeks (calisma sirasi) | Bagimlilik: fmt.py LAYER_NAMES, mcnn.py LAYER_ORDER, vectors/<img>/<ad>.bin */
    ZC_L1 = 0, ZC_L2, ZC_L3, ZC_L4,
    ZC_M1, ZC_M2, ZC_M3, ZC_M4,
    ZC_S1, ZC_S2, ZC_S3, ZC_S4,
    ZC_F                  /* = 12, FLAG_PSONLY */
};

/* ---------------------------------------------------------------------------
 * 8) Yapilar. Tum alanlar dogal hizali; pack(1) duzeni degistirmez, yalniz
 *    derleyiciler arasi farki kapatir. Cortex-A9'da hizasiz erisim olusmaz.
 * ------------------------------------------------------------------------- */
#pragma pack(push, 1)

typedef struct {                  /* 64 B -- Python: HDR_FMT = "<IHHHHBBHIIII8I" */
    uint32_t magic;               /* ofs 0  | Gorevi: ZC_MAGIC olmali | Birim: uint32 */
    uint16_t version;             /* ofs 4  | Gorevi: ZC_FORMAT_VERSION ile esit olmali | Birim: uint16 */
    uint16_t n_layers;            /* ofs 6  | Gorevi: tanimlayici sayisi (= ZC_N_LAYERS) | Birim: adet */
    uint16_t in_w;                /* ofs 8  | Gorevi: modelin egitildigi giris genisligi (= ZC_IMG_W) | Birim: piksel */
    uint16_t in_h;                /* ofs 10 | Gorevi: giris yuksekligi (= ZC_IMG_H) | Birim: piksel */
    uint8_t  tn;                  /* ofs 12 | Gorevi: paketlemede kullanilan Tn (= ZC_TN) | Birim: kanal */
    uint8_t  tm;                  /* ofs 13 | Gorevi: paketlemede kullanilan Tm (= ZC_TM) | Birim: kanal */
    uint16_t density_scale;       /* ofs 14 | Gorevi: yogunluk carpani (= ZC_DENSITY_SCALE) | Birim: tamsayi */
    uint32_t desc_off;            /* ofs 16 | Gorevi: tanimlayicilarin ofseti (= ZC_DESC_OFF) | Birim: bayt */
    uint32_t blob_off;            /* ofs 20 | Gorevi: blob ofseti (= ZC_BLOB_OFF) | Birim: bayt, 64 hizali */
    uint32_t blob_bytes;          /* ofs 24 | Gorevi: blob uzunlugu | Birim: bayt, 64'un kati */
    uint32_t crc32;               /* ofs 28 | Gorevi: [desc_off, blob_off+blob_bytes) CRC32 (zlib) | Birim: uint32 */
    uint32_t reserved[8];         /* ofs 32 | Gorevi: gelecek alanlar; 0 yazilir | Birim: - */
} zc_model_header_t;

typedef struct {                  /* 64 B -- Python: DESC_FMT = "<8B4H2I3I2BH2f4I" */
    uint8_t  column;              /* ofs 0  | Gorevi: zc_column_e | Birim: enum */
    uint8_t  index;               /* ofs 1  | Gorevi: zc_layer_e (dizideki konumuyla ayni) | Birim: enum */
    uint8_t  k;                   /* ofs 2  | Gorevi: cekirdek boyutu K (3/5/7/9; F icin 1) | Birim: piksel */
    uint8_t  flags;               /* ofs 3  | Gorevi: ZC_FLAG_* bit maskesi | Birim: bit alani */
    uint8_t  kx_step;             /* ofs 4  | Gorevi: yatay dokunus adimi (normal 1, x8 icin 8) | Birim: piksel */
    uint8_t  kx_taps;             /* ofs 5  | Gorevi: yatay dokunus sayisi (normal K, x8 icin ceil(K/8)) | Birim: adet */
    uint8_t  pad_in;              /* ofs 6  | Gorevi: girdinin sifir cercevesi (= K//2) | Birim: piksel */
    uint8_t  pad_out;             /* ofs 7  | Gorevi: cikisa yazilacak cerceve (= sonraki katman K//2, son katmanda 0) | Birim: piksel */
    uint16_t cin_pad;             /* ofs 8  | Gorevi: 8'e dolgulu giris kanal sayisi (x8 icin 8) | Birim: kanal */
    uint16_t cout_pad;            /* ofs 10 | Gorevi: 8'e dolgulu cikis kanal sayisi | Birim: kanal */
    uint16_t w;                   /* ofs 12 | Gorevi: konvolusyon cikis genisligi (pool oncesi) | Birim: piksel */
    uint16_t h;                   /* ofs 14 | Gorevi: konvolusyon cikis yuksekligi (pool oncesi, cift) | Birim: piksel */
    uint32_t in_stride;           /* ofs 16 | Gorevi: girdi duzleminin satir uzunlugu (= w + 2*pad_in; x8 icin w + 2*ZC_X8_PAD) | Birim: 64-bit word */
    uint32_t out_stride;          /* ofs 20 | Gorevi: cikis duzleminin satir uzunlugu (= w_out + 2*pad_out) | Birim: 64-bit word */
    uint32_t w_off;               /* ofs 24 | Gorevi: agirlik blogunun dosya ofseti (F: float32[32]) | Birim: bayt, 64 hizali */
    uint32_t w_bytes;             /* ofs 28 | Gorevi: agirlik blogu uzunlugu (= cout_pad/8 * taps * 64) | Birim: bayt */
    uint32_t q_off;               /* ofs 32 | Gorevi: int32 bias[cout_pad] + uint32 mq[cout_pad] ofseti (F: float32 bias) | Birim: bayt, 64 hizali */
    uint8_t  in_slot;             /* ofs 36 | Gorevi: girdi DDR slotu (ZC_SLOT_*) | Birim: slot */
    uint8_t  out_slot;            /* ofs 37 | Gorevi: cikis DDR slotu (ZC_SLOT_*) | Birim: slot */
    uint16_t reserved0;           /* ofs 38 | Gorevi: hizalama dolgusu; 0 | Birim: - */
    float    s_in;                /* ofs 40 | Gorevi: girdi olcegi (yalniz hata ayiklama) | Birim: float32 */
    float    s_out;               /* ofs 44 | Gorevi: cikis olcegi (F katmaninda fuse'a katlanmis) | Birim: float32 */
    uint32_t reserved[4];         /* ofs 48 | Gorevi: gelecek alanlar; 0 | Birim: - */
} zc_layer_desc_t;

#pragma pack(pop)

#ifdef __cplusplus
static_assert(sizeof(zc_model_header_t) == ZC_HDR_BYTES, "zc_model_header_t 64 B olmali");
static_assert(sizeof(zc_layer_desc_t) == ZC_DESC_BYTES, "zc_layer_desc_t 64 B olmali");
#else
_Static_assert(sizeof(zc_model_header_t) == ZC_HDR_BYTES, "zc_model_header_t 64 B olmali");
_Static_assert(sizeof(zc_layer_desc_t) == ZC_DESC_BYTES, "zc_layer_desc_t 64 B olmali");
#endif

/* ---------------------------------------------------------------------------
 * 9) Yardimci makrolar (C ve C++ ortak)
 * ------------------------------------------------------------------------- */
#define ZC_CEIL_DIV(a, b)   (((a) + (b) - 1u) / (b))                  /* Gorevi: tavan bolme | Birim: - */
#define ZC_ALIGN_UP(x, a)   ((((x) + (a) - 1u) / (a)) * (a))          /* Gorevi: yukari hizalama | Birim: bayt */
#define ZC_DESC_TAPS(d)     ((uint32_t)(d)->k * (d)->kx_taps * ZC_CEIL_DIV((uint32_t)(d)->cin_pad, ZC_TN)) /* Gorevi: lane basina dokunus sayisi (Ky*Kx*Hc) | Birim: adet */

#endif /* ZC_MODEL_FORMAT_H */
