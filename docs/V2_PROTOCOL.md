# ScaleBridge V2 Experimental Protocol & Firmware Engine

This document specifies the experimental V2 extensions implemented on the `exp/full-live-scales` branch (`ScaleBridge/v2_engine.s`, `build_v2_exp.py`, and `LPP3_NativeLab/protocol.py`).

> **Verification status:** Verified offline in Unicorn ARM Thumb emulation across 192 RC1 pairs, all 420 Ableton Live 13 scale×root pairs (`35 × 12`), all 4 color modes across Note Mode and Sequencer Play Area, `LPS\x04`/`LPS\x05` bidirectional device reporting, closed-loop `Launchpad <-> LPP3_NativeLab -> simulated ROLI` playback, and on-device NAFFS non-volatile Chromatic/Scale persistence + `LPS\x06`/`LPS\x07` play-mode memory. Pending user confirmation for reflashing V2 and physical testing.

## 1. SysEx Protocol (`Port 3`, Manufacturer `0x7D`, Signature `'L' 'P' 'S'`)

### `LPS\x01` — Native Scale Index (9 bytes, RC1 compatible)

```text
F0 7D 4C 50 53 01 <root: 0..11> <scale_idx: 0..15> F7
```

- Selects one of Novation build 483's 16 built-in scale patterns.
- Clears `custom_active = 0` in the RAM sideband and updates `model.property[0..1]`.

### `LPS\x02` — Custom 12-Bit Scale (10 bytes)

```text
F0 7D 4C 50 53 02 <root: 0..11> <mask_lo7: 0..127> <mask_hi5: 0..31> F7
```

- `mask12 = mask_lo7 | (mask_hi5 << 7)` (bit `n` = semitone `n` above `root`; bit `0` must be `1`).
- Computes the 24-bit `Scaler` word (`0 = in-scale`, `1 = -1st`, `2 = +1st`, `3 = +2st`) inside the firmware; frames whose maximum cyclic gap exceeds `4` semitones are rejected (`0`, no state change).
- Stores the custom scale (`custom_active = 1`, `custom_len`, `custom_mask13`, `custom_scaler_word`, `custom_intervals[12]`) in the 64-byte RAM sideband while keeping `model.property[1]` and `mirror[1]` strictly within `0..15`.

### `LPS\x03` — LED Color Palette (20 bytes)

```text
F0 7D 4C 50 53 03 <color_mode: 0..3> <c0..c11: 0..127> F7
```

Selects how `NoteModePadView` (Scale and Chromatic layouts, including press/release restoration) and `PerformancePadView` (Sequencer Play Area idle pads on Scale and Chromatic tracks) color lit scale pads:

| `color_mode` | Name | Mapping | Notes |
| ---: | --- | --- | --- |
| `0` | `COLOR_NATIVE` | Stock Novation (`root=94`, `scale=36` in Note; track colors in Sequencer) | Ignores `c0..c11`; firmware boot default |
| `1` | `COLOR_BY_DEGREE` | `c[degree]` (`0..scale_len-1`) | Works for 5–10 note scales; also carries `COLOR_TRACK` (`[root_idx, scale_idx * 11]`) |
| `2` | `COLOR_BY_INTERVAL` | `c[(note - root) % 12]` (`0..11`) | Relative chromatic interval color from root |
| `3` | `COLOR_BY_PITCH_CLASS` | `c[note % 12]` (`0=C .. 11=B`) | Fixed absolute pitch colors (ROLI Rainbow style) across root changes |

`Launchpad_Extended` on `v1.0.0` defaults to `COLOR_TRACK` (`-1`), which tracks Live's `song.view.selected_track.color` (ROLI-for-Live style: bright root + matching medium-brightness scale hue via `track_color_pair()` / `encode_track_palette()`) and emits it over `LPS\x03` (`mode=1`) with no firmware changes.

In modes `1..3`, lit scale pads are written using Novation's native 0..127 palette mode (`mode=4`). In the Sequencer Play Area, Drum tracks (`track_type=0`), active steps, currently playing/pressed pads, out-of-range notes, empty pads, and out-of-scale Chromatic pads preserve stock Sequencer feedback (`mode=0`).

Default presets in `Launchpad_Extended/protocol.py`:

