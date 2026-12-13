"""Read-only format comparison. No MIDI backend or device access."""
from pathlib import Path
import contextlib, hashlib, io, sys, tempfile
sys.path.insert(0,str(Path('refs/corefw/tools').resolve()))
import flash,syxtool
src=Path('refs/protocol/483.syx')
raw=src.read_bytes()
digest=hashlib.sha256(raw).hexdigest()
assert digest=='35d5572942cd9a1d2d5099f4c3533ef888ac7eaffe5a832f6ad2977f2aa22a37'
frames=flash.parse_sysex_messages(raw)
assert b''.join(frames)==raw
assert all(all(x<128 for x in f[1:-1]) for f in frames)
print('CoreFW parser:',len(frames),'frames;',len(raw),'bytes; exact reassembly')
with contextlib.redirect_stdout(io.StringIO()):
    from inspect483 import data
with tempfile.TemporaryDirectory() as td:
    dest=Path(td)/'comparison.bin'
    with contextlib.redirect_stdout(io.StringIO()):
        syxtool.syxtobin(str(src),str(dest))
    alt=dest.read_bytes()
print('decoded sizes:',len(data),len(alt),'identical:',data==alt)
assert data==alt
assert src.read_bytes()==raw and 'mido' not in sys.modules
print('OK source unchanged; MIDI backend not loaded')
