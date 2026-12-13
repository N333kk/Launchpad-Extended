# ScaleBridge Native

**Change the key in Ableton Live and play it on the native Launchpad Pro [MK3] grid.**

ScaleBridge pairs a small extension to Novation firmware 1.2.2 (build 483)
with a Python MIDI Remote Script that subclasses the Launchpad Pro MK3
control surface shipped with Live. It does not replace Session with a custom
grid, transpose notes after they reach Live, or require Max for Live.

**v1.0.0-rc.1 | Experimental | Windows 11 | Live 13 Beta 13.0b26**

Independent project, not affiliated with or supported by Novation or Ableton.
Only the Pro MK3 was tested. Do not use this with the original Pro, X or Mini.
This is source for the extension, not source for Novation firmware.

## Hear the difference

Program degrees 1, 3, 5 and 6 on a Scale sequencer track. Keep the pattern
running and change the global scale in Live:

| Live | Notes captured from the same pattern |
| --- | --- |
| C major | C E G A |
| C natural minor | C Eb G Ab |
| D natural minor | D F A Bb |
| D Dorian | D F A B |
| G major | G B D E |
| C major again | C E G A |

On the test unit all 72 notes across 18 passes matched. D Dorian changed
only the sixth. This describes playback, not how patterns are stored.
Drum tracks, arbitrary saved chords and all firmware revisions are not covered.

- **Note / Scale:** the pitches follow Live. Root positions can stay fixed.
- **Note / Chromatic:** scale highlighting changes while the fingering stays familiar.
- **Chord:** the same orange triad pad played C, Cm, D and Gm.
- **Session:** uses the bundled Live surface. Clip launching and switching
  back to Note and Chord were checked by the tester.
- **Reconnect:** the script resends after identification, including on Set changes.

## Before installing

Both components are required. The stock firmware ignores the experimental
message. The guided installer can flash firmware after explicit confirmation. There is no bundled factory or modified
firmware image. If the device already runs the RC1 extension, skip the build.

Firmware modification can leave a unit unbootable. Back up projects and
custom modes first. Review [the build and recovery notes](FIRMWARE.md)
before deciding whether to proceed. Physical recovery was not tested.

## Guided Windows installation

**Experimental firmware can leave the controller unable to start.** Read
[FIRMWARE.md](FIRMWARE.md), back up your projects and Custom Modes, and check
that you can reach the manufacturer's recovery screen before proceeding.

1. Download **ScaleBridge-Windows-v1.0.0-rc.1.zip** from [Releases](https://github.com/N333kk/ScaleBridge-Native/releases)
   and extract the entire folder. Install [uv](https://docs.astral.sh/uv/)
   if it is not already on your PATH. Internet is required for Python,
   pinned dependencies and two hash-checked CoreFW tools.
2. Save your Live Set. Close Live, Components and MIDI utilities. Connect
   only one Pro MK3. Keep the computer powered and disable sleep for this session.
3. Double-click **Install-Windows.cmd**. Paste the path to your own original
   Novation Pro MK3 build 483 .syx file. Do NOT supply a modified image.
   The wizard verifies the input, builds locally and runs the emulator tests.
   It does not upload your image or include it in the download.
4. Confirm the detected Live User Library or type its full path. The wizard
   installs the script or verifies an identical copy. A different copy stops
   installation. Cancellation after this step leaves the script installed.
5. **Only when prompted**, unplug the Launchpad USB cable. Hold **Setup**,
   reconnect USB, then release Setup when bootloader mode appears. Once
   Windows detects it, press Enter. Check the displayed target carefully.
   The name check is not hardware authentication.
6. Type **FLASH 483** only if you accept the risk. Do not disconnect,
   close the console or interrupt power during transfer. If it stops or the
   normal ports do not return, do not blindly repeat the transfer. Read the
   recovery section. The wizard never retries a write automatically.
7. Open Live, select **LPP3 NativeLab** with Port 3 for both directions
   as described below, and perform the Note test. Live preferences are not edited.

**Dry run:** from PowerShell in the extracted directory, run:
~~~powershell
uv run --python 3.12 --script install.py --check-only "C:\path to\483.syx"
~~~
This checks the image and emulator without installing or opening MIDI.
The guided wrapper was tested in dry-run and mocked-device tests; the
physical RC1 transfer used the same CoreFW sender separately, not this wrapper.
If RC1 already works on your device, do not flash again.

## Remote Script only (already running ScaleBridge)


1. Save your Set and close Live. Extract the Windows release ZIP.
2. Run the following in PowerShell from the extracted directory, or copy
   LPP3_NativeLab into the Remote Scripts folder of your Live User Library.
   Keep the folder name unchanged. The installer refuses to overwrite an existing copy.

~~~powershell
.\Install-RemoteScript.ps1
~~~

The default reads Library.cfg for Live 13.0b26. To specify another library:

~~~powershell
.\Install-RemoteScript.ps1 -UserLibrary "D:\Music\User Library"
~~~

3. Restart Live. In Link, Tempo & MIDI select LPP3 NativeLab once, using
   LPProMK3 MIDI (Port 3) for both input and output. Do not assign another
   Launchpad control surface to those ports. Use the main MIDI input for notes.
4. Enable Live's global scale. In Note / Scale switch C major to C minor:
   E, A and B should become Eb, Ab and Bb. No project reload is needed.

To remove the script, deselect it in Live, close Live and move only the
LPP3_NativeLab folder out of Remote Scripts. Select the stock surface after
restarting. This does not restore factory firmware.

## Limits and troubleshooting

Sync is one-way, from Live. The script waits for two identical display ticks,
matches exact interval tuples and sends no update for unsupported scales or
when global scale mode is off. The last device scale remains active. See
[LPP3_NativeLab/protocol.py](LPP3_NativeLab/protocol.py) for all 16 mappings.
The device may start in Chromatic; the extension does not force Scale mode.
No per-clip sync, acknowledgement, automatic retry on silent loss or reverse sync.

Check Live's Log.txt for NativeLab identified and NativeLab TX. TX reports
a host send, not a device acknowledgement. Check Port 3, the firmware build
and the selected scale before reporting a problem. Share only relevant,
redacted lines, never complete logs or firmware images.

## Credits

Inspired by [ROLI for Live](https://github.com/ehsuun/ROLI-for-Live).
The build uses external [CoreFW tools](https://github.com/anthonyhfm/launchpad-core-firmware)
for format conversion, not the CoreFW firmware. The original Live script
is imported at runtime, not redistributed. Third-party components retain
their own terms. No open-source license has been selected for this snapshot.

