# Firmware Build & Recovery

For testers and contributors using a **Novation Launchpad Pro MK3**. A complete `.syx` firmware image is generated strictly on your local machine from your separately obtained, unmodified Novation `1.2.2` build `483` firmware file. Neither image is distributed or uploaded by this project.

## Reproduce the v1.1.0 Image

From the repository root using Git, [uv](https://docs.astral.sh/uv/), and Python 3.12:

```powershell
git clone https://github.com/anthonyhfm/launchpad-core-firmware.git refs/corefw
git -C refs/corefw checkout 9fdc7bc54abac5e450be3cc5555b65b6522055e3
```

Download the unmodified Novation Pro MK3 `1.2.2` (build `483`) firmware directly from Novation's official Components server — [launchpadpromk3-firmware-483.syx](https://components.novationmusic.com/api/v2/firmwares/153/file) (see also [Novation Launchpad Pro MK3 Downloads](https://downloads.novationmusic.com/novation/launchpad-mk3/launchpad-pro-mk3-0)) — and save it at `refs/protocol/483.syx` (the build validates its SHA-256 and rejects any other file):

```powershell
New-Item -ItemType Directory -Force -Path refs/protocol | Out-Null
Invoke-WebRequest -Uri "https://components.novationmusic.com/api/v2/firmwares/153/file" -OutFile "refs/protocol/483.syx"
```

```bash
# macOS / Linux
mkdir -p refs/protocol
curl -fL "https://components.novationmusic.com/api/v2/firmwares/153/file" -o refs/protocol/483.syx
```

Do **not** run Python with `-O` because verification relies on assertions.

```powershell
uv run --python 3.12 --with keystone-engine --with unicorn python -B build_v2_exp.py
uv run --python 3.12 --with keystone-engine --with unicorn python -B test_v2_exp.py
uv run --python 3.12 --with keystone-engine --with unicorn python -B test_chord_mods.py
```

| File | Expected SHA-256 |
| --- | --- |
| `refs/protocol/483.syx` | `35d5572942cd9a1d2d5099f4c3533ef888ac7eaffe5a832f6ad2977f2aa22a37` |
| `Lab483/ScaleBridge-ProMK3-483-V2-EXP.syx` | `ee25bb7ca98628d3e35f5521c2fb1489b4fba3746e9525862793aa1742be1634` |

Both images still identify themselves as build `483`; distinguish them by SHA-256 or protocol (`LPS\x01..07`) response rather than firmware version number alone. `test_v2_exp.py` verifies all `420` root × Live 13 scale pairs, LED coloring, bidirectional SysEx, and the real build `483` `NAFFS` filesystem over a strict 16 MB SPI NOR model, and `test_chord_mods.py` verifies all right-column Chord Mode modifiers, voicings, inversions, latch, and polyphonic refcounting in Unicorn emulation, though emulation is still no substitute for hardware power-cycle checks.

To install from source interactively on **Windows, macOS, or Linux**:

```bash
uv run --python 3.12 --script gui.py
# or headless CLI:
uv run --python 3.12 --script install.py
```

## Hardware Flashing & Recovery

Use the guided GUI wizard (`Launchpad-Extended-Windows-x64.exe` on Windows or `uv run --script gui.py` on macOS/Linux) for a supervised install. Both `gui.py` and `install.py` require explicit confirmation before sending any SysEx frames, and `--check-only` / unit tests never open MIDI ports.

If a transfer is interrupted, keep USB power stable, record any error details, and do not retry blindly during a partial write. To restore stock Novation firmware, enter Bootloader mode (hold **Setup** while connecting USB) and use [Novation Components Firmware Reinstall](https://support.novationmusic.com/hc/en-gb/articles/360002211360-Updating-firmware-using-Novation-Components). Hardware observation confirmed the *Reinstall firmware* flow appears in Components while in Bootloader mode, though recovery from an intentionally bricked flash state was not performed.

## Windows Portable GUI Build (Maintainers Only)

End users on Windows only need the compiled EXE. To build `dist/Launchpad-Extended-Windows-x64.exe` from verified inputs:

```powershell
uv run --python 3.12 --with pyinstaller --with mido==1.3.3 --with python-rtmidi==1.5.8 python -B build_gui.py refs/protocol/483.syx Lab483/ScaleBridge-ProMK3-483-V2-EXP.syx
uv run --python 3.12 --with mido==1.3.3 --with python-rtmidi==1.5.8 python -B -m unittest test_gui test_wizard test_scale_matrix
```

The builder checks both hashes, computes a sparse XOR delta (`changes.dat`), and bundles only the delta, icons, license notices, and `Launchpad_Extended/`. Run the standalone smoke check from a clean directory (with `PATH` stripped of Python and `uv` if testing zero-dependency portability):

```powershell
Start-Process -Wait -FilePath .\dist\Launchpad-Extended-Windows-x64.exe -ArgumentList '--check-only refs\protocol\483.syx check-report.txt'
Get-Content .\check-report.txt
```
