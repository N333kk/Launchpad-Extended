# Ableton Live 13 Scale Compatibility & Firmware Expansion Analysis

This document records the scale inventory of Ableton Live 13, the current compatibility matrix against ScaleBridge Native (build 483 / RC2), an architectural separation of limitations across host, protocol, and device firmware, and a feasibility assessment for supporting all Live scales natively.

## 1. Sources & Evidence Classification

Every claim below is categorized by its verification level:

- **Static binary analysis (Ableton Live 13 Beta, build 13.0b26)**: Extracted the 35 ordered `(name, intervals)` definitions initialized by `Live.Song.get_all_scales_ordered()` in `Ableton Live 13 Beta.exe` (`RVA 0x5279afe..0x527b600`, bound at `0x4d92c0a`).
- **Static disassembly & Unicorn emulation (Novation Pro MK3 firmware 1.2.2, build 483)**: Inspected `appnote_scaler.cpp`, `appcontrol_scalecontroller.cpp`, `appview_notemodepadview.cpp`, `appview_chordmodemodelcontroller.cpp`, `appview_chordmodetriadview.cpp`, `appview_scaletypeselectview.cpp`, `appview_scalerootselectview.cpp`, and the Sequencer Play Area layout builder (`0x492c..0x4b40`). Emulated `0x492c` in Unicorn for 5-, 6-, and 7-note scales; emulated all 16 native scale indices (`0..15`) across 192 root/scale pairs (`test_lab483.py`).
- **Physical hardware verification (1 unit, ScaleBridge 483 LAB)**: Confirmed live switching between **Major** (`idx=1`), **Minor** (`idx=0`), and **Dorian** (`idx=2`) across Note (Scale & Chromatic), Chord, Sequencer Play Area, and live Sequencer Scale patterns. The remaining 13 build-483 patterns were tested in ARM emulation only.

## 2. Summary Metrics

- **Scales exposed by Live 13 (`get_all_scales_ordered()`)**: **35**
- **Compatible today (exact interval match with build 483)**: **13 / 35 (37.1%)**
  - Physically verified on hardware: **3** (`Major`, `Minor`, `Dorian`)
  - Emulated in Unicorn; pending physical hardware validation: **10** (`Mixolydian`, `Phrygian`, `Whole Tone`, `Minor Blues`, `Minor Pentatonic`, `Harmonic Minor`, `Dorian #4`, `Melodic Minor`, `Hungarian Minor`, `Hirajoshi`)
- **Incompatible today (no exact match in build 483)**: **22 / 35 (62.9%)**
  - **Tier 1 (5–7 notes)**: **15** scales (`Lydian`, `Locrian`, `Major Pentatonic`, `Harmonic Major`, `Phrygian Dominant`, `Lydian Augmented`, `Lydian Dominant`, `Super Locrian`, `Bhairav`, `In-Sen`, `Iwato`, `Kumoi`, `Pelog Selisir`, `Pelog Tembung`, `Messiaen 5`)
  - **Tier 2 (8–10 notes)**: **7** scales (`Half-whole Dim.`, `Whole-half Dim.`, `8-Tone Spanish`, `Messiaen 3`, `Messiaen 4`, `Messiaen 6`, `Messiaen 7`)
- **Build-483 native scales with no match in Live 13**: **3** (`idx=7`, `idx=12`, `idx=13`)

## 3. Full Compatibility Matrix (35 Live 13 Scales)

Generated reproducibly from [`tools/scale_matrix.py`](../tools/scale_matrix.py).

