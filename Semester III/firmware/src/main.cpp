/*
 * main.cpp - STM32F103ZET6 (ALIENTEK "Elite") PIL firmware.
 *
 * Processor-in-the-loop target: the laptop simulates the UAV+USV plant and
 * streams the current state over USB-serial (CH340 on USART1, PA9/PA10). This
 * firmware runs the SAME condensed MPC C++ (../../cpp/src/mpc.cpp) that was
 * validated in SIL, times the solve with the Cortex-M3 DWT cycle counter, and
 * returns the input increment. Nothing UAV-specific is hard-coded here - it is a
 * thin transport around mpc_condensed_step().
 *
 * Framework: Arduino (STM32duino). `Serial` maps to USART1 on this board, which
 * is the CH340 USB port used for both flashing and this link.
 *
 * Protocol: see tests/pil_protocol.py (fixed-length little-endian frames).
 */
#include <Arduino.h>

extern "C" {
#include "mpc.h"
}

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

/* Wait for the 2-byte request magic. */
static void wait_magic() {
    uint8_t b;
    for (;;) {
        read_exact(&b, 1);
        if (b != REQ_MAGIC0) continue;
        read_exact(&b, 1);
        if (b == REQ_MAGIC1) return;
    }
}

void setup() {
    Serial.begin(460800);
    Serial.setTimeout(1000);
    pil_dwt_init();
    Serial.write((const uint8_t *)"PIL1\r\n", 6);   /* boot banner (diagnostic) */
}

void loop() {
    wait_magic();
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
    int iters = mpc_condensed_step(x, uPrev, ref, mode, deck, du, 0);
    uint32_t cycles = *DWT_CYCCNT - t0;

    /* build response */
    respbuf[0] = RESP_MAGIC0; respbuf[1] = RESP_MAGIC1;
    memcpy(respbuf + 2, du, 4 * MPC_NU);
    memcpy(respbuf + 2 + 4 * MPC_NU, &cycles, 4);
    memcpy(respbuf + 2 + 4 * MPC_NU + 4, &iters, 4);
    respbuf[2 + RESP_PAYLOAD] = xorsum(respbuf + 2, RESP_PAYLOAD);
    Serial.write(respbuf, sizeof(respbuf));
}
