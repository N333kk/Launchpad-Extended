# ScaleBridge Native

**Change the key in Ableton Live. Keep playing on your Launchpad Pro MK3.**

ScaleBridge connects Live's global root and scale to the Launchpad's own
Note, Chord and Sequencer modes. It pairs an extension to Novation firmware
1.2.2 (build 483) with a MIDI Remote Script that inherits Live's bundled
Launchpad Pro MK3 surface. No Max for Live, Custom Mode or MIDI effect required.

**[Download the Windows x64 installer](https://github.com/N333kk/ScaleBridge-Native/releases/download/v1.0.0-rc.2/ScaleBridge-Native-Windows-x64.exe)** · [Release notes](https://github.com/N333kk/ScaleBridge-Native/releases/tag/v1.0.0-rc.2) · [Firmware & recovery](FIRMWARE.md)

> **RC2 is an installer update.** If RC1 already works, keep playing. The
> firmware and Remote Script are unchanged. Choose **Script only** to set
> up another PC with an already extended controller.

## Hear the difference

Play a melody, hold its fingering constant, then change the key in Live.
Changing the **root** moves the music to a different pitch. Changing the
**scale** changes the distances between notes. The Launchpad generates the
new pitches itself, before the MIDI reaches your instrument in Live.

| Where you play | What follows Live |
| --- | --- |
| **Note / Scale** | Pads follow scale degrees. Switch C major to C minor and the third, sixth and seventh drop a semitone. The root pads can stay in the same places. |
| **Note / Chromatic** | All twelve pitches remain available. Highlighting shows which ones belong to the scale. Changing only the root can transpose the grid without moving the lights. |
| **Chord** | The orange triad column follows the harmony. The same tonic pad can give you C major, C minor or D major without leaving Chord. |
| **Sequencer / Scale tracks** | Change the harmony of a running pattern without re-entering the steps. The rhythm stays in place while upcoming notes follow the new scale. |
| **Session** | Keep the original Live workflow for clips, scenes and track controls. No extra Session gesture is required. |

**Try it:** program the first, third, fifth and sixth degrees on a Scale
track. Start in D natural minor: **D – F – A – B♭**. Switch Live to D Dorian
and listen for **D – F – A – B**. Only the sixth moves. Switch back to
recover the original phrase. This example concerns Scale tracks, not Drum
tracks, saved chord slots or recorded MIDI clips in Live.

## Which scales work?

Live is the master. NativeLab compares the **intervals**, not the displayed
name, with the [16 patterns in build 483](LPP3_NativeLab/protocol.py).
An exact match works in any of the 12 keys. On identification, the script
reads the current Set, so it also catches up after reconnection.

If the interval pattern is unsupported or Live's global Scale mode is off,
the script sends nothing. The Launchpad keeps the last valid root and scale.
It never silently substitutes a nearby scale. The Chromatic / Scale switch
is a separate choice on the device; it may start in Chromatic.

**Roadmap:** support the full Ableton Live scale library, including scales
with no native equivalent. This needs a way to represent additional intervals
on the device, not just more names in a lookup table. It is not in RC2.
Bidirectional control and per-clip switching are also outside this release.

## Windows setup

Tested configuration: **Windows 11 x64, Ableton Live 13 Beta 13.0b26,
Launchpad Pro MK3**. Not the 2015 Pro, Mini or X. This independent project
is not affiliated with Novation or Ableton.

The portable installer runs offline. No separate Python, uv, Git, terminal
or dependency installation. You supply an **original, unmodified Novation
Pro MK3 build 483 .syx** file. Neither firmware image is distributed.
The installer applies the changes in memory and checks both SHA-256 hashes.
Your original file is not changed or uploaded.

**Before you begin:** back up projects and Custom Modes, save your Live Set,
close Live and Components, and read [recovery notes](FIRMWARE.md). This is
experimental firmware. Failure or power loss can prevent startup. Recovery
has not been tested on a failed device. The executable is unsigned; verify
its SHA-256 against the release before running it.

1. **Firmware.** Run the EXE and click **Choose .syx file**. Select your
   original build 483 file. An incompatible file stops here. If your device
   already has ScaleBridge, click **Script only** and skip step 3.
2. **Live library.** Confirm your User Library or click **Browse**. Select
   the library itself, not its Remote Scripts folder. Click **Install script**.
   A differing installation is never overwritten. Cancelling later leaves
   the script installed.
3. **Device.** Connect only one Pro MK3. When prompted, unplug USB, hold
   **Setup**, reconnect USB, then release Setup when bootloader mode appears.
   Wait for Windows, click **Check device** and verify the target in the
   confirmation dialog. A port name is not proof of hardware identity.
   Confirm only if ready to write. Do not disconnect or interrupt power.
   Wait for the normal MIDI ports to return. Do not retry a failed write blindly.
4. **Live.** Start Live. In **Link, Tempo & MIDI** select **LPP3 NativeLab**
   once, with **LPProMK3 MIDI (Port 3)** for input and output. Do not assign
   a second surface to those ports. Use the main MIDI input for playing notes.
   The installer does not change your Live preferences.

### Verify with your ears

Enable Live's global Scale mode, select **Note → Scale** on the controller
and play the bottom row in C major, then C minor. Listen for E, A and B
moving down one semitone. The normal ports returning alone does not confirm
the firmware. Check Live's Log.txt for NativeLab identified and NativeLab TX.
TX records a host send, not a device acknowledgement.

To remove the script, deselect it, close Live and move LPP3_NativeLab out
of User Library/Remote Scripts. Choose the stock surface after restarting.
This does not restore factory firmware.

## Evidence and source

On one physical unit, all 72 notes across 18 passes of a four-step melody
followed the selected degrees. Note, triads, Session, changing Sets and USB
reconnection were also checked. The 192 root/scale pairs were tested in
emulation, not exhaustively on hardware. RC2 builds the same verified image
as RC1. The GUI transfer path has been tested with simulated MIDI, not a
second physical firmware write.

See [FIRMWARE.md](FIRMWARE.md) for source builds and recovery. The legacy
Python wizard remains available for developers. The Live script runs inside
Live's own Python environment. Do not post firmware images or private logs.

## Credits

Inspired by [ROLI for Live](https://github.com/ehsuun/ROLI-for-Live).
Source builds use [CoreFW tools](https://github.com/anthonyhfm/launchpad-core-firmware)
for format conversion, not the CoreFW firmware. The original Live script is
imported at runtime. Third-party notices are available inside the installer.
No open-source license has been selected for this snapshot.
