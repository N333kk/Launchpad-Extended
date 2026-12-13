# Firmware build and recovery

For experienced testers with a Launchpad Pro MK3 only. A complete image is
generated locally using a separately obtained, unmodified Novation build 483
file. Do not upload either image. This is not an official firmware update.

## Reproduce the RC1 image

From the repository root, using Git, uv and Python 3.12:

~~~powershell
git clone https://github.com/anthonyhfm/launchpad-core-firmware.git refs/corefw
git -C refs/corefw checkout 9fdc7bc54abac5e450be3cc5555b65b6522055e3
~~~

Place your own factory file in refs/protocol/483.syx. The build rejects
other input. Do not use optimized Python (-O); validation relies on assertions.

~~~powershell
uv run --python 3.12 --with keystone-engine --with unicorn python -B build_lab483.py
uv run --python 3.12 --with keystone-engine --with unicorn python -B test_lab483.py
~~~

| File | Expected SHA-256 |
| --- | --- |
| refs/protocol/483.syx | 35d5572942cd9a1d2d5099f4c3533ef888ac7eaffe5a832f6ad2977f2aa22a37 |
| Lab483/ScaleBridge-ProMK3-483-LAB.syx | 98f40ecb67dfbff88cb341a1a05b934b6f9aad6a7342bb89190cec7003abd2f5 |

Both images report build 483. Do not identify them by version number alone.
The test reopens the generated image and exercises selected initialization
and receive paths with simulated memory and allocation, 192 root/scale pairs
and repeats. It does not emulate a full boot, USB, scheduling or recovery.

## Hardware

Use the guided wizard in [README.md](README.md) for a supervised install. Both gui.py and the optional install.py wizard require explicit confirmation before sending firmware. The manual build and emulator tests above never send MIDI. If a transfer fails, keep USB power stable, record the error and do not retry during an active transfer.

For factory recovery consult [Novation Components firmware reinstall](https://support.novationmusic.com/hc/en-gb/articles/360002211360-Updating-firmware-using-Novation-Components).
The tester observed the Reinstall firmware option in bootloader mode but did
not perform a recovery. A local file backup cannot guarantee hardware recovery.



## Windows GUI build (maintainers only)

End users need only the EXE. For a build from source, first follow the
RC1 image reproduction steps above. On Windows x64, from the repository root:

~~~powershell
uv run --python 3.12 --with pyinstaller==6.22.3 --with mido==1.3.3 --with python-rtmidi==1.5.8 python build_gui.py refs/protocol/483.syx Lab483/ScaleBridge-ProMK3-483-LAB.syx
uv run --python 3.12 --with mido==1.3.3 --with python-rtmidi==1.5.8 python -B -m unittest test_gui test_wizard
~~~

The build checks both hashes before deriving a sparse set of byte changes.
PyInstaller bundles those differences, the Remote Script, runtime and MIDI
dependencies. Neither complete image is packaged. The EXE verifies the input
and the generated output against the hashes above. No online tools are fetched
by the GUI. A local smoke test opens no MIDI ports and uses a temporary library.
Specify a new, non-existing report path:

~~~powershell
Start-Process -Wait -FilePath .\dist\ScaleBridge-Native-Windows-x64.exe -ArgumentList '--check-only refs/protocol/483.syx check-report.txt'
Get-Content .\check-report.txt
~~~