| # | Live 13 Scale | Notes | Max Gap | Intervals | 13-bit Mask | Scaler Word | 483 Idx | Status |
| ---: | --- | ---: | ---: | --- | --- | --- | ---: | --- |
| 1 | Major | 7 | 2 | `0, 2, 4, 5, 7, 9, 11` | `0x1ab5` | `0x111044` | 1 | Compatible (physically verified) |
| 2 | Minor | 7 | 2 | `0, 2, 3, 5, 7, 8, 10` | `0x15ad` | `0x441104` | 0 | Compatible (physically verified) |
| 3 | Dorian | 7 | 2 | `0, 2, 3, 5, 7, 9, 10` | `0x16ad` | `0x411104` | 2 | Compatible (physically verified) |
| 4 | Mixolydian | 7 | 2 | `0, 2, 4, 5, 7, 9, 10` | `0x16b5` | `0x411044` | 4 | Compatible (emulated; pending physical validation) |
| 5 | Lydian | 7 | 2 | `0, 2, 4, 6, 7, 9, 11` | `0x1ad5` | `0x110444` | — | Incompatible (Tier 1: 5-7 notes) |
| 6 | Phrygian | 7 | 2 | `0, 1, 3, 5, 7, 8, 10` | `0x15ab` | `0x441110` | 3 | Compatible (emulated; pending physical validation) |
| 7 | Locrian | 7 | 2 | `0, 1, 3, 5, 6, 8, 10` | `0x156b` | `0x444110` | — | Incompatible (Tier 1: 5-7 notes) |
| 8 | Whole Tone | 6 | 2 | `0, 2, 4, 6, 8, 10` | `0x1555` | `0x444444` | 14 | Compatible (emulated; pending physical validation) |
| 9 | Half-whole Dim. | 8 | 2 | `0, 1, 3, 4, 6, 7, 9, 10` | `0x16db` | `0x410410` | — | Incompatible (Tier 2: 8-10 notes) |
| 10 | Whole-half Dim. | 8 | 2 | `0, 2, 3, 5, 6, 8, 9, 11` | `0x1b6d` | `0x104104` | — | Incompatible (Tier 2: 8-10 notes) |
| 11 | Minor Blues | 6 | 3 | `0, 3, 5, 6, 7, 10` | `0x14e9` | `0x490124` | 8 | Compatible (emulated; pending physical validation) |
| 12 | Minor Pentatonic | 5 | 3 | `0, 3, 5, 7, 10` | `0x14a9` | `0x491124` | 9 | Compatible (emulated; pending physical validation) |
| 13 | Major Pentatonic | 5 | 3 | `0, 2, 4, 7, 9` | `0x1295` | `0x912444` | — | Incompatible (Tier 1: 5-7 notes) |
| 14 | Harmonic Minor | 7 | 3 | `0, 2, 3, 5, 7, 8, 11` | `0x19ad` | `0x241104` | 6 | Compatible (emulated; pending physical validation) |
| 15 | Harmonic Major | 7 | 3 | `0, 2, 4, 5, 7, 8, 11` | `0x19b5` | `0x241044` | — | Incompatible (Tier 1: 5-7 notes) |
| 16 | Dorian #4 | 7 | 3 | `0, 2, 3, 6, 7, 9, 10` | `0x16cd` | `0x410904` | 11 | Compatible (emulated; pending physical validation) |
| 17 | Phrygian Dominant | 7 | 3 | `0, 1, 4, 5, 7, 8, 10` | `0x15b3` | `0x441090` | — | Incompatible (Tier 1: 5-7 notes) |
| 18 | Melodic Minor | 7 | 2 | `0, 2, 3, 5, 7, 9, 11` | `0x1aad` | `0x111104` | 5 | Compatible (emulated; pending physical validation) |
| 19 | Lydian Augmented | 7 | 2 | `0, 2, 4, 6, 8, 9, 11` | `0x1b55` | `0x104444` | — | Incompatible (Tier 1: 5-7 notes) |
| 20 | Lydian Dominant | 7 | 2 | `0, 2, 4, 6, 7, 9, 10` | `0x16d5` | `0x410444` | — | Incompatible (Tier 1: 5-7 notes) |
| 21 | Super Locrian | 7 | 2 | `0, 1, 3, 4, 6, 8, 10` | `0x155b` | `0x444410` | — | Incompatible (Tier 1: 5-7 notes) |
| 22 | 8-Tone Spanish | 8 | 2 | `0, 1, 3, 4, 5, 6, 8, 10` | `0x157b` | `0x444010` | — | Incompatible (Tier 2: 8-10 notes) |
| 23 | Bhairav | 7 | 3 | `0, 1, 4, 5, 7, 8, 11` | `0x19b3` | `0x241090` | — | Incompatible (Tier 1: 5-7 notes) |
| 24 | Hungarian Minor | 7 | 3 | `0, 2, 3, 6, 7, 8, 11` | `0x19cd` | `0x240904` | 10 | Compatible (emulated; pending physical validation) |
| 25 | Hirajoshi | 5 | 4 | `0, 2, 3, 7, 8` | `0x118d` | `0xb42d04` | 15 | Compatible (emulated; pending physical validation) |
| 26 | In-Sen | 5 | 4 | `0, 1, 5, 7, 10` | `0x14a3` | `0x4912d0` | — | Incompatible (Tier 1: 5-7 notes) |
| 27 | Iwato | 5 | 4 | `0, 1, 5, 6, 10` | `0x1463` | `0x4b42d0` | — | Incompatible (Tier 1: 5-7 notes) |
| 28 | Kumoi | 5 | 4 | `0, 2, 3, 7, 9` | `0x128d` | `0x912d04` | — | Incompatible (Tier 1: 5-7 notes) |
| 29 | Pelog Selisir | 5 | 4 | `0, 1, 3, 7, 8` | `0x118b` | `0xb42d10` | — | Incompatible (Tier 1: 5-7 notes) |
| 30 | Pelog Tembung | 5 | 4 | `0, 1, 5, 7, 8` | `0x11a3` | `0xb412d0` | — | Incompatible (Tier 1: 5-7 notes) |
| 31 | Messiaen 3 | 9 | 2 | `0, 2, 3, 4, 6, 7, 8, 10, 11` | `0x1ddd` | `0x040404` | — | Incompatible (Tier 2: 8-10 notes) |
| 32 | Messiaen 4 | 8 | 3 | `0, 1, 2, 5, 6, 7, 8, 11` | `0x19e7` | `0x240240` | — | Incompatible (Tier 2: 8-10 notes) |
| 33 | Messiaen 5 | 6 | 4 | `0, 1, 5, 6, 7, 11` | `0x18e3` | `0x2d02d0` | — | Incompatible (Tier 1: 5-7 notes) |
| 34 | Messiaen 6 | 8 | 2 | `0, 2, 4, 5, 6, 8, 10, 11` | `0x1d75` | `0x044044` | — | Incompatible (Tier 2: 8-10 notes) |
| 35 | Messiaen 7 | 10 | 2 | `0, 1, 2, 3, 5, 6, 7, 8, 9, 11` | `0x1bef` | `0x100100` | — | Incompatible (Tier 2: 8-10 notes) |

