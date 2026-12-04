/*
 * main_daqp.cpp - STM32F103ZET6 firmware that solves the controller's QP with DAQP.
 *
 * Comparison firmware (not part of the controller): the host forms the condensed QP
 * (H, f) of every step exactly as for the other solvers and sends it; the board runs the
 * DAQP active-set solver on it and returns the first move together with the cycle counts
 * of the two phases (setup = factorisation of H, solve = active-set iterations).
 *
 * Frames (little endian)
 *   host to board  0xAA 0x59, float duMax, float f[56], float H[1596] (lower triangle packed
 *                  by rows), XOR checksum of everything after the magic
 *   board to host  0xAA 0x5A, float du[4], uint32 setup_cycles, uint32 solve_cycles,
 *                  int32 iterations, int32 exit flag, XOR checksum
 *
 * H is expanded into the solver's dense matrix as the rows arrive, so only one row is
 * buffered. DAQP is built in double precision (DAQP_SINGLE_PRECISION unset) unless the
 * environment says otherwise.
 */
#include <Arduino.h>

extern "C" {
#include "daqp_wrap.h"
}

static const uint8_t M0 = 0xAA, REQ1 = 0x59, RESP1 = 0x5A;

static volatile uint32_t *const DWT_CYCCNT = (uint32_t *)0xE0001004;
static volatile uint32_t *const DWT_CTRL   = (uint32_t *)0xE0001000;
static volatile uint32_t *const DEMCR      = (uint32_t *)0xE000EDFC;

static unsigned dwt_now() { return *DWT_CYCCNT; }

static void read_exact(uint8_t *dst, int n) {
    int got = 0;
    while (got < n) {
        int r = Serial.readBytes((char *)(dst + got), n - got);
        if (r > 0) got += r;
    }
}

static uint8_t g_chk;
static void read_sum(uint8_t *dst, int n) {
    read_exact(dst, n);
    for (int i = 0; i < n; ++i) g_chk ^= dst[i];
}

void setup() {
    Serial.begin(460800);
    Serial.setTimeout(1000);
    *DEMCR |= (1u << 24);
    *DWT_CYCCNT = 0;
    *DWT_CTRL |= 1u;
    daqp_wrap_clock = dwt_now;
    daqp_wrap_configure(0, 0, 0, 0, 5000);
    Serial.write((const uint8_t *)"DAQP\r\n", 6);
}

void loop() {
    uint8_t b;
    read_exact(&b, 1);
    if (b != M0) return;
    read_exact(&b, 1);
    if (b != REQ1) return;

    g_chk = 0;
    float duMax, f[DW_N], row[DW_N];
    read_sum((uint8_t *)&duMax, 4);
    read_sum((uint8_t *)f, 4 * DW_N);
    for (int i = 0; i < DW_N; ++i) {
        read_sum((uint8_t *)row, 4 * (i + 1));
        daqp_wrap_load_row(i, row);
    }
    uint8_t chk;
    read_exact(&chk, 1);
    if (chk != g_chk) return;                        /* drop a corrupt frame */
    daqp_wrap_load_f(f);

    float z[DW_N];
    int iters = 0;
    int flag = daqp_wrap_solve_loaded(duMax, z, &iters);

    uint8_t out[2 + 16 + 4 + 4 + 4 + 4 + 1];
    uint32_t su = daqp_wrap_setup_ticks, so = daqp_wrap_solve_ticks;
    int32_t it = iters, fl = flag;
    out[0] = M0; out[1] = RESP1;
    memcpy(out + 2, z, 16);
    memcpy(out + 18, &su, 4);
    memcpy(out + 22, &so, 4);
    memcpy(out + 26, &it, 4);
    memcpy(out + 30, &fl, 4);
    uint8_t c = 0;
    for (int i = 2; i < 34; ++i) c ^= out[i];
    out[34] = c;
    Serial.write(out, sizeof(out));
}
