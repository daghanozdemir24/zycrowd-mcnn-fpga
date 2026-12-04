/* =============================================================================
 * zc_ps_app/app/src/hal/zc_irq.h -- GIC (XScuGic) ve conv_engine kesmesi (Faz 6)
 * IRQ_F2P[0] -> GIC SPI ID 61 (UG585: PL-PS kesmeleri 61..68). Tetik: seviye-yuksek
 * (HLS kesmesi InterruptClear'a kadar yuksek kalir).
 * ===========================================================================*/
#ifndef ZC_IRQ_H
#define ZC_IRQ_H

#include <stdint.h>

#define ZC_CONV_IRQ_ID      61u    /* Gorevi: conv_engine kesme ID'si (XPS_FPGA0_INT_ID) | Birim: GIC ID | Bagimlilik: bd_zycrowd.tcl IRQ_F2P[0] */
#define ZC_IRQ_PRIORITY     0xA0u  /* Gorevi: GIC onceligi (dusuk deger = yuksek oncelik, 8'in kati) | Birim: 0..0xF8 */
#define ZC_IRQ_TRIG_LEVEL_H 0x1u   /* Gorevi: seviye-yuksek tetik kodu (XScuGic_SetPriorityTriggerType) | Birim: kod */

extern volatile uint32_t zc_irq_conv_done;  /* Gorevi: ISR'in kurdugu "katman bitti" bayragi | Bagimlilik: hal/zc_conv_drv.c */

/* Gorevi: GIC'i kurar, ID 61'i baglar ve etkinlestirir. Donus: 0 = basari. */
int zc_irq_init(void);

#endif /* ZC_IRQ_H */
