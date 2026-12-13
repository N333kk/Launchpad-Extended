"""Build only: stock LPP3 483, no MIDI access."""
if not __debug__: raise RuntimeError('Assertions required')
from check_core_transport import *
from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB
folder=Path('Lab483')
candidate=folder/'ScaleBridge-ProMK3-483-LAB.syx'
folder.mkdir(exist_ok=True)
base=0x08010000
start=0x6c000
def asm(s,a):
    return bytes(Ks(KS_ARCH_ARM,KS_MODE_THUMB).asm(s,base+a)[0])
def branch(a,b):
    return asm('bl '+hex(base+b),a)
# Extended adapter owns a three-word MIDI interface alongside the original two words.
entry=start+32
init=asm(f"""
movs r3,#0
str.w r3,[r4,#0x10c]
str r2,[r0,#16]
str r4,[r0,#12]
adr r3,methods
str r3,[r0,#8]
adds r2,r0,#8
b.w {hex(base+0x4eada)}
.align 2
methods:
.word {base+entry+1}
""",start)
assert len(init)<=32
music=asm('\n'.join((Path('ScaleBridge')/f).read_text() for f in ('compat.s','pair.s')),entry)
body=init.ljust(32,b'\xff')+music
image=bytearray(data)
def change(a,old,new):
    assert len(old)==len(new) and image[a:a+len(old)]==old
    image[a:a+len(old)]=new
change(0x4d04e,asm('movs r0,#8',0x4d04e),asm('movs r0,#20',0x4d04e))
change(0x4d060,branch(0x4d060,0x4eada),branch(0x4d060,start))
change(start,b'\xff'*len(body),body)
def decode(p):
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)/'decoded.bin'
        with contextlib.redirect_stdout(io.StringIO()): syxtool.syxtobin(str(p),str(tmp))
        return tmp.read_bytes()
def build():
    product=next(p for p in syxtool.PRODUCTS if p.flag=='/lppmk3')
    with tempfile.TemporaryDirectory() as td:
        inp=Path(td)/'lab.bin'
        out=Path(td)/'lab.syx'
        inp.write_bytes(image)
        with contextlib.redirect_stdout(io.StringIO()):
            syxtool.BinToSyx(product,'483',str(inp),str(out)).convert()
        rebuilt=decode(out)
        assert rebuilt[:-4]==image[:-4] and len(rebuilt)==len(data)
        packed=out.read_bytes()
        packets=flash.parse_sysex_messages(packed)
        assert len(packets)==len(frames) and b''.join(packets)==packed and packets[0]==frames[0]
        assert all(all(x<128 for x in p[1:-1]) for p in packets)
        assert hashlib.sha256(packed).hexdigest()=='98f40ecb67dfbff88cb341a1a05b934b6f9aad6a7342bb89190cec7003abd2f5'
        candidate.write_bytes(packed)
    assert decode(candidate)==rebuilt and src.read_bytes()==raw
    print('LAB',len(packed),hashlib.sha256(packed).hexdigest())
    print('Changed decoded bytes',sum(a!=b for a,b in zip(data,rebuilt)))
if __name__=='__main__':build()

