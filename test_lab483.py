from build_lab483 import *
from unicorn import *
from unicorn.arm_const import *
from struct import pack,unpack
sys.path.insert(0,str(Path("Launchpad_Extended").resolve()))
from protocol import encode,SCALES
def run(binary,extended):
    u=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    ram=0x20000000
    app=ram+0x1000
    receiver=ram+0x2000
    mirror=ram+0x3000
    msg=ram+0x4000
    stack=ram+0x8000
    heap=ram+0x9000
    u.mem_map(base,len(binary),UC_PROT_READ|UC_PROT_EXEC)
    u.mem_write(base,binary)
    u.mem_map(ram,0x50000)
    def put(a,*v):u.mem_write(a,pack('<'+'I'*len(v),*v))
    def word(a):return unpack('<I',u.mem_read(a,4))[0]
    def alloc(cpu,pc,size,user):
        nonlocal heap
        n=cpu.reg_read(UC_ARM_REG_R0)
        cpu.reg_write(UC_ARM_REG_R0,heap)
        heap+=(n+7)&~7
        assert heap<ram+0xe000
        cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
    for a in (0x3e38,0x3ed4,0x3f22):
        u.hook_add(UC_HOOK_CODE,alloc,begin=base+a,end=base+a)
    def execute(a,end,*args):
        for i,v in enumerate(args):u.reg_write(UC_ARM_REG_R0+i,v)
        u.reg_write(UC_ARM_REG_SP,stack)
        u.reg_write(UC_ARM_REG_LR,base+end+1)
        u.reg_write(UC_ARM_REG_R4,app)
        u.emu_start(base+a+1,base+end,count=20000)
        assert u.reg_read(UC_ARM_REG_PC)==base+end
        return u.reg_read(UC_ARM_REG_R0)
    put(app+0x10c,0xdeadbeef)
    execute(0x4d046,0x4d066,receiver,0,0,0)
    assert word(ram+0x7c0)==word(app+0x28)
    if extended: assert word(app+0x10c)==0
    u.mem_write(ram+0xe940,b'\x01')
    trace=[]
    def note(cpu,pc,size,user):trace.append(pc-base)
    for a in (0x4e9b8,0x4b1d6,entry):
        u.hook_add(UC_HOOK_CODE,note,begin=base+a,end=base+a)
    def send(b,port=16):
        trace.clear()
        u.mem_write(msg,b)
        execute(0x56da4,0x56ea2,port,0,msg,len(b))
        assert (entry in trace)==extended
        return 0x4e9b8 in trace
    packet=encode(2,(0,2,4,5,7,9,11))
    assert send(packet)
    execute(0x4d2de,0x4d2ee)
    ctrl=word(app+0x10c)
    assert send(packet)
    put(mirror,0x01000207)
    execute(0x4b148,0x6fff0,ctrl,mirror)
    for source in (1,2,16):
        assert send(bytes.fromhex('f0002029020e00f7'),source)
        if source!=16:assert send(packet,source)
    assert send(packet)!=extended
    if extended:
        for steps,index in SCALES.items():
            for root in range(12):
                b=encode(root,steps)
                assert not send(b) and u.mem_read(mirror,2)==bytes([root,index])
                assert not send(b) and 0x4b1d6 not in trace
    else:assert u.mem_read(mirror,2)==bytes([7,2])
    assert u.mem_read(base,len(binary))==binary
    print('OK','LAB 192 pairs + repeats' if extended else 'STOCK ignored','early frames + layout query')
run(data,False)
lab=decode(candidate)
assert lab[:-4]==image[:-4]
run(lab,True)
run(decode(src),False)
assert syxtool.crc32_bitwise(lab[:-8])==int.from_bytes(lab[-4:],'little')
diff=folder/'DIFF_FILE.txt'
diff.write_text('Decoded image: byte index, stock, lab (hex)\n'+''.join(f'{i:06x} {a:02x} {b:02x}\n' for i,(a,b) in enumerate(zip(data,lab)) if a!=b))
print('Internal CRC OK;',len(diff.read_text().splitlines())-1,'changed bytes')