### Build-483 Native Scales Absent from Live 13

| 483 Idx | Intervals | Notes | Notes / Observation |
| ---: | --- | ---: | --- |
| 7 | `0, 3, 4, 5, 7, 9, 10` | 7 | Build 483 anomaly: 7-note pattern (documented elsewhere as 8-note Bebop Dorian; mismatch confirmed in firmware `0x67c68`, `0x666ad`, `0x64919`, and mask `0x16b9`) |
| 12 | `0, 1, 4, 6, 7, 9, 11` | 7 | Marva (no matching scale in Live 13 built-in list) |
| 13 | `0, 1, 3, 6, 7, 8, 11` | 7 | Todi (no matching scale in Live 13 built-in list) |

## 4. Architectural Separation of Limitations

### 4.1 Remote Script (`Launchpad_Extended`)

- **Baseline state**: Originally read `song.root_note`, `song.scale_intervals`, and `song.scale_mode`, waited for two identical `update_display()` ticks, and called `protocol.encode()`, which only matched the 16 stock patterns in `protocol.py`. With the V2 custom-scale engine (`LPS\x02`), `Launchpad_Extended` now supports all 35 Live 13 scales cleanly.
- **Limitation**: Purely a lookup restriction in Python; Live 13 already exposes arbitrary `song.scale_intervals` tuples for all 35 scales. Extending the host encoder to emit a 12-bit pitch-class mask is trivial and backward-compatible.

### 4.2 Current SysEx Protocol (`LPS\x01`)

