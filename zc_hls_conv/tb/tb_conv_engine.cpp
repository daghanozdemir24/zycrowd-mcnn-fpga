/* =============================================================================
 * zc_hls_conv/tb/tb_conv_engine.cpp -- bit-exact C-sim / Co-sim testbench
 *
 * Veri: zc_hls_conv/tb/tb_data/ (scripts/zc_sync.sh doldurur, git disi)
 *   model.bin, vectors/list.txt, vectors/<img>/{x8.bin, L1..S4.bin, count.txt}
 * Akis: model.bin -> sim_ddr + host kopyasi -> zc_model_validate -> her vektor icin
 *   x8 -> slot 0 ; zc_sched_run (TB backend: conv_engine'i dogrudan cagirir) ;
 *   her PL katmaninda slot icerigi <katman>.bin ile memcmp ; F sayimi count.txt ile +-0.01.
 * Donus: 0 = tum katmanlar bit-exact, 1 = fark var (HLS csim/cosim bunu FAIL sayar).
 * ===========================================================================*/
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include "conv_engine.h"
extern "C" {
#include "layer_scheduler.h"
#include "zc_crc32.h"
}

#define TB_MODEL_ADDR   0x00000000u                    /* Gorevi: sim_ddr icinde model.bin adresi | Birim: bayt | Bagimlilik: ZC_MODEL_MAX_BYTES */
#define TB_SLOT_BASE    ZC_MODEL_MAX_BYTES             /* Gorevi: slot 0 adresi (modelin hemen ardi) | Birim: bayt, 64 hizali */
#define TB_DDR_BYTES    (TB_SLOT_BASE + ZC_FM_SLOTS * ZC_FM_SLOT_BYTES)  /* Gorevi: toplam simule DDR (4.25 MB) | Birim: bayt */
#define TB_COUNT_TOL    0.01f                          /* Gorevi: sayim toleransi | Birim: kisi | Bagimlilik: zc_verify/compare_dump.py COUNT_TOL */
#define TB_DATA_ENV     "ZC_TB_DATA"                   /* Gorevi: veri klasoru ortam degiskeni | Bagimlilik: zc_hls_conv/run_hls.sh */
#define TB_DATA_DEFAULT "tb/tb_data"                   /* Gorevi: yedek veri klasoru (zc_hls_conv'a gore) */
#ifdef __RTL_SIMULATION__
#define TB_MAX_VECTORS  1                              /* Gorevi: co-sim'de vektor sayisi (yavas) */
#else
#define TB_MAX_VECTORS  1000                           /* Gorevi: C-sim'de tum vektorler */
#endif

static word_t   sim_ddr[TB_DDR_BYTES / 8];             /* Gorevi: simule DDR (64-bit word) */
static uint8_t  model_host[ZC_MODEL_MAX_BYTES];        /* Gorevi: scheduler'in okudugu model kopyasi */
static std::string g_vec_dir;                          /* Gorevi: aktif vektor klasoru */
static int g_fail = 0;                                 /* Gorevi: hatali katman sayaci */
static float g_count = 0.0f;                           /* Gorevi: son F sonucu */

static const char *k_names[ZC_N_LAYERS] = {"L1","L2","L3","L4","M1","M2","M3","M4","S1","S2","S3","S4","F"};

static void ddr_write(uint32_t addr, const uint8_t *src, uint32_t n) {
    for (uint32_t i = 0; i < n; i++) {
        uint32_t a = addr + i;
        sim_ddr[a / 8].range(8 * (a % 8) + 7, 8 * (a % 8)) = src[i];
    }
}
static void ddr_read(uint32_t addr, uint8_t *dst, uint32_t n) {
    for (uint32_t i = 0; i < n; i++) {
        uint32_t a = addr + i;
        dst[i] = (uint8_t)sim_ddr[a / 8].range(8 * (a % 8) + 7, 8 * (a % 8));
    }
}
static std::vector<uint8_t> read_file(const std::string &p) {
    std::vector<uint8_t> v;
    FILE *f = fopen(p.c_str(), "rb");
    if (!f) { printf("[TB] dosya yok: %s\n", p.c_str()); return v; }
    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    v.resize((size_t)n);
    if (fread(v.data(), 1, (size_t)n, f) != (size_t)n) v.clear();
    fclose(f);
    return v;
}
static uint32_t out_bytes(const zc_layer_desc_t *d) {
    uint32_t h_out = (d->flags & ZC_FLAG_POOL) ? d->h / 2u : d->h;
    return (d->cout_pad / ZC_TM) * (h_out + 2u * d->pad_out) * d->out_stride * 8u;
}

