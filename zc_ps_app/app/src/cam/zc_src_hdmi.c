/* =============================================================================
 * zc_ps_app/app/src/cam/zc_src_hdmi.c -- FAZ 7: HDMI-in (dvi2rgb -> v_vid_in_axi4s -> AXI VDMA S2MM -> DDR)
 * ZC_ENABLE_HDMI tanimli degilse kaynak "desteklenmiyor" doner (Faz 0-6 BSP'sinde VDMA yok).
 * Referans: Digilent ZYBO hdmi_in demosu (SDK donemi, DeviceId) -> burada SDT/BaseAddress.
 * ===========================================================================*/
#include "zc_src.h"
#include "zc_memmap.h"

#define ZC_HDMI_W        640u   /* Gorevi: giris video genisligi | Birim: piksel (EDID ile kaynaga bildirilir) */
#define ZC_HDMI_H        480u   /* Gorevi: giris video yuksekligi | Birim: piksel */
#define ZC_HDMI_BPP      3u     /* Gorevi: VDMA bellek piksel boyu (24-bit) | Birim: bayt */
#define ZC_HDMI_STRIDE   (ZC_HDMI_W * ZC_HDMI_BPP)  /* Gorevi: kare satir adimi | Birim: bayt */
#define ZC_HDMI_DOWN     4u     /* Gorevi: blok ortalama orani (640x480 -> 160x120) | Bagimlilik: zc_ml/data/transforms.py block_mean */
#define ZC_GRAY_R_Q8     77u    /* Gorevi: gri katsayi R (0.299*256) | Birim: Q8 | Bagimlilik: transforms.py GRAY_R_Q8 */
#define ZC_GRAY_G_Q8     150u   /* Gorevi: gri katsayi G (0.587*256) | Birim: Q8 | Bagimlilik: transforms.py GRAY_G_Q8 */
#define ZC_GRAY_B_Q8     29u    /* Gorevi: gri katsayi B (0.114*256) | Birim: Q8 | Bagimlilik: transforms.py GRAY_B_Q8 */
#define ZC_HDMI_R_OFS    2u     /* Gorevi: pikseldeki R bayt konumu (Digilent dvi2rgb sirasini Faz 7'de dogrulayin) */
#define ZC_HDMI_G_OFS    0u     /* Gorevi: G bayt konumu (dogrulanacak) */
#define ZC_HDMI_B_OFS    1u     /* Gorevi: B bayt konumu (dogrulanacak) */

_Static_assert(ZC_HDMI_STRIDE * ZC_HDMI_H <= FRAME_BYTES, "HDMI karesi FRAME_BYTES'a sigmiyor");
_Static_assert(ZC_HDMI_W / ZC_HDMI_DOWN == ZC_IMG_W && ZC_HDMI_H / ZC_HDMI_DOWN == ZC_IMG_H, "olcek orani");

#ifdef ZC_ENABLE_HDMI
#include "xaxivdma.h"
#include "zc_cache.h"
static XAxiVdma g_vdma;          /* Gorevi: VDMA surucu ornegi */
static uint32_t g_frame = 0u;    /* Gorevi: kare sayaci */

static int hdmi_init(void)
{
    /* TODO(Faz 7):
     * 1) XAxiVdma_Config *cfg = XAxiVdma_LookupConfig(XPAR_AXI_VDMA_0_BASEADDR);   (SDT: BaseAddress)
     * 2) XAxiVdma_CfgInitialize(&g_vdma, cfg, cfg->BaseAddress);
     * 3) XAxiVdma_DmaSetup ws = { .VertSizeInput = ZC_HDMI_H, .HoriSizeInput = ZC_HDMI_STRIDE,
     *        .Stride = ZC_HDMI_STRIDE, .EnableCircularBuf = 1 }; XAxiVdma_DmaConfig(&g_vdma, XAXIVDMA_WRITE, &ws);
     * 4) UINTPTR addrs[FRAME_COUNT] = { FRAME_ADDR(0), FRAME_ADDR(1), FRAME_ADDR(2) };
     *    XAxiVdma_DmaSetBufferAddr(&g_vdma, XAXIVDMA_WRITE, addrs);
     * 5) XAxiVdma_DmaStart(&g_vdma, XAXIVDMA_WRITE); dvi2rgb kilitlenmesini (aPixelClkLckd) bekle.
     */
    return -1;
}

static int hdmi_grab(uint8_t *gray, uint32_t *frame_id)
{
    /* TODO(Faz 7): VDMA'nin en son tamamlanan karesi = (park pointer - 1) mod FRAME_COUNT. */
    uint32_t idx = 0u;                                  /* Gorevi: okunacak kare indeksi */
    const uint8_t *src = (const uint8_t *)FRAME_ADDR(idx);
    uint32_t x, y, i, j;
    zc_cache_invalidate(FRAME_ADDR(idx), ZC_HDMI_STRIDE * ZC_HDMI_H);   /* Kural 3: PL (VDMA) yazdi */
    for (y = 0; y < ZC_IMG_H; y++)
        for (x = 0; x < ZC_IMG_W; x++) {
            uint32_t acc = 0u;                          /* Gorevi: 4x4 blok gri toplami */
            for (j = 0; j < ZC_HDMI_DOWN; j++)
                for (i = 0; i < ZC_HDMI_DOWN; i++) {
                    const uint8_t *p = src + (y * ZC_HDMI_DOWN + j) * ZC_HDMI_STRIDE + (x * ZC_HDMI_DOWN + i) * ZC_HDMI_BPP;
                    acc += (ZC_GRAY_R_Q8 * p[ZC_HDMI_R_OFS] + ZC_GRAY_G_Q8 * p[ZC_HDMI_G_OFS] + ZC_GRAY_B_Q8 * p[ZC_HDMI_B_OFS]) >> 8;
                }
            gray[y * ZC_IMG_W + x] = (uint8_t)(acc / (ZC_HDMI_DOWN * ZC_HDMI_DOWN));
        }
    *frame_id = g_frame++;
    return 0;
}

static void hdmi_close(void) { XAxiVdma_DmaStop(&g_vdma, XAXIVDMA_WRITE); }
#else
static int  hdmi_init(void) { return -1; }   /* VDMA donanimi Faz 7'de eklenir */
static int  hdmi_grab(uint8_t *gray, uint32_t *frame_id) { (void)gray; (void)frame_id; return -1; }
static void hdmi_close(void) { }
#endif

const zc_src_ops_t zc_src_hdmi = { "hdmi", hdmi_init, hdmi_grab, hdmi_close };
