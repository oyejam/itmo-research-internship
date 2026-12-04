/*
 * bench.cpp - replay recorded solver inputs on an emulated Cortex-M and time them.
 *
 * Build-time switches (-D):
 *   BENCH_BASELINE        use mpc.cpp (form H every step); otherwise mpc_fast.cpp
 *   CPU_HZ                core clock the SysTick counter is programmed for
 *   UART_BASE, UART_F7    USART1 address; UART_F7 selects the ISR/TDR register layout
 *   VECTORS_H             header with the recorded inputs
 *   BENCH_WS, BENCH_RHO, BENCH_MARGIN, BENCH_CAP   solver options (fast solver)
 * Output (USART1): one line per step "S k mode iters cycles du0*1e6", then "DONE".
 */
#include <stdint.h>

#ifdef BENCH_BASELINE
#include "mpc.h"
#else
#include "mpc_fast.h"
#endif
#include VECTORS_H

#ifndef CPU_HZ
#define CPU_HZ 72000000u
#endif
#ifndef BENCH_WS
#define BENCH_WS 0
#endif
#ifndef BENCH_RHO
#define BENCH_RHO 0.0f
#endif
#ifndef BENCH_MARGIN
#define BENCH_MARGIN 1.0f
#endif
#ifndef BENCH_CAP
#define BENCH_CAP 0
#endif

#define SYST_CSR (*(volatile uint32_t *)0xE000E010)
#define SYST_RVR (*(volatile uint32_t *)0xE000E014)
#define SYST_CVR (*(volatile uint32_t *)0xE000E018)

static volatile uint32_t g_ms;
extern "C" void SysTick_Handler(void) { ++g_ms; }

static uint64_t cycles(void) {
    uint32_t a, b, c;
    do { a = g_ms; c = SYST_CVR; b = g_ms; } while (a != b);
    return (uint64_t)a * (SYST_RVR + 1u) + (SYST_RVR - c);
}

static void putc_(char c) {
#ifdef UART_F7
    *(volatile uint32_t *)(UART_BASE + 0x28) = (uint32_t)c;
#else
    *(volatile uint32_t *)(UART_BASE + 0x04) = (uint32_t)c;
#endif
}
static void puts_(const char *s) { while (*s) putc_(*s++); }
static void putu(uint64_t v) {
    char b[24]; int n = 0;
    if (v == 0) b[n++] = '0';
    while (v) { b[n++] = (char)('0' + (int)(v % 10)); v /= 10; }
    while (n) putc_(b[--n]);
}
static void puti(int32_t v) { if (v < 0) { putc_('-'); putu((uint64_t)(-(int64_t)v)); } else putu((uint64_t)v); }

int main(void) {
#ifdef UART_F7
    *(volatile uint32_t *)(UART_BASE + 0x00) = 0x9;      /* UE | TE */
#else
    *(volatile uint32_t *)(UART_BASE + 0x0C) = 0x2008;   /* UE | TE */
#endif
    SYST_RVR = CPU_HZ / 1000u - 1u;
    SYST_CVR = 0;
    SYST_CSR = 7;

#ifdef BENCH_BASELINE
    mpc_reset();
#else
    mpcf_reset();
    mpcf_configure(BENCH_WS, 1.0f, 1, 0.97f);
    mpcf_configure_constraints(BENCH_RHO, BENCH_MARGIN, 12);
#endif
    for (int k = 0; k < VEC_K; ++k) {
        float du[4];
        const uint64_t t0 = cycles();
#ifdef BENCH_BASELINE
        const int it = mpc_condensed_step(VEC_X[k], VEC_U[k], VEC_REF[k], VEC_MODE[k], VEC_DECK[k], du, 600);
#elif defined(BENCH_NET)
        const int it = mpcf_step_net(VEC_X[k], VEC_U[k], VEC_REF[k], VEC_MODE[k], VEC_DECK[k], du, BENCH_CAP);
#else
        const int it = mpcf_step(VEC_X[k], VEC_U[k], VEC_REF[k], VEC_MODE[k], VEC_DECK[k], du, BENCH_CAP);
#endif
        const uint64_t t1 = cycles();
        puts_("S "); putu((uint64_t)k); putc_(' '); puti(VEC_MODE[k]); putc_(' '); puti(it);
        putc_(' '); putu(t1 - t0); putc_(' '); puti((int32_t)(du[0] * 1.0e6f)); putc_('\n');
    }
    SYST_CSR = 0;
    puts_("DONE\n");
    for (;;) { __asm volatile("wfi"); }
}
