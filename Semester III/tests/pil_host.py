"""
pil_host.py - processor-in-the-loop host.

Runs the UAV+USV plant, state machine and reference generator on the laptop, and
delegates the MPC solve to the STM32 over USB-serial each step (protocol in
pil_protocol.py). Collects landing metrics and per-step solve time measured on
the board (DWT cycles -> microseconds).

Modes:
  --port /dev/tty.usbserial-XXXX   talk to the real board (M2 steps 2-3)
  --loopback                       spin up an in-process FAKE board (the ctypes
                                   C++ lib over a pty) to validate host+protocol
                                   WITHOUT hardware. Timing is N/A in loopback.

Run now (no board):
    python tests/pil_host.py --loopback
On the board later:
    python tests/pil_host.py --port /dev/tty.usbserial-XXXX
"""
import argparse
import ctypes
import os
import sys
import threading
import time

import numpy as np
import scipy.io as sio

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "oracle"))
import mpc_oracle as O
import pil_protocol as P

REPO = os.path.abspath(os.path.join(HERE, "..", "..", "Semester II"))


# ---------------------------------------------------------------------------
# Fake board (loopback): the compiled C++ lib answering the same protocol.
# ---------------------------------------------------------------------------
def _load_lib():
    for name in ("libmpc.dylib", "libmpc.so"):
        cand = os.path.join(HERE, "..", "cpp", "build", name)
        if os.path.exists(cand):
            lib = ctypes.CDLL(cand)
            fp = ctypes.POINTER(ctypes.c_float)
            lib.mpc_condensed_step.restype = ctypes.c_int
            lib.mpc_condensed_step.argtypes = [fp, fp, fp, ctypes.c_int,
                                               ctypes.c_float, fp, ctypes.c_int]
            return lib
    sys.exit("build the C++ first: cd cpp && cmake -S . -B build && cmake --build build")


