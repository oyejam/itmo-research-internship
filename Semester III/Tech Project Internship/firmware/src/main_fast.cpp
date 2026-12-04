/*
 * main_fast.cpp - STM32F103ZET6 (ALIENTEK "Elite") PIL firmware for the structured
 * solver (cpp/src/mpc_fast.cpp).
 *
 * Same transport and frame format as main.cpp, so tests/pil_host.py drives it
 * unchanged. The solver options are fixed at build time (see platformio.ini):
 *   FAST_WS      warm start: 0 previous, 1 shifted
 *   FAST_RHO     state-constraint penalty weight (0 = unconstrained solver)
 *   FAST_MARGIN  constraint back-off factor
 *   FAST_CAP     inner-iteration budget per step (0 = no limit)
 * The learned warm start (-DMPCF_NET with an exported mpc_net.h) is optional.
 *
 * Framework: Arduino (STM32duino). `Serial` maps to USART1 on this board, which
 * is the CH340 USB port used for both flashing and this link.
 *
 * Protocol: see tests/pil_protocol.py (fixed-length little-endian frames).
 */
#include <Arduino.h>

extern "C" {
#include "mpc_fast.h"
}

#ifndef FAST_WS
#define FAST_WS 1
#endif
#ifndef FAST_RHO
#define FAST_RHO 0.0f
#endif
#ifndef FAST_MARGIN
#define FAST_MARGIN 1.0f
#endif
#ifndef FAST_CAP
#define FAST_CAP 0
#endif

/* `Serial` is bound to USART1 (PA9=TX, PA10=RX) - the CH340 USB_232 port - and
 * native USB is disabled, via build flags in platformio.ini. */

/* ---- protocol (mirror of tests/pil_protocol.py) ------------------------- */
static const uint8_t REQ_MAGIC0 = 0xAA, REQ_MAGIC1 = 0x55;
static const uint8_t RESP_MAGIC0 = 0xAA, RESP_MAGIC1 = 0x56;

/* request payload: int32 mode, float deck, float x[12], uPrev[4], ref[NREF] */
static const int REQ_PAYLOAD = 4 + 4 + 4 * MPC_NX + 4 * MPC_NU + 4 * MPC_NREF;
/* response payload: float du[4], uint32 cycles, int32 iters */
static const int RESP_PAYLOAD = 4 * MPC_NU + 4 + 4;

static uint8_t reqbuf[REQ_PAYLOAD];
static uint8_t respbuf[2 + RESP_PAYLOAD + 1];

/* ---- DWT cycle counter (Cortex-M3) ------------------------------------- */
static volatile uint32_t *const DWT_CYCCNT = (uint32_t *)0xE0001004;
static volatile uint32_t *const DWT_CTRL   = (uint32_t *)0xE0001000;
static volatile uint32_t *const DEMCR      = (uint32_t *)0xE000EDFC;

static void pil_dwt_init() {   /* named to avoid the framework's dwt_init() */
    *DEMCR |= (1u << 24);      /* TRCENA */
    *DWT_CYCCNT = 0;
    *DWT_CTRL |= 1u;           /* enable CYCCNT */
}

static uint8_t xorsum(const uint8_t *b, int n) {
    uint8_t c = 0;
    for (int i = 0; i < n; ++i) c ^= b[i];
    return c;
}

/* Blocking read of exactly n bytes. */
static void read_exact(uint8_t *dst, int n) {
    int got = 0;
    while (got < n) {
        int r = Serial.readBytes((char *)(dst + got), n - got);
        if (r > 0) got += r;
    }
}

/* Wait for a frame magic; returns the second magic byte (0x55 request, 0x57 control). */
static const uint8_t CTRL_MAGIC1 = 0x57;
static const uint8_t ACK_MAGIC1 = 0x58;
static uint8_t wait_magic() {
    uint8_t b;
    for (;;) {
        read_exact(&b, 1);
        if (b != REQ_MAGIC0) continue;
        read_exact(&b, 1);
        if (b == REQ_MAGIC1 || b == CTRL_MAGIC1) return b;
    }
}

/* Control frame (host to board): 0xAA 0x57, int32 cmd, int32 a, int32 b, XOR checksum.
 *   cmd 1: reset the solver state and set the warm start (a: 0 previous, 1 shifted) and the
 *          factor reuse (b: 0 off, 1 on). Used to start every landing from the same state and
 *          to run the solver ablations without reflashing.
 * The board answers 0xAA 0x58 0x01. A board running the older firmware ignores the frame. */
static void handle_control() {
    uint8_t body[12];
    read_exact(body, 12);
    uint8_t chk; read_exact(&chk, 1);
    if (chk != xorsum(body, 12)) return;
    int32_t cmd, a, b;
    memcpy(&cmd, body, 4); memcpy(&a, body + 4, 4); memcpy(&b, body + 8, 4);
    if (cmd == 1) {
        mpcf_reset();
        mpcf_configure(a, 1.0f, b, 0.97f);
        mpcf_configure_constraints(FAST_RHO, FAST_MARGIN, 12);
        const uint8_t ack[3] = { RESP_MAGIC0, ACK_MAGIC1, 0x01 };
        Serial.write(ack, 3);
    }
}

void setup() {
    Serial.begin(460800);
    Serial.setTimeout(1000);
    pil_dwt_init();
    mpcf_reset();
    mpcf_configure(FAST_WS, 1.0f, 1, 0.97f);
    mpcf_configure_constraints(FAST_RHO, FAST_MARGIN, 12);
    Serial.write((const uint8_t *)"PIL2\r\n", 6);   /* boot banner (diagnostic) */
}

void loop() {
    if (wait_magic() == CTRL_MAGIC1) { handle_control(); return; }
    read_exact(reqbuf, REQ_PAYLOAD);
    uint8_t chk; read_exact(&chk, 1);
    if (chk != xorsum(reqbuf, REQ_PAYLOAD)) return;   /* drop corrupt frame */

    /* parse (little-endian; STM32 and x86 are both little-endian) */
    int32_t mode; memcpy(&mode, reqbuf + 0, 4);
    float deck;   memcpy(&deck, reqbuf + 4, 4);
    const float *x     = (const float *)(reqbuf + 8);
    const float *uPrev = (const float *)(reqbuf + 8 + 4 * MPC_NX);
    const float *ref   = (const float *)(reqbuf + 8 + 4 * MPC_NX + 4 * MPC_NU);

    float du[MPC_NU];
    uint32_t t0 = *DWT_CYCCNT;
#ifdef MPCF_NET
    int iters = mpcf_step_net(x, uPrev, ref, mode, deck, du, FAST_CAP);
#else
    int iters = mpcf_step(x, uPrev, ref, mode, deck, du, FAST_CAP);
#endif
    uint32_t cycles = *DWT_CYCCNT - t0;

    /* build response */
    respbuf[0] = RESP_MAGIC0; respbuf[1] = RESP_MAGIC1;
    memcpy(respbuf + 2, du, 4 * MPC_NU);
    memcpy(respbuf + 2 + 4 * MPC_NU, &cycles, 4);
    memcpy(respbuf + 2 + 4 * MPC_NU + 4, &iters, 4);
    respbuf[2 + RESP_PAYLOAD] = xorsum(respbuf + 2, RESP_PAYLOAD);
    Serial.write(respbuf, sizeof(respbuf));
}
