from pathlib import Path
frames=Path('refs/protocol/483.syx').read_bytes().split(b'\xf7')[2:-1]
def unpack(m):
    return (int(''.join(f'{v:07b}' for v in m[6:]),2)>>3).to_bytes(32,'big')
blocks=[unpack(m) for m in frames]
data=blocks[-1]+b''.join(blocks[:-1])
