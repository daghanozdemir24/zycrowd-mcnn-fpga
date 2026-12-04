/* =============================================================================
 * zc_ps_app/app/src/hal/zc_conv_drv.h -- conv_engine HLS IP surucusu sarmalayicisi (SDT, 2024.1)
 * HLS'in urettigi surucu: xconv_engine.h (XConv_engine_*). SDT akisinda
 * XConv_engine_LookupConfig(UINTPTR BaseAddress) kullanilir; DEVICE_ID yoktur.
 * ===========================================================================*/
#ifndef ZC_CONV_DRV_H
#define ZC_CONV_DRV_H

#include <stdint.h>
#include "xparameters.h"
#include "model_format.h"

/* Gorevi: s_axi_control taban adresi (Vivado Address Editor 0x4000_0000).
 * Makro adi platform derlemesinden sonra xparameters.h icinde "grep BASEADDR" ile teyit edilir. */
#if defined(XPAR_CONV_ENGINE_0_BASEADDR)
#define ZC_CONV_BASEADDR  XPAR_CONV_ENGINE_0_BASEADDR
#elif defined(XPAR_XCONV_ENGINE_0_BASEADDR)
#define ZC_CONV_BASEADDR  XPAR_XCONV_ENGINE_0_BASEADDR
#else
#error "conv_engine BASEADDR makrosu bulunamadi: xparameters.h icinde grep BASEADDR yapin ve buraya ekleyin"
#endif

#define ZC_CONV_TIMEOUT_US   200000u  /* Gorevi: tek katman icin en uzun bekleme (L2 ~19 ms @100 MHz) | Birim: us */
#define ZC_CONV_AP_DONE_MASK 0x1u     /* Gorevi: HLS kesme maskesi (bit0 = ap_done) | Birim: bit | Bagimlilik: hal/zc_irq.c */

/* Gorevi: surucuyu baslatir. Donus: 0 = basari, <0 hata. */
int  zc_conv_init(void);
/* Gorevi: bir katmanin yazmaclarini doldurur ve ap_start verir (beklemez). Adresler 32-bit, 64 B hizali. */
void zc_conv_start(const zc_layer_desc_t *d, uint32_t in_addr, uint32_t w_addr, uint32_t q_addr, uint32_t out_addr);
/* Gorevi: ap_done'u yoklar (use_irq=1 ise kesme bayragini bekler). Donus: 0 = bitti, -1 = zaman asimi. */
int  zc_conv_wait(int use_irq, uint32_t timeout_us);
/* Gorevi: kesme kaynagini etkinlestirir (Faz 6). */
void zc_conv_enable_irq(void);
/* Gorevi: ISR icinden kesme bayragini temizler. */
void zc_conv_clear_irq(void);

#endif /* ZC_CONV_DRV_H */
