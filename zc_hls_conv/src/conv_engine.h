/* =============================================================================
 * zc_hls_conv/src/conv_engine.h -- ZyCrowd parametrik INT8 konvolusyon motoru
 * Vitis HLS 2024.1, hedef xc7z010clg400-1, 100 MHz (hedef 125 MHz)
 * Islev: conv (K = 3/5/7/9) + ReLU + requant + (opsiyonel) 2x2 max-pool, Tn x Tm = 8 x 8 MAC.
 * Kaynak butcesi (tasarim hedefi): DSP <= 76/80 (64 MAC + 8 requant), BRAM36 <= 36/60,
 * LUT <= 11.000/17.600. Ilk C-sentez raporuyla dogrulanacak.
 * ===========================================================================*/
#ifndef ZC_CONV_ENGINE_H
#define ZC_CONV_ENGINE_H

#include <ap_int.h>
#include "model_format.h"

/* ---------------------------------------------------------------------------
 * Veri tipleri
 * ------------------------------------------------------------------------- */
typedef ap_uint<64> word_t;   /* Gorevi: DDR/AXI veri kelimesi = 8 kanal x 8 bit | Birim: 64 bit | Bagimlilik: zc_quant/pack.py WORD_BYTES=8, HP0/HP1 64-bit */
typedef ap_uint<8>  act_t;    /* Gorevi: aktivasyon (ReLU sonrasi) | Birim: UINT8, olcek s_out | Bagimlilik: requant.py UINT8_MAX */
typedef ap_int<8>   wt_t;     /* Gorevi: agirlik | Birim: INT8 [-127,127] | Bagimlilik: calibrate.py W_QMAX */
typedef ap_int<17>  prod_t;   /* Gorevi: act x wt carpimi (255*127 = 32385) | Birim: INT17 | Bagimlilik: - */
typedef ap_int<20>  psum_t;   /* Gorevi: 8 carpimin toplami (8*32385 < 2^19) | Birim: INT20 */
typedef ap_int<32>  acc_t;    /* Gorevi: kanal birikimi (bias dahil) | Birim: INT32 | Bagimlilik: model.bin q blogu int32 bias */
typedef ap_uint<32> mq_t;     /* Gorevi: paketli requant = (sh<<16)|m | Birim: uint32 | Bagimlilik: model_format.h ZC_MQ_PACK */
typedef ap_uint<24> accs_t;   /* Gorevi: doyurulmus birikim (0..2^24-1) | Birim: UINT24 | Bagimlilik: ZC_REQ_ACC_MAX */
typedef ap_uint<15> rqm_t;    /* Gorevi: requant carpani m | Birim: uint15 [2^14, 2^15) | Bagimlilik: ZC_REQ_M_MIN/MAX */
typedef ap_uint<6>  rqsh_t;   /* Gorevi: requant kaydirmasi sh | Birim: 1..47 | Bagimlilik: ZC_REQ_SH_MIN/MAX */
typedef ap_uint<40> rqp_t;    /* Gorevi: 24x15 carpim + yuvarlama terimi | Birim: UINT40 */

/* ---------------------------------------------------------------------------
 * Paralellik ve tampon boyutlari
 * ------------------------------------------------------------------------- */
