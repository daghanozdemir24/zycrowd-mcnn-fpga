/* =============================================================================
 * zc_hls_conv/src/conv_engine.cpp -- ZyCrowd INT8 konvolusyon motoru (Vitis HLS 2024.1)
 *
 * Akis (katman basina bir cagri):
 *   load_weights  : agirlik (cout_g*taps*8 word) -> wbuf[8][...], bias/mq -> bq/mqb
 *   write_pad_rows: her cikis duzleminin ust/alt dolgu satirlarini sifirlar
 *   doseme dongusu (r0 = 0, TH, 2TH, ...):
 *     load_tile   : her giris duzleminden (th + K - 1) satir -> ibuf (tek burst/duzlem)
 *     her cikis grubu g icin:
 *       compute_tile : piksel x dokunus duzlestirilmis dongu, II=1, 64 MAC/cevrim, requant
 *       store_tile   : (pool) + sol/sag dolgu dahil tam satir burst yazimi
 * Bit-exact referans: zc_quant/golden.py GoldenModel.run_pl_layer
 * NOT: Bu dosya bu ortamda HLS ile derlenmedi; Faz 3'te C-sim ile dogrulanacak.
 * ===========================================================================*/
#include "conv_engine.h"

/* ---------------------------------------------------------------------------
 * requant: y = clamp(((min(max(acc,0),2^24-1) * m + 2^(sh-1)) >> sh), 0, 255)
 * zc_quant/requant.py requant() ile BIREBIR ayni.
 * ------------------------------------------------------------------------- */
static act_t requant(acc_t acc, mq_t mq)
{
#pragma HLS INLINE
    accs_t a  = (acc < 0) ? accs_t(0) : ((acc > acc_t(ZC_REQ_ACC_MAX)) ? accs_t(ZC_REQ_ACC_MAX) : accs_t(acc)); /* Gorevi: ReLU + 24-bit doyurma */
    rqm_t  m  = mq.range(14, 0);       /* Gorevi: carpan m (bit 14..0) | Bagimlilik: ZC_MQ_PACK */
    rqsh_t sh = mq.range(21, 16);      /* Gorevi: kaydirma sh (bit 21..16) */
    rqp_t  p  = (rqp_t)a * m;          /* Gorevi: 24x15 carpim -> tek DSP48E1 */
    rqp_t  r  = (p + (rqp_t(1) << (sh - 1))) >> sh;  /* Gorevi: half-up yuvarlama + kaydirma */
    return (r > 255) ? act_t(255) : act_t(r);
}

/* Gorevi: iki word'un lane bazli (8 x UINT8) maksimumu (2x2 max-pool icin) */
static word_t max8(word_t a, word_t b)
{
#pragma HLS INLINE
    word_t r = 0;
    for (int n = 0; n < TN; n++) {
#pragma HLS UNROLL
        act_t x = a.range(8 * n + 7, 8 * n);
        act_t y = b.range(8 * n + 7, 8 * n);
        r.range(8 * n + 7, 8 * n) = (x > y) ? x : y;
    }
    return r;
}

/* ---------------------------------------------------------------------------
 * load_weights: kelime i -> lane (i % TM), adres (i / TM). Toplam cout_g * taps * TM word.
 * q blogu: word j (0..cout_pad/2-1) = bias[2j] | bias[2j+1]<<32; sonra mq ayni duzende.
 * ------------------------------------------------------------------------- */
static void load_weights(const word_t *wq, const word_t *qp,
                         word_t wbuf[TM][WBUF_DEPTH], acc_t bq[MAX_COUT], mq_t mqb[MAX_COUT],
                         int cout_g, int taps)
{
    const int n_w = cout_g * taps * TM;          /* Gorevi: okunacak agirlik word sayisi | Birim: word */
LW: for (int i = 0; i < n_w; i++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT min=120 max=3136
        wbuf[i % TM][i / TM] = wq[i];
    }
    const int cout_pad = cout_g * TM;            /* Gorevi: dolgulu cikis kanali | Birim: kanal */
LB: for (int j = 0; j < cout_pad / 2; j++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT min=4 max=24
        word_t v = qp[j];
        bq[2 * j]     = (acc_t)v.range(31, 0);
        bq[2 * j + 1] = (acc_t)v.range(63, 32);
    }
LM: for (int j = 0; j < cout_pad / 2; j++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT min=4 max=24
        word_t v = qp[cout_pad / 2 + j];
        mqb[2 * j]     = (mq_t)v.range(31, 0);
        mqb[2 * j + 1] = (mq_t)v.range(63, 32);
    }
}