/* --- TB backend ---------------------------------------------------------- */
static int tb_run_pl(void *, const zc_layer_desc_t *d, uint32_t in_a, uint32_t w_a, uint32_t q_a, uint32_t out_a) {
    conv_engine(&sim_ddr[in_a / 8], &sim_ddr[w_a / 8], &sim_ddr[q_a / 8], &sim_ddr[out_a / 8],
                d->k, d->flags, d->kx_step, d->kx_taps, d->pad_in, d->pad_out, d->cin_pad, d->cout_pad,
                d->w, d->h, d->in_stride, d->out_stride);
    return ZC_OK;
}
static float tb_fuse(void *, const zc_layer_desc_t *d, const uint32_t col[3], uint32_t w_a, uint32_t q_a) {
    float wf[ZC_FUSE_W_LEN], bias;
    ddr_read(w_a, (uint8_t *)wf, sizeof wf);
    ddr_read(q_a, (uint8_t *)&bias, 4);
    const int need[3] = {8, 10, 12};
    const zc_layer_desc_t *src[3] = {zc_model_desc(model_host, ZC_L4), zc_model_desc(model_host, ZC_M4),
                                     zc_model_desc(model_host, ZC_S4)};
    double sum = 0.0;
    for (int y = 0; y < d->h; y++) for (int x = 0; x < d->w; x++) {
        float acc = bias; int c = 0;
        for (int s = 0; s < 3; s++) {
            const zc_layer_desc_t *L = src[s];
            uint32_t rows = L->h + 2u * L->pad_out;
            for (int ch = 0; ch < need[s]; ch++, c++) {
                uint32_t a = col[s] + (((ch / 8) * rows + (y + L->pad_out)) * L->out_stride + x + L->pad_out) * 8u + ch % 8;
                uint8_t q; ddr_read(a, &q, 1);
                acc += wf[c] * (float)q;
            }
        }
        if ((d->flags & ZC_FLAG_RELU) && acc < 0.0f) acc = 0.0f;   // post/zc_fuse.c ile ayni
        sum += acc;
    }
    g_count = (float)(sum / ((const zc_model_header_t *)model_host)->density_scale);
    return g_count;
}
static void tb_done(void *, uint32_t layer, const zc_layer_desc_t *d, uint32_t out_a) {
    if (d->flags & ZC_FLAG_PSONLY) return;
    std::vector<uint8_t> exp = read_file(g_vec_dir + "/" + k_names[layer] + ".bin");
    uint32_t n = out_bytes(d);
    std::vector<uint8_t> got(n);
    ddr_read(out_a, got.data(), n);
    if (exp.size() != n || memcmp(exp.data(), got.data(), n) != 0) {
        uint32_t i = 0;
        while (i < n && i < exp.size() && exp[i] == got[i]) i++;
        uint32_t word = i / 8, plane = word / ((n / 8) / (d->cout_pad / ZC_TM));
        printf("[TB] FARK %s: bayt %u (duzlem %u, kanal %u) golden=%u hls=%u\n", k_names[layer], i, plane,
               plane * 8 + i % 8, i < exp.size() ? exp[i] : 999, got[i]);
        g_fail++;
    } else {
        printf("[TB] %s OK (%u B, CRC 0x%08X)\n", k_names[layer], n, zc_crc32(0, got.data(), n));
    }
}

int main(int argc, char **argv) {
    const char *env = getenv(TB_DATA_ENV);
    std::string data = env ? env : (argc > 1 ? argv[1] : TB_DATA_DEFAULT);
    std::vector<uint8_t> model = read_file(data + "/model.bin");
    if (model.empty() || model.size() > ZC_MODEL_MAX_BYTES) { printf("[TB] model.bin okunamadi\n"); return 1; }
    memcpy(model_host, model.data(), model.size());
    int v = zc_model_validate(model_host, (uint32_t)model.size());
    if (v != ZC_OK) { printf("[TB] zc_model_validate = %d\n", v); return 1; }
    ddr_write(TB_MODEL_ADDR, model_host, (uint32_t)model.size());

    uint32_t slots[ZC_FM_SLOTS];
    for (uint32_t i = 0; i < ZC_FM_SLOTS; i++) slots[i] = TB_SLOT_BASE + i * ZC_FM_SLOT_BYTES;
    zc_backend_t be = {tb_run_pl, tb_fuse, tb_done, NULL};

    FILE *lst = fopen((data + "/vectors/list.txt").c_str(), "r");
    if (!lst) { printf("[TB] vectors/list.txt yok (scripts/zc_sync.sh calistirin)\n"); return 1; }
    char name[256]; int nvec = 0;
    while (nvec < TB_MAX_VECTORS && fscanf(lst, "%255s", name) == 1) {
        g_vec_dir = data + "/vectors/" + name;
        std::vector<uint8_t> x8 = read_file(g_vec_dir + "/x8.bin");
        ddr_write(slots[ZC_SLOT_X8], x8.data(), (uint32_t)x8.size());
        float cnt = 0.0f;
        if (zc_sched_run(model_host, TB_MODEL_ADDR, slots, &be, &cnt) != ZC_OK) g_fail++;
        std::vector<uint8_t> ct = read_file(g_vec_dir + "/count.txt");
        float exp = ct.empty() ? -1.0f : (float)atof(std::string(ct.begin(), ct.end()).c_str());
        if (fabsf(exp - cnt) > TB_COUNT_TOL) { printf("[TB] sayim FARK %s: %f != %f\n", name, cnt, exp); g_fail++; }
        else printf("[TB] %s sayim %f OK\n", name, cnt);
        nvec++;
    }
    fclose(lst);
    printf("[TB] %d vektor, %d hata -> %s\n", nvec, g_fail, g_fail ? "FAIL" : "PASS");
    return (g_fail || nvec == 0) ? 1 : 0;
}