#define TN          ZC_TN                       /* Gorevi: giris kanal paralelligi | Birim: kanal | Bagimlilik: model_format.h ZC_TN */
#define TM          ZC_TM                       /* Gorevi: cikis kanal paralelligi (lane) | Birim: kanal | Bagimlilik: ZC_TM */
#define TH          8                           /* Gorevi: doseme basina cikis satiri (cift: pool) | Birim: satir | Bagimlilik: - */
#define TH_LOG2     3                           /* Gorevi: log2(TH); doseme ofseti kaydirmayla hesaplanir | Birim: bit */
static_assert((1 << TH_LOG2) == TH, "TH 2'nin kuvveti olmali ve TH_LOG2 ile uyusmali");
static_assert((TH % 2) == 0, "TH cift olmali (2x2 pool satir ciftleri)");
#define MAX_W       ZC_MAX_W                    /* Gorevi: en genis katman (L1/M1/S1 = 160) | Birim: piksel | Bagimlilik: ZC_MAX_W */
#define MAX_K       ZC_MAX_K                    /* Gorevi: en buyuk cekirdek | Birim: piksel | Bagimlilik: ZC_MAX_K */
#define MAX_PAD     ZC_X8_PAD                   /* Gorevi: en buyuk dolgu (9//2) | Birim: piksel | Bagimlilik: ZC_X8_PAD */
#define MAX_STRIDE  (MAX_W + 2 * MAX_PAD)       /* Gorevi: en uzun duzlem satiri (168) | Birim: word */
#define MAX_COUT    48                          /* Gorevi: en fazla cikis kanali (S2) | Birim: kanal | Bagimlilik: zc_ml/config.py MCNN_LAYERS */
#define MAX_COUT_G  (MAX_COUT / TM)             /* Gorevi: en fazla cikis grubu (6) | Birim: grup */
#define MAX_CIN_G   6                           /* Gorevi: en fazla giris grubu (48/8, S3) | Birim: grup */
#define IBUF_DEPTH  3072                        /* Gorevi: giris dosemesi (maks. M2: 3 x 12 x 84 = 3024) | Birim: word | Bagimlilik: docs/ARCHITECTURE.md Bolum 3 */
#define WBUF_DEPTH  512                         /* Gorevi: lane basina agirlik (maks. L2/L3: 392) | Birim: word | Bagimlilik: model.bin w_bytes/64 */
#define OBUF_DEPTH  (TH * MAX_W)                /* Gorevi: bir cikis grubunun doseme sonucu (1280) | Birim: word */
#define DEPTH_FM    (ZC_FM_SLOT_BYTES / 8)      /* Gorevi: co-sim m_axi derinligi (bir slot) | Birim: word | Bagimlilik: ZC_FM_SLOT_BYTES */
#define DEPTH_W     4096                        /* Gorevi: co-sim agirlik derinligi (32 KB) | Birim: word */
#define DEPTH_Q     64                          /* Gorevi: co-sim q derinligi (cout_pad = 48 word) | Birim: word */

/* ---------------------------------------------------------------------------
 * Ust fonksiyon (Vivado IP: xilinx.com:hls:conv_engine:1.0)
 * Isaretciler 32-bit cihaz adresleridir (syn.interface.m_axi_addr64=false).
 * ------------------------------------------------------------------------- */
void conv_engine(
    const word_t *fm_in,     /* Gorevi: girdi duzlem(ler)i, x8 ofseti uygulanmis | Birim: word | AXI: m_axi gmem0 -> HP0 */
    const word_t *wq,        /* Gorevi: katman agirlik blogu (model + w_off) | AXI: m_axi gmem0 */
    const word_t *qp,        /* Gorevi: int32 bias[cout_pad] + uint32 mq[cout_pad] (model + q_off) | AXI: m_axi gmem0 */
    word_t       *fm_out,    /* Gorevi: cikis slotu tabani; duzlemler dolgu dahil TAMAMEN yazilir | AXI: m_axi gmem1 -> HP1 */
    ap_uint<8>   k,          /* Gorevi: cekirdek K | Birim: piksel | Bagimlilik: zc_layer_desc_t.k */
    ap_uint<8>   flags,      /* Gorevi: ZC_FLAG_POOL | ZC_FLAG_X8IN | Bagimlilik: zc_layer_desc_t.flags */
    ap_uint<8>   kx_step,    /* Gorevi: yatay dokunus adimi (1 veya 8) | Bagimlilik: zc_layer_desc_t.kx_step */
    ap_uint<8>   kx_taps,    /* Gorevi: yatay dokunus sayisi | Bagimlilik: zc_layer_desc_t.kx_taps */
    ap_uint<8>   pad_in,     /* Gorevi: girdi dolgusu (x8 icin yalniz bilgi) | Bagimlilik: zc_layer_desc_t.pad_in */
    ap_uint<8>   pad_out,    /* Gorevi: cikis dolgusu | Bagimlilik: zc_layer_desc_t.pad_out */
    ap_uint<16>  cin_pad,    /* Gorevi: dolgulu giris kanali | Bagimlilik: zc_layer_desc_t.cin_pad */
    ap_uint<16>  cout_pad,   /* Gorevi: dolgulu cikis kanali | Bagimlilik: zc_layer_desc_t.cout_pad */
    ap_uint<16>  w,          /* Gorevi: konv cikis genisligi | Birim: piksel <= MAX_W */
    ap_uint<16>  h,          /* Gorevi: konv cikis yuksekligi | Birim: piksel, cift */
    ap_uint<32>  in_stride,  /* Gorevi: girdi satir uzunlugu | Birim: word */
    ap_uint<32>  out_stride  /* Gorevi: cikis satir uzunlugu | Birim: word */
);

#endif /* ZC_CONV_ENGINE_H */
