"""
run_renode.py - execute a benchmark ELF in Renode and parse its UART report.

The CPU is set to one instruction per clock cycle (PerformanceInMips = core MHz), so
the SysTick-based "cycles" printed by the firmware equal the executed-instruction
count. Multiply by an instructions-to-cycles factor (see emu/analyze.py) for time.
"""
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RENODE = r"C:\Program Files\Renode\bin\Renode.exe"
PLATFORM = {"f103": "stm32f103", "f407": "stm32f4", "f746": "stm32f746"}
MHZ = {"f103": 72, "f407": 168, "f746": 216}


def run(elf, target, virtual="02:00:00", timeout=3600, port=3456):
    work = os.path.join(tempfile.gettempdir(), "renode_bench")
    os.makedirs(work, exist_ok=True)
    local = os.path.join(work, os.path.basename(elf))
    shutil.copyfile(elf, local)          # Renode paths cannot contain spaces
    resc = os.path.join(work, os.path.basename(elf) + ".resc")
    elf_u = local.replace("\\", "/")
    with open(resc, "w") as fh:
        fh.write(f'''mach create "bench"
machine LoadPlatformDescription @platforms/cpus/{PLATFORM[target]}.repl
emulation CreateServerSocketTerminal {port} "term"
connector Connect sysbus.usart1 term
sysbus LoadELF @{elf_u}
cpu PerformanceInMips {MHZ[target]}
cpu VectorTableOffset 0x08000000
emulation RunFor "{virtual}"
quit
''')
    proc = subprocess.Popen([RENODE, "--console", "--disable-xwt", "--plain", "--hide-log", "-e",
                             f'include @{resc.replace(chr(92), "/")}'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    text = b""
    try:
        sock = None
        t0 = time.time()
        while sock is None and time.time() - t0 < 60:
            try:
                sock = socket.create_connection(("127.0.0.1", port), timeout=2)
            except OSError:
                time.sleep(0.5)
        if sock is None:
            raise RuntimeError("could not connect to the Renode UART terminal")
        sock.settimeout(5)
        t0 = time.time()
        while time.time() - t0 < timeout and b"DONE" not in text:
            try:
                chunk = sock.recv(65536)
            except socket.timeout:
                if proc.poll() is not None:
                    break
                continue
            if not chunk:
                break
            text += chunk
    finally:
        if proc.poll() is None:
            proc.kill()
    if not text:
        raise RuntimeError("no UART output from " + elf)
    return parse(text.decode("ascii", "replace"))


def parse(text):
    rows = []
    for m in re.finditer(r"^S (\d+) (-?\d+) (-?\d+) (\d+) (-?\d+)\s*$", text, re.M):
        k, mode, it, cyc, du = (int(g) for g in m.groups())
        rows.append((k, mode, it, cyc, du))
    done = "DONE" in text
    return rows, done


if __name__ == "__main__":
    elf, target = sys.argv[1], sys.argv[2]
    rows, done = run(elf, target)
    print("steps", len(rows), "done", done)
    for r in rows[:6]:
        print(r)
    if rows:
        import numpy as np
        c = np.array([r[3] for r in rows], float)
        print("cycles/step mean %.0f max %.0f" % (c.mean(), c.max()))
