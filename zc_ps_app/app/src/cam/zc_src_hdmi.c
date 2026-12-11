/* ============================================================================
 * zc_ps_app/app/src/cam/zc_src_hdmi.c -- FAZ 7: HDMI-in (dvi2rgb -> v_vid_in_axi4s -> AXI VDMA S2MM -> DDR)
 * ZC_ENABLE_HDMI=0 ise (varsayilan) kaynak "desteklenmiyor" doner (Faz 0-6 BSP'sinde VDMA yok).
 * Giris 1280x720@60: Digilent dgl_720p_cea EDID'inin tercih ettigi kip (kClkRange=2, 74,25 MHz).
 * Ortadaki 960x720 (4:3) bolge 6x6 blok ortalamasiyla 160x120 griye indirilir; en-boy orani korunur.
 * Okuma sirasinda VDMA o an yazdigi tampona park edilir; okunan kare yarim yazilmis olamaz.
 * ============================================================================ */
#include "zc_src.h"
#include "zc_memmap.h"

#ifndef ZC_ENABLE_HDMI
#define ZC_ENABLE_HDMI  0     /* Gorevi: 1 = VDMA surucusu derlenir (UserConfig.cmake / create_ws.py) */
#endif

#define ZC_HDMI_W       1280u /* Gorevi: giris video genisligi (720p) | Birim: piksel | Bagimlilik: bd_zycrowd.tcl kClkRange=2, EDID */
#define ZC_HDMI_H       720u  /* Gorevi: giris video yuksekligi | Birim: piksel */
#define ZC_HDMI_BPP     3u    /* Gorevi: VDMA bellek piksel boyutu (24-bit) | Birim: bayt */
#define ZC_HDMI_STRIDE  (ZC_HDMI_W * ZC_HDMI_BPP) /* Gorevi: kare satir adimi | Birim: bayt */
#define ZC_HDMI_DOWN    6u    /* Gorevi: blok ortalama orani (720 -> 120 satir) */
#define ZC_HDMI_CROP_W  (ZC_IMG_W * ZC_HDMI_DOWN) /* Gorevi: kullanilan 4:3 bolge genisligi (960) | Birim: piksel */
#define ZC_HDMI_X0      ((ZC_HDMI_W - ZC_HDMI_CROP_W) / 2u) /* Gorevi: kirpma sol kenari (160) | Birim: piksel */
#define ZC_GRAY_R_Q8    77u   /* Gorevi: gri katsayi R (0.299*256) | Birim: Q8 */
#define ZC_GRAY_G_Q8    150u  /* Gorevi: gri katsayi G (0.587*256) | Birim: Q8 */
#define ZC_GRAY_B_Q8    29u   /* Gorevi: gri katsayi B (0.114*256) | Birim: Q8 */
#define ZC_HDMI_R_OFS   2u    /* Gorevi: pikseldeki R bayt konumu (Digilent dvi2rgb RBG sirasi) */
#define ZC_HDMI_G_OFS   0u    /* Gorevi: G bayt konumu */
#define ZC_HDMI_B_OFS   1u    /* Gorevi: B bayt konumu */

_Static_assert(ZC_HDMI_STRIDE * ZC_HDMI_H <= FRAME_BYTES, "HDMI karesi FRAME_BYTES'a sigmiyor");
_Static_assert(ZC_HDMI_H / ZC_HDMI_DOWN == ZC_IMG_H && ZC_HDMI_H % ZC_HDMI_DOWN == 0u, "dikey olcek orani");
_Static_assert(ZC_HDMI_CROP_W <= ZC_HDMI_W, "kirpma bolgesi kareden genis");

#if ZC_ENABLE_HDMI
#include <string.h>
#include "xparameters.h"
#include "xaxivdma.h"
#include "xil_printf.h"
#include "sleep.h"
#include "zc_cache.h"

#define ZC_HDMI_WAIT_SEC  15u /* Gorevi: ilk HDMI karesi bekleme suresi | Birim: saniye */

static XAxiVdma g_vdma;
static uint32_t g_frame = 0u;
static uint32_t g_park_fail = 0u;   /* Gorevi: park edilemeyen (VDMA durmus) kare sayisi | Birim: adet */

