"""Offline Unicorn ARM emulation test suite for ScaleBridge V2 experimental firmware.

Validates:
- SysEx ingress (LPS\\x01, LPS\\x02, LPS\\x03) and stock passthrough
- All 35 Live 13 scales x 12 roots (420 pairs) across Scaler, Note Mode (Scale & Chromatic),
  Chord Mode (including 8/9/10-note scales with zero asserts), Sequencer Play Area,
  ScaleRootSelectView, and ScaleTypeSelectView safety
- Per-note / per-degree / ROLI Rainbow LED coloring in Note Mode (render + press/release)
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
    UC_ARM_REG_SP,
    UC_ARM_REG_R4,
)

from build_v2_exp import BASE, STOCK_SYX, build, decode_syx, load_corefw_tools

sys.path.insert(0, str(Path(__file__).resolve().parent / 'LPP3_NativeLab'))
import protocol  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent / 'tools'))
import scale_matrix as sm  # noqa: E402


ROOT_PAD_OFFSETS = [8, 1, 9, 2, 10, 11, 4, 12, 5, 13, 6, 14]


def run_suite() -> None:
    _, syxtool = load_corefw_tools()
    stock_bin = decode_syx(STOCK_SYX, syxtool)
    v2_syx, v2_bin, offs = build()
    assert v2_syx.is_file()

    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    ram = 0x20000000
    app = ram + 0x1000
    receiver = ram + 0x2000
    mirror = ram + 0x3000
    msg = ram + 0x4000
    stack = ram + 0x8000
    heap = ram + 0x9000

    # Dedicated RAM objects for views & controllers
    note_view = ram + 0x10000
    note_led_holder = ram + 0x10400
    note_leds = ram + 0x10410       # 64 * 3 = 192 bytes
    note_settings = ram + 0x10600
    note_settings_vals = ram + 0x10640

    chord_ctrl = ram + 0x11000      # 0x200 bytes
    chord_notify = ram + 0x11400

    play_area = ram + 0x12000       # 0x300 bytes
    play_notify = ram + 0x12400

    root_view = ram + 0x13000
    root_led_holder = ram + 0x13100
    root_leds = ram + 0x13110       # 16 * 3 = 48 bytes

    type_view = ram + 0x14000
    type_led_holder = ram + 0x14100
    type_leds = ram + 0x14110       # 16 * 3 = 48 bytes
    type_guard = ram + 0x14140      # canary after 48B LED buffer!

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

    # Trap ANY firmware assertion (0x40ea) immediately!
    assert_hits = []

    def on_assert(cpu, pc, size, user):
        lr = cpu.reg_read(UC_ARM_REG_LR)
        assert_hits.append(hex(lr - BASE))
        raise AssertionError(f'Firmware assert 0x40ea hit from LR={hex(lr - BASE)}')

    u.hook_add(UC_HOOK_CODE, on_assert, begin=BASE + 0x40EA, end=BASE + 0x40EA)

    trace = []

    def on_trace(cpu, pc, size, user):
        trace.append(pc - BASE)

    for a in (0x4E9B8, 0x4B1D6, offs['sb_midi_rx']):
        u.hook_add(UC_HOOK_CODE, on_trace, begin=BASE + a, end=BASE + a)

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

    def send(payload: bytes, port: int = 16) -> bool:
        trace.clear()
        u.mem_write(msg, payload)
        execute(0x56DA4, 0x56EA2, port, 0, msg, len(payload))
        assert offs['sb_midi_rx'] in trace
        return 0x4E9B8 in trace

    # ------------------------------------------------------------------
    # 1. Boot & ingress verification (same contract as RC1 test_lab483.py)
    # ------------------------------------------------------------------
    put(app + 0x10C, 0xDEADBEEF)
    execute(0x4D046, 0x4D066, receiver, 0, 0, 0)
    sb_ptr = word(ram + 0x7C0)
    assert sb_ptr == word(app + 0x28) and sb_ptr != 0
    assert word(app + 0x10C) == 0
    assert u.mem_read(sb_ptr + 0x14, 44) == b'\x00' * 44
    u.mem_write(ram + 0xE940, b'\x01')

    pkt_d_maj = protocol.encode_v1(2, (0, 2, 4, 5, 7, 9, 11))
    assert send(pkt_d_maj)  # early before ScaleController ctor
    execute(0x4D2DE, 0x4D2EE)
    ctrl = word(app + 0x10C)
    assert ctrl != 0
    assert send(pkt_d_maj)  # early before bind
    put(mirror, 0x01000207)
    execute(0x4B148, 0x6FFF0, ctrl, mirror)
    scale_model = word(ctrl + 4)

    for src in (1, 2, 16):
        assert send(bytes.fromhex('f0002029020e00f7'), src)
        if src != 16:
            assert send(pkt_d_maj, src)
    assert not send(pkt_d_maj)

    # Set up views pointing to real scale_model
    put(note_led_holder, note_leds)
    put(note_settings, 0x104, 0, 0, note_settings_vals, 0)
    # octave=-1 (base C=36), scale_mode=1 (Scale), scale_overlap=0 (1 row per octave), chrom_overlap=3
    put(note_settings_vals, 0xFF, 1, 0, 3)
    put(note_view + 4, note_led_holder)
    u.mem_write(note_view + 0x120, b'\x15')  # pressed LED = 21 (green)
    put(note_view + 0x128, note_settings)
    put(note_view + 0x12C, scale_model)

    put(chord_ctrl + 4, scale_model)
    put(chord_ctrl + 8, chord_notify)
    put(chord_notify, 4, 0, 0, 0, 0)

    put(play_area + 4, play_notify)
    put(play_area + 8, scale_model)
    put(play_notify, 4, 0, 0, 0, 0)

    put(root_led_holder, root_leds)
    put(root_view + 4, root_led_holder)
    put(root_view + 0xC, scale_model)

    put(type_led_holder, type_leds)
    put(type_view + 4, type_led_holder)
    put(type_view + 0xC, scale_model)
    u.mem_write(type_guard, b'\xA5' * 32)

    # ------------------------------------------------------------------
    # 2. RC1 compatibility: 192 pairs via LPS\x01
    # ------------------------------------------------------------------
    for steps, sidx in protocol.SCALES.items():
        for root in range(12):
            frame = protocol.encode_v1(root, steps)
            assert not send(frame)
            assert not send(frame) and 0x4B1D6 not in trace
            assert u.mem_read(sb_ptr + 0x14, 1) == b'\x00'
            assert u.mem_read(mirror, 2) == bytes([root, sidx])
            row = [root + i for i in range(36, 60) if execute(0x5088, 0x6FFF0, ctrl + 0xC, i)][:8]
            expected = [root + i for i in range(36, 60) if i % 12 in steps][:8]
            assert row == expected
    print('OK: RC1 LPS\\x01 192 pairs + repeats')

    # ------------------------------------------------------------------
    # 3. Full 35 Live 13 scales x 12 roots = 420 pairs (LPS\x01 + LPS\x02)
    # ------------------------------------------------------------------
    for scale_name, steps in sm.LIVE13_SCALES:
        step_set = set(steps)
        n_notes = len(steps)
        for root in range(12):
            frame = protocol.encode(root, steps)
            assert not send(frame), f'Unexpected passthrough for {scale_name}'
            assert not send(frame) and 0x4B1D6 not in trace

            # Safety invariant: model.property[1] and mirror[1] must NEVER exceed 15
            prop1 = u.mem_read(mirror + 1, 1)[0]
            assert 0 <= prop1 <= 15

            # 3a. Scaler::quantize strict mode (mode=1): Scaler operates in root-relative space (0..11)
            strict_pcs = {i for i in range(12) if execute(0x5088, 0x6FFF0, ctrl + 0xC, 36 + i)}
            assert strict_pcs == step_set, f'{scale_name} root={root} Scaler strict mismatch'

            # 3b. NoteModePadView Scale mode (0x2aeac), overlap=0 (bottom row = pad 56..63, top row = pad 0..7)
            u.mem_write(note_settings_vals, pack('<4I', 0xFF, 1, 0, 3))
            execute(0x2AEAC, 0x6FFF0, note_view)
            pad_notes = list(u.mem_read(note_view + 0x14, 64))
            pad_back = {5: 3, 6: 2, 7: 1}.get(n_notes, 0)
            for pad_idx, note in enumerate(pad_notes):
                top_row, col = divmod(pad_idx, 8)
                row_idx = 7 - top_row
                deg_idx = row_idx * (8 - pad_back) + col
                octv, deg = divmod(deg_idx, n_notes)
                expected_note = 36 + root + 12 * octv + steps[deg]
                if 0x0C <= expected_note <= 0x8B:
                    assert note == expected_note, (
                        f'{scale_name} root={root} Scale pad[{row_idx},{col}]={note} != {expected_note}'
                    )
                else:
                    assert note == 0

            # 3c. NoteModePadView Chromatic mode (0x2ab70) + LED check
            u.mem_write(note_settings_vals, pack('<4I', 0xFF, 0, 0, 3))
            execute(0x2AB70, 0x6FFF0, note_view)
            chrom_notes = list(u.mem_read(note_view + 0x14, 64))
            chrom_leds = u.mem_read(note_leds, 192)
            for pad_idx, note in enumerate(chrom_notes):
                led0, led1, led2 = chrom_leds[3 * pad_idx:3 * pad_idx + 3]
                assert led1 == 0 and led2 == 6
                if (note - root) % 12 in step_set:
                    expected_led = 3 if (note - root) % 12 == 0 else 4
                else:
                    expected_led = 0
                assert led0 == expected_led, f'{scale_name} Chromatic LED mismatch at pad {pad_idx}'

            # 3d. ChordModeModelController (0x2bea0): 96 chords, zero asserts, every note in scale
            execute(0x2BEA0, 0x6FFF0, chord_ctrl)
            chord_data = u.mem_read(chord_ctrl + 0xC, 96 * 5)
            for c_idx in range(96):
                voicing = chord_data[5 * c_idx:5 * c_idx + 5]
                for note in voicing:
                    if note != 0:
                        assert (note - root) % 12 in step_set, (
                            f'{scale_name} root={root} chord[{c_idx}] note {note} outside scale'
                        )

            # 3e. Sequencer Play Area (0x492c): 15x8 grid bounds + in-scale notes
            execute(0x492C, 0x6FFF0, play_area)
            pa_grid = list(u.mem_read(play_area + 0x24, 0xE0))
            pa_dup = list(u.mem_read(play_area + 0x19B, 0xE0))
            assert pa_grid[:8] == [0] * 8
            nonzero_notes = [n for n in pa_grid[8:] if n != 0]
            assert len(nonzero_notes) > 0
            for n in nonzero_notes:
                assert n % 12 in step_set, f'{scale_name} PlayArea note {n} outside scale'
            if n_notes == 8:
                assert all(x == 0xFF for x in pa_dup)
                # Row 5 (base=0x90-48=96) has 8 distinct notes across cols 0..7
                row5 = pa_grid[8 + 4 * 8:8 + 5 * 8]
                assert len(row5) == 8 and len({n % 12 for n in row5}) == 8
            elif n_notes >= 9:
                assert all(x == 0xFF for x in pa_dup)
                assert {n % 12 for n in nonzero_notes} == step_set

            # 3f. ScaleRootSelectView (0x2e048)
            execute(0x2E048, 0x6FFF0, root_view)
            rleds = u.mem_read(root_leds, 48)
            for pc in range(12):
                pad = ROOT_PAD_OFFSETS[pc]
                c0 = rleds[3 * pad]
                if pc == root:
                    assert c0 == 12
                elif (pc - root) % 12 in step_set:
                    assert c0 == 13
                else:
                    assert c0 == 14

            # 3g. ScaleTypeSelectView safety (0x2df62 is the +8 ModelListener thunk)
            execute(0x2DF62, 0x6FFF0, type_view + 8, scale_model, 2)
            assert u.mem_read(type_guard, 32) == b'\xA5' * 32

    # 3h. Scaler::quantize mode 0 (snap out-of-scale notes) for custom scales with gap 4 (Pelog Selisir, In-Sen)
    for cname in ('Pelog Selisir', 'In-Sen', 'Messiaen 7', 'Lydian'):
        _, steps = next(x for x in sm.LIVE13_SCALES if x[0] == cname)
        assert not send(protocol.encode(4, steps))
        execute(0x4F90, 0x6FFF0, ctrl + 0xC, u.mem_read(mirror + 1, 1)[0], 4, 0)
        for pitch in range(36, 48):
            q = execute(0x5088, 0x6FFF0, ctrl + 0xC, pitch)
            assert q % 12 in set(steps), f'{cname} quantize({pitch}) -> {q}'

    # 3i. Manual press in ScaleTypeSelectView clears custom_active even on same index
    assert not send(protocol.encode(0, (0, 2, 4, 6, 7, 9, 11)))  # Lydian (custom_active=1)
    assert u.mem_read(sb_ptr + 0x14, 1) == b'\x01'
    cur_idx = u.mem_read(mirror + 1, 1)[0]
    execute(0x2DF32, 0x6FFF0, type_view, cur_idx)
    assert u.mem_read(sb_ptr + 0x14, 1) == b'\x00'

    # 3j. Invalid LPS\x02 rejections
    assert send(bytes([240, 125, 76, 80, 83, 2, 0, 0x21, 0x01, 247]))  # (0, 5, 7) gap=5 -> rejected
    assert send(bytes([240, 125, 76, 80, 83, 2, 0, 0x04, 0x00, 247]))  # bit 0 == 0 -> rejected
    assert send(bytes([240, 125, 76, 80, 83, 2, 12, 0x01, 0x00, 247]))  # root=12 -> rejected
    assert send(bytes([240, 125, 76, 80, 83, 2, 0, 0x01, 247]))         # bad len -> rejected

    print('OK: All 35 Live 13 scales x 12 roots (420 pairs) verified across all engines')

    # ------------------------------------------------------------------
    # 4. Per-Note / Per-Degree / ROLI Coloring (LPS\x03)
    # ------------------------------------------------------------------
    # 4a. By Scale Degree (color_mode = 1) on C Major & C Lydian & F# Messiaen 7
    pal_deg = protocol.PALETTE_DEGREE_VIVID
    assert not send(protocol.encode_palette(protocol.COLOR_BY_DEGREE, pal_deg))
    assert not send(protocol.encode(0, (0, 2, 4, 5, 7, 9, 11)))  # C Major
    u.mem_write(note_settings_vals, pack('<4I', 0xFF, 1, 0, 3))
    execute(0x2AEAC, 0x6FFF0, note_view)
    leds = u.mem_read(note_leds, 192)
    # Bottom row is pad 56..63: pads 56..62 are degrees 0..6, pad 63 is octave (degree 0)
    for col in range(8):
        pad = 56 + col
        deg = col % 7
        assert leds[3 * pad:3 * pad + 3] == bytes([pal_deg[deg], 0, 4])

    # Press pad 58 (E2, degree 2 on bottom row) -> color 21; release -> restores pal_deg[2] with mode=4
    execute(0x2A5D8, 0x6FFF0, note_view, 58, 1)
    assert u.mem_read(note_leds + 3 * 58, 3) == bytes([21, 0, 4])
    execute(0x2A5D8, 0x6FFF0, note_view, 58, 0)
    assert u.mem_read(note_leds + 3 * 58, 3) == bytes([pal_deg[2], 0, 4])

    # C Lydian (custom scale) in Chromatic mode: in-scale get pal_deg[deg], out-of-scale stay off
    lydian = (0, 2, 4, 6, 7, 9, 11)
    assert not send(protocol.encode(0, lydian))
    u.mem_write(note_settings_vals, pack('<4I', 0xFF, 0, 0, 3))
    execute(0x2AB70, 0x6FFF0, note_view)
    chrom_notes = list(u.mem_read(note_view + 0x14, 64))
    leds = u.mem_read(note_leds, 192)
    for pad_idx, note in enumerate(chrom_notes):
        triple = leds[3 * pad_idx:3 * pad_idx + 3]
        pc = note % 12
        if pc in lydian:
            deg = lydian.index(pc)
            assert triple == bytes([pal_deg[deg], 0, 4])
        else:
            assert triple == bytes([0, 0, 6])

    # 10-note Messiaen 7 in Scale mode (10 degrees -> first row 8 notes + 2 on row 1, wait: 1 row/octave wraps at col 8!)
    m7 = (0, 1, 2, 3, 5, 6, 7, 8, 9, 11)
    assert not send(protocol.encode(0, m7))
    u.mem_write(note_settings_vals, pack('<4I', 0xFF, 1, 0, 3))
    execute(0x2AEAC, 0x6FFF0, note_view)
    leds = u.mem_read(note_leds, 192)
    for deg in range(8):
        pad = 56 + deg
        assert leds[3 * pad:3 * pad + 3] == bytes([pal_deg[deg], 0, 4])
    # Next row up (pad 48, 49) holds degrees 8 and 9!
    assert leds[3 * 48:3 * 48 + 3] == bytes([pal_deg[8], 0, 4])
    assert leds[3 * 49:3 * 49 + 3] == bytes([pal_deg[9], 0, 4])

    # 4b. By Semitone Interval (color_mode = 2) on D Dorian
    pal_int = protocol.PALETTE_INTERVAL_VIVID
    assert not send(protocol.encode_palette(protocol.COLOR_BY_INTERVAL, pal_int))
    assert not send(protocol.encode(2, (0, 2, 3, 5, 7, 9, 10)))
    execute(0x2AEAC, 0x6FFF0, note_view)
    notes = list(u.mem_read(note_view + 0x14, 64))
    leds = u.mem_read(note_leds, 192)
    for pad_idx, note in enumerate(notes):
        if note != 0:
            rel = (note - 2) % 12
            assert leds[3 * pad_idx:3 * pad_idx + 3] == bytes([pal_int[rel], 0, 4])

    # 4c. Absolute Pitch Class / ROLI Rainbow (color_mode = 3): C stays pal_roli[0], F# stays pal_roli[6] across roots
    pal_roli = protocol.PALETTE_ROLI_RAINBOW
    assert not send(protocol.encode_palette(protocol.COLOR_BY_PITCH_CLASS, pal_roli))
    for root in (0, 2, 6):
        assert not send(protocol.encode(root, (0, 2, 4, 5, 7, 9, 11)))
        execute(0x2AEAC, 0x6FFF0, note_view)
        notes = list(u.mem_read(note_view + 0x14, 64))
        leds = u.mem_read(note_leds, 192)
        for pad_idx, note in enumerate(notes):
            if note != 0:
                assert leds[3 * pad_idx:3 * pad_idx + 3] == bytes([pal_roli[note % 12], 0, 4])

    # 4d. Restore Native colors (color_mode = 0)
    assert not send(protocol.encode_palette(protocol.COLOR_NATIVE))
    assert not send(protocol.encode(0, (0, 2, 4, 5, 7, 9, 11)))
    execute(0x2AEAC, 0x6FFF0, note_view)
    leds = u.mem_read(note_leds, 192)
    assert leds[3 * 56:3 * 56 + 3] == bytes([3, 0, 6])
    assert leds[3 * 57:3 * 57 + 3] == bytes([4, 0, 6])
    execute(0x2A5D8, 0x6FFF0, note_view, 57, 0)
    assert u.mem_read(note_leds + 3 * 57, 3) == bytes([36, 0, 4])

    # Invalid LPS\x03 rejections (note: >=128 is also caught earlier by 0x56da4 SysEx parser)
    assert send(bytes([240, 125, 76, 80, 83, 3, 4] + [0] * 12 + [247]))    # mode=4
    assert send(bytes([240, 125, 76, 80, 83, 3, 1] + [0] * 11 + [247]))    # len=19
    u.mem_write(msg, bytes([240, 125, 76, 80, 83, 3, 1, 128] + [0] * 11 + [247]))
    put(ram + 0x4400, 20, msg)
    execute(offs['sb_midi_rx'], 0x6FFF0, sb_ptr + 8, 2, ram + 0x4400)      # color=128 rejected inside handler
    assert u.mem_read(sb_ptr + 0x28, 1) == b'\x00'                         # color_mode stayed Native

    # ROM immutability check
    assert u.mem_read(BASE, len(v2_bin)) == v2_bin
    assert not assert_hits
    assert len(stock_bin) == len(v2_bin)
    print('OK: Note Mode coloring (Native, Degree, Interval, ROLI Rainbow) + press/release verified')


if __name__ == '__main__':
    run_suite()
