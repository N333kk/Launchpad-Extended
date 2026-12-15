# Launchpad Extended v1.1.0

**Enhanced Chord Mode release — adds real-time right-column chord qualities, diatonic/explicit 7th & 9th extensions, inversions, Close/Open/Drop-2 voicings, one-handed Latch, and zero-retrigger *legato morphing* to the Novation Launchpad Pro MK3.**

## What Is New in v1.1.0

- **8 Right-Column Chord Modifiers (`Patterns` .. `Print to Clip`, buttons `16..23`)**:
  - **Qualities (`Maj`, `Min`, `Sus / Dim`)**: Shape any pad in columns `0..4` or column `5` into Major, Minor, `Aug` (`Maj + Min`), `Sus4`, `Sus2` (`Maj + Sus`), `Dim` (`Min + Sus`), or `Dim7` (`Maj + Min + Sus + 7th`).
  - **Diatonic & Explicit Extensions (`7th`, `9th`)**: Pressing `7th` or `9th` alone automatically chooses the **diatonic** 7th/9th for each scale degree across your active Ableton Live / Launchpad scale; combining with `Maj`/`Min`/`Sus` forces explicit chords (`Maj7`, `m7`, `Dom7`, `m7♭5`, `7sus4`, `add9`, `Maj9`, `m9`, `Dom9`).
  - **Inversions (`Inv`) & Voicings (`Voicing`)**: Cycle **Root → 1st → 2nd → 3rd** inversion and **Close → Open/Spread → Drop-2** spreads live on the fly.
  - **One-Handed `Latch`**: Lock active quality/extension buttons to play progressions single-handedly; tap modifiers to toggle them or tap `Latch` again to clear.
- **Zero-retrigger *legato morphing* & Chord Bank compatibility**: Holding a pad and adding, removing, or switching modifiers updates only changed notes without cutting or retriggering the root or shared tones across up to `8` simultaneous pads (`cm_slots[8]`), while keeping Novation's stock Chord Mode, Chord Bank recording (cols `6..7`), Octave Up/Down, and Live DAW Scene Launch separation intact.
- **Firmware & Verification**: Sideband expanded cleanly to `240` bytes (`0x4D04E`, `5,088` bytes total flash code used out of `16,376` free), physically verified on Launchpad Pro MK3 + Live 13 Beta (`v1.0.1` Remote Script `Launchpad_Extended` remains unchanged).

## Downloads & SHA-256 Checksums

- **`Launchpad-Extended-Windows-x64.exe`** — Portable offline Windows 11 x64 GUI installer *(no Python, uv, or Git required)*
  - Size: `14,805,039` bytes
  - SHA-256: `f35b641d15aaf18d466b10f64ec4dcc2d120899ab0b5dc9f27203ff75c50c894`
- **`Launchpad-Extended-RemoteScript-v1.1.0.zip`** — Standalone `Launchpad_Extended` Ableton Remote Script *(for macOS, Linux, or Windows "Script only" setups)*
  - Size: `12,500` bytes
  - SHA-256: `af63e9ff96004228863720dab5b515a57c154c8d523e46d5c8a3407dd72949e`
- **`SHA256SUMS.txt`** — Checksums for all release assets (`212` bytes, SHA-256 `22235166104184a7460bacfc10f6a2d1339259dec51c8412bafc81b9be8a5f03`).

## Notes for Upgraders & Testers

- **Upgrading from `v1.0.x`?** Re-flash the `v1.1.0` firmware using **`Launchpad-Extended-Windows-x64.exe`** (or `uv run --python 3.12 --script gui.py` on macOS/Linux). If `Launchpad_Extended` is already installed in your User Library, you do not need to reinstall the Remote Script separately.
- **Requirements**: An unmodified local copy of **Novation Pro MK3 1.2.2 (build 483)** `.syx` (`630,829` bytes, `SHA-256: 35d5572942cd9a1d2d5099f4c3533ef888ac7eaffe5a832f6ad2977f2aa22a37`), downloadable directly from Novation's official server as [launchpadpromk3-firmware-483.syx](https://components.novationmusic.com/api/v2/firmwares/153/file) (official downloads & recovery: [Novation Launchpad Pro MK3 Downloads](https://downloads.novationmusic.com/novation/launchpad-mk3/launchpad-pro-mk3-0)). Neither original nor patched firmware images are hosted in this repository.

See [README](https://github.com/N333kk/Launchpad-Extended/blob/v1.1.0/README.md) and [FIRMWARE.md](https://github.com/N333kk/Launchpad-Extended/blob/v1.1.0/FIRMWARE.md) for setup, customization (`prefs.json`), and recovery instructions.