static int hdmi_init(void)
{
    XAxiVdma_Config *cfg;
    XAxiVdma_DmaSetup ws;
    UINTPTR addrs[FRAME_COUNT] = {
        (UINTPTR)FRAME_ADDR(0),
        (UINTPTR)FRAME_ADDR(1),
        (UINTPTR)FRAME_ADDR(2)
    };
    int status;
    int cur0;
    uint32_t sec;
    uint32_t rst_try;

    cfg = XAxiVdma_LookupConfig(XPAR_AXI_VDMA_0_BASEADDR);
    if (cfg == NULL) {
        xil_printf("ZC_HDMI err: LookupConfig failed\r\n");
        return -1;
    }

    status = XAxiVdma_CfgInitialize(&g_vdma, cfg, cfg->BaseAddress);
    if (status != XST_SUCCESS) {
        xil_printf("ZC_HDMI err: CfgInitialize=%d\r\n", status);
        return -1;
    }

    XAxiVdma_Reset(&g_vdma, XAXIVDMA_WRITE);
    for (rst_try = 0u; rst_try < 100000u; rst_try++) {
        if (!XAxiVdma_ResetNotDone(&g_vdma, XAXIVDMA_WRITE)) {
            break;
        }
    }
    if (XAxiVdma_ResetNotDone(&g_vdma, XAXIVDMA_WRITE)) {
        xil_printf("ZC_HDMI err: S2MM reset timeout\r\n");
        return -1;
    }

    memset(&ws, 0, sizeof(ws));
    ws.VertSizeInput       = (int)ZC_HDMI_H;
    ws.HoriSizeInput       = (int)ZC_HDMI_STRIDE;
    ws.Stride              = (int)ZC_HDMI_STRIDE;
    ws.FrameDelay          = 0;
    ws.EnableCircularBuf   = 1;
    ws.EnableSync          = 0;
    ws.PointNum            = 0;
    ws.EnableFrameCounter  = 0;
    ws.FixedFrameStoreAddr = 0u;

    status = XAxiVdma_DmaConfig(&g_vdma, XAXIVDMA_WRITE, &ws);
    if (status != XST_SUCCESS) {
        xil_printf("ZC_HDMI err: DmaConfig=%d\r\n", status);
        return -1;
    }

    status = XAxiVdma_DmaSetBufferAddr(&g_vdma, XAXIVDMA_WRITE, addrs);
    if (status != XST_SUCCESS) {
        xil_printf("ZC_HDMI err: SetBufferAddr=%d\r\n", status);
        return -1;
    }

    XAxiVdma_ClearDmaChannelErrors(&g_vdma, XAXIVDMA_WRITE, XAXIVDMA_SR_ERR_ALL_MASK);

    status = XAxiVdma_DmaStart(&g_vdma, XAXIVDMA_WRITE);
    if (status != XST_SUCCESS) {
        xil_printf("ZC_HDMI err: DmaStart=%d\r\n", status);
        return -1;
    }

    /* Ilk HDMI karesinin DDR'a yazilmasini bekle (CurrFrameStore ilerleyince kilit tamdir) */
    cur0 = XAxiVdma_CurrFrameStore(&g_vdma, XAXIVDMA_WRITE);
    for (sec = 0u; sec < ZC_HDMI_WAIT_SEC * 10u; sec++) {
        int cur = XAxiVdma_CurrFrameStore(&g_vdma, XAXIVDMA_WRITE);
        u32 sr = XAxiVdma_GetStatus(&g_vdma, XAXIVDMA_WRITE);
        if (cur != cur0) {
            xil_printf("ZC_HDMI locked cur=%d sr=0x%08x\r\n", cur, (unsigned int)sr);
            g_frame = 0u;
            return 0;
        }
        if ((sec % 10u) == 0u) {
            xil_printf("ZC_HDMI wait %u/%us cur=%d sr=0x%08x\r\n",
                       (unsigned int)(sec / 10u + 1u),
                       (unsigned int)ZC_HDMI_WAIT_SEC,
                       cur,
                       (unsigned int)sr);
        }
        usleep(100000u);
    }

    xil_printf("ZC_HDMI err: timeout (1280x720@60 HDMI sinyali yok, sr=0x%08x)\r\n",
               (unsigned int)XAxiVdma_GetStatus(&g_vdma, XAXIVDMA_WRITE));
    XAxiVdma_DmaStop(&g_vdma, XAXIVDMA_WRITE);
    return -1;
}

