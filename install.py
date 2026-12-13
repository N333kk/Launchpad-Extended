# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["keystone-engine==0.9.2","unicorn==2.1.4","mido==1.3.3","python-rtmidi==1.5.8"]
# ///
"""Windows installer. Build in a private temporary directory; never upload firmware."""
import argparse, hashlib, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from urllib.request import urlopen
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
STOCK = '35d5572942cd9a1d2d5099f4c3533ef888ac7eaffe5a832f6ad2977f2aa22a37'
LAB = '98f40ecb67dfbff88cb341a1a05b934b6f9aad6a7342bb89190cec7003abd2f5'
URL = 'https://raw.githubusercontent.com/anthonyhfm/launchpad-core-firmware/9fdc7bc54abac5e450be3cc5555b65b6522055e3/tools/'
TOOLS = {'flash.py':'ad1c81d4d1ca01b49abe3b0e4a6614e39660ba92f0f989793ff87a212656b4f2',
         'syxtool.py':'e221ff6258ec03f23cf5819b968cabd3d8e9b3972cef8080c110a9aa7938c9dd'}
FILES = ('__init__.py','protocol.py')

def check(data, expected, label):
    if hashlib.sha256(data).hexdigest()!=expected:
        raise ValueError('Wrong SHA-256: '+label)
    return data

def prepare(stock, work):
    data=check(stock.read_bytes(),STOCK,'expected original Pro MK3 build 483')
    tools=work/'refs/corefw/tools'
    tools.mkdir(parents=True)
    (work/'refs/protocol').mkdir()
    (work/'refs/protocol/483.syx').write_bytes(data)
    for name,digest in TOOLS.items():
        with urlopen(URL+name,timeout=30) as response:
            (tools/name).write_bytes(check(response.read(),digest,name))
    for name in ['ScaleBridge','LPP3_NativeLab']:
        shutil.copytree(ROOT/name,work/name)
    for name in ['build_lab483.py','check_core_transport.py','inspect483.py','test_lab483.py']:
        shutil.copyfile(ROOT/name,work/name)
    for name in ['build_lab483.py','test_lab483.py']:
        subprocess.run([sys.executable,'-E','-B',name],cwd=work,check=True)
    image=work/'Lab483/ScaleBridge-ProMK3-483-LAB.syx'
    check(image.read_bytes(),LAB,'generated image')
    return image

def library():
    cfg=Path(os.environ['APPDATA'])/'Ableton/Live 13.0b26/Preferences/Library.cfg'
    if cfg.is_file():
        lib=ET.parse(cfg).find('.//UserLibrary/LibraryProject')
        if lib is not None:
            return str(Path(lib.find('ProjectPath').get('Value'))/lib.find('ProjectName').get('Value'))
    return ''

def install_script(folder):
    if not folder.is_dir():raise ValueError('Select an existing User Library')
    dest=folder/'Remote Scripts/LPP3_NativeLab'
    source=ROOT/'LPP3_NativeLab'
    if not dest.exists():
        dest.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            stage=Path(tmp)/dest.name
            stage.mkdir()
            for f in FILES:shutil.copyfile(source/f,stage/f)
            stage.rename(dest)
    for f in FILES:
        if (dest/f).read_bytes()!=(source/f).read_bytes():
            raise ValueError('Existing script differs. Back it up and move it outside Remote Scripts.')
    print('Verified Remote Script:',dest)

def boot(midi):
    ports=[]
    for names in [midi.get_input_names(),midi.get_output_names()]:
        found=[n for n in names if re.fullmatch(r'LPProMK3 Bootloader(?: [0-9]+)?',n)]
        if len(found)!=1 or any('LPProMK3 MIDI' in n for n in names):
            raise RuntimeError('Expected exactly one Pro MK3 in bootloader mode, no other Pro MK3.')
        ports.append(found[0])
    return ports[1]

def send(image,midi):
    port=boot(midi)
    print('Target:',port,'| Experimental ScaleBridge 483 LAB. A failed update can prevent startup.')
    if input('Type FLASH 483 to write firmware, anything else cancels: ')!='FLASH 483':
        print('No firmware sent. Remote Script remains installed.')
        return
    if boot(midi)!=port:raise RuntimeError('Port changed; cancelled.')
    check(image.read_bytes(),LAB,'final image')
    sys.path.insert(0,str(image.parents[1]/'refs/corefw/tools'))
    import flash
    print('Do not disconnect USB. Sending once.')
    flash.send_sysex_file(midi,image,port,1.0)
    for _ in range(90):
        time.sleep(1)
        if all(sum('LPProMK3 MIDI' in n for n in names)>=3 for names in
               [midi.get_input_names(),midi.get_output_names()]):
            print('Normal ports returned. Select LPP3 NativeLab in Live with Port 3 in/out.')
            print('Verify the C major to C minor test in README.md. Port return alone is not proof.')
            return
    raise RuntimeError('Normal ports not confirmed. Do not retry automatically. See FIRMWARE.md.')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--check-only',action='store_true')
    parser.add_argument('stock',nargs='?')
    args=parser.parse_args()
    print('Only Launchpad Pro MK3. Back up projects and close Live and Components first.')
    stock=Path(args.stock or input('Original Novation 483 .syx path: ').strip().strip('"'))
    with tempfile.TemporaryDirectory() as tmp:
        image=prepare(stock,Path(tmp))
        if args.check_only:
            print('Verified. No script installed or MIDI opened.')
            return
        default=library()
        folder=input(f'Live User Library [{default}]: ').strip().strip('"') or default
        if not folder or not Path(folder).is_absolute():raise ValueError('Absolute path required')
        install_script(Path(folder))
        print('Connect only ONE Launchpad Pro MK3. Unplug its USB cable, hold Setup,')
        print('reconnect USB, then release Setup once bootloader mode appears.')
        input('Wait for Windows to detect it, then press Enter to inspect ports: ')
        import mido
        send(image,mido)

if __name__=='__main__':
    try:main()
    except Exception as e:
        print('Stopped:',e)
        sys.exit(1)
