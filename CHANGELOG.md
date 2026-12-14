# Changelog

All notable releases of **Launchpad Extended** (formerly *ScaleBridge Native*) are documented in this file.

## v1.0.1 — USB MIDI Boot Fix

Hotfix for `v1.0.0` fixing a boot-time register clobber in `ScaleBridge/v2_engine.s`:

- **Fixed `sb_init` `r1` register preservation**: Preserved `r1` (`recv_obj` loaded from `[app + 0x1c]`) across the `sb_init_zero` loop using `ip` (`mov ip, r1` / `mov r1, ip`) before tail-calling `0x0805eada`, preventing `[adapter + 0]` from being overwritten with `0x80` and restoring clean USB MIDI enumeration in Windows 11 (`MidiSrv`) and Ableton Live across reconnects and power cycles.
- **Added boot-adapter regression assertions**: `test_v2_exp.py` now asserts `word(sb_ptr) == recv_obj`, `word(sb_ptr + 4) == sb_ptr + 8`, `word(sb_ptr + 12) == app`, and `word(sb_ptr + 16) == recv_obj + 4` on initial boot, standalone reboots, and real SPI NOR NAFFS tests.

## v1.0.0 — Launchpad Extended

Formal release merging the full Live 13 scale engine, LED coloring, bidirectional sync, and on-device flash persistence into `main`:

- **Rebrand & Remote Script**: Renamed repository and Remote Script to **Launchpad Extended** (`Launchpad_Extended`).
- **All 35 Ableton Live 13 scales (`LPS\x02`)**: Custom 12-bit scale mask engine supporting 5-to-10-note Live scales across Note (Scale & Chromatic), Chord, Sequencer Play Area, Sequencer Scale track quantization, and Scale Root view while keeping all 16 Novation factory scales intact.
- **ROLI-style & per-degree LED coloring (`LPS\x03`)**: Live track color tracking (`COLOR_TRACK` default), vivid degree palette (`COLOR_BY_DEGREE`), interval palette (`COLOR_BY_INTERVAL`), ROLI Rainbow (`COLOR_BY_PITCH_CLASS`), and stock colors (`COLOR_NATIVE`) across both Note Mode and Sequencer Play Area.
- **Bidirectional hardware <-> Live <-> ROLI sync (`LPS\x04` / `LPS\x05`)**: Manual Root/Scale changes on the Launchpad Pro MK3 sync back to Ableton Live and companion devices such as ROLI Piano M, with configurable `SYNC_BIDIRECTIONAL`, `SYNC_LIVE_MASTER`, `SYNC_LAUNCHPAD_MASTER`, and `SYNC_LOCKED` modes.
- **On-device SPI flash memory (NAFFS v3, `type=0x53 'S'`, `index=0`)**: Persists `Chromatic/Scale` mode, `Scale Overlap`, `Chromatic Overlap`, `Root`, and native/custom `Scale` across power cycles and USB unplug/replug (including updates sent by Live) without using any User Project slot, with strict deduplication and backward compatibility for `v2` records.
- **Cross-platform tooling & licensing**: Added MIT License, brand icon & banner assets, Windows x64 portable GUI EXE, cross-platform macOS/Linux/Windows source GUI & CLI installers (`uv run --script gui.py` / `install.py`), Remote Script ZIP archive, and GitHub Actions CI.

## v1.0.0-rc.2

- Portable offline Windows x64 GUI setup wizard (`ScaleBridge-Native-Windows-x64.exe`).
- Unchanged RC1 firmware image supporting the 16 native Launchpad Pro MK3 scale patterns.

## v1.0.0-rc.1

- Initial experimental release of ScaleBridge Native (`LPP3_NativeLab` + `ScaleBridge-ProMK3-483-LAB.syx`) synchronizing the 16 native scales unidirectional `Live -> Launchpad`.
