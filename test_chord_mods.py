"""Offline Unicorn ARM emulation tests for ScaleBridge v1.1 Enhanced Chord Mode.

Validates right-column chord modifiers (buttons 16..23) in build 483 Thumb-2 flash:
  1. Stock passthrough (cols 0..4 single notes, col 5 stock triad, cols 6..7 bank, btn 8..9 octave)
  2. Explicit qualities & extensions (Maj, Min, Aug, Sus4, Sus2, Dim, Dim7, Maj7, m7, Dom7,
     m7b5, 7sus4, add9, Maj9, m9, Dom9) across cols 0..4 and col 5
  3. Diatonic 7th & 9th across C Major (all 7 degrees), D Dorian, and custom Live 13 scales
     via LPS\\x02 (5-note Pentatonic, 8-note Diminished)
  4. Zero-retrigger legato morphing when holding a pad and changing/combining modifiers
  5. Live Inversions (Root, 1st, 2nd, 3rd) and Voicings (Close, Open/Spread, Drop-2)
  6. Latch mode (btn 23) ON/OFF locking held modifiers, toggling latched bits, and clearing
  7. Polyphonic shared-note safety across simultaneous pads
  8. Extreme low/high range clamping (0x0C..0x8B) with Drop-2 and 3rd Inv, zero firmware asserts
  9. ChordMode::render LED output for right-column buttons (+0x30..+0x47) and col-5 pressed pads
"""
from __future__ import annotations

from pathlib import Path
from struct import pack, unpack
import sys

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB, UC_PROT_EXEC, UC_PROT_READ, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_R4,
    UC_ARM_REG_SP,
)

from build_v2_exp import BASE, build

sys.path.insert(0, str(Path(__file__).resolve().parent / 'Launchpad_Extended'))
import protocol  # noqa: E402


def pad_id(row_from_bottom: int, col: int) -> int:
    """Convert (row 0..7 bottom-to-top, col 0..7 left-to-right) to Novation pad_id (top-to-bottom)."""
    return (7 - row_from_bottom) * 8 + col