/* ---------------------------------------------------------------------------
 * load_tile: duzlem hc'nin r0..r0+rows_t-1 satirlari -> ibuf[(hc*rows_t + r) * in_stride + x]
 * ------------------------------------------------------------------------- */
static void load_tile(const word_t *fm_in, word_t ibuf[IBUF_DEPTH],
                      int r0, int rows_t, int in_stride, int in_plane, int cin_g)
{
LT_HC: for (int hc = 0; hc < cin_g; hc++) {
#pragma HLS LOOP_TRIPCOUNT min=1 max=6
        const int n   = rows_t * in_stride;                       /* Gorevi: duzlem basina word | Birim: word */
        const int src = hc * in_plane + r0 * in_stride;           /* Gorevi: kaynak word ofseti */
        const int dst = hc * n;                                   /* Gorevi: ibuf hedef ofseti */
LT_I:   for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT min=420 max=2688
            ibuf[dst + i] = fm_in[src + i];
        }
    }
}

/* ---------------------------------------------------------------------------
 * compute_tile: bir doseme (th satir) x bir cikis grubu g (8 kanal).
 * Sayac sirasi (en ic -> dis): hc, kxi, ky ; sonra x, y. Agirlik adresi = g*taps + t.
 * ------------------------------------------------------------------------- */
static void compute_tile(const word_t ibuf[IBUF_DEPTH], const word_t wbuf[TM][WBUF_DEPTH],
                         const acc_t bq[MAX_COUT], const mq_t mqb[MAX_COUT],
                         word_t obuf[OBUF_DEPTH],
                         int g, int th, int w, int k, int kx_taps, int kx_step,
                         int cin_g, int in_stride, int rows_t, int taps)
{
    const int total = th * w * taps;   /* Gorevi: duzlestirilmis dongu uzunlugu | Birim: cevrim (II=1) */
    const int wbase = g * taps;        /* Gorevi: grubun wbuf baslangic adresi | Birim: word */
    int t   = 0;                       /* Gorevi: dokunus sayaci 0..taps-1 */
    int hc  = 0;                       /* Gorevi: giris grubu sayaci 0..cin_g-1 */
    int kxi = 0;                       /* Gorevi: yatay dokunus sayaci 0..kx_taps-1 */
    int ky  = 0;                       /* Gorevi: dikey dokunus sayaci 0..k-1 */
    int x   = 0;                       /* Gorevi: cikis sutunu 0..w-1 | Birim: piksel */
    int y   = 0;                       /* Gorevi: dosemedeki cikis satiri 0..th-1 | Birim: satir */
    acc_t acc[TM];                     /* Gorevi: 8 lane birikimi | Birim: INT32 */
#pragma HLS ARRAY_PARTITION variable=acc type=complete dim=1

CT: for (int i = 0; i < total; i++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT min=6000 max=23040
        int ia = (hc * rows_t + y + ky) * in_stride + x + kxi * kx_step;   /* Gorevi: ibuf adresi | Birim: word */
#pragma HLS BIND_OP variable=ia op=mul impl=fabric
        word_t xin = ibuf[ia];         /* Gorevi: 8 giris kanalinin bir pikseli */
        word_t packed = 0;             /* Gorevi: 8 lane'in requant sonucu (tek 64-bit yazim) */
        for (int m = 0; m < TM; m++) {
#pragma HLS UNROLL
            word_t wv = wbuf[m][wbase + t];  /* Gorevi: lane m'nin 8 agirligi */
            psum_t s = 0;                    /* Gorevi: 8 carpimin toplami */
            for (int n = 0; n < TN; n++) {
#pragma HLS UNROLL
                act_t  a = xin.range(8 * n + 7, 8 * n);
                wt_t   b = wv.range(8 * n + 7, 8 * n);
                prod_t p = a * b;
#pragma HLS BIND_OP variable=p op=mul impl=dsp
                s += p;
            }
            acc_t nv = ((t == 0) ? bq[g * TM + m] : acc[m]) + s;
            acc[m] = nv;
            packed.range(8 * m + 7, 8 * m) = requant(nv, mqb[g * TM + m]);
        }
        if (t == taps - 1) obuf[y * w + x] = packed;
        if (++hc == cin_g) { hc = 0; if (++kxi == kx_taps) { kxi = 0; if (++ky == k) ky = 0; } }
        if (++t == taps) { t = 0; if (++x == w) { x = 0; ++y; } }
    }
}

/* ---------------------------------------------------------------------------
 * store_tile: doseme sonucunu cikis duzlemi g'ye yazar. Her satir sol/sag dolgu dahil
 * out_stride word'luk TEK burst'tur (slot yeniden kullanimi guvenli).
 * ------------------------------------------------------------------------- */
