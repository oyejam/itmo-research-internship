"""
build.py - cross-compile the replay benchmark for the emulated targets.

Targets   f103 : Cortex-M3,  72 MHz,  no FPU          (the board used so far)
          f407 : Cortex-M4F, 168 MHz, single-precision FPU
          f746 : Cortex-M7,  216 MHz, double-precision FPU
Variants  see VARIANTS below.

Usage:  python emu/build.py f103 baseline
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CPP = os.path.join(HERE, "..", "cpp")
GCC = os.path.expanduser("~/.platformio/packages/toolchain-gccarmnoneeabi/bin/arm-none-eabi-g++.exe")
CC = os.path.expanduser("~/.platformio/packages/toolchain-gccarmnoneeabi/bin/arm-none-eabi-gcc.exe")
SIZE = os.path.expanduser("~/.platformio/packages/toolchain-gccarmnoneeabi/bin/arm-none-eabi-size.exe")

TARGETS = {
    "f103": dict(cpu=["-mcpu=cortex-m3"], flash=(0x08000000, 0x80000), ram=(0x20000000, 0x10000),
                 hz=72_000_000, uart=0x40013800, f7=False),
    "f407": dict(cpu=["-mcpu=cortex-m4", "-mfpu=fpv4-sp-d16", "-mfloat-abi=hard"],
                 flash=(0x08000000, 0x100000), ram=(0x20000000, 0x20000),
                 hz=168_000_000, uart=0x40011000, f7=False),
    "f746": dict(cpu=["-mcpu=cortex-m7", "-mfpu=fpv5-d16", "-mfloat-abi=hard"],
                 flash=(0x08000000, 0x100000), ram=(0x20000000, 0x40000),
                 hz=216_000_000, uart=0x40011000, f7=True),
}

# name -> (source, defines, vector set)
VARIANTS = {
    "baseline":       ("mpc.cpp", ["BENCH_BASELINE"], "board"),
    "fast64_prev":    ("mpc_fast.cpp", ["MPC_REAL=double", "BENCH_WS=0"], "board"),
    "fast64_shift":   ("mpc_fast.cpp", ["MPC_REAL=double", "BENCH_WS=1"], "board"),
    "fast32_shift":   ("mpc_fast.cpp", ["MPC_REAL=float", "BENCH_WS=1"], "board"),
    "con64_shift":    ("mpc_fast.cpp", ["MPC_REAL=double", "BENCH_WS=1", "BENCH_RHO=1e5f",
                                        "BENCH_MARGIN=0.7f", "BENCH_CAP=4000"], "con"),
    # exactly the firmware elite_f103ze_fast_con (cap 1000) on the board mission
    "con64_pil":      ("mpc_fast.cpp", ["MPC_REAL=double", "BENCH_WS=1", "BENCH_RHO=1e5f",
                                        "BENCH_MARGIN=0.7f", "BENCH_CAP=1000"], "pilcon"),
}
# learned warm start: network size, iteration budget; vectors recorded from that controller
for _net, _caps in (("net64", (10, 20)), ("net256", (2, 3, 5))):
    for _cap in _caps:
        VARIANTS[f"con64_{_net}_c{_cap}"] = (
            "mpc_fast.cpp",
            ["MPC_REAL=double", "BENCH_WS=5", "BENCH_RHO=1e5f", "BENCH_MARGIN=0.7f", f"BENCH_CAP={_cap}",
             "BENCH_NET", "MPCF_NET"], f"con{_net}c{_cap}")

NETS = {"net64": "ml/runs/r3/net_64x2.npz", "net256": "ml/runs/r3/net_256x2.npz"}


def net_dir(variant):
    """Directory holding the exported mpc_net.h for a network variant (or None)."""
    for tag, npz in NETS.items():
        if f"_{tag}_" in variant:
            d = os.path.join(HERE, "build", tag)
            os.makedirs(d, exist_ok=True)
            subprocess.run([sys.executable, os.path.join(HERE, "..", "ml", "export_net.py"),
                            os.path.join(HERE, "..", npz), os.path.join(d, "mpc_net.h")], check=True,
                           capture_output=True)
            return d
    return None


def build(target, variant, extra=(), tag="", fast_math=True):
    """fast_math=False builds without -ffast-math (used by emu/rounding_test.py)"""
    t = TARGETS[target]
    src, defs, vec = VARIANTS[variant]
    out = os.path.join(HERE, "build", f"{variant}{tag}_{target}.elf")
    cmd = [GCC, *t["cpu"], "-mthumb", "-O2", *(["-ffast-math"] if fast_math else []), "-std=gnu++11",
           "-fno-exceptions", "-fno-rtti", "-fno-threadsafe-statics",
           "-ffunction-sections", "-fdata-sections",
           f"-DCPU_HZ={t['hz']}u", f"-DUART_BASE=0x{t['uart']:X}u", "-DMPCF_NO_COUNT",
           f'-DVECTORS_H="vectors_{vec}.h"']
    if t["f7"]:
        cmd.append("-DUART_F7")
        # the emulated M7 core lacks the FPv5 min/max (vminnm, vmaxnm) and fused instructions
        cmd += ["-ffp-contract=off", "-fsigned-zeros"]
    cmd += [f"-D{d}" for d in list(defs) + list(extra)]
    nd = net_dir(variant)
    if nd:
        cmd += ["-I", nd]
    cmd += ["-I", os.path.join(CPP, "include"), "-I", os.path.join(HERE, "build"),
            os.path.join(HERE, "bench.cpp"), os.path.join(CPP, "src", src), os.path.join(HERE, "startup.c"),
            "-T", os.path.join(HERE, "link.ld"),
            f"-Wl,--defsym=FLASH_ORG=0x{t['flash'][0]:X}", f"-Wl,--defsym=FLASH_LEN=0x{t['flash'][1]:X}",
            f"-Wl,--defsym=RAM_ORG=0x{t['ram'][0]:X}", f"-Wl,--defsym=RAM_LEN=0x{t['ram'][1]:X}",
            "-Wl,--gc-sections", "-nostartfiles", "--specs=nano.specs", "--specs=nosys.specs",
            "-o", out, "-lm"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-3000:])
        raise SystemExit(f"build failed: {variant} on {target}")
    s = subprocess.run([SIZE, out], capture_output=True, text=True).stdout.strip().splitlines()[-1].split()
    text, data, bss = int(s[0]), int(s[1]), int(s[2])
    return out, dict(flash=text + data, ram=data + bss)


if __name__ == "__main__":
    tgt, var = sys.argv[1], sys.argv[2]
    elf, sz = build(tgt, var)
    print(elf, sz)
