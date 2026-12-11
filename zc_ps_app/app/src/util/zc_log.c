/* zc_ps_app/app/src/util/zc_log.c */
#include "xil_printf.h"
#include "model_format.h"
#include "zc_log.h"
#include "zc_prof.h"

static const char *const k_names[ZC_PROF_SLOTS] = {      /* Gorevi: katman/profil adlari | Bagimlilik: zc_quant/fmt.py LAYER_NAMES, bench_uart.py */
    "L1", "L2", "L3", "L4", "M1", "M2", "M3", "M4", "S1", "S2", "S3", "S4", "F", "GRAB", "FRAME"};

const char *zc_layer_name(uint32_t idx) { return idx < ZC_PROF_SLOTS ? k_names[idx] : "?"; }

void zc_log_crc(uint32_t img, uint32_t layer, uint32_t crc)
{
    xil_printf("%s %d %s %08x\r\n", ZC_LOG_TAG_CRC, (int)img, zc_layer_name(layer), (unsigned)crc);
}

void zc_log_count(uint32_t img, float count)
{
    int milli = (int)(count * ZC_COUNT_MILLI + (count >= 0.0f ? 0.5f : -0.5f));   /* Gorevi: yuvarlanmis milikisi */
    xil_printf("%s %d %d\r\n", ZC_LOG_TAG_CNT, (int)img, milli);
}

void zc_log_prof(uint32_t idx, uint32_t us) { xil_printf("%s %s %d\r\n", ZC_LOG_TAG_PROF, zc_layer_name(idx), (int)us); }

void zc_log_err(const char *where, int code) { xil_printf("%s %s %d\r\n", ZC_LOG_TAG_ERR, where, code); }