static void store_tile(const word_t obuf[OBUF_DEPTH], word_t *fm_out,
                       int g, int r0, int th, int w, bool pool, int pad_out,
                       int out_stride, int out_plane)
{
    const int rows_o = pool ? th / 2 : th;          /* Gorevi: yazilacak cikis satiri | Birim: satir */
    const int w_o    = pool ? w / 2 : w;            /* Gorevi: cikis genisligi | Birim: piksel */
    const int ro0    = (pool ? r0 / 2 : r0) + pad_out;  /* Gorevi: ilk cikis satiri (dolgulu koordinat) */
ST_Y: for (int yy = 0; yy < rows_o; yy++) {
#pragma HLS LOOP_TRIPCOUNT min=4 max=8
        const int dst = g * out_plane + (ro0 + yy) * out_stride;   /* Gorevi: satir hedef word ofseti */
ST_X:   for (int xo = 0; xo < out_stride; xo++) {
#pragma HLS PIPELINE II=2
#pragma HLS LOOP_TRIPCOUNT min=40 max=168
            const int xi = xo - pad_out;            /* Gorevi: dolgusuz cikis sutunu */
            word_t v = 0;
            if (xi >= 0 && xi < w_o) {
                if (pool) {
                    const int b = (2 * yy) * w + 2 * xi;
                    v = max8(max8(obuf[b], obuf[b + 1]), max8(obuf[b + w], obuf[b + w + 1]));
                } else {
                    v = obuf[yy * w + xi];
                }
            }
            fm_out[dst + xo] = v;
        }
    }
}

/* Gorevi: duzlem g'nin ust (0..pad_out-1) ve alt (pad_out+h_out..out_rows-1) satirlarini sifirlar */
static void write_pad_rows(word_t *fm_out, int g, int pad_out, int h_out, int out_stride, int out_plane)
{
    const int out_rows = h_out + 2 * pad_out;      /* Gorevi: duzlem yuksekligi | Birim: satir */
PR_R: for (int r = 0; r < out_rows; r++) {
#pragma HLS LOOP_TRIPCOUNT min=30 max=66
        if (r >= pad_out && r < pad_out + h_out) continue;
PR_X:   for (int xo = 0; xo < out_stride; xo++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT min=40 max=168
            fm_out[g * out_plane + r * out_stride + xo] = 0;
        }
    }
}

