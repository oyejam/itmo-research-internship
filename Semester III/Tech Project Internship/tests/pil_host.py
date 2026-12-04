"""
pil_host.py - processor-in-the-loop host.

Runs the UAV+USV plant, state machine and reference generator on the laptop, and
delegates the MPC solve to the STM32 over USB-serial each step (protocol in
pil_protocol.py). Collects landing metrics and per-step solve time measured on
the board (DWT cycles -> microseconds).

Modes:
  --port COM5 (or /dev/tty.usbserial-XXXX)
                                   talk to the real board
  --dry-run {baseline,fast,con,daqp}    no hardware: the compiled solver of the laptop
                                   answers like the matching firmware (works on
                                   every system). Timing is N/A, iteration counts
                                   are the reference for the board run.
  --loopback                       older variant of the dry run over a pty (macOS
                                   and Linux only; needs libmpc built)

Options:
  --log FILE.csv                   write one row per step (mode, board cycles,
                                   solve time, iterations) and FILE.json with the
                                   landing metrics

Run now (no board):
    python tests/pil_host.py --dry-run baseline
On the board later:
    python tests/pil_host.py --port COM5
"""
import argparse
import csv
import ctypes
import json
import os
import struct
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

REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "Semester II"))


# ---------------------------------------------------------------------------
# Fake board (loopback): the compiled C++ lib answering the same protocol.
# ---------------------------------------------------------------------------
def _load_lib():
    for name in ("libmpc.dylib", "libmpc.so", "libmpc.dll"):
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
# Dry run: a stand-in for the serial port that answers like the firmware.
# ---------------------------------------------------------------------------
class DryRunBoard:
    """Pyserial-like object. It parses the same request frames as the firmware and
    answers with the compiled solver of the laptop, configured exactly like the
    matching PlatformIO environment (see firmware/platformio.ini):
        baseline  elite_f103ze           mpc.cpp, no iteration limit
        fast      elite_f103ze_fast      structured solver, shifted start, no state limits
        con       elite_f103ze_fast_con  structured solver, penalty 1e5, back-off 0.7, 1000 iterations
    The cycle count is reported as 0 because a laptop has no DWT counter."""

    def __init__(self, kind):
        import fastlib
        names = {v: k for k, v in fastlib.MODE_CODE.items()}
        self._mode_name = names
        if kind == "baseline":
            self.sol, self.cap = fastlib.Baseline(), 0
        elif kind == "fast":
            self.sol, self.cap = fastlib.Fast(64, ws=fastlib.WS_SHIFT, rho=0.0, margin=1.0, outer=12), 0
        elif kind == "con":
            self.sol, self.cap = fastlib.Fast(64, ws=fastlib.WS_SHIFT, rho=1e5, margin=0.7, outer=12), 1000
        elif kind == "daqp":
            self.sol, self.cap = None, 0
            sys.path.insert(0, os.path.join(HERE, "..", "daqp_bench"))
            import laptop_test
            self._dl = laptop_test
            self._daqp = laptop_test.load("daqp64.dll")
        else:
            raise ValueError(kind)
        self._kind = kind
        self._rx = b""
        self._tx = b""

    def _daqp_request(self):
        """The DAQP comparison firmware, with the compiled DAQP of the laptop (double precision)."""
        n = len(P.DAQP_REQ_MAGIC) + 4 + 4 * P.NV + 4 * (P.NV * (P.NV + 1) // 2) + 1
        if len(self._rx) < n:
            return False
        frame, self._rx = self._rx[:n], self._rx[n:]
        payload = frame[2:-1]
        if frame[-1] != P._xor(payload):
            return True
        duMax = struct.unpack("<f", payload[:4])[0]
        f = np.frombuffer(payload[4:4 + 4 * P.NV], np.float32)
        Hp = np.frombuffer(payload[4 + 4 * P.NV:], np.float32)
        z, flag, it, _ = self._dl.solve(self._daqp, Hp, f, duMax)
        self._tx += P.pack_daqp_response(z, 0, 0, it, flag)
        return True

    def write(self, data):
        self._rx += data
        while len(self._rx) >= 2:
            if self._rx[:2] == P.DAQP_REQ_MAGIC:
                if not self._daqp_request():
                    break
                continue
            if self._rx[:2] == P.CTRL_MAGIC:               # control frame: 2 + 12 + 1 bytes
                if len(self._rx) < 15:
                    break
                frame, self._rx = self._rx[:15], self._rx[15:]
                if frame[-1] == P._xor(frame[2:-1]):
                    cmd, a, b = struct.unpack("<iii", frame[2:14])
                    if cmd == P.CTRL_RESET:
                        ws, scale, cache, snap = self.sol.cfg
                        self.sol.cfg = (a, 1.0, b, 0.97)
                        self.sol.reset()
                        self._tx += P.ACK_MAGIC + b"\x01"
                continue
            if len(self._rx) < P.REQ_LEN:
                break
            frame, self._rx = self._rx[:P.REQ_LEN], self._rx[P.REQ_LEN:]
            if frame[:2] != P.REQ_MAGIC or frame[-1] != P._xor(frame[2:-1]):
                continue                                   # the firmware drops corrupt frames too
            mode, deck, x, uPrev, ref = P.unpack_request(frame[2:-1])
            du = self.sol.step(x, uPrev, ref, self._mode_name[mode], deck, self.cap)
            self._tx += P.pack_response(du, 0, self.sol.last_iters)

    def flush(self):
        pass

    def read(self, n):
        out, self._tx = self._tx[:n], self._tx[n:]
        return out

    def close(self):
        pass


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


def start_program(ser):
    """Start the program on the board from the laptop, with no jumper or button.

    The USB_232 circuit of the board lets the USB-serial chip drive RESET (DTR) and BOOT0 (RTS). The
    sequence resets the chip into its serial loader, then sends the loader's Go command to the start of
    the flash, which is what the uploader does after flashing. Everything happens on this one open port,
    because opening a port again resets the chip."""
    import serial
    keep_timeout = ser.timeout
    ser.timeout = 0.5
    ser.baudrate = 115200
    ser.parity = serial.PARITY_EVEN
    ser.rts = True
    ser.dtr = False; time.sleep(0.1)
    ser.dtr = True;  time.sleep(0.2)
    ser.reset_input_buffer()

    ACK, NACK = bytes([0x79]), bytes([0x1F])

    def ack(step):
        b = ser.read(1)
        if b != ACK:
            raise IOError(f"the serial loader did not accept {step} (answer {b!r})")

    for _ in range(10):
        ser.write(bytes([0x7F]))
        if ser.read(1) in (ACK, NACK):
            break
    else:
        raise IOError("the serial loader of the board did not answer")
    ser.write(bytes([0x21, 0xDE])); ack("the Go command")
    ser.write(bytes([0x08, 0x00, 0x00, 0x00, 0x08])); ack("the start address")
    time.sleep(0.3)
    ser.parity = serial.PARITY_NONE
    ser.baudrate = 460800
    ser.rts = False
    time.sleep(1.0)
    ser.reset_input_buffer()
    ser.timeout = keep_timeout


def send_control(ser, ws, cache):
    """Reset the solver on the board and set its warm start (0 previous, 1 shifted) and factor
    reuse (0 off, 1 on). Needs the firmware with the control frame; an older one never answers."""
    _ser_write_chunked(ser, P.pack_control(P.CTRL_RESET, ws, cache))
    try:
        ack = _ser_read_exact(ser, 3)
    except TimeoutError:
        raise SystemExit("the board did not acknowledge the control frame: flash the current "
                         "elite_f103ze_fast firmware (firmware/src/main_fast.cpp)")
    if ack != P.ACK_MAGIC + b"\x01":
        raise IOError(f"bad acknowledgement {ack!r}")


def random_start(trial):
    """Same start distribution as tests/mc_eval.py (Monte Carlo of the thesis)."""
    rng = np.random.RandomState(trial)
    x = np.zeros(12)
    x[0:3] = [-42 + 5 * rng.randn(), -18 + 3 * rng.randn(), 2.0]
    return x


def run_plant(ser, trial=1, x0=None, quiet=False, solver="mpc"):
    p = O.default_params(); p["mpc"]["N"] = P.EMBED_N
    model = O.build_model(p); pred = O.build_prediction(model, p)
    if x0 is None:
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
    cycles_list, iters_list, modes_list = [], [], []
    daqp_log = []                       # (setup cycles, solve cycles, exit flag) per step, DAQP only
    duMax = float(p["uav"]["maxDeltaOmegaSq"])

    for step in range(p["sim"]["maxSteps"]):
        t = step * p["sim"]["dt"]
        usv = O.gerstner_usv(t, p, trial); mode = sm.update(t, x, usv)
        dd = x[2] - usv["position"][2]
        lg["t"].append(t); lg["x"].append(x.copy())
        lg["usv"].append(usv["fullState"].copy()); lg["mode"].append(mode)
        if mode == "LANDED":
            break
        ref = O.reference_trajectory(x, O.usv_prediction(t, p, trial), mode, p).reshape(-1)

        if solver == "daqp":
            H, fq, _ = O._qp_cost(p, pred, x, uPrev, ref, mode, dd)
            _ser_write_chunked(ser, P.pack_daqp_request(duMax, fq, H))
            frame = _ser_read_exact(ser, P.DAQP_RESP_LEN)
            if frame[:2] != P.DAQP_RESP_MAGIC:
                raise IOError("bad response magic")
            du, c_setup, c_solve, iters, flag = P.unpack_daqp_response(frame[2:-1])
            cycles = c_setup + c_solve
            daqp_log.append((c_setup, c_solve, flag))
        else:
            _ser_write_chunked(ser, P.pack_request(MODE[mode], dd, x, uPrev, ref))
            frame = _ser_read_exact(ser, P.RESP_LEN)
            if frame[:2] != P.RESP_MAGIC:
                raise IOError("bad response magic")
            du, cycles, iters = P.unpack_response(frame[2:2 + P._RESP_PAYLOAD])
        cycles_list.append(cycles); iters_list.append(iters); modes_list.append(mode)
        if step % 25 == 0 and not quiet:
            print(f"    step {step:3d} mode={mode:14s} "
                  f"solve={cycles/P.CPU_HZ*1e3:7.1f} ms  iters={iters}", flush=True)

        uPrev = np.clip(uPrev + np.array(du), umin, umax)
        x = model["A"] @ x + model["B"] @ uPrev
        x[5] = (x[5] + np.pi) % (2 * np.pi) - np.pi

    for k in lg:
        lg[k] = np.array(lg[k]) if k != "mode" else lg[k]
    lg["daqp"] = np.array(daqp_log, dtype=np.int64).reshape(-1, 3)
    return lg, np.array(cycles_list), np.array(iters_list), modes_list


def _wrap(a):
    return (a + np.pi) % (2 * np.pi) - np.pi


def run_batch(ser, n, first, ws, cache, outdir, label, solver="mpc"):
    """Fly n randomised landings (trials first..first+n-1) through the board. The solver is reset
    before every landing, so each one starts from the same state as in the laptop Monte Carlo."""
    os.makedirs(outdir, exist_ok=True)
    rows = []
    for k in range(n):
        trial = first + k
        if solver != "daqp":
            send_control(ser, ws, cache)      # DAQP keeps no state between steps
        t0 = time.time()
        lg, cycles, iters, modes = run_plant(ser, trial=trial, x0=random_start(trial), quiet=True, solver=solver)
        wall = time.time() - t0
        xs, us = lg["x"][-1], lg["usv"][-1]
        landed = lg["mode"][-1] == "LANDED"
        pos = float(np.linalg.norm(xs[0:2] - us[0:2]))
        vv = float(xs[8] - us[8])
        ms = cycles / P.CPU_HZ * 1e3
        row = dict(trial=trial, landed=int(landed), success=int(bool(landed and pos < 1.0 and abs(vv) < 1.2)),
                   pos=pos, vvert=vv, t_touch=float(lg["t"][-1]), steps=int(len(cycles)),
                   iters_mean=float(iters.mean()), iters_max=int(iters.max()),
                   ms_mean=float(ms.mean()) if np.any(cycles > 0) else None,
                   ms_median=float(np.median(ms)) if np.any(cycles > 0) else None,
                   ms_max=float(ms.max()) if np.any(cycles > 0) else None,
                   wall_s=float(wall))
        if solver == "daqp" and len(lg["daqp"]):
            d = lg["daqp"]
            row.update(setup_ms_median=float(np.median(d[:, 0]) / P.CPU_HZ * 1e3),
                       solve_ms_median=float(np.median(d[:, 1]) / P.CPU_HZ * 1e3),
                       not_optimal=int(np.sum(d[:, 2] != 1)))
        rows.append(row)
        with open(os.path.join(outdir, f"{label}_trial{trial}.csv"), "w", newline="") as fh:
            extra = len(lg["daqp"]) > 0
            w = csv.writer(fh)
            w.writerow(["step", "mode", "cycles", "solve_ms", "iters"] + (["setup_cycles", "solve_cycles", "exit_flag"] if extra else []))
            for j in range(len(cycles)):
                w.writerow([j, modes[j], int(cycles[j]), f"{ms[j]:.3f}", int(iters[j])]
                           + ([int(v) for v in lg["daqp"][j]] if extra else []))
        with open(os.path.join(outdir, f"{label}_summary.json"), "w") as fh:
            json.dump(dict(label=label, ws=ws, cache=cache, first=first, rows=rows), fh, indent=2)
        print(f"  [{k + 1:2d}/{n}] trial {trial}: success={row['success']} pos={pos:.3f} m "
              f"v={vv:+.2f} m/s steps={row['steps']} iters={row['iters_mean']:.1f} "
              f"median={row['ms_median'] if row['ms_median'] is None else round(row['ms_median'], 1)} ms "
              f"wall={wall:.0f} s", flush=True)
    ok = sum(r["success"] for r in rows)
    print(f"\n  {label}: {ok}/{n} successful landings")
    return rows


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--port", help="serial device of the real board")
    g.add_argument("--loopback", action="store_true",
                   help="in-process fake board over a pty (macOS/Linux only), to test host+protocol")
    g.add_argument("--dry-run", choices=("baseline", "fast", "con", "daqp"),
                   help="no hardware: the laptop solver answers like the matching firmware environment")
    ap.add_argument("--log", help="write per-step results to this CSV file (and the metrics to the same name with .json)")
    ap.add_argument("--baud", type=int, default=460800)
    ap.add_argument("--auto-start", action="store_true",
                    help="start the flashed program from the laptop (no jumper or RESET button), see start_program()")
    ap.add_argument("--timeout", type=float, default=120.0,
                    help="seconds to wait for the board to answer one step (the constrained solver can need tens of seconds)")
    ap.add_argument("--solver", choices=("mpc", "daqp"), default="mpc",
                    help="what the board runs: the controller (default) or the DAQP comparison firmware")
    ap.add_argument("--landings", type=int, default=0,
                    help="batch mode: fly this many randomised landings (trials first..first+N-1), "
                         "needs the fast firmware with the control frame")
    ap.add_argument("--first-trial", type=int, default=3001)
    ap.add_argument("--ws", type=int, default=1, help="batch: warm start, 0 previous solution, 1 shifted")
    ap.add_argument("--cache", type=int, default=1, help="batch: factor reuse, 0 off, 1 on")
    ap.add_argument("--outdir", default=os.path.join(HERE, "..", "results", "board_batch"))
    ap.add_argument("--label", default=None, help="batch: name of the variant in the output files")
    args = ap.parse_args()

    import serial

    stop = threading.Event(); thread = None
    if args.dry_run:
        ser = DryRunBoard(args.dry_run)
        where = f"DRY RUN (laptop solver imitating the '{args.dry_run}' firmware)"
    elif args.loopback:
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
        if args.auto_start:
            start_program(ser)
        else:
            ser.dtr = False; ser.rts = False
            time.sleep(2.5)   # let the board boot/settle
            ser.reset_input_buffer()
        where = f"{args.port} @ {args.baud} baud"

    solver = "daqp" if args.dry_run == "daqp" else args.solver
    print(f"=== PIL host - board: {where} ===")
    print(f"    horizon N={P.EMBED_N}, request={P.REQ_LEN} B, response={P.RESP_LEN} B")
    if args.landings:
        label = args.label or ("daqp" if solver == "daqp" else f"ws{args.ws}_cache{args.cache}")
        run_batch(ser, args.landings, args.first_trial, args.ws, args.cache, args.outdir, label, solver)
        try:
            ser.close()
        except Exception:
            pass
        return 0
    t0 = time.time()
    lg, cycles, iters, modes = run_plant(ser, solver=solver)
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
        print("    board solve time: N/A (no hardware) - real cycles come from the STM32")

    ok = m["landed"] and m["positionDeviation"] < 0.5
    if args.log:
        ms = cycles / P.CPU_HZ * 1e3
        os.makedirs(os.path.dirname(os.path.abspath(args.log)), exist_ok=True)
        with open(args.log, "w", newline="") as fh:
            w = csv.writer(fh)
            extra = len(lg["daqp"]) > 0
            w.writerow(["step", "mode", "cycles", "solve_ms", "iters"] + (["setup_cycles", "solve_cycles", "exit_flag"] if extra else []))
            for k in range(len(cycles)):
                w.writerow([k, modes[k], int(cycles[k]), f"{ms[k]:.3f}", int(iters[k])]
                           + ([int(v) for v in lg["daqp"][k]] if extra else []))
        summary = {"source": where, "landed": int(m["landed"]), "touchdown_s": float(m["touchdownTime"]),
                   "position_dev_m": float(m["positionDeviation"]), "roll_dev_deg": float(np.degrees(m["rollDeviation"])),
                   "steps": int(len(cycles)), "wall_s": float(wall), "iters_mean": float(iters.mean()),
                   "iters_max": int(iters.max()),
                   "solve_ms_mean": float(ms.mean()) if np.any(cycles > 0) else None,
                   "solve_ms_max": float(ms.max()) if np.any(cycles > 0) else None, "passed": bool(ok)}
        with open(os.path.splitext(args.log)[0] + ".json", "w") as fh:
            json.dump(summary, fh, indent=2)
        print(f"    log written     : {args.log}")
    print("\nRESULT:", "PASS - PIL loop closed and landed." if ok else "FAIL.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