def _read_exact(fd, n):
    buf = b""
    while len(buf) < n:
        chunk = os.read(fd, n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def fake_board_loop(master_fd, lib, stop):
    """Emulate the firmware: read requests, call the C++ MPC, reply."""
    fp = ctypes.POINTER(ctypes.c_float)
    while not stop.is_set():
        # sync to magic
        b = _read_exact(master_fd, 1)
        if b is None:
            return
        if b[0] != P.REQ_MAGIC[0]:
            continue
        b = _read_exact(master_fd, 1)
        if b is None or b[0] != P.REQ_MAGIC[1]:
            continue
        payload = _read_exact(master_fd, P._REQ_PAYLOAD)
        chk = _read_exact(master_fd, 1)
        if payload is None or chk is None:
            return
        mode, deck, x, uPrev, ref = P.unpack_request(payload)
        xf = np.ascontiguousarray(x, np.float32)
        uf = np.ascontiguousarray(uPrev, np.float32)
        rf = np.ascontiguousarray(ref, np.float32)
        du = np.zeros(4, np.float32)
        iters = lib.mpc_condensed_step(xf.ctypes.data_as(fp), uf.ctypes.data_as(fp),
                                       rf.ctypes.data_as(fp), mode,
                                       ctypes.c_float(deck), du.ctypes.data_as(fp), 0)
        os.write(master_fd, P.pack_response(du.astype(float), 0, iters))  # cycles=0 (loopback)


# ---------------------------------------------------------------------------
# Closed-loop plant driving the board over `ser` (a pyserial-like object).
# ---------------------------------------------------------------------------
def _ser_read_exact(ser, n):
    buf = b""
    while len(buf) < n:
        chunk = ser.read(n - len(buf))
        if not chunk:
            raise TimeoutError("serial read timeout")
        buf += chunk
    return buf


def _ser_write_chunked(ser, data, chunk=32, pause=0.001):
    """Send in small paced chunks so the STM32's small UART RX ring never
    overflows (its default is 64 bytes; our request is ~747)."""
    for i in range(0, len(data), chunk):
        ser.write(data[i:i + chunk]); ser.flush()
        time.sleep(pause)


def run_plant(ser, trial=1):
    p = O.default_params(); p["mpc"]["N"] = P.EMBED_N
    model = O.build_model(p); pred = O.build_prediction(model, p)
    x0 = np.atleast_2d(sio.loadmat(os.path.join(REPO, "results",
         "single_trial_result.mat"), squeeze_me=True,
         struct_as_record=False)["result"].log.x).astype(float)[0].copy()

    MODE = {"GET_ALTITUDE": 0, "APPROACH": 1, "TRACKING": 2, "TRACKING_STABLE": 3,
            "DESCENT": 4, "FLARE": 5, "LANDED": 6}
    nu = 4; hover = model["hoverInput"]; uPrev = np.zeros(nu); x = x0.copy()
    sm = O.StateMachine(p)
    umin = (p["uav"]["minOmegaSq"] - 1) * np.ones(nu)
    umax = (p["uav"]["maxOmegaSq"] - 1) * np.ones(nu)
    lg = {k: [] for k in ("t", "x", "usv", "mode")}
    cycles_list, iters_list = [], []

    for step in range(p["sim"]["maxSteps"]):
        t = step * p["sim"]["dt"]
        usv = O.gerstner_usv(t, p, trial); mode = sm.update(t, x, usv)
        dd = x[2] - usv["position"][2]
        lg["t"].append(t); lg["x"].append(x.copy())
        lg["usv"].append(usv["fullState"].copy()); lg["mode"].append(mode)
        if mode == "LANDED":
            break
        ref = O.reference_trajectory(x, O.usv_prediction(t, p, trial), mode, p).reshape(-1)

        _ser_write_chunked(ser, P.pack_request(MODE[mode], dd, x, uPrev, ref))
        frame = _ser_read_exact(ser, P.RESP_LEN)
        if frame[:2] != P.RESP_MAGIC:
            raise IOError("bad response magic")
        du, cycles, iters = P.unpack_response(frame[2:2 + P._RESP_PAYLOAD])
        cycles_list.append(cycles); iters_list.append(iters)
        if step % 25 == 0:
            print(f"    step {step:3d} mode={mode:14s} "
                  f"solve={cycles/P.CPU_HZ*1e3:7.1f} ms  iters={iters}", flush=True)

        uPrev = np.clip(uPrev + np.array(du), umin, umax)
        x = model["A"] @ x + model["B"] @ uPrev
        x[5] = (x[5] + np.pi) % (2 * np.pi) - np.pi

    for k in lg:
        lg[k] = np.array(lg[k]) if k != "mode" else lg[k]
    return lg, np.array(cycles_list), np.array(iters_list)


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--port", help="serial device of the real board")
    g.add_argument("--loopback", action="store_true",
                   help="in-process fake board (no hardware) to test host+protocol")
    ap.add_argument("--baud", type=int, default=460800)
    ap.add_argument("--timeout", type=float, default=120.0,
                    help="seconds to wait for the board to answer one step (the constrained solver can need tens of seconds)")
    args = ap.parse_args()

    import serial

    stop = threading.Event(); thread = None
    if args.loopback:
        import tty
        master_fd, slave_fd = os.openpty()
        tty.setraw(master_fd); tty.setraw(slave_fd)
        lib = _load_lib()
        thread = threading.Thread(target=fake_board_loop,
                                  args=(master_fd, lib, stop), daemon=True)
        thread.start()
        ser = serial.Serial(os.ttyname(slave_fd), timeout=5)
        where = "LOOPBACK (in-process C++ fake board)"
    else:
        # Keep DTR/RTS de-asserted: on ALIENTEK's one-key-download circuit they
        # are wired to RESET/BOOT0, so the default asserted state would hold the
        # chip in reset (or in the bootloader) and it would never answer.
        ser = serial.Serial()
        ser.port = args.port; ser.baudrate = args.baud; ser.timeout = args.timeout
        ser.dtr = False; ser.rts = False
        ser.open()
        ser.dtr = False; ser.rts = False
        time.sleep(2.5)   # let the board boot/settle
        ser.reset_input_buffer()
        where = f"{args.port} @ {args.baud} baud"

    print(f"=== PIL host - board: {where} ===")
    print(f"    horizon N={P.EMBED_N}, request={P.REQ_LEN} B, response={P.RESP_LEN} B")
    t0 = time.time()
    lg, cycles, iters = run_plant(ser)
    wall = time.time() - t0
    stop.set()
    try:
        ser.close()
    except Exception:
        pass

    m = O.touchdown_metrics(lg)
    print(f"\n    landed          : {int(m['landed'])}")
    print(f"    touchdown time  : {m['touchdownTime']:.2f} s")
    print(f"    position dev    : {m['positionDeviation']:.3f} m")
    print(f"    roll dev        : {np.degrees(m['rollDeviation']):.2f} deg")
    print(f"    steps           : {len(cycles)}   (host wall {wall:.2f} s)")
    print(f"    active-set iters: mean {iters.mean():.1f}, max {iters.max()}")
    if np.any(cycles > 0):
        us = cycles / P.CPU_HZ * 1e6
        print(f"    board solve time: mean {us.mean():.0f} us, max {us.max():.0f} us "
              f"(worst = {us.max()/1000:.2f} ms; 100 ms budget @ 10 Hz)")
    else:
        print("    board solve time: N/A (loopback) - real cycles come from the STM32")

    ok = m["landed"] and m["positionDeviation"] < 0.5
    print("\nRESULT:", "PASS - PIL loop closed and landed." if ok else "FAIL.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
