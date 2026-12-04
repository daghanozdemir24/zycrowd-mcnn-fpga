/* zc_ps_app/app/src/hal/zc_irq.c -- XScuGic kurulumu (SDT: LookupConfig(BaseAddress)) */
#include <stddef.h>
#include "xparameters.h"
#include "xscugic.h"
#include "xil_exception.h"
#include "zc_irq.h"
#include "zc_conv_drv.h"

/* Gorevi: GIC dagitici taban adresi; SDT makro adi xparameters.h icinde teyit edilir. */
#if defined(XPAR_XSCUGIC_0_BASEADDR)
#define ZC_GIC_BASEADDR XPAR_XSCUGIC_0_BASEADDR
#elif defined(XPAR_SCUGIC_0_DIST_BASEADDR)
#define ZC_GIC_BASEADDR XPAR_SCUGIC_0_DIST_BASEADDR
#else
#error "GIC BASEADDR makrosu bulunamadi: xparameters.h icinde grep SCUGIC yapin"
#endif

volatile uint32_t zc_irq_conv_done = 0u;   /* Gorevi: ISR bayragi */
static XScuGic g_gic;                      /* Gorevi: GIC surucu ornegi */

static void conv_isr(void *ref)
{
    (void)ref;
    zc_conv_clear_irq();
    zc_irq_conv_done = 1u;
}

int zc_irq_init(void)
{
    XScuGic_Config *cfg = XScuGic_LookupConfig(ZC_GIC_BASEADDR);
    if (cfg == NULL) return -1;
    if (XScuGic_CfgInitialize(&g_gic, cfg, cfg->CpuBaseAddress) != XST_SUCCESS) return -2;
    Xil_ExceptionRegisterHandler(XIL_EXCEPTION_ID_INT, (Xil_ExceptionHandler)XScuGic_InterruptHandler, &g_gic);
    if (XScuGic_Connect(&g_gic, ZC_CONV_IRQ_ID, (Xil_InterruptHandler)conv_isr, NULL) != XST_SUCCESS) return -3;
    XScuGic_SetPriorityTriggerType(&g_gic, ZC_CONV_IRQ_ID, ZC_IRQ_PRIORITY, ZC_IRQ_TRIG_LEVEL_H);
    XScuGic_Enable(&g_gic, ZC_CONV_IRQ_ID);
    Xil_ExceptionEnable();
    zc_conv_enable_irq();
    return 0;
}
