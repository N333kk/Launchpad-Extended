# Launchpad Extended v1.0.1

**Hotfix release fixing USB MIDI enumeration and receiver initialization on the Novation Launchpad Pro MK3.**

All `v1.0.0` users should upgrade to **`v1.0.1`**.

## What Fixed in v1.0.1

- **Fixed `sb_init` USB MIDI receiver pointer clobber (`ScaleBridge/v2_engine.s`)**: `v1.0.0` cleared the expanded 128-byte RAM sideband using `r1` as a loop counter (`0x14..0x80`), overwriting `recv_obj` (`[app + 0x1c]`) passed to `0x0805eada` and causing Windows `MidiSrv` / Ableton Live to fail USB MIDI enumeration after reconnecting or restarting. `sb_init` now preserves `r1` in `ip` (`mov ip, r1` / `mov r1, ip`), and `test_v2_exp.py` verifies all boot-adapter pointer fields (`[sb+0..+16]`) on cold boot and NOR remounts.
- **Physically verified after flashing**: Two consecutive Port 3 Universal Device Inquiry + `LPS\x05`/`LPS\x04` cycles (zero Windows `MidiSrv` PnP errors) and full live operation inside Ableton Live 13 (`Launchpad Extended` identified on `LPProMK3 MIDI Port 3`, track palette and scale sync working).

## Downloads & SHA-256 Checksums

- **`Launchpad-Extended-Windows-x64.exe`** — Portable offline Windows 11 x64 GUI installer *(no Python, uv, or Git required)*
  - Size: `14,798,214` bytes
  - SHA-256: `af4f745899ad4d2a55472cd980c0856a15c00679cf07f9337bd51e38d837ab4a`
- **`Launchpad-Extended-RemoteScript-v1.0.1.zip`** — Standalone `Launchpad_Extended` Ableton Remote Script *(for macOS, Linux, or Windows "Script only" setups)*
  - Size: `11,352` bytes
  - SHA-256: `4410d4cdee7fe6e7f7771ee9406652147d5957f26c04d24ce000358e3683da52`
- **`SHA256SUMS.txt`** — Checksums for all release assets.

## Notes for Upgraders & Testers

- **Upgrading from v1.0.0?** Re-flash the `v1.0.1` firmware using **`Launchpad-Extended-Windows-x64.exe`** (or `uv run --python 3.12 --script gui.py` on macOS/Linux). If `LPProMK3 MIDI` appears stuck in Windows from `v1.0.0`, unplug USB, reboot Windows, and hold **Setup** while reconnecting USB to enter Bootloader before running the installer.
- **Requirements**: An unmodified local copy of **Novation Pro MK3 1.2.2 (build 483)** `.syx` (`630,829` bytes, `SHA-256: 35d5572942cd9a1d2d5099f4c3533ef888ac7eaffe5a832f6ad2977f2aa22a37`), downloadable directly from Novation's official server as [launchpadpromk3-firmware-483.syx](https://components.novationmusic.com/api/v2/firmwares/153/file) (official downloads & recovery: [Novation Launchpad Pro MK3 Downloads](https://downloads.novationmusic.com/novation/launchpad-mk3/launchpad-pro-mk3-0)). Neither original nor patched firmware images are hosted in this repository.

See [README](https://github.com/N333kk/Launchpad-Extended/blob/v1.0.1/README.md) and [FIRMWARE.md](https://github.com/N333kk/Launchpad-Extended/blob/v1.0.1/FIRMWARE.md) for setup, customization (`prefs.json`), and recovery instructions.
