/* Minimal Cortex-M start-up shared by the emulation benchmarks. */
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

extern uint32_t _sidata, _sdata, _edata, _sbss, _ebss, _estack;
extern int main(void);
extern void __libc_init_array(void);

void Reset_Handler(void) {
    uint32_t *src = &_sidata;
    uint32_t *dst = &_sdata;
    while (dst < &_edata) *dst++ = *src++;
    for (dst = &_sbss; dst < &_ebss;) *dst++ = 0;
#if defined(__ARM_FP)
    *(volatile uint32_t *)0xE000ED88 |= (0xFu << 20);   /* CPACR: enable CP10/CP11 */
    __asm volatile("dsb\n isb");
#endif
    __libc_init_array();
    main();
    for (;;) {}
}

void _init(void) {}
void _fini(void) {}
void Default_Handler(void) { for (;;) {} }
void SysTick_Handler(void);

__attribute__((section(".isr_vector"), used))
void (*const vector_table[16])(void) = {
    (void (*)(void))(&_estack),
    Reset_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    0, 0, 0, 0,
    Default_Handler, Default_Handler,
    0,
    Default_Handler,
    SysTick_Handler,
};

#ifdef __cplusplus
}
#endif
