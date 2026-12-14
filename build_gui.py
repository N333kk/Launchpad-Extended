"""Build the portable Windows wizard from two verified local images."""
import hashlib
import importlib.metadata as meta
from pathlib import Path
import struct
import subprocess
import sys
import install


def build(stock, lab):
    a = install.check(stock.read_bytes(), install.STOCK, 'factory')
    b = install.check(lab.read_bytes(), install.LAB, 'lab')
    if len(a) != len(b):
        raise ValueError('Size mismatch')
    out = Path('build')
    out.mkdir(exist_ok=True)
    (out / 'changes.dat').write_bytes(
        b''.join(struct.pack('<IB', n, x ^ y) for n, (x, y) in enumerate(zip(a, b)) if x != y)
    )
    notices = []
    for pkg in ('mido', 'python-rtmidi', 'packaging'):
        for file in meta.files(pkg):
            if 'dist-info' in str(file) and 'LICENSE' in file.name:
                notices.append(pkg + ' ' + meta.version(pkg) + '\n' + file.read_text())
    for file in [Path(sys.base_prefix) / 'LICENSE.txt', *Path(sys.base_prefix).glob('tcl/*/license.terms')]:
        if file.is_file():
            notices.append(file.read_text(encoding='utf8', errors='replace'))
    (out / 'Notices.txt').write_text('\n\n'.join(notices), encoding='utf8')
    cmd = [
        sys.executable, '-m', 'PyInstaller', '--clean', '--noconfirm', '--onefile',
        '--windowed', '--noupx', '--name', 'Launchpad-Extended-Windows-x64',
        '--hidden-import', 'mido.backends.rtmidi', '--collect-all', 'rtmidi',
        '--add-data', 'build/changes.dat:.',
        '--add-data', 'build/Notices.txt:.',
        '--add-data', 'Launchpad_Extended/*.py:Launchpad_Extended',
    ]
    ico = Path('assets/icon.ico')
    png = Path('assets/icon.png')
    if ico.is_file():
        cmd.extend(['--icon', str(ico), '--add-data', 'assets/icon.ico:assets'])
    if png.is_file():
        cmd.extend(['--add-data', 'assets/icon.png:assets'])
    cmd.append('gui.py')
    subprocess.run(cmd, check=True)
    exe = Path('dist/Launchpad-Extended-Windows-x64.exe')
    print(hashlib.sha256(exe.read_bytes()).hexdigest(), exe)


if __name__ == '__main__':
    build(*map(Path, sys.argv[1:]))