- **Current state**: 9-byte message `F0 7D 4C 50 53 01 <root> <scale_idx> F7`. `ScaleBridge/pair.s` validates `length == 9`, `root <= 11`, and `scale_idx <= 15`.
- **Limitation**: A 4-bit `scale_idx` can only select one of the 16 precompiled tables in build 483. It cannot carry custom interval sets.
- **Extension path**: Keep `LPS\x01` untouched for stock indices `0..15`, and add a 10-byte custom-scale command `F0 7D 4C 50 53 02 <root> <mask_lo7> <mask_hi5> F7` where `(mask_lo7 | (mask_hi5 << 7))` encodes bits `0..11` (with bit 0 required to be `1`, yielding up to 2,048 12-TET scales containing the root). Notice that all bytes stay `< 128` for valid MIDI SysEx framing.

### 4.3 Device Musical Engine (Firmware Build 483)

Static disassembly of build 483 shows that the 16-scale restriction is baked into **three hardcoded data tables** and **fifteen inlined 13-bit mask switches** (`movw #0x15ad`):

- **Three 16-entry ROM tables**:
  1. `0x67c4c` (`16 x uint32`, xref `0x5108`): 2-bit-per-semitone snap words for `Scaler::configure` (`0x4f90`).
  2. `0x6667c` (`16 x 7 bytes`, xref `0x2b464`): 7-byte padded interval lists for `NoteModePadView`.
  3. `0x648e8` (`16 x 7 bytes`, xref `0x2c12c`): 7-byte padded interval lists for `ChordModeModelController`.
- **Fifteen inlined 16-case mask switches** (`0x4942`, `0x4a10`, `0x2a604`, `0x2a744`, `0x2a800`, `0x2a8ba`, `0x2ad7e`, `0x2aeea`, `0x2afa6`, `0x2b060`, `0x2b1ee`, `0x2b33a`, `0x2b360`, `0x2bec2`, `0x2e068`): Each maps `scale_idx 0..15` to a 13-bit mask (`0..11` plus octave bit `12`).

Subsystem-by-subsystem impact:

1. **`Scaler` (`appnote_scaler.cpp`, `0x4f90` / `0x5088`) & Sequencer Scale Tracks**:
   - `Scaler::quantize` (`0x5088`) uses a 2-bit code per semitone (`0 = in-scale`, `1 = -1`, `2 = +1`, `3 = +2`).
   - This representation encodes **every 12-TET scale whose maximum cyclic gap is `<= 4` semitones**. All 35 Live 13 scales have `max_gap <= 4` (`Hirajoshi`, `In-Sen`, `Iwato`, `Kumoi`, `Pelog Selisir`, `Pelog Tembung`, and `Messiaen 5` have `max_gap == 4`).
   - **Impact**: `Scaler::quantize` needs zero algorithmic changes; only `Scaler::configure` (`0x4f90`) needs to read a custom 32-bit snap word from RAM when custom mode is active. Sequencer Scale tracks call `0x5088` directly and gain full 35-scale support automatically.

2. **Note Mode — Chromatic (`NoteModePadView`, `0x2ab70..0x2ae92`)**:
   - Pad pitches depend only on `root` and `overlap`; pad LEDs highlight root vs in-scale vs out-of-scale using only the 13-bit mask (`0x2ad7e..0x2ae58`).
   - **Impact**: Replacing the 13-bit mask switch with the custom 13-bit mask makes Chromatic highlighting work for all 35 scales (including 8–10 note scales).

3. **Note Mode — Scale (`NoteModePadView`, `0x2aeac..0x2b45e`)**:
   - Overlap auto-calculation (`0x2af7e..0x2af94`, `0x2b0f4..0x2b10c`, `0x2a890..0x2a8aa`, `0x2a94e..0x2a968`) computes `popcount(mask & (mask - 1) ...)` to assign `overlap = 3` for 5 notes, `2` for 6 notes, `1` for 7 notes, and `0` otherwise (`8..10` notes cleanly default to `0` / sequential rows without collision).
   - **Blocker**: `0x2b2b4..0x2b2c4` computes `r1 = 0x6667c + idx * 7` and reads `r1[deg]`. With stride 7, any scale with `>= 8` notes overflows into the next table row.
   - **Impact**: Reading a 12-byte custom interval array from RAM when custom mode is active resolves both Tier 1 and Tier 2 scales in Note / Scale.

