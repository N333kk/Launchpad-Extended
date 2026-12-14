# Launchpad Extended v1.0.0

**Native Ableton Live scale synchronization, ROLI-style LEDs, bidirectional sync, and on-device flash memory for the Novation Launchpad Pro MK3.**

Formerly released as pre-releases under *ScaleBridge Native* (`v1.0.0-rc.1` / `v1.0.0-rc.2`), **`v1.0.0`** is the first formal release of **Launchpad Extended**.

## What's New in v1.0.0

- **All 35 Ableton Live 13 scales (`LPS\x02`)**: Custom 12-bit scale mask engine supporting 5-to-10-note scales across **Note**, **Chromatic**, **Chord**, and **Sequencer** (`Play Area` + `Scale` track quantization), alongside all 16 native Launchpad patterns.
- **ROLI-Style & Custom LED Colors (`LPS\x03`)**: Tracks Live's selected track hue across Note Mode and Sequencer Play Area (`COLOR_TRACK`), with optional `COLOR_BY_DEGREE`, `COLOR_BY_INTERVAL`, `COLOR_BY_PITCH_CLASS` (ROLI Rainbow), and `COLOR_NATIVE` modes configurable in `prefs.json`.
- **Bidirectional Sync (`LPS\x04` / `LPS\x05`)**: Manual Root and Scale changes on the Launchpad update Ableton Live and mirror cleanly to companion controllers like the ROLI Piano M (`SYNC_BIDIRECTIONAL`, `SYNC_LIVE_MASTER`, `SYNC_LAUNCHPAD_MASTER`, `SYNC_LOCKED`).
- **On-Device SPI Flash Persistence (NAFFS v3)**: Remembers `Chromatic/Scale` mode, `Scale Overlap`, `Chromatic Overlap`, `Root`, and native/custom `Scale` (whether set on the hardware or sent from Live) across USB reconnects and power cycles—without touching any User Project slot.
- **Renamed to `Launchpad_Extended` + Cross-Platform Tooling**: Updated portable Windows x64 GUI installer, cross-platform `uv` GUI/CLI scripts supporting Windows, macOS, and Linux MIDI ports, downloadable Remote Script ZIP for macOS/Linux/second-PC installs, and MIT License.

## Downloads & SHA-256 Checksums

- **`Launchpad-Extended-Windows-x64.exe`** — Portable offline Windows 11 x64 GUI installer *(no Python, uv, or Git required)*
  - Size: `14,798,614` bytes
  - SHA-256: `4ae1d8bb480e8709498e7c73693424f7ade560d9b217eefa648c84f7992cead2`
- **`Launchpad-Extended-RemoteScript-v1.0.0.zip`** — Standalone `Launchpad_Extended` Ableton Remote Script *(for macOS, Linux, or Windows "Script only" setups)*
  - Size: `10,884` bytes
  - SHA-256: `bffadd107386aaf7604f49ad9df386599018c2918f30cdd1acd7c342be2fed99`
- **`SHA256SUMS.txt`** — Checksums for all release assets.

## Notes for Upgraders & Testers

- **Upgrading from RC1 / RC2?** Re-flash using the `v1.0.0` installer and select **`Launchpad Extended`** in Ableton Live → **Link, Tempo & MIDI** (`LPProMK3 MIDI` Port 3 on Windows / DAW port on macOS & Linux).
- **Requirements**: An unmodified local copy of **Novation Pro MK3 1.2.2 (build 483)** `.syx` (`630,829` bytes, `SHA-256: 35d5572942cd9a1d2d5099f4c3533ef888ac7eaffe5a832f6ad2977f2aa22a37`), downloadable directly from Novation's official server as [launchpadpromk3-firmware-483.syx](https://components.novationmusic.com/api/v2/firmwares/153/file) (official downloads & recovery: [Novation Launchpad Pro MK3 Downloads](https://downloads.novationmusic.com/novation/launchpad-mk3/launchpad-pro-mk3-0)). Neither original nor patched firmware images are hosted in this repository.
- **Verification**: Hardware-tested on Launchpad Pro MK3 + Windows 11 x64 + Ableton Live 13 Beta; full 420-pair matrix and real SPI NOR flash stress tests verified in ARM Unicorn emulation; standalone EXE verified offline via `--check-only`; macOS CoreMIDI and Linux ALSA port/path handling verified via mocked CI unit tests.

See [README](https://github.com/N333kk/Launchpad-Extended/blob/v1.0.0/README.md) and [FIRMWARE.md](https://github.com/N333kk/Launchpad-Extended/blob/v1.0.0/FIRMWARE.md) for setup, customization (`prefs.json`), and recovery instructions.
