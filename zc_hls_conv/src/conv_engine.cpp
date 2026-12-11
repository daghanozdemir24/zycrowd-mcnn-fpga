/* =========================================================================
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
 * ========================================================================= */
#include "conv_engine.h"

/* -------------------------------------------------------------------------
 * requant: y = clamp(((min(max(acc,0),2^24-1) * m + 2^(sh-1)) >> sh), 0, 255)
 * sh >= 1 icin ((p >> (sh-1)) + 1) >> 1 ile birebir bit-exact aynidir.
 * ------------------------------------------------------------------------- */
static act_t requant(acc_t acc, rqm_t m, rqsh_t sh1)
{
#pragma HLS INLINE
    accs_t a = (acc < 0) ? accs_t(0) : ((acc > acc_t(ZC_REQ_ACC_MAX)) ? accs_t(ZC_REQ_ACC_MAX) : accs_t(acc));
    rqp_t  p = (rqp_t)a * m;                 /* Gorevi: 24x15 carpim -> tek DSP48E1 */
    rqp_t  r = ((p >> sh1) + rqp_t(1)) >> 1; /* Gorevi: half-up yuvarlama + kaydirma (tek barrel shifter) */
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

/* -------------------------------------------------------------------------
 * load_weights: kelime i -> lane (i & 7), adres (i >> 3). Toplam cout_g * taps * TM word.
 * q blogu: word j (0..cout_pad/2-1) = bias[2j] | bias[2j+1]<<32; sonra mq ayni duzende.
 * ------------------------------------------------------------------------- */
static void load_weights(const word_t *wq, const word_t *qp,
                         word_t wbuf[TM][WBUF_DEPTH], acc_t bq[MAX_COUT], mq_t mqb[MAX_COUT],
                         ap_uint<4> cout_g, ap_uint<10> taps)
{
    const ap_uint<13> cg_taps = (ap_uint<13>)cout_g * (ap_uint<13>)taps;
#pragma HLS BIND_OP variable=cg_taps op=mul impl=fabric
    const ap_uint<13> n_w = cg_taps << 3;
LW: for (ap_uint<13> i = 0; i < n_w; i++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT min=120 max=3136
        wbuf[i & 7][i >> 3] = wq[i];
    }
    const ap_uint<5> cout_half = (ap_uint<5>)cout_g << 2;
LB: for (ap_uint<5> j = 0; j < cout_half; j++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT min=4 max=24
        word_t v = qp[j];
        ap_uint<6> j2 = (ap_uint<6>)j << 1;
        bq[j2]     = (acc_t)v.range(31, 0);
        bq[j2 | 1] = (acc_t)v.range(63, 32);
    }
LM: for (ap_uint<5> j = 0; j < cout_half; j++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT min=4 max=24
        word_t v = qp[(ap_uint<6>)cout_half + j];
        ap_uint<6> j2 = (ap_uint<6>)j << 1;
        mqb[j2]     = (mq_t)v.range(31, 0);
        mqb[j2 | 1] = (mq_t)v.range(63, 32);
    }
}

/* -------------------------------------------------------------------------
 * load_tile: duzlem hc'nin r0..r0+rows_t-1 satirlari -> ibuf[(hc*rows_t + r) * in_stride + x]
 * ------------------------------------------------------------------------- */
static void load_tile(const word_t *fm_in, word_t ibuf[IBUF_DEPTH],
                      ap_uint<19> r0_off, ap_uint<12> n, ap_uint<16> in_plane, ap_uint<4> cin_g)
{
    ap_uint<19> src_base = r0_off;
    ap_uint<12> dst_base = 0;
LT_HC: for (ap_uint<4> hc = 0; hc < cin_g; hc++) {
#pragma HLS LOOP_TRIPCOUNT min=1 max=6
LT_I:   for (ap_uint<12> i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT min=420 max=2688
            ibuf[dst_base + i] = fm_in[src_base + i];
        }
        src_base += in_plane;
        dst_base += n;
    }
}

/* -------------------------------------------------------------------------
 * compute_tile: bir doseme (th satir) x bir cikis grubu g (8 kanal).
 * Sayac sirasi (en ic -> dis): hc, kxi, ky ; sonra x, y. Agirlik adresi = wbase + t.
 * ------------------------------------------------------------------------- */
static void compute_tile(const word_t ibuf[IBUF_DEPTH], const word_t wbuf[TM][WBUF_DEPTH],
                         const acc_t bq[MAX_COUT], const mq_t mqb[MAX_COUT],
                         word_t obuf[OBUF_DEPTH],
                         ap_uint<4> g, ap_uint<10> wbase, ap_uint<4> th, ap_uint<8> w,
                         ap_uint<4> k, ap_uint<4> kx_taps, ap_uint<4> kx_step,
                         ap_uint<4> cin_g, ap_uint<8> in_stride, ap_uint<5> rows_t,
                         ap_uint<10> taps)
{
    const ap_uint<12> rows_t_stride = (ap_uint<12>)rows_t * (ap_uint<12>)in_stride;
#pragma HLS BIND_OP variable=rows_t_stride op=mul impl=fabric
    const ap_uint<12> hw = (ap_uint<12>)th * (ap_uint<12>)w;
#pragma HLS BIND_OP variable=hw op=mul impl=fabric
    const ap_uint<20> total = (ap_uint<20>)hw * (ap_uint<20>)taps;
#pragma HLS BIND_OP variable=total op=mul impl=fabric

    acc_t  bq_g[TM];
    rqm_t  m_g[TM];
    rqsh_t sh1_g[TM];
#pragma HLS ARRAY_PARTITION variable=bq_g  type=complete dim=1
#pragma HLS ARRAY_PARTITION variable=m_g   type=complete dim=1
#pragma HLS ARRAY_PARTITION variable=sh1_g type=complete dim=1

LOAD_QG: for (ap_uint<4> m = 0; m < TM; m++) {
#pragma HLS PIPELINE II=1
        ap_uint<6> qidx = ((ap_uint<6>)g << 3) | (ap_uint<6>)m;
        bq_g[m]  = bq[qidx];
        mq_t mqv = mqb[qidx];
        m_g[m]   = mqv.range(14, 0);
        sh1_g[m] = (rqsh_t)(mqv.range(21, 16) - 1);
    }

    const ap_uint<10> taps_m1    = taps - 1;
    const ap_uint<4>  cin_g_m1   = cin_g - 1;
    const ap_uint<4>  kx_taps_m1 = kx_taps - 1;
    const ap_uint<4>  k_m1       = k - 1;
    const ap_uint<8>  w_m1       = w - 1;

    ap_uint<10> t       = 0;
    ap_uint<4>  hc      = 0;
    ap_uint<4>  kxi     = 0;
    ap_uint<4>  ky      = 0;
    ap_uint<8>  x       = 0;
    ap_uint<11> out_idx = 0;
    ap_uint<12> hc_off  = 0;
    ap_uint<7>  kxi_off = 0;
    ap_uint<12> ky_off  = 0;
    ap_uint<12> y_off   = 0;

    acc_t acc[TM];
#pragma HLS ARRAY_PARTITION variable=acc type=complete dim=1

CT: for (ap_uint<20> i = 0; i < total; i++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT min=6000 max=23040
        ap_uint<12> ia = hc_off + y_off + ky_off + (ap_uint<12>)x + (ap_uint<12>)kxi_off;
        word_t xin    = ibuf[ia];
        word_t packed = 0;
        const bool is_first = (t == 0);
        const bool is_last  = (t == taps_m1);
        const ap_uint<10> wa = wbase + t;

        for (int m = 0; m < TM; m++) {
#pragma HLS UNROLL
            word_t wv = wbuf[m][wa];
            psum_t s  = 0;
            for (int n = 0; n < TN; n++) {
#pragma HLS UNROLL
                act_t  a = xin.range(8 * n + 7, 8 * n);
                wt_t   b = wv.range(8 * n + 7, 8 * n);
                prod_t p = a * b;
#pragma HLS BIND_OP variable=p op=mul impl=dsp
                s += p;
            }
            acc_t nv = (is_first ? bq_g[m] : acc[m]) + s;
            acc[m]   = nv;
            packed.range(8 * m + 7, 8 * m) = requant(nv, m_g[m], sh1_g[m]);
        }

        if (is_last) {
            obuf[out_idx] = packed;
            out_idx++;
        }

        if (hc == cin_g_m1) {
            hc     = 0;
            hc_off = 0;
            if (kxi == kx_taps_m1) {
                kxi     = 0;
                kxi_off = 0;
                if (ky == k_m1) {
                    ky     = 0;
                    ky_off = 0;
                } else {
                    ky++;
                    ky_off += in_stride;
                }
            } else {
                kxi++;
                kxi_off += kx_step;
            }
        } else {
            hc++;
            hc_off += rows_t_stride;
        }

        if (is_last) {
            t = 0;
            if (x == w_m1) {
                x = 0;
                y_off += in_stride;
            } else {
                x++;
            }
        } else {
            t++;
        }
    }
}

/* -------------------------------------------------------------------------
 * store_tile: doseme sonucunu cikis duzlemi g'ye yazar. Her satir sol/sag dolgu dahil
 * out_stride word'luk TEK burst'tur (slot yeniden kullanimi guvenli).
 * ------------------------------------------------------------------------- */
static void store_tile(const word_t obuf[OBUF_DEPTH], word_t *fm_out,
                       ap_uint<19> g_out_off, ap_uint<8> r0, ap_uint<4> th, ap_uint<8> w,
                       bool pool, ap_uint<4> pad_out, ap_uint<8> out_stride)
{
    const ap_uint<4>  rows_o  = pool ? (ap_uint<4>)(th >> 1) : th;
    const ap_uint<8>  w_o     = pool ? (ap_uint<8>)(w >> 1)  : w;
    const ap_uint<8>  ro0     = (pool ? (ap_uint<8>)(r0 >> 1) : r0) + (ap_uint<8>)pad_out;
    const ap_uint<8>  xo_end  = (ap_uint<8>)pad_out + w_o;
    const ap_uint<16> ro0_off = (ap_uint<16>)ro0 * (ap_uint<16>)out_stride;
#pragma HLS BIND_OP variable=ro0_off op=mul impl=fabric
    ap_uint<19> dst_row = g_out_off + ro0_off;
    ap_uint<11> ob_row  = 0;
    const ap_uint<11> ob_step = pool ? ((ap_uint<11>)w << 1) : (ap_uint<11>)w;

ST_Y: for (ap_uint<4> yy = 0; yy < rows_o; yy++) {
#pragma HLS LOOP_TRIPCOUNT min=4 max=8
ST_X:   for (ap_uint<8> xo = 0; xo < out_stride; xo++) {
#pragma HLS PIPELINE II=2
#pragma HLS LOOP_TRIPCOUNT min=40 max=168
            word_t v = 0;
            if (xo >= pad_out && xo < xo_end) {
                ap_uint<8> xi = xo - (ap_uint<8>)pad_out;
                if (pool) {
                    ap_uint<11> b = ob_row + ((ap_uint<11>)xi << 1);
                    v = max8(max8(obuf[b], obuf[b + 1]), max8(obuf[b + w], obuf[b + w + 1]));
                } else {
                    v = obuf[ob_row + (ap_uint<11>)xi];
                }
            }
            fm_out[dst_row + xo] = v;
        }
        dst_row += out_stride;
        ob_row  += ob_step;
    }
}

/* Gorevi: duzlem g'nin ust (0..pad_out-1) ve alt (pad_out+h_out..out_rows-1) satirlarini sifirlar */
static void write_pad_rows(word_t *fm_out, ap_uint<19> g_out_off,
                           ap_uint<4> pad_out, ap_uint<8> h_out, ap_uint<8> out_stride)
{
    const ap_uint<8> out_rows  = h_out + ((ap_uint<8>)pad_out << 1);
    const ap_uint<8> bot_start = (ap_uint<8>)pad_out + h_out;
    ap_uint<19> row_off = g_out_off;
PR_R: for (ap_uint<8> r = 0; r < out_rows; r++) {
#pragma HLS LOOP_TRIPCOUNT min=30 max=66
        if (r < pad_out || r >= bot_start) {
PR_X:       for (ap_uint<8> xo = 0; xo < out_stride; xo++) {
#pragma HLS PIPELINE II=1
#pragma HLS LOOP_TRIPCOUNT min=40 max=168
                fm_out[row_off + xo] = 0;
            }
        }
        row_off += out_stride;
    }
}

void conv_engine(const word_t *fm_in, const word_t *wq, const word_t *qp, word_t *fm_out,
                 ap_uint<8> k, ap_uint<8> flags, ap_uint<8> kx_step, ap_uint<8> kx_taps,
                 ap_uint<8> pad_in, ap_uint<8> pad_out, ap_uint<16> cin_pad, ap_uint<16> cout_pad,
                 ap_uint<16> w, ap_uint<16> h, ap_uint<32> in_stride, ap_uint<32> out_stride)
{
#pragma HLS INTERFACE mode=m_axi port=fm_in  offset=slave bundle=gmem0 depth=DEPTH_FM max_read_burst_length=64 num_read_outstanding=4
#pragma HLS INTERFACE mode=m_axi port=wq     offset=slave bundle=gmem0 depth=DEPTH_W
#pragma HLS INTERFACE mode=m_axi port=qp     offset=slave bundle=gmem0 depth=DEPTH_Q
#pragma HLS INTERFACE mode=m_axi port=fm_out offset=slave bundle=gmem1 depth=DEPTH_FM max_write_burst_length=64 num_write_outstanding=4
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

    static word_t wbuf[TM][WBUF_DEPTH];
#pragma HLS ARRAY_PARTITION variable=wbuf type=complete dim=1
#pragma HLS BIND_STORAGE variable=wbuf type=ram_1p impl=bram
    static acc_t bq[MAX_COUT];
#pragma HLS ARRAY_PARTITION variable=bq type=cyclic factor=2 dim=1
    static mq_t mqb[MAX_COUT];
#pragma HLS ARRAY_PARTITION variable=mqb type=cyclic factor=2 dim=1
    static word_t ibuf[IBUF_DEPTH];
#pragma HLS BIND_STORAGE variable=ibuf type=ram_2p impl=bram
    static word_t obuf[OBUF_DEPTH];
#pragma HLS BIND_STORAGE variable=obuf type=ram_2p impl=bram

    const bool        x8        = (flags & ZC_FLAG_X8IN) != 0;
    const bool        pool      = (flags & ZC_FLAG_POOL) != 0;
    const ap_uint<4>  K         = k;
    const ap_uint<4>  cin_g     = x8 ? ap_uint<4>(1) : (ap_uint<4>)(cin_pad >> 3);
    const ap_uint<4>  cout_g    = (ap_uint<4>)(cout_pad >> 3);
    const ap_uint<8>  k_kxt     = (ap_uint<8>)K * (ap_uint<8>)kx_taps;
#pragma HLS BIND_OP variable=k_kxt op=mul impl=fabric
    const ap_uint<10> taps      = (ap_uint<10>)k_kxt * (ap_uint<10>)cin_g;
#pragma HLS BIND_OP variable=taps op=mul impl=fabric
    const ap_uint<8>  H         = h;
    const ap_uint<8>  W         = w;
    const ap_uint<8>  istr      = in_stride;
    const ap_uint<8>  ostr      = out_stride;
    const ap_uint<4>  pout      = pad_out;
    const ap_uint<8>  in_rows   = x8 ? (ap_uint<8>)(H + 2 * MAX_PAD) : (ap_uint<8>)(H + ((ap_uint<8>)pad_in << 1));
    const ap_uint<16> in_plane  = (ap_uint<16>)istr * (ap_uint<16>)in_rows;
#pragma HLS BIND_OP variable=in_plane op=mul impl=fabric
    const ap_uint<8>  h_out     = pool ? (ap_uint<8>)(H >> 1) : H;
    const ap_uint<8>  out_rows  = h_out + ((ap_uint<8>)pout << 1);
    const ap_uint<16> out_plane = (ap_uint<16>)ostr * (ap_uint<16>)out_rows;
#pragma HLS BIND_OP variable=out_plane op=mul impl=fabric

    load_weights(wq, qp, wbuf, bq, mqb, cout_g, taps);

    ap_uint<19> g_out_off = 0;
G_PAD: for (ap_uint<4> g = 0; g < cout_g; g++) {
#pragma HLS LOOP_TRIPCOUNT min=1 max=6
        write_pad_rows(fm_out, g_out_off, pout, h_out, ostr);
        g_out_off += out_plane;
    }

    const ap_uint<12> th_istr = (ap_uint<12>)istr << TH_LOG2;   // = TH * in_stride (conv_engine.h static_assert)
    ap_uint<19> r0_off = 0;
TILE: for (ap_uint<8> r0 = 0; r0 < H; r0 += TH) {
#pragma HLS LOOP_TRIPCOUNT min=4 max=15
        const ap_uint<4>  th     = (H - r0 < TH) ? (ap_uint<4>)(H - r0) : ap_uint<4>(TH);
        const ap_uint<5>  rows_t = (ap_uint<5>)th + (ap_uint<5>)K - 1;
        const ap_uint<12> n_in   = (ap_uint<12>)rows_t * (ap_uint<12>)istr;
#pragma HLS BIND_OP variable=n_in op=mul impl=fabric
        load_tile(fm_in, ibuf, r0_off, n_in, in_plane, cin_g);

        ap_uint<19> grp_out_off = 0;
        ap_uint<10> wbase       = 0;
GRP:    for (ap_uint<4> g = 0; g < cout_g; g++) {
#pragma HLS LOOP_TRIPCOUNT min=1 max=6
            compute_tile(ibuf, wbuf, bq, mqb, obuf, g, wbase, th, W, K,
                         (ap_uint<4>)kx_taps, (ap_uint<4>)kx_step, cin_g, istr, rows_t, taps);
            store_tile(obuf, fm_out, grp_out_off, r0, th, W, pool, pout, ostr);
            grp_out_off += out_plane;
            wbase       += taps;
        }
        r0_off += th_istr;
    }
}