void conv_engine(const word_t *fm_in, const word_t *wq, const word_t *qp, word_t *fm_out,
                 ap_uint<8> k, ap_uint<8> flags, ap_uint<8> kx_step, ap_uint<8> kx_taps,
                 ap_uint<8> pad_in, ap_uint<8> pad_out, ap_uint<16> cin_pad, ap_uint<16> cout_pad,
                 ap_uint<16> w, ap_uint<16> h, ap_uint<32> in_stride, ap_uint<32> out_stride)
{
#pragma HLS INTERFACE mode=m_axi port=fm_in  offset=slave bundle=gmem0 depth=DEPTH_FM max_read_burst_length=64 num_read_outstanding=4 max_write_burst_length=2 num_write_outstanding=1
#pragma HLS INTERFACE mode=m_axi port=wq     offset=slave bundle=gmem0 depth=DEPTH_W
#pragma HLS INTERFACE mode=m_axi port=qp     offset=slave bundle=gmem0 depth=DEPTH_Q
#pragma HLS INTERFACE mode=m_axi port=fm_out offset=slave bundle=gmem1 depth=DEPTH_FM max_write_burst_length=64 num_write_outstanding=4 max_read_burst_length=2 num_read_outstanding=1
#pragma HLS INTERFACE mode=s_axilite port=fm_in      bundle=control
#pragma HLS INTERFACE mode=s_axilite port=wq         bundle=control
#pragma HLS INTERFACE mode=s_axilite port=qp         bundle=control
#pragma HLS INTERFACE mode=s_axilite port=fm_out     bundle=control
#pragma HLS INTERFACE mode=s_axilite port=k          bundle=control
#pragma HLS INTERFACE mode=s_axilite port=flags      bundle=control
#pragma HLS INTERFACE mode=s_axilite port=kx_step    bundle=control
#pragma HLS INTERFACE mode=s_axilite port=kx_taps    bundle=control
#pragma HLS INTERFACE mode=s_axilite port=pad_in     bundle=control
#pragma HLS INTERFACE mode=s_axilite port=pad_out    bundle=control
#pragma HLS INTERFACE mode=s_axilite port=cin_pad    bundle=control
#pragma HLS INTERFACE mode=s_axilite port=cout_pad   bundle=control
#pragma HLS INTERFACE mode=s_axilite port=w          bundle=control
#pragma HLS INTERFACE mode=s_axilite port=h          bundle=control
#pragma HLS INTERFACE mode=s_axilite port=in_stride  bundle=control
#pragma HLS INTERFACE mode=s_axilite port=out_stride bundle=control
#pragma HLS INTERFACE mode=s_axilite port=return     bundle=control

    static word_t wbuf[TM][WBUF_DEPTH];   /* Gorevi: lane basina agirlik | Birim: 8 x 512 word -> 8 BRAM36 */
#pragma HLS ARRAY_PARTITION variable=wbuf type=complete dim=1
#pragma HLS BIND_STORAGE variable=wbuf type=ram_1p impl=bram
    static acc_t bq[MAX_COUT];            /* Gorevi: kanal bias'i | Birim: INT32 */
#pragma HLS ARRAY_PARTITION variable=bq type=cyclic factor=8 dim=1
    static mq_t mqb[MAX_COUT];            /* Gorevi: kanal requant parametresi | Birim: (sh<<16)|m */
#pragma HLS ARRAY_PARTITION variable=mqb type=cyclic factor=8 dim=1
    static word_t ibuf[IBUF_DEPTH];       /* Gorevi: giris dosemesi | Birim: 3072 word -> ~6 BRAM36 */
#pragma HLS BIND_STORAGE variable=ibuf type=ram_2p impl=bram
    static word_t obuf[OBUF_DEPTH];       /* Gorevi: bir grubun doseme sonucu | Birim: 1280 word -> ~3 BRAM36 */
#pragma HLS BIND_STORAGE variable=obuf type=ram_2p impl=bram

    const bool x8      = (flags & ZC_FLAG_X8IN) != 0;            /* Gorevi: x8 girdisi mi */
    const bool pool    = (flags & ZC_FLAG_POOL) != 0;            /* Gorevi: 2x2 pool var mi */
    const int  K       = k;                                      /* Gorevi: cekirdek */
    const int  cin_g   = x8 ? 1 : (int)(cin_pad / TN);           /* Gorevi: giris grubu sayisi */
    const int  cout_g  = (int)(cout_pad / TM);                   /* Gorevi: cikis grubu sayisi */
    const int  taps    = K * (int)kx_taps * cin_g;               /* Gorevi: lane basina dokunus | Bagimlilik: ZC_DESC_TAPS */
    const int  H       = h;                                      /* Gorevi: konv cikis yuksekligi */
    const int  W       = w;                                      /* Gorevi: konv cikis genisligi */
    const int  istr    = in_stride;                              /* Gorevi: girdi satir uzunlugu | Birim: word */
    const int  ostr    = out_stride;                             /* Gorevi: cikis satir uzunlugu | Birim: word */
    const int  pout    = pad_out;                                /* Gorevi: cikis dolgusu */
    const int  in_rows = x8 ? (H + 2 * MAX_PAD) : (H + 2 * (int)pad_in);  /* Gorevi: girdi duzlem yuksekligi | Bagimlilik: fmt.LayerDesc.in_rows */
    const int  in_plane  = istr * in_rows;                       /* Gorevi: girdi duzlem boyu | Birim: word */
    const int  h_out     = pool ? H / 2 : H;                     /* Gorevi: cikis yuksekligi */
    const int  out_plane = ostr * (h_out + 2 * pout);            /* Gorevi: cikis duzlem boyu | Birim: word */

    load_weights(wq, qp, wbuf, bq, mqb, cout_g, taps);
G_PAD: for (int g = 0; g < cout_g; g++) {
#pragma HLS LOOP_TRIPCOUNT min=1 max=6
        write_pad_rows(fm_out, g, pout, h_out, ostr, out_plane);
    }
TILE: for (int r0 = 0; r0 < H; r0 += TH) {
#pragma HLS LOOP_TRIPCOUNT min=4 max=15
        const int th     = (H - r0 < TH) ? (H - r0) : TH;        /* Gorevi: bu dosemenin satir sayisi (cift) */
        const int rows_t = th + K - 1;                           /* Gorevi: gereken girdi satiri */
        load_tile(fm_in, ibuf, r0, rows_t, istr, in_plane, cin_g);
GRP:    for (int g = 0; g < cout_g; g++) {
#pragma HLS LOOP_TRIPCOUNT min=1 max=6
            compute_tile(ibuf, wbuf, bq, mqb, obuf, g, th, W, K, (int)kx_taps, (int)kx_step,
                         cin_g, istr, rows_t, taps);
            store_tile(obuf, fm_out, g, r0, th, W, pool, pout, ostr, out_plane);
        }
    }
}