4. **Chord Mode (`ChordModeModelController`, `0x2bea0..0x2c150` & `ChordModeTriadView`, `0x2d4dc..0x2d94a`)**:
   - Build 483 already contains **4 chord voicing stride tables** at `0x2c134..0x2c150` for scale lengths `5, 6, 7, 8` (`5 -> [0,4,7,3,6]`, `6 -> [0,4,8,5,10]`, `7 -> [0,4,9,6,11]`, `8 -> [0,4,10,6,12]`), and `ChordModeTriadView` supports 8 physical chord pads per bank (octave +/- accesses all 96 chords).
   - **Blockers**:
     - `0x2bfae..0x2bfdc` reads `0x648e8 + idx * 7 + deg` (stride-7 overflow for `>= 8` notes).
     - `0x2bf84..0x2bf92` runs `subs r0, r4, #5; cmp r0, #4; blhs assert_fail`, which **traps (`0x40ea`) for 9- and 10-note scales** (`Messiaen 3`, `Messiaen 7`).
   - **Impact**: Reading the 12-byte custom interval array from RAM fixes 5–8 note scales using Novation's native voicing tables; clamping `voicing_len = min(scale_len, 8)` (or defining 9/10-note stackings) avoids the `>= 9` assert trap while indexing the true `9`- or `10`-note intervals for chord roots.

5. **Sequencer — Play Area (`0x492c..0x4b40`)**:
   - Emulation of `0x492c` confirms it iterates `r7 = 0..14` rows and `r4 = 0..12` bits (`13`-bit mask), writing MIDI notes at `grid[r7 * 8 + r8]` where `r8` starts at `8` (skipping row 0) and increments per set bit.
   - **Blocker**: An 8-column physical grid row fits `5`-note (`+ octave = 6`), `6`-note (`+ octave = 7`), and `7`-note (`+ octave = 8`) scales within one row (`8` columns). For `>= 8` notes plus the octave bit (`9..11` bits set), `r8` spills across row boundaries (`> 8` columns/row), misaligning rows and corrupting `dup_map` (`0x4afc..0x4b2e`).
   - **Impact**:
     - For **8-note scales**, dropping the octave-duplicate bit `12` (`mask12`) gives **8 exact notes per row** (`8` columns) with no `dup_map` aliasing.
     - For **9- and 10-note scales**, a sequential degree packer can fill rows linearly inside the existing `224`-byte (`0xE0`) grid buffer without overflowing `0x104`.

6. **Critical Safety Constraints (`ScaleTypeSelectView` & Project Save)**:
   - `ScaleTypeSelectView::onChange` (`0x2df7c..0x2dfca`) indexes a 16-pad LED array at `property[1] * 3` **with no upper-bounds check**. Project saving stores `mirror[1]` into `USER[77]`.
   - **Mandatory rule**: `model.property[1]` and `mirror[1]` **must never exceed `15` (`0..15`)**.
   - **Design**: Store custom scale state in a RAM sideband attached to the existing adapter struct (accessible anywhere via the existing global adapter pointer at `0x200007c0`, bumping the boot allocation at `0x4d04e` from `20` bytes to `48` bytes). Clear `custom_active = 0` whenever the user manually selects a scale pad in `ScaleTypeSelectView` (`0x2df32`) or whenever `LPS\x01` arrives; set `custom_active = 1` on `LPS\x02` and trigger `ScaleController` / observer notifications (`mask = 3`) while keeping `property[1]` within `0..15`.

## 5. Feasibility Verdict & Next Technical Step

- **Verdict**: **Technically viable** for **all 35 Live 13 scales** (and arbitrary 12-TET custom scales with `max_gap <= 4`) while preserving Note, Chromatic, Chord, Sequencer, Session, and `LPS\x01` behavior.
- **Available flash headroom**: `0x6bdb1..0x6fff8` provides **16,967 bytes** of free `0xFF` flash (RC1 uses only 254 changed decoded bytes).
- **Recommended Phase 1 (off-device)**: Prototype `LPS\x02` + the RAM sideband hooks on `exp/full-live-scales` and validate **all 35 Live 13 scales × 12 roots (420 pairs)** in Unicorn across `Scaler`, `NoteModePadView` (Scale & Chromatic), `ChordModeModelController`, `Sequencer Play Area`, and `ScaleTypeSelectView` safety before requesting any physical hardware test.
