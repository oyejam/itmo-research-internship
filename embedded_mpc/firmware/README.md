# STM32F103 PIL firmware — build & flash

Firmware for the ALIENTEK "Elite" **STM32F103ZET6** that runs the condensed MPC
(`../cpp/src/mpc.cpp`) and answers the PIL host (`../tests/pil_host.py`) over the
CH340 USB-serial port (USART1, PA9/PA10). This is Milestone 2, steps 2–3.

## One-time setup (macOS)
1. **CH340 driver** — install the macOS CH34x driver (the board's USB_232 port is
   a CH340). Confirm the device appears:
   ```bash
   ls /dev/tty.wchusbserial* /dev/tty.usbserial*   # note the exact name
   ```
2. **PlatformIO** — install the VS Code extension (or `pip install platformio`).
   It auto-downloads the ARM toolchain the first time you build; nothing else to
   install on your 2017 MacBook Air.

## Regenerate the constants (only if you changed the horizon)
The C++ constants are produced at the embedded horizon (`EMBED_N = 14`):
```bash
cd ..                       # embedded_mpc/
source oracle-env/bin/activate
python oracle/export_cpp_constants.py
```

## Build & flash
```bash
cd firmware
pio run                     # compile (main.cpp + shared mpc.cpp)
```
Enter the STM32 serial bootloader, then upload:
- Set **BOOT0 = 1** (jumper), press **RESET**. (ALIENTEK boards with the one-key
  download circuit also let the uploader do this automatically.)
```bash
pio run -t upload --upload-port /dev/tty.wchusbserial-XXXX
```
Then set **BOOT0 = 0** and press **RESET** to run the flashed firmware.

> Alternative flasher (no PlatformIO upload): `brew install stm32flash`, then
> `stm32flash -w .pio/build/elite_f103ze/firmware.bin -v -g 0x0 /dev/tty.wchusbserial-XXXX`

## Run the PIL demo
```bash
cd ..
python tests/pil_host.py --port /dev/tty.wchusbserial-XXXX
```
It flies the mission with the STM32 computing every MPC step and prints the
landing metrics plus the **measured worst-case solve time** (DWT cycles → µs) on
the Cortex-M3 — the headline PIL number for the report.

## Memory note
At N=14 the solver's double-precision buffers use ≈54.7 KB of the 64 KB RAM
(two 56×56 matrices dominate). If the linker reports an overflow (other globals,
larger stack), drop the horizon: set `EMBED_N = 12` in
`../oracle/export_cpp_constants.py`, re-export, and rebuild (N=12 ≈ 41 KB).