- `PALETTE_DEGREE_VIVID = (94, 45, 5, 9, 13, 21, 37, 53, 17, 33, 49, 3)`
- `PALETTE_INTERVAL_VIVID = (94, 57, 45, 5, 9, 13, 60, 21, 33, 37, 49, 53)`
- `PALETTE_ROLI_RAINBOW = (5, 60, 9, 96, 13, 21, 29, 37, 41, 45, 49, 53)`

### `LPS\x04` — Device State Report (Launchpad -> Host, 11 bytes)

```text
F0 7D 4C 50 53 04 <root: 0..11> <scale: 0..15 | 0x7F> <mask_lo7> <mask_hi5> F7
```

- Transmitted on USB MIDI Port 3 (`0x10`) whenever the user changes Root (`ScaleRootSelectView` `0x2e040`) or Scale (`ScaleTypeSelectView` `0x2df5a`) directly on the hardware, or in response to `LPS\x05`.
- Host-initiated `LPS\x01`/`LPS\x02` updates do **not** trigger `LPS\x04`, preventing firmware-level echo loops.
- `scale = 0x7F` indicates `custom_active == 1` (e.g. Root changed manually while a custom Live 13 scale is active); `mask_lo7`/`mask_hi5` encode the active 12-bit scale mask so Ableton Live (and connected controllers such as ROLI Piano M via ROLI for Live) can match the exact intervals without overwriting Launchpad-only patterns (`7`, `12` Marva, `13` Todi).

### `LPS\x05` — Host State Query (Host -> Launchpad, 7 bytes)

```text
F0 7D 4C 50 53 05 F7
```

- Requests an immediate `LPS\x04` state report from the firmware (used by `SYNC_LAUNCHPAD_MASTER` on connect).

### `LPS\x06` — Host Play Mode Set (Host -> Launchpad, 8 bytes)

```text
F0 7D 4C 50 53 06 <scale_mode: 0 | 1> F7
```

- Applies `0` (Chromatic) or `1` (Scale) once on device identification/reconnect by updating the captured `note_settings` model (`[sb+0x38]`, property `1`) without echoing `LPS\x07`. Never forces the layout mid-session when the user manually switches between Chromatic and Scale.

### `LPS\x07` — Device Play Mode Report (Launchpad -> Host, 8 bytes)

```text
F0 7D 4C 50 53 07 <scale_mode: 0 | 1> F7
```