static int hdmi_grab(uint8_t *gray, uint32_t *frame_id)
{
    int cur = XAxiVdma_CurrFrameStore(&g_vdma, XAXIVDMA_WRITE);
    uint32_t idx;
    const uint8_t *src;
    uint32_t x, y, i, j;
    u32 sr = XAxiVdma_GetStatus(&g_vdma, XAXIVDMA_WRITE);

    if ((sr & XAXIVDMA_SR_ERR_ALL_MASK) != 0u) {
        XAxiVdma_ClearDmaChannelErrors(&g_vdma, XAXIVDMA_WRITE, XAXIVDMA_SR_ERR_ALL_MASK);
    }

    if (cur < 0 || (uint32_t)cur >= FRAME_COUNT) {
        cur = 0;
    }
    /* VDMA su an 'cur' tamponuna yaziyor; en son tamamlanan kare (cur - 1) mod FRAME_COUNT.
     * VDMA'yi 'cur'a park et: o kareyi bitirince ayni tampona yazmaya devam eder, 'idx'e dokunmaz.
     * Park edilmezse donusum 1-2 kare suresinden uzun surdugunde VDMA 'idx'in uzerine yazabilir. */
    idx = ((uint32_t)cur + FRAME_COUNT - 1u) % FRAME_COUNT;
    /* 'cur' okunduktan sonra VDMA bir sonraki tampona gecmis olsa bile guvenli: 3 tamponda yazilan
     * (cur veya cur+1) ve park hedefi (cur) hicbir zaman 'idx' olmaz. */
    if (XAxiVdma_StartParking(&g_vdma, cur, XAXIVDMA_WRITE) != XST_SUCCESS) {
        /* Kanal calismiyor (HDMI koptu / DMA hatasi): kare eski veya yirtik olabilir; uyar, yeniden baslat */
        if (g_park_fail++ == 0u)
            xil_printf("ZC_HDMI warn: VDMA calismiyor (sr=0x%08x), yeniden baslatiliyor\r\n", (unsigned int)sr);
        XAxiVdma_ClearDmaChannelErrors(&g_vdma, XAXIVDMA_WRITE, XAXIVDMA_SR_ERR_ALL_MASK);
        (void)XAxiVdma_DmaStart(&g_vdma, XAXIVDMA_WRITE);
    }
    src = (const uint8_t *)(UINTPTR)FRAME_ADDR(idx);

    zc_cache_invalidate(FRAME_ADDR(idx), ZC_HDMI_STRIDE * ZC_HDMI_H); /* PL (VDMA) yazdi */
    for (y = 0u; y < ZC_IMG_H; y++) {
        for (x = 0u; x < ZC_IMG_W; x++) {
            uint32_t acc = 0u;
            for (j = 0u; j < ZC_HDMI_DOWN; j++) {
                for (i = 0u; i < ZC_HDMI_DOWN; i++) {
                    const uint8_t *p = src + (y * ZC_HDMI_DOWN + j) * ZC_HDMI_STRIDE
                                           + (ZC_HDMI_X0 + x * ZC_HDMI_DOWN + i) * ZC_HDMI_BPP;
                    acc += (ZC_GRAY_R_Q8 * p[ZC_HDMI_R_OFS]
                          + ZC_GRAY_G_Q8 * p[ZC_HDMI_G_OFS]
                          + ZC_GRAY_B_Q8 * p[ZC_HDMI_B_OFS]) >> 8;
                }
            }
            gray[y * ZC_IMG_W + x] = (uint8_t)(acc / (ZC_HDMI_DOWN * ZC_HDMI_DOWN));
        }
    }
    XAxiVdma_StopParking(&g_vdma, XAXIVDMA_WRITE);   /* dairesel yazmaya don */
    *frame_id = g_frame++;
    return 0;
}

static void hdmi_close(void)
{
    XAxiVdma_DmaStop(&g_vdma, XAXIVDMA_WRITE);
}
#else
static int hdmi_init(void) { return -1; }
static int hdmi_grab(uint8_t *gray, uint32_t *frame_id) { (void)gray; (void)frame_id; return -1; }
static void hdmi_close(void) {}
#endif

const zc_src_ops_t zc_src_hdmi = { "hdmi", hdmi_init, hdmi_grab, hdmi_close };
