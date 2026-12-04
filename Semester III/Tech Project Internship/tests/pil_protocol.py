"""
pil_protocol.py - binary framing shared by the PIL host and the STM32 firmware.

Little-endian, fixed-length frames (both sides know EMBED_N, so no length field).

Request  (host -> board):
    magic 0xAA 0x55
    int32   mode
    float32 deckDistance
    float32 x[12]
    float32 uPrev[4]
    float32 ref[NREF]         (NREF = EMBED_N*12)
    uint8   checksum          (XOR of all payload bytes)

Response (board -> host):
    magic 0xAA 0x56
    float32 du[4]
    uint32  cycles            (DWT cycle count of the solve)
    int32   iters             (active-set iterations used)
    uint8   checksum
"""
import struct

EMBED_N = 14                     # MUST match oracle/export_cpp_constants.EMBED_N
NX, NU, NREF = 12, 4, EMBED_N * 12
CPU_HZ = 72_000_000              # STM32F103 core clock (for cycles -> microseconds)

REQ_MAGIC = b"\xAA\x55"
RESP_MAGIC = b"\xAA\x56"

_REQ_FMT = "<i f %df %df %df" % (NX, NU, NREF)
_REQ_PAYLOAD = struct.calcsize(_REQ_FMT)
_RESP_FMT = "<%df I i" % NU
_RESP_PAYLOAD = struct.calcsize(_RESP_FMT)

REQ_LEN = 2 + _REQ_PAYLOAD + 1
RESP_LEN = 2 + _RESP_PAYLOAD + 1


def _xor(b):
    c = 0
    for x in b:
        c ^= x
    return c & 0xFF


def pack_request(mode, deck, x, uPrev, ref):
    payload = struct.pack(_REQ_FMT, int(mode), float(deck),
                          *[float(v) for v in x],
                          *[float(v) for v in uPrev],
                          *[float(v) for v in ref])
    return REQ_MAGIC + payload + bytes([_xor(payload)])


def unpack_request(payload):
    vals = struct.unpack(_REQ_FMT, payload)
    mode = vals[0]; deck = vals[1]
    x = list(vals[2:2 + NX])
    uPrev = list(vals[2 + NX:2 + NX + NU])
    ref = list(vals[2 + NX + NU:2 + NX + NU + NREF])
    return mode, deck, x, uPrev, ref


def pack_response(du, cycles, iters):
    payload = struct.pack(_RESP_FMT, *[float(v) for v in du],
                          int(cycles) & 0xFFFFFFFF, int(iters))
    return RESP_MAGIC + payload + bytes([_xor(payload)])


CTRL_MAGIC = b"\xAA\x57"          # host to board: control frame
ACK_MAGIC = b"\xAA\x58"           # board to host: 0xAA 0x58 0x01 (3 bytes)
CTRL_RESET = 1                    # cmd 1: reset solver state, set warm start (a) and factor reuse (b)


def pack_control(cmd, a=0, b=0):
    body = struct.pack("<iii", int(cmd), int(a), int(b))
    return CTRL_MAGIC + body + bytes([_xor(body)])


DAQP_REQ_MAGIC = b"\xAA\x59"      # host to board: QP for the DAQP comparison firmware
DAQP_RESP_MAGIC = b"\xAA\x5A"
NV = EMBED_N * NU                  # decision variables of the condensed QP (56)
_DAQP_RESP_FMT = "<%df I I i i" % NU
DAQP_RESP_LEN = 2 + struct.calcsize(_DAQP_RESP_FMT) + 1


def pack_daqp_request(duMax, f, H):
    """duMax, f[NV], H[NV,NV] (only the lower triangle is sent, packed by rows), all float32."""
    parts = [struct.pack("<f", float(duMax)), struct.pack("<%df" % NV, *[float(v) for v in f])]
    for i in range(NV):
        parts.append(struct.pack("<%df" % (i + 1), *[float(v) for v in H[i, :i + 1]]))
    payload = b"".join(parts)
    return DAQP_REQ_MAGIC + payload + bytes([_xor(payload)])


def pack_daqp_response(z, setup, solve, iters, flag):
    payload = struct.pack(_DAQP_RESP_FMT, *[float(v) for v in z[:NU]], int(setup) & 0xFFFFFFFF,
                          int(solve) & 0xFFFFFFFF, int(iters), int(flag))
    return DAQP_RESP_MAGIC + payload + bytes([_xor(payload)])


def unpack_daqp_response(payload):
    v = struct.unpack(_DAQP_RESP_FMT, payload)
    return list(v[:NU]), v[NU], v[NU + 1], v[NU + 2], v[NU + 3]   # du, setup, solve, iters, flag


def unpack_response(payload):
    vals = struct.unpack(_RESP_FMT, payload)
    du = list(vals[:NU]); cycles = vals[NU]; iters = vals[NU + 1]
    return du, cycles, iters