- Emitted over Port 3 (`0x10`) when the user manually toggles Chromatic / Scale in `NoteSettingsView` (`0x2e524`).
- The firmware directly persists manual Note Settings changes (both Chromatic/Scale play mode and Scale/Chromatic Overlap) in the Launchpad's external SPI flash filesystem (NAFFS, dedicated file `type=0x53 'S'`, `index=0`, 8-byte v2 record `53 42 02 <scale_mode:0|1> <scale_overlap:0|3..6> <chrom_overlap:0|3..6> 00 <0xB6^mode^scale_ov^chrom_ov>`, zero project slots sacrificed) so standalone and USB reboots remember everything automatically.
- `Launchpad_Extended` also records `last_scale_mode` in `%APPDATA%\Launchpad-Extended\prefs.json` (falling back to legacy `ScaleBridge-Native\prefs.json` on read) and defaults to `PLAY_MODE_NATIVE` (respecting the Launchpad's on-device flash state), while still supporting `PLAY_MODE_ALWAYS_SCALE`, `PLAY_MODE_ALWAYS_CHROMATIC`, and `PLAY_MODE_REMEMBER_LAST` overrides via `prefs.json`.

## 2. Firmware Hooks, Bidirectional Host Sync & Safety Guarantees

- **RAM Sideband**: Boot allocation at `0x4d04e` expands from `8` bytes (`20`-byte adapter) to `240` bytes (`+0x38` `note_settings*`, `+0x3c` `naffs_cache_valid`, `+0x3d` NAFFS ping-pong slot, `+0x40..+0x4F` persistent 16-byte TX / synthetic boot-restore buffer, `+0x50..+0x5B` cached 12-byte NAFFS record, `+0x60..+0x7F` two 16-byte NAFFS ping-pong buffers, `+0x80..+0x85` Chord Mode modifier/latch/inversion/voicing state, and `+0x88..+0xE7` `cm_slots[8]` polyphonic active chord slots), anchored by `0x200007c0`.
- **Bounds safety**: `ScaleTypeSelectView::onChange` (`0x2df7c`) indexes a 16-pad LED buffer without bounds checking and project save writes `mirror[1]` to `USER[77]`. `model.property[1]` is never set above `15`. Pressing any scale pad on the controller clears `custom_active = 0` (`0x2df44`).
- **Engines patched**:
  - `Scaler::configure` (`0x4f96`) -> feeds `Sequencer` Scale tracks and `Note` quantize/filter.
  - All `15` inlined 13-bit mask switches (`movw #0x15ad`) -> `Note` Scale/Chromatic, `Note` highlight/overlap, `Chord`, `Sequencer Play Area`, `ScaleRootSelectView`.
  - `NoteModePadView` interval table (`0x2b2b4`), LED builders (`0x2ae62`, `0x2b42c`), and release restore (`0x2a6cc`).
  - `ChordModeModelController` voicing table (`0x2bf66`, removing the `len 5..8` assert trap at `0x2bf84`) and interval table (`0x2bfae`).
  - `Sequencer Play Area` (`0x4a08`): delegates `<= 7`-note scales to stock layout, maps `8`-note scales as 8 columns/row (no duplicate column), and packs `9–10`-note scales sequentially within the existing `224`-byte grid buffer. `PerformancePadView::getColor` (`0x1310`, `0x133c`) and all `9` LED-write callers apply `LPS\x03` palette colors to idle Scale/Chromatic Play Area pads while preserving Drum tracks, active steps, playing highlights, and out-of-range feedback.
  - **Bidirectional reporting**: `ScaleTypeSelectView::onPress` (`0x2df5a`) and `ScaleRootSelectView::onPress` (`0x2e040`) tail-call `sb_manual_notify_tx`, updating all local views first, persisting the full v3 record when changed, and sending `LPS\x04` over Port 3 (`0x08065607`). `Launchpad_Extended` supports `SYNC_BIDIRECTIONAL` (default, with 3-tick holdoff & Launchpad-only scale protection), `SYNC_LIVE_MASTER`, `SYNC_LAUNCHPAD_MASTER`, and `SYNC_LOCKED`.
  - **Full musical + Note Settings NAFFS persistence (`v3`, `type=0x53 'S'`, `index=0`)**: `ProjectController::ctor` (`0x48818..0x48858`) normally loads Project 1's `0xB669..0xB66B` bytes into `note_settings` right after `ScaleController::bind` (`0x48792`) and `NoteSettingsModel::ctor` (`0x4d8e0`). Hooking `0x48858` (`sb_boot_restore_note_settings`, replacing `bl 0x08014266`) captures `note_settings*` into `[sb+0x38]`, reads NAFFS `(type=0x53, index=0)` synchronously (`0x4280e`/`0x427a0`), validates either a **12-byte `v3` record** (`53 42 03 <mode:0|1> <scale_ov:0|3..6> <chrom_ov:0|3..6> <root:0..11> <custom:0|1> <scale_idx:0..15> <mask_lo> <mask_hi> <checksum>`) or a **legacy 8-byte `v2` record** (`53 42 02 <mode> <scale_ov> <chrom_ov> 00 <csum>`), restores Play Mode/Overlaps onto `note_settings*`, and for `v3` restores Root + Native/Custom Scale onto `ScaleModel` via synthetic `LPS\x01`/`LPS\x02` dispatch with `naffs_cache` pre-populated so cold boot emits zero flash writes. All changes from Ableton Live (`LPS\x01`/`LPS\x02` in `sb_publish`), manual Root/Scale presses (`sb_manual_notify_tx`), and manual Note Settings presses (`sb_note_settings_notify_tx`) call `sb_persist_all`, which deduplicates against `[sb+0x50..+0x5B]` and enqueues an async NAFFS write via `0x42e34` (`cb=NULL`). `LPS\x03` palette changes and `LPS\x06` host play-mode writes never write flash. All 64 Project slots and 8 Custom Mode slots remain untouched.
  - **Enhanced Chord Mode (`ScaleBridge/chord_mods.s`)**: Patches `ChordMode`'s 5 vtable slots (`0x69398..0x693AC`: `onPadPress`, `onPadRelease`, `onButtonPress`, `onButtonRelease`, `render`). Stock `ChordMode` only inspects buttons `8` and `9` (Octave Up/Down) and `AppView`'s DAW button mask (`0x20b74` -> `AppView + 0x2794`) already excludes buttons `16..23` in Chord Mode, so the 8 right-column buttons (`Patterns..Print to Clip`) route cleanly without triggering Live Scene Launch. Uses `[ChordMode + 0x23c]` (`NoteSender*`) with zero-retrigger *legato morphing* and 8-slot shared-note refcounting (`cm_slots[8]`), preserving stock cols `0..4`, col `5` triads, Chord Bank cols `6..7`, and Fixed Velocity.

## 3. Offline Emulation Results (`test_v2_exp.py`)

Executed via `uv run --python 3.12 --with keystone-engine --with unicorn python -B test_v2_exp.py`:

- **Build**: `build_v2_exp.py` places Thumb-2 extension code in free flash (`0x6c000`), validates bitwise CRC-32 and `14,338` SysEx frames.
- **RC1 parity**: `192` root×scale pairs + repeat suppression + early-frame & port filtering.
- **Full Live 13 coverage**: All `35` scales × `12` roots (`420` pairs) passed with zero `0x40ea` firmware assertions across `Scaler`, `NoteModePadView` (Scale & Chromatic), `ChordModeModelController`, `Sequencer Play Area`, `ScaleRootSelectView`, and `ScaleTypeSelectView` safety.
- **Note Mode & Sequencer Play Area coloring**: All 4 `color_mode` values (`0..3`), press/release restoration, `dup_map` dual-pad writes, Drum track preservation, Chromatic Play Area in/out-of-scale separation, playing/out-of-range preservation, invalid `LPS\x03` rejections, and simulated `Launchpad_Extended` default `COLOR_TRACK` (ROLI-style track color sync) playback verified.
- **Bidirectional & Closed-Loop ROLI Sync**: Verified manual Root/Scale hardware presses (`LPS\x04`), zero hardware echo on host writes, `LPS\x05` host queries, preservation of custom scale on manual Root press, `Launchpad <-> Launchpad_Extended -> simulated ROLI` propagation without loopback ticks, Launchpad-only scale preservation (Marva), and all 4 `SYNC_*` modes.
- **Boot/Reconnect Full NAFFS Persistence (`v3` + legacy `v2`)**: Verified `0x48818..0x4885C` genuine `ProjectController::ctor` load + `sb_boot_restore_note_settings` (`0x48858`, leaving `0x4d8e0` and `0x2a54c` stock), standalone cold-boot restoration of Play Mode, Scale/Chromatic Overlap, Root, Native Scale, and Custom Live 13 Scale (`F# Lydian`) with zero boot-time flash writes, flash persistence across Live `LPS\x01`/`LPS\x02` and manual Root/Scale/NoteSettings changes with strict 7-byte deduplication (zero writes on `LPS\x03`, `LPS\x06`, or repeats), legacy 8-byte `v2` compatibility and auto-upgrade, corrupt `v3` record rejection, `PLAY_MODE_*` host policies, and **full real build 483 NAFFS (`naffs_init`, `naffs_open`, `naffs_write`, `naffs_cleanup`, `naffs_close`) against a strict 16 MB SPI NOR flash model** across mixed Live + manual + NoteSettings sequences, `naffs_cleanup`, 3 full cold remounts, and 100% Novation file preservation.
- **Enhanced Chord Mode (`test_chord_mods.py`)**: Verified stock passthrough (cols `0..4`, col `5`, cols `6..7` bank, `btn 8..9`), all `16` explicit chord qualities/extensions, diatonic `7th` and `9th` across C Major (`7` degrees), D Dorian, Pentatonic, and 8-note Diminished, zero-retrigger *legato morphing*, live `Root..3rd` inversions, `Close`/`Open`/`Drop-2` voicings, `Latch` capture/toggle/clear, polyphonic shared-note safety, `0x0C..0x8B` range clamping, and `ChordMode::render` LED outputs (`+0x30..+0x47`).
