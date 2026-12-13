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

The build and tests do not send MIDI. Read the upstream CoreFW manual
flashing documentation before using any separate sender. Close Live and other
MIDI clients first. Never send to a performance port or a different model.
Use a reliable USB connection and do not disconnect during a transfer.
This release has no unattended firmware installer.

For factory recovery consult [Novation Components firmware reinstall](https://support.novationmusic.com/hc/en-gb/articles/360002211360-Updating-firmware-using-Novation-Components).
The tester observed the Reinstall firmware option in bootloader mode but did
not perform a recovery. A local file backup cannot guarantee hardware recovery.
