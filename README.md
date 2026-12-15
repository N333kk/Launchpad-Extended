<p align="center">
  <img src="assets/banner.svg" alt="Launchpad Extended — Native Ableton Live Scale Sync for Novation Launchpad Pro MK3" width="100%">
</p>

<p align="center">
  <a href="https://github.com/N333kk/Launchpad-Extended/releases/tag/v1.1.0"><img src="https://img.shields.io/badge/release-v1.1.0-62e5bc?style=flat-square" alt="Release v1.1.0"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-8b5cf6?style=flat-square" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-38bdf8?style=flat-square" alt="Windows | macOS | Linux">
  <img src="https://img.shields.io/badge/hardware-Launchpad%20Pro%20MK3%20(FW%20483)-1e293b?style=flat-square" alt="Novation Launchpad Pro MK3 (FW 483)">
</p>

**Launchpad Extended** (formerly *ScaleBridge Native*) brings deep, native Ableton Live musical integration to the **Novation Launchpad Pro MK3**. Change root, scale, track color, or playing layout in Live—or directly on the Launchpad—and keep Note, Chromatic, Chord, and Sequencer in lockstep without Max for Live, Custom Modes, or external MIDI translation scripts.

**[Download Windows x64 Installer (v1.1.0)](https://github.com/N333kk/Launchpad-Extended/releases/download/v1.1.0/Launchpad-Extended-Windows-x64.exe)** · **[Remote Script ZIP (macOS / Linux / Windows)](https://github.com/N333kk/Launchpad-Extended/releases/download/v1.1.0/Launchpad-Extended-RemoteScript-v1.1.0.zip)** · **[Release Notes](https://github.com/N333kk/Launchpad-Extended/releases/tag/v1.1.0)** · **[Firmware & Recovery](FIRMWARE.md)**

---

## Highlights

| Feature | How It Works on Hardware |
| --- | --- |
| **All 35 Ableton Live 13 Scales** | Native patterns `0..15` plus custom 12-bit SysEx masks (`LPS\x02`) for 5–10 note scales across Note, Chromatic, Chord, and Sequencer Play Area & Scale tracks ([compatibility matrix](docs/SCALE_COMPATIBILITY.md)). |
| **ROLI-Style & Per-Degree LEDs** | Defaults to tracking Live's selected track color across Note Mode and Sequencer Play Area (`COLOR_TRACK`), alongside `COLOR_BY_DEGREE`, `COLOR_BY_INTERVAL`, `COLOR_BY_PITCH_CLASS` (ROLI Rainbow), and `COLOR_NATIVE`. |
| **Bidirectional Sync** | Changing Root or Scale directly on the Launchpad updates Ableton Live and propagates cleanly to companion controllers such as a ROLI Piano M, with loop prevention and 4 sync modes. |
| **On-Device Persistent Memory** | Saves `Chromatic/Scale` mode, `Scale Overlap`, `Chromatic Overlap`, `Root`, and native/custom `Scale` inside Novation's internal SPI NOR flash (`NAFFS`) across USB reconnects and power cycles—consuming **zero** User Project slots. |
| **Enhanced Chord Mode** | Right-column buttons `Patterns..Print to Clip` add real-time chord qualities (`Maj`, `Min`, `Sus/Dim`, `Aug`), diatonic/explicit `7th` & `9th`, inversions (`Root..3rd`), voicings (`Close`, `Open/Spread`, `Drop-2`), `Latch`, and zero-retrigger *legato morphing*. |
| **100% Native Experience** | Subclasses Ableton's stock `Launchpad_Pro_MK3` surface and extends Novation firmware `1.2.2` build `483`, keeping Session, DAW control, Custom Modes, and Sequencer patterns intact. |

---

## Enhanced Chord Mode (Right-Column Modifiers)

While in **Chord Mode**, the 8 otherwise unused right-column buttons (`Patterns` through `Print to Clip`) act as real-time harmonic modifiers without affecting Ableton DAW Scene Launch. With no modifiers engaged, Novation's stock note pads, orange triad column, Chord Bank slots, and Octave buttons behave identically to factory firmware.

| Right Button | Function | Behavior & Combinations |
| --- | --- | --- |
| **1 · Patterns** | **`Maj`** | Major triad (`1-3-5`); combine with `Min` (alone) for `Aug`, or with `Sus/Dim` for `Sus2`. |
| **2 · Steps** | **`Min`** | Minor triad (`1-♭3-5`); combine with `Sus/Dim` for `Dim`. |
| **3 · Pattern Settings** | **`Sus / Dim`** | `Sus4` alone; `Maj + Sus` → `Sus2`; `Min + Sus` → `Dim`; `Maj + Min + Sus + 7th` → `Dim7`. |
| **4 · Velocity** | **`7th`** | **Diatonic 7th** following the active scale when pressed alone; `Maj7`, `m7`, `Dom7` (`Maj+Min+7th`), `m7♭5`, `7sus4` when combined. |
| **5 · Probability** | **`9th`** | **Diatonic 9th** alone; `add9`, `Maj9`, `m9`, `Dom9` when combined. |
| **6 · Mutation** | **`Inv`** | Cycles chord inversion LED & voicing: **Root → 1st → 2nd → 3rd**. |
| **7 · Micro Step** | **`Voicing`** | Cycles spread shape: **Close → Open/Spread → Drop-2**. |
| **8 · Print to Clip** | **`Latch`** | **OFF**: buttons 1–5 are momentary. **ON** (red): locks active modifiers for one-handed progressions; tap 1–5 to toggle, tap `Latch` again to clear. |

- **Zero-retrigger legato morphing**: Hold a pad and add or swap modifiers on the fly—only newly added or changed voices emit MIDI Note On/Off, leaving the root and shared notes ringing smoothly with full polyphonic refcounting across up to `8` simultaneous pads and native Chord Bank recording support (columns `6–7`).

---

## Architecture

```mermaid
flowchart LR
    Live["Ableton Live 13\n(Root, Scale, Track Color)"] <-->|USB MIDI Port 3 · SysEx LPS| Script["Launchpad_Extended\nMIDI Remote Script"]
    Script <-->|MIDI / SysEx| FW["Launchpad Pro MK3\nStock FW 483 + V2 Extension"]
    FW --> Engines["Note · Chromatic · Chord\nSequencer Play Area & Patterns"]
    FW <-->|NAFFS 0x53:0| Flash["Internal SPI NOR Flash\nMode · Overlaps · Root · Scale"]
    Live -->|Companion Sync| ROLI["ROLI Piano M / Other Gear"]
```

No Max for Live devices, Custom Modes, or host MIDI effect racks sit between your pads and instruments—the Launchpad itself computes every note and LED. See [docs/V2_PROTOCOL.md](docs/V2_PROTOCOL.md) for the complete SysEx specification and memory layout.

---

## Installation

### Prerequisites

- **Hardware**: **Novation Launchpad Pro MK3 only** (not the 2015 Pro, Mini MK3, or Launchpad X).
- **Stock Firmware**: Your own unmodified copy of **Novation Pro MK3 1.2.2 (build 483)** `.syx` file (neither stock nor modified firmware binaries are distributed here).
- **Safety**: Back up your User Projects and Custom Modes, save your Ableton Live Set, close Live and Novation Components, and read [FIRMWARE.md](FIRMWARE.md). This is experimental firmware; the executable is unsigned (verify SHA-256 against [SHA256SUMS.txt](https://github.com/N333kk/Launchpad-Extended/releases/download/v1.1.0/SHA256SUMS.txt)).

### Getting the Original Firmware (Build 483)

This repository does not redistribute Novation firmware binaries. You can download the exact unmodified factory build `483` `.syx` directly from Novation's official Components server:

- **Direct download (Novation official server):** [launchpadpromk3-firmware-483.syx](https://components.novationmusic.com/api/v2/firmwares/153/file) (`630,829` bytes)
- **Official product & recovery portal:** [Novation Launchpad Pro MK3 Downloads](https://downloads.novationmusic.com/novation/launchpad-mk3/launchpad-pro-mk3-0) · [Novation Components](https://components.novationmusic.com/)

Or download it from a terminal:

```powershell
# Windows (PowerShell)
Invoke-WebRequest -Uri "https://components.novationmusic.com/api/v2/firmwares/153/file" -OutFile "launchpadpromk3-firmware-483.syx"
```

```bash
# macOS / Linux
curl -fL "https://components.novationmusic.com/api/v2/firmwares/153/file" -o launchpadpromk3-firmware-483.syx
```

Expected verification values (checked automatically by the installer before writing anything to your controller):
- **Size:** `630,829` bytes
- **SHA-256:** `35d5572942cd9a1d2d5099f4c3533ef888ac7eaffe5a832f6ad2977f2aa22a37`

### Windows (Portable GUI Installer — No Python Required)

1. Download **`Launchpad-Extended-Windows-x64.exe`** from the [v1.1.0 Release](https://github.com/N333kk/Launchpad-Extended/releases/tag/v1.1.0).
2. Run the executable and click **Choose .syx file** to select your original build `483` `.syx` (verified offline in memory; never uploaded or modified).
   - *Already flashed v1.1.0 on another computer?* Click **Script only** to skip the device step.
3. Confirm your **Ableton User Library** folder (not `Remote Scripts` inside it) and click **Install script**. Differing existing scripts are never overwritten.
4. Follow the on-screen bootloader steps (unplug USB, hold **Setup**, reconnect USB, release Setup), click **Check device**, and confirm the write prompt. Wait ~45–50 seconds until all normal MIDI ports return.
5. Open Ableton Live → **Link, Tempo & MIDI**, and select **Launchpad Extended** with **LPProMK3 MIDI (Port 3)** for both Input and Output (leave only one surface on Port 3).

### macOS & Linux (Source Installer with `uv` or Manual Script ZIP)

Because firmware binaries are built locally on your machine from your own factory `.syx`, macOS and Linux users can launch the exact same cross-platform GUI or CLI installer from source using [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/N333kk/Launchpad-Extended.git
cd Launchpad-Extended

# Launch the cross-platform Tk GUI wizard (macOS CoreMIDI / Linux ALSA auto-detected)
uv run --python 3.12 --script gui.py

# Or use the terminal CLI installer
uv run --python 3.12 --script install.py
```

If your controller is already flashed and you only need the Remote Script on macOS/Linux, download **`Launchpad-Extended-RemoteScript-v1.1.0.zip`** from the release and extract `Launchpad_Extended/` into your Ableton `User Library/Remote Scripts/` directory, then select **Launchpad Extended** with the Launchpad Pro MK3 DAW/Port 3 interface in Live.

> **Note:** Physical firmware flashing has been verified on **Windows 11 x64** (`Ableton Live 13 Beta`). macOS CoreMIDI and Linux ALSA port-detection paths (`LPProMK3 Bootloader` / `LPProMK3 MIDI|DAW|DIN`) are covered by automated unit tests and CI on `macos-latest` and `ubuntu-latest`, pending physical verification by macOS/Linux testers.

---

## Customization (`prefs.json`)

**Launchpad Extended** works immediately with zero configuration, storing user overrides in:
- **Windows**: `%APPDATA%\Launchpad-Extended\prefs.json` *(automatically reads legacy `%APPDATA%\ScaleBridge-Native\prefs.json` if present)*
- **macOS / Linux**: `~/Launchpad-Extended/prefs.json`

Example optional configuration:

```json
{
  "color_mode": -1,
  "sync_mode": "bidirectional",
  "play_mode": "native"
}
```

| Key | Options | Default |
| --- | --- | --- |
| `color_mode` | `-1` (selected Live track hue), `0` (Novation stock), `1` (by degree), `2` (by interval), `3` (ROLI Rainbow pitch class) | `-1` |
| `sync_mode` | `"bidirectional"`, `"live_master"`, `"launchpad_master"`, `"locked"` | `"bidirectional"` |
| `play_mode` | `"native"` (respects on-device NAFFS flash memory), `"always_scale"`, `"always_chromatic"`, `"remember_last"` | `"native"` |

---

## Verification Transparency

We strictly distinguish hardware-tested behavior from emulation and host unit tests:

- **Physically verified on Launchpad Pro MK3 + Windows 11 x64 + Ableton Live 13**:
  - Live 13 scale sync (native and custom scales), Note Scale, Note Chromatic (`Overlap 3` & `1 row/oct`), Chord triads, Sequencer Play Area (`Scale` track CH2), and live harmonic adaptation of pre-programmed Sequencer steps.
  - Selected-track ROLI-style LED colors and degree palettes across Note Mode and Sequencer Play Area.
  - Bidirectional `Launchpad <-> Live -> ROLI Piano M` sync and USB hot-replug while Live is open.
  - Full **NAFFS v3** on-device persistence: disconnecting/reconnecting USB preserves `Chromatic/Scale` play mode, `Overlap`, `Root`, and `Scale` (both manual hardware changes and changes sent from Ableton Live), while keeping User Projects intact.
  - **Enhanced Chord Mode (`v1.1.0`)**: Right-column modifiers (`Maj`, `Min`, `Sus/Dim`, diatonic/explicit `7th` & `9th`, `Inv`, `Voicing`, `Latch`), zero-retrigger *legato morphing*, right-column LED feedback, and zero Live DAW Scene Launch conflict.
- **Verified offline in ARM Thumb-2 Unicorn emulation + strict 16 MB SPI NOR flash model (`test_v2_exp.py`, `test_chord_mods.py`)**:
  - All `35` Live 13 scales × `12` roots (`420` combinations) across Scaler, Note, Chord (including 8–10 note scales), Sequencer Play Area, and Root/Type views with zero firmware assertions.
  - All `16` explicit Chord Mode qualities/extensions, diatonic `7th`/`9th` across Major/Dorian/5-note/8-note scales, inversions, Close/Open/Drop-2 voicings, Latch, polyphonic shared-note refcounting, `0x0C..0x8B` range clamping, and right-column LED rendering (`test_chord_mods.py`).
  - Real build `483` NAFFS filesystem (`naffs_init`/`write`/`cleanup`/cold SRAM wipe remount) confirming strict deduplication, legacy `v2` upgrade compatibility, and byte-for-byte preservation of Novation's Global Settings, Projects 1 & 64, Custom Mode 1, and Metadata.
- **Standalone Windows EXE**: Built and verified offline in an isolated environment (`PATH` stripped of Python and `uv`) with `--check-only` (`14,338` SysEx frames verified); full GUI wizard tested via mocked MIDI.

---

## Documentation Index

- [FIRMWARE.md](FIRMWARE.md) — Source build reproduction, expected SHA-256 checksums, and recovery guidance.
- [docs/V2_PROTOCOL.md](docs/V2_PROTOCOL.md) — `LPS\x01`–`LPS\x07` SysEx spec, 240-byte RAM sideband, `ChordMode` modifier architecture, and NAFFS v3 record layout.
- [docs/SCALE_COMPATIBILITY.md](docs/SCALE_COMPATIBILITY.md) — Full Ableton Live 13 scale inventory and compatibility matrix.
- [CHANGELOG.md](CHANGELOG.md) — Version history (`v1.1.0`, `v1.0.1`, `v1.0.0`, `v1.0.0-rc.2`, `v1.0.0-rc.1`).

---

## Credits & License

- Inspired by [ROLI for Live](https://github.com/ehsuun/ROLI-for-Live).
- Build formatting tools adapted from [launchpad-core-firmware](https://github.com/anthonyhfm/launchpad-core-firmware) (`CoreFW`), while preserving Novation's native synthesis/sequencer engine.
- Original code, ARM assembly patches, documentation, and tooling in this repository are licensed under the **MIT License** — see [LICENSE](LICENSE) for full scope (does not cover or distribute Novation firmware or Ableton built-in scripts). Independent project; not affiliated with Novation or Ableton.