def run_chord_mods_tests() -> None:
    _, v2_bin, offs = build()

    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    ram = 0x20000000
    app = ram + 0x1000
    receiver = ram + 0x2000
    mirror = ram + 0x3000
    msg = ram + 0x4000
    stack = ram + 0x8000
    heap = ram + 0x9000

    # ChordMode object & collaborator RAM layout
    chord_mode = ram + 0x18000       # 0x500 bytes
    canvas_holder = ram + 0x18600
    canvas = ram + 0x18620           # 0x150 bytes
    fixed_vel_model = ram + 0x18800
    fixed_vel_vals = ram + 0x18840
    oct_model = ram + 0x18900
    oct_vals = ram + 0x18940
    triad_notify = ram + 0x18980
    chord_notify = ram + 0x18A00
    note_sender = ram + 0x18B00
    note_sender_vt = ram + 0x18B40
    subview_vt = ram + 0x18C00
    sub_holders = ram + 0x18D00      # 5 * 0x10 holders + backing buffers

    # Stub addresses inside 0x6FFxx unused/sandbox area for NoteSender & passthrough spies
    # Note: flash end is 0x6FFF8, so place NoteSender stub thumb instructions at 0x6FF20/0x6FF30 or hook!
    note_on_stub = BASE + 0x6FF00
    note_off_stub = BASE + 0x6FF10

    u.mem_map(BASE, len(v2_bin), UC_PROT_READ | UC_PROT_EXEC)
    u.mem_write(BASE, v2_bin)
    u.mem_map(ram, 0x50000)

    def put(addr: int, *words: int) -> None:
        u.mem_write(addr, pack('<' + 'I' * len(words), *words))

    def word(addr: int) -> int:
        return unpack('<I', u.mem_read(addr, 4))[0]

    def alloc(cpu, pc, size, user):
        nonlocal heap
        n = cpu.reg_read(UC_ARM_REG_R0)
        cpu.reg_write(UC_ARM_REG_R0, heap)
        heap += (n + 7) & ~7
        assert heap < ram + 0xE000
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    for a in (0x3E38, 0x3ED4, 0x3F22):
        u.hook_add(UC_HOOK_CODE, alloc, begin=BASE + a, end=BASE + a)

    def on_assert(cpu, pc, size, user):
        lr = cpu.reg_read(UC_ARM_REG_LR)
        raise AssertionError(f'Firmware assert 0x40ea hit from LR={hex(lr - BASE)}')

    u.hook_add(UC_HOOK_CODE, on_assert, begin=BASE + 0x40EA, end=BASE + 0x40EA)

    def on_sysex_tx(cpu, pc, size, user):
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    u.hook_add(UC_HOOK_CODE, on_sysex_tx, begin=BASE + 0x55606, end=BASE + 0x55606)

    midi_events: list[tuple[str, int, int]] = []
    sounding: set[int] = set()

    def on_note_on(cpu, pc, size, user):
        note = cpu.reg_read(UC_ARM_REG_R1) & 0xFF
        vel = cpu.reg_read(UC_ARM_REG_R2) & 0xFF
        midi_events.append(('on', note, vel))
        sounding.add(note)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def on_note_off(cpu, pc, size, user):
        note = cpu.reg_read(UC_ARM_REG_R1) & 0xFF
        midi_events.append(('off', note, 0))
        sounding.discard(note)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    u.hook_add(UC_HOOK_CODE, on_note_on, begin=note_on_stub, end=note_on_stub)
    u.hook_add(UC_HOOK_CODE, on_note_off, begin=note_off_stub, end=note_off_stub)

    stock_calls: list[tuple[str, int]] = []

    for tag, off in (
        ('stock_pad_press', 0x2385C),
        ('stock_pad_release', 0x238EE),
        ('stock_btn_press', 0x239C0),
        ('stock_btn_release', 0x239D2),
    ):
        def make_spy(t=tag):
            def _spy(cpu, pc, size, user):
                stock_calls.append((t, cpu.reg_read(UC_ARM_REG_R1)))
                cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))
            return _spy
        u.hook_add(UC_HOOK_CODE, make_spy(), begin=BASE + off, end=BASE + off)

    def execute(addr: int, end: int, *args: int) -> int:
        for i, val in enumerate(args):
            u.reg_write(UC_ARM_REG_R0 + i, val)
        u.reg_write(UC_ARM_REG_SP, stack)
        u.reg_write(UC_ARM_REG_LR, BASE + end + 1)
        u.reg_write(UC_ARM_REG_R4, app)
        u.emu_start(BASE + addr + 1, BASE + end, count=200000)
        assert u.reg_read(UC_ARM_REG_PC) == BASE + end, (
            f'Ended at {hex(u.reg_read(UC_ARM_REG_PC) - BASE)} instead of {hex(end)}'
        )
        return u.reg_read(UC_ARM_REG_R0)

    def call_vt(slot: int, *args: int) -> int:
        vt_fn = unpack('<I', v2_bin[0x69398 + slot * 4:0x69398 + slot * 4 + 4])[0]
        return execute(vt_fn - BASE - 1, 0x6FFF4, chord_mode, *args)

    def send_sysex(payload: bytes) -> None:
        u.mem_write(msg, payload)
        execute(0x56DA4, 0x56EA2, 16, 0, msg, len(payload))

    # Boot init + ScaleController bind (Mirror starts as C Major: root=0, scale_idx=1)
    put(app + 0x10C, 0xDEADBEEF)
    execute(0x4D046, 0x4D066, receiver, 0, 0, 0)
    sb_ptr = word(ram + 0x7C0)
    u.mem_write(ram + 0xE940, b'\x01')
    execute(0x4D2DE, 0x4D2EE)
    ctrl = word(app + 0x10C)
    put(mirror, 0x01000100)  # root=0 (C), scale_idx=1 (Major)
    execute(0x4B148, 0x6FFF0, ctrl, mirror)
    scale_model = word(ctrl + 4)

    # Wire ChordMode object fixture
    u.mem_write(chord_mode, b'\x00' * 0x500)
    vt_addr = BASE + 0x69398
    put(chord_mode + 0x000, vt_addr)
    put(chord_mode + 0x004, canvas_holder)
    put(canvas_holder, canvas)
    u.mem_write(canvas, b'\x00' * 0x150)

    put(fixed_vel_vals, 0)  # bit 1 = 0 -> velocity as given
    put(fixed_vel_model, 0x104, 0, 0, fixed_vel_vals)
    put(chord_mode + 0x008, fixed_vel_model)

    # ChordModeModelController at ChordMode + 0x0c
    put(chord_mode + 0x010, scale_model)
    put(chord_mode + 0x014, chord_notify)
    put(chord_notify, 4, 0, 0, 0, 0)

    # Octave model (default 3 => C3=48 MIDI? Wait: internal 36 -> +12 in NoteView = MIDI 48 (C3) or 60)
    put(oct_vals, 2)  # oct=2 -> row 0 gives deg 2*7=14 => C (36+24=60)
    put(oct_model, 0x104, 0, 0, oct_vals)

    # NoteView (+0x228), TriadView (+0x318), BankView (+0x3ec), RecView (+0x214), OctView (+0x1fc)
    put(note_sender_vt, note_on_stub + 1, note_off_stub + 1)
    put(note_sender, note_sender_vt)
    put(chord_mode + 0x228 + 0x14, note_sender)
    put(chord_mode + 0x228 + 0x20, oct_model)

    put(chord_mode + 0x318 + 0x0c, chord_mode + 0x0c)
    put(chord_mode + 0x318 + 0x14, note_sender)
    put(chord_mode + 0x318 + 0x18, triad_notify)
    put(triad_notify, 4, 0, 0, 0, 0)
    u.mem_write(chord_mode + 0x318 + 0x1c, b'\x02')  # TriadView oct = 2

    # Base View vtable returning holder LED pointer for real ChordMode::render execution
    put(subview_vt, *([BASE + 0x3DAB] * 8))
    subview_offsets = [0x1fc, 0x214, 0x228, 0x318, 0x3ec]
    for i, off in enumerate(subview_offsets):
        h = sub_holders + i * 0x10
        buf = sub_holders + 0x100 + i * 0x100
        u.mem_write(buf, b'\x00' * 0x100)
        put(h, buf)
        put(chord_mode + off, subview_vt, h)

    def update_chord_models() -> None:
        execute(0x2BEA0, 0x6FFF0, chord_mode + 0x0c)
        execute(0x2D4DC, 0x6FFF0, chord_mode + 0x318)

    update_chord_models()

    def pad_press(row: int, col: int, vel: int = 100) -> list[tuple[str, int, int]]:
        midi_events.clear()
        call_vt(0, pad_id(row, col), vel)
        return list(midi_events)

    def pad_release(row: int, col: int) -> list[tuple[str, int, int]]:
        midi_events.clear()
        call_vt(1, pad_id(row, col))
        return list(midi_events)

    def btn_press(idx: int) -> list[tuple[str, int, int]]:
        midi_events.clear()
        call_vt(2, 16 + idx)
        return list(midi_events)

    def btn_release(idx: int) -> list[tuple[str, int, int]]:
        midi_events.clear()
        call_vt(3, 16 + idx)
        return list(midi_events)

    # ------------------------------------------------------------------
    # 1. Stock passthrough checks
    # ------------------------------------------------------------------
    ev = pad_press(0, 0, 90)
    c4_internal = ev[0][1]
    assert ev == [('on', c4_internal, 90)]
    assert pad_release(0, 0) == [('off', c4_internal, 0)]
    assert not sounding

    # Fixed velocity = 0x60 when bit 1 set
    put(fixed_vel_vals, 2)
    ev = pad_press(0, 0, 40)
    assert ev == [('on', c4_internal, 0x60)]
    pad_release(0, 0)
    put(fixed_vel_vals, 0)

    # Col 5 stock triad (nov open 1-5-10)
    triad_expected = list(u.mem_read(chord_mode + 0x33c + 7 * 3, 3))
    ev = pad_press(0, 5, 110)
    assert [e[1] for e in ev] == triad_expected
    assert pad_release(0, 5) == [('off', n, 0) for n in triad_expected]
    assert not sounding

    # Col 6..7 bank & btn 8..9 octave passthrough to stock handlers
    stock_calls.clear()
    call_vt(0, pad_id(0, 6), 100)
    call_vt(1, pad_id(0, 6))
    call_vt(2, 8)
    call_vt(3, 9)
    assert stock_calls == [
        ('stock_pad_press', pad_id(0, 6)),
        ('stock_pad_release', pad_id(0, 6)),
        ('stock_btn_press', 8),
        ('stock_btn_release', 9),
    ]
    print('OK: Stock passthrough (cols 0..4, col 5 triad, cols 6..7 bank, btn 8..9 octave)')

    # ------------------------------------------------------------------
    # 2. All explicit chord qualities & extensions (0x0C..0x8B internal)
    # ------------------------------------------------------------------
    # C Major col 0 row 0 -> c4_internal (60 internal = C)
    cases = [
        ((0,), [0, 4, 7], 'Maj'),
        ((1,), [0, 3, 7], 'Min'),
        ((0, 1), [0, 4, 8], 'Aug'),
        ((2,), [0, 5, 7], 'Sus4'),
        ((0, 2), [0, 2, 7], 'Sus2'),
        ((1, 2), [0, 3, 6], 'Dim'),
        ((0, 1, 2, 3), [0, 3, 6, 9], 'Dim7'),
        ((0, 3), [0, 4, 7, 11], 'Maj7'),
        ((1, 3), [0, 3, 7, 10], 'm7'),
        ((0, 1, 3), [0, 4, 7, 10], 'Dom7'),
        ((1, 2, 3), [0, 3, 6, 10], 'm7b5'),
        ((2, 3), [0, 5, 7, 10], '7sus4'),
        ((0, 4), [0, 4, 7, 14], 'add9'),
        ((0, 3, 4), [0, 4, 7, 11, 14], 'Maj9'),
        ((1, 3, 4), [0, 3, 7, 10, 14], 'm9'),
        ((0, 1, 3, 4), [0, 4, 7, 10, 14], 'Dom9'),
    ]
    for btns, semis, label in cases:
        for b in btns:
            btn_press(b)
        pad_press(0, 0, 100)
        assert sorted(sounding) == [c4_internal + s for s in semis], f'{label}: got {sorted(sounding)}'
        pad_release(0, 0)
        assert not sounding
        for b in btns:
            btn_release(b)
    # Also verify col 5 works identically with explicit Maj7
    btn_press(0)
    btn_press(3)
    pad_press(0, 5, 95)
    c5_root = u.mem_read(chord_mode + 0x33c + 7 * 3, 1)[0]
    assert sorted(sounding) == [c5_root, c5_root + 4, c5_root + 7, c5_root + 11]
    pad_release(0, 5)
    btn_release(0)
    btn_release(3)
    assert not sounding
    print('OK: All 16 explicit chord qualities/extensions across cols 0..4 and col 5')

    # ------------------------------------------------------------------
    # 3. Diatonic 7th & 9th across C Major, D Dorian, and custom Live 13 scales
    # ------------------------------------------------------------------
    expected_cmaj_7th = [
        [0, 4, 7, 11],    # Cmaj7
        [0, 3, 7, 10],    # Dm7
        [0, 3, 7, 10],    # Em7
        [0, 4, 7, 11],    # Fmaj7
        [0, 4, 7, 10],    # G7
        [0, 3, 7, 10],    # Am7
        [0, 3, 6, 10],    # Bm7b5
    ]
    btn_press(3)  # 7th only
    for deg in range(7):
        ev = pad_press(deg, 0, 100)
        root_n = ev[0][1]
        assert sorted(sounding) == [root_n + s for s in expected_cmaj_7th[deg]], f'C Maj deg {deg}'
        pad_release(deg, 0)
        assert not sounding
    # Check 9th added on G (deg 4): G9 = [0, 4, 7, 10, 14]
    btn_press(4)
    ev = pad_press(4, 0, 100)
    g_root = ev[0][1]
    assert sorted(sounding) == [g_root + s for s in (0, 4, 7, 10, 14)]
    pad_release(4, 0)
    btn_release(4)
    btn_release(3)

    # D Dorian via LPS\x01: root=2, minor/dorian steps=(0,2,3,5,7,9,10) -> deg 0 = Dm7 [0,3,7,10]
    send_sysex(protocol.encode(2, (0, 2, 3, 5, 7, 9, 10)))
    update_chord_models()
    btn_press(3)
    ev = pad_press(0, 0, 100)
    d_root = ev[0][1]
    assert sorted(sounding) == [d_root, d_root + 3, d_root + 7, d_root + 10]
    pad_release(0, 0)
    btn_release(3)

    # Custom Live 13 scales via LPS\x02:
    # 5-note Major Pentatonic (0,2,4,7,9) on C: step[0,2,3,4,6] => [0, 4, 7, 9, 14]
    send_sysex(protocol.encode(0, (0, 2, 4, 7, 9)))
    update_chord_models()
    btn_press(3)
    btn_press(4)
    ev = pad_press(0, 0, 100)
    r5 = ev[0][1]
    assert sorted(sounding) == [r5, r5 + 4, r5 + 7, r5 + 9, r5 + 14]
    pad_release(0, 0)

    # 8-note Whole-Half Diminished (0,2,3,5,6,8,9,11) on C: step[0,2,4,7,9] => [0, 3, 6, 11, 14]
    send_sysex(protocol.encode(0, (0, 2, 3, 5, 6, 8, 9, 11)))
    update_chord_models()
    ev = pad_press(0, 0, 100)
    r8 = ev[0][1]
    assert sorted(sounding) == [r8, r8 + 3, r8 + 6, r8 + 11, r8 + 14]
    pad_release(0, 0)
    btn_release(4)
    btn_release(3)
    assert not sounding

    # Restore C Major for subsequent tests
    send_sysex(protocol.encode(0, (0, 2, 4, 5, 7, 9, 11)))
    update_chord_models()
    print('OK: Diatonic 7th & 9th across C Major (7 degrees), D Dorian, Pentatonic, and 8-note Diminished')

    # ------------------------------------------------------------------
    # 4. Zero-retrigger legato morphing (hold pad first -> modify chord live)
    # ------------------------------------------------------------------
    ev1 = pad_press(0, 0, 105)
    assert ev1 == [('on', c4_internal, 105)]

    ev2 = btn_press(0)  # + Maj -> emits ONLY E & G, zero off/on on C!
    assert ev2 == [('on', c4_internal + 4, 105), ('on', c4_internal + 7, 105)]

    ev3 = btn_press(3)  # + 7th -> emits ONLY B!
    assert ev3 == [('on', c4_internal + 11, 105)]

    # Switch Maj -> Min cleanly: hold Min, then release Maj -> first Dom7 (Off B, On Bb), then m7 (Off E, On Eb)
    ev4 = btn_press(1)  # Maj+Min+7th = Dom7 -> Off(B), On(Bb)
    assert ev4 == [('off', c4_internal + 11, 0), ('on', c4_internal + 10, 105)]
    ev5 = btn_release(0)  # Min+7th = m7 -> Off(E), On(Eb)
    assert ev5 == [('off', c4_internal + 4, 0), ('on', c4_internal + 3, 105)]
    assert sorted(sounding) == [c4_internal, c4_internal + 3, c4_internal + 7, c4_internal + 10]

    # Release buttons -> drops back cleanly to root C without retriggering C!
    ev6 = btn_release(3)
    assert ev6 == [('off', c4_internal + 10, 0)]
    ev7 = btn_release(1)
    assert sorted(ev7) == [('off', c4_internal + 3, 0), ('off', c4_internal + 7, 0)]
    assert sounding == {c4_internal}

    ev8 = pad_release(0, 0)
    assert ev8 == [('off', c4_internal, 0)] and not sounding
    print('OK: Zero-retrigger legato morphing verified')

    # ------------------------------------------------------------------
    # 5. Live Inversions (Inv 0..3) and Voicings (Close, Open/Spread, Drop-2)
    # ------------------------------------------------------------------
    btn_press(0)
    btn_press(3)  # Maj7 = [0, 4, 7, 11]
    pad_press(0, 0, 100)
    assert sorted(sounding) == [c4_internal + s for s in (0, 4, 7, 11)]

    btn_press(5); btn_release(5)  # Inv 1 -> [4, 7, 11, 12]
    assert sorted(sounding) == [c4_internal + s for s in (4, 7, 11, 12)]
    btn_press(5); btn_release(5)  # Inv 2 -> [7, 11, 12, 16]
    assert sorted(sounding) == [c4_internal + s for s in (7, 11, 12, 16)]
    btn_press(5); btn_release(5)  # Inv 3 -> [11, 12, 16, 19]
    assert sorted(sounding) == [c4_internal + s for s in (11, 12, 16, 19)]
    btn_press(5); btn_release(5)  # back to Root Inv 0

    btn_press(6); btn_release(6)  # Voicing 1 = Open/Spread: [0, 4, 7, 11] -> notes[1]+=12 -> [0, 7, 11, 16]
    assert sorted(sounding) == [c4_internal + s for s in (0, 7, 11, 16)]
    btn_press(6); btn_release(6)  # Voicing 2 = Drop-2: [0, 4, 7, 11] -> notes[2]-=12 -> [-5, 0, 4, 11]
    assert sorted(sounding) == [c4_internal + s for s in (-5, 0, 4, 11)]
    btn_press(6); btn_release(6)  # back to Close

    pad_release(0, 0)
    btn_release(3)
    btn_release(0)
    assert not sounding
    print('OK: Inversions (Root..3rd) and Voicings (Close, Open/Spread, Drop-2)')

    # ------------------------------------------------------------------
    # 6. Latch (btn 23) ON/OFF + one-hand workflow
    # ------------------------------------------------------------------
    btn_press(0)
    btn_press(3)
    btn_press(7); btn_release(7)  # Latch ON while holding Maj + 7th -> locks both
    btn_release(0)
    btn_release(3)
    pad_press(0, 0, 100)
    assert sorted(sounding) == [c4_internal, c4_internal + 4, c4_internal + 7, c4_internal + 11]

    # Tap 7th while Latch ON -> toggles 7th OFF, leaves Maj
    btn_press(3); btn_release(3)
    assert sorted(sounding) == [c4_internal, c4_internal + 4, c4_internal + 7]

    # Turn Latch OFF while holding pad -> drops back to single root C cleanly
    btn_press(7); btn_release(7)
    assert sounding == {c4_internal}
    pad_release(0, 0)
    assert not sounding
    print('OK: Latch ON/OFF, held capture, toggle, and clear on exit')

    # ------------------------------------------------------------------
    # 7. Polyphonic shared-note safety across simultaneous pads
    # ------------------------------------------------------------------
    # C Maj (C, E, G) + E Min (E, G, B) share E & G!
    btn_press(0)  # Maj
    pad_press(0, 0, 100)  # C + Maj -> C, E, G
    btn_release(0)
    btn_press(1)  # Wait: switch HELD modifier while C is held! Wait: let's use two separate chords via Latch or momentary
    # Instead: press both C and E with Diatonic 7th? Or C (row 0 -> C) + E (row 2 -> E) with Diatonic triad on col 5 or 7th!
    # In C Major: deg 0 (C) + 7th = C, E, G, B; deg 2 (E) + 7th = E, G, B, D -> share E, G, B!
    pad_release(0, 0)
    btn_release(1)
    assert not sounding

    btn_press(3)  # Diatonic 7th
    pad_press(0, 0, 100)  # Cmaj7: C, E, G, B
    ev_e = pad_press(2, 0, 100)  # Em7: only D should NoteOn (E, G, B already sounding!)
    e4_internal = ev_e[0][1] - 10  # root E
    assert len(ev_e) == 1 and ev_e[0][0] == 'on'
    assert sounding == {c4_internal, c4_internal + 4, c4_internal + 7, c4_internal + 11, c4_internal + 14}
    ev_rel_c = pad_release(0, 0)  # releasing C should ONLY NoteOff C (E, G, B kept by Em7!)
    assert ev_rel_c == [('off', c4_internal, 0)]
    assert len(sounding) == 4
    pad_release(2, 0)
    assert not sounding
    btn_release(3)
    print('OK: Polyphonic shared-note refcounting across simultaneous pads')

    # ------------------------------------------------------------------
    # 8. Extreme low/high range clamping (0x0C..0x8B), zero asserts
    # ------------------------------------------------------------------
    put(oct_vals, 0)  # lowest octave -> root = 12 (0x0C)
    btn_press(0); btn_press(3)
    btn_press(6); btn_release(6)
    btn_press(6); btn_release(6)  # Drop-2 at note 0x0C (root-5 = 7 < 0x0C clamped out!)
    pad_press(0, 0, 100)
    assert all(0x0C <= n <= 0x8B for n in sounding) and len(sounding) == 3
    pad_release(0, 0)
    btn_press(6); btn_release(6)  # back to Close

    put(oct_vals, 9)  # high octave
    btn_press(5); btn_release(5)  # Inv 1
    btn_press(4)  # +9th
    for r in range(8):
        pad_press(r, 4, 100)
        assert all(0x0C <= n <= 0x8B for n in sounding)
        pad_release(r, 4)
    btn_release(4); btn_release(3); btn_release(0)
    btn_press(5); btn_release(5)  # Inv 2
    btn_press(5); btn_release(5)  # Inv 3
    btn_press(5); btn_release(5)  # Inv 0
    put(oct_vals, 2)
    assert not sounding
    print('OK: Extreme low/high clamping (0x0C..0x8B) with zero firmware asserts')

    # ------------------------------------------------------------------
    # 9. LED rendering check (right-column buttons +0x30..+0x47 + col-5 pressed)
    # ------------------------------------------------------------------
    # Idle state: dims [47,51,11,23,35], Inv=1, Voicing=1, Latch=1
    assert call_vt(5) == canvas
    for i, exp in enumerate((47, 51, 11, 23, 35, 1, 1, 1)):
        rgb = list(u.mem_read(canvas + 0x30 + i * 3, 3))
        assert rgb == [exp, 0, 4], f'Idle btn {i}: {rgb} != {[exp, 0, 4]}'

    # Held Maj (white=3), Latched 7th (bright=21), Inv 1 (13), Voicing Open (37), Latch ON (red=5) + col-5 row 0 pressed
    btn_press(3)
    btn_press(7); btn_release(7)  # Latch ON (7th latched)
    btn_release(3)
    btn_press(0)                  # Hold Maj (physically held -> white 3!)
    btn_press(5); btn_release(5)  # Inv 1 -> 13
    btn_press(6); btn_release(6)  # Voicing 1 -> 37
    pad_press(0, 5, 100)          # top_row = 7 -> offset 0x90 + 7*0x18 = 0x138
    assert call_vt(5) == canvas
    assert list(u.mem_read(canvas + 0x30 + 0 * 3, 3)) == [3, 0, 4]   # Maj held
    assert list(u.mem_read(canvas + 0x30 + 3 * 3, 3)) == [21, 0, 4]  # 7th latched
    assert list(u.mem_read(canvas + 0x30 + 5 * 3, 3)) == [13, 0, 4]  # Inv 1
    assert list(u.mem_read(canvas + 0x30 + 6 * 3, 3)) == [37, 0, 4]  # Open voicing
    assert list(u.mem_read(canvas + 0x30 + 7 * 3, 3)) == [5, 0, 4]   # Latch ON
    assert list(u.mem_read(canvas + 0x138, 3)) == [0x7E, 0, 0]       # col-5 pad pressed white
    pad_release(0, 5)
    btn_release(0)
    btn_press(7); btn_release(7)  # Latch OFF
    assert not sounding
    print('OK: ChordMode::render LED states (+0x30..+0x47) and col-5 pressed highlight verified')

    print('ALL CHORD MODIFIER TESTS PASSED')


if __name__ == '__main__':
    run_chord_mods_tests()
