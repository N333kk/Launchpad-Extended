"""Build the portable Windows wizard from two verified local images."""
from pathlib import Path
import importlib.metadata as meta
import struct, sys, subprocess, hashlib
import install

def build(stock, lab):
    a=install.check(stock.read_bytes(),install.STOCK,'factory')
    b=install.check(lab.read_bytes(),install.LAB,'lab')
    if len(a)!=len(b): raise ValueError('Size mismatch')
    out=Path('build')
    out.mkdir(exist_ok=True)
    (out/'changes.dat').write_bytes(b''.join(struct.pack('<IB',n,x^y)
        for n,(x,y) in enumerate(zip(a,b)) if x!=y))
    notices=[]
    for pkg in ('mido','python-rtmidi','packaging'):
        for file in meta.files(pkg):
            if 'dist-info' in str(file) and 'LICENSE' in file.name:
                notices.append(pkg+' '+meta.version(pkg)+'\n'+file.read_text())
    for file in [Path(sys.base_prefix)/'LICENSE.txt',*Path(sys.base_prefix).glob('tcl/*/license.terms')]:
        if file.is_file():notices.append(file.read_text(encoding='utf8',errors='replace'))
    (out/'Notices.txt').write_text('\n\n'.join(notices),encoding='utf8')
    subprocess.run([sys.executable,'-m','PyInstaller','--clean','--noconfirm','--onefile',
        '--windowed','--noupx','--name','ScaleBridge-Native-Windows-x64',
        '--hidden-import','mido.backends.rtmidi','--collect-all','rtmidi',
        '--add-data','build/changes.dat:.','--add-data','build/Notices.txt:.',
        '--add-data','LPP3_NativeLab/*.py:LPP3_NativeLab','gui.py'],check=True)
    exe=Path('dist/ScaleBridge-Native-Windows-x64.exe')
    print(hashlib.sha256(exe.read_bytes()).hexdigest(),exe)

if __name__=='__main__':build(*map(Path,sys.argv[1:]))
