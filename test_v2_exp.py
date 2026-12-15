"""Offline Unicorn ARM emulation test suite for ScaleBridge V2 experimental firmware.

Validates:
- SysEx ingress (LPS\\x01, LPS\\x02, LPS\\x03, LPS\\x05, LPS\\x06) and device TX (LPS\\x04, LPS\\x07) + stock passthrough
- All 35 Live 13 scales x 12 roots (420 pairs) across Scaler, Note Mode (Scale & Chromatic),
  Chord Mode (including 8/9/10-note scales with zero asserts), Sequencer Play Area,
  ScaleRootSelectView, and ScaleTypeSelectView safety
- Per-note / per-degree / ROLI Rainbow LED coloring in Note Mode (render + press/release)
  and Sequencer Play Area (Scale/Chromatic/Drum tracks, playing/out-of-range/dup_map)
- Simulated Launchpad_Extended Remote Script default COLOR_TRACK (ROLI-style track color sync),
  closed-loop bidirectional Launchpad <-> Live -> ROLI sync, mode locks, and boot/reconnect
  Chromatic/Scale play-mode memory (Native, Always Scale, Always Chromatic, Remember Last)
"""
from __future__ import annotations

import json
from pathlib import Path
from struct import pack, unpack
import sys
import tempfile

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB, UC_PROT_EXEC, UC_PROT_READ, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_R4,
    UC_ARM_REG_R5,
    UC_ARM_REG_R6,
    UC_ARM_REG_R7,
    UC_ARM_REG_R8,
    UC_ARM_REG_SB,
    UC_ARM_REG_SP,
)

from build_v2_exp import BASE, STOCK_SYX, asm_at, build, decode_syx, load_corefw_tools

sys.path.insert(0, str(Path(__file__).resolve().parent / 'Launchpad_Extended'))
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
    pa_track_idx_model = ram + 0x12500
    pa_tracks_arr = ram + 0x12520   # 4 pointers
    pa_track_props = [ram + 0x12540 + 0x20 * i for i in range(4)]

    perf_view = ram + 0x15000       # 0x100 bytes
    perf_led_holder = ram + 0x15200
    perf_leds = ram + 0x15210       # 224 * 3 = 672 bytes
    perf_tracks = ram + 0x15600     # 4 * 0x20 bytes
    perf_step_model = ram + 0x15700
    perf_playing_model = ram + 0x15740
    perf_playing_bits = ram + 0x15760
    perf_mode_model = ram + 0x15780
    perf_view_step_en = ram + 0x157A0
    perf_pat_model = ram + 0x157C0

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

    tx_frames: list[tuple[int, bytes]] = []

    def on_sysex_tx(cpu, pc, size, user):
        port_mask = cpu.reg_read(UC_ARM_REG_R0)
        desc_ptr = cpu.reg_read(UC_ARM_REG_R1)
        data_ptr, length = unpack('<II', u.mem_read(desc_ptr, 8))
        tx_frames.append((port_mask, bytes(u.mem_read(data_ptr, length))))
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    u.hook_add(UC_HOOK_CODE, on_sysex_tx, begin=BASE + 0x55606, end=BASE + 0x55606)

    # Simulated NAFFS flash filesystem hooks:
    # - 0x4280e: App_Naffs_GetFileSizeSync(type, index) -> size
    # - 0x427a0: App_Naffs_ReadSync(type, index, offset, dst_buf, [sp+0]=len) -> 0 on success
    # - 0x42e34: NaffsModule_EnqueueWrite(type, index, src_buf, len, [sp+0]=append, [sp+4]=cb, [sp+8]=ctx) -> 0
    naffs_store: dict[tuple[int, int], bytes] = {}
    naffs_writes: list[tuple[int, int, int, bytes, int, int, int]] = []

    def on_naffs_size(cpu, pc, size, user):
        ftype = cpu.reg_read(UC_ARM_REG_R0) & 0xFF
        fidx = cpu.reg_read(UC_ARM_REG_R1) & 0xFFFF
        cpu.reg_write(UC_ARM_REG_R0, len(naffs_store.get((ftype, fidx), b'')))
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def on_naffs_read(cpu, pc, size, user):
        ftype = cpu.reg_read(UC_ARM_REG_R0) & 0xFF
        fidx = cpu.reg_read(UC_ARM_REG_R1) & 0xFFFF
        offset = cpu.reg_read(UC_ARM_REG_R2)
        dst = cpu.reg_read(UC_ARM_REG_R3)
        sp = cpu.reg_read(UC_ARM_REG_SP)
        length = unpack('<I', u.mem_read(sp, 4))[0]
        blob = naffs_store.get((ftype, fidx))
        if blob is None or offset + length > len(blob):
            cpu.reg_write(UC_ARM_REG_R0, 1)
        else:
            u.mem_write(dst, blob[offset:offset + length])
            cpu.reg_write(UC_ARM_REG_R0, 0)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def on_naffs_write(cpu, pc, size, user):
        ftype = cpu.reg_read(UC_ARM_REG_R0) & 0xFF
        fidx = cpu.reg_read(UC_ARM_REG_R1) & 0xFFFF
        src = cpu.reg_read(UC_ARM_REG_R2)
        length = cpu.reg_read(UC_ARM_REG_R3)
        sp = cpu.reg_read(UC_ARM_REG_SP)
        append, cb, ctx = unpack('<III', u.mem_read(sp, 12))
        data = bytes(u.mem_read(src, length))
        naffs_writes.append((ftype, fidx, src, data, append, cb, ctx))
        if append == 0:
            naffs_store[(ftype, fidx)] = data
        else:
            naffs_store[(ftype, fidx)] = naffs_store.get((ftype, fidx), b'') + data
        cpu.reg_write(UC_ARM_REG_R0, 0)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    u.hook_add(UC_HOOK_CODE, on_naffs_size, begin=BASE + 0x4280E, end=BASE + 0x4280E)
    u.hook_add(UC_HOOK_CODE, on_naffs_read, begin=BASE + 0x427A0, end=BASE + 0x427A0)
    u.hook_add(UC_HOOK_CODE, on_naffs_write, begin=BASE + 0x42E34, end=BASE + 0x42E34)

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
    recv_obj = word(app + 0x1C)
    assert recv_obj != 0
    assert sb_ptr == word(app + 0x28) and sb_ptr != 0
    assert word(sb_ptr) == recv_obj
    assert word(sb_ptr + 4) == sb_ptr + 8
    assert word(sb_ptr + 12) == app
    assert word(sb_ptr + 16) == recv_obj + 4
    assert word(app + 0x10C) == 0
    # +0x14..+0xef (220B zeros): custom fields, note_settings*, naffs cache/ping-pong, chord modifiers all zeroed at init
    assert u.mem_read(sb_ptr + 0x14, 220) == b'\x00' * 220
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

    # Assert BOTH NoteModePadView::ctor (0x2a54c) and NoteSettingsModel::ctor site (0x4d8e0) are 100% stock untouched
    assert v2_bin[0x2A54C:0x2A550] == stock_bin[0x2A54C:0x2A550]
    assert v2_bin[0x4D8E0:0x4D8E4] == stock_bin[0x4D8E0:0x4D8E4]

    # Genuine boot sequence: NoteSettingsModel::ctor (0x4d8e0) followed by ProjectController::ctor initial load (0x48818..0x4885C)
    proj_ctrl = ram + 0x17000
    proj_ram = ram + 0x32000
    put(proj_ctrl + 0x10, proj_ram)
    put(proj_ctrl + 0xA4, note_settings)
    u.mem_write(proj_ram + 0xB669, bytes([0, 3, 3]))  # stock Project 1 defaults: Chromatic=0, ScaleOv=3, ChromOv=3

    def run_boot_proj_load() -> None:
        u.reg_write(UC_ARM_REG_R6, proj_ctrl)
        u.reg_write(UC_ARM_REG_SP, stack)
        u.reg_write(UC_ARM_REG_LR, BASE + 0x6FFF1)
        u.emu_start(BASE + 0x48818 + 1, BASE + 0x4885C, count=50000)

    put(note_led_holder, note_leds)
    u.mem_write(note_settings, b'\x00' * 0x20)
    assert execute(0x4D8E0, 0x4D8E4, note_settings, 4) == note_settings
    run_boot_proj_load()
    assert word(sb_ptr + 0x38) == note_settings
    assert word(note_settings + 8) == 0
    assert u.mem_read(sb_ptr + 0x3C, 4) == b'\x00' * 4
    assert u.mem_read(execute(0x437E, 0x6FFF0, note_settings, 1), 1)[0] == 0  # Project 1 Chromatic
    assert u.mem_read(execute(0x437E, 0x6FFF0, note_settings, 2), 1)[0] == 3  # Project 1 Scale Overlap
    assert u.mem_read(execute(0x437E, 0x6FFF0, note_settings, 3), 1)[0] == 3  # Project 1 Chrom Overlap
    note_settings_vals = word(note_settings + 0xC)
    # octave=-1 (base C=36), scale_mode=1 (Scale), scale_overlap=0 (1 row per octave), chrom_overlap=3
    u.mem_write(note_settings_vals, pack('<8I', 0xFF, 1, 0, 3, 0xFF, 1, 0, 3))
    put(note_view + 4, note_led_holder)
    u.mem_write(note_view + 0x120, b'\x15')  # pressed LED = 21 (green)
    put(note_view + 0x128, note_settings)
    put(note_view + 0x12C, scale_model)

    put(chord_ctrl + 4, scale_model)
    put(chord_ctrl + 8, chord_notify)
    put(chord_notify, 4, 0, 0, 0, 0)

    put(play_area + 4, play_notify)
    put(play_area + 8, scale_model)
    put(play_area + 0x0C, ctrl + 0x0C)          # Scaler*
    put(play_area + 0x10, ctrl + 0x14)          # root_ptr (ScaleController + 0x14)
    put(play_area + 0x14, 4)                    # track pointer stride
    put(play_area + 0x18, 4)                    # num_tracks
    put(play_area + 0x1C, pa_tracks_arr)
    put(play_area + 0x20, pa_track_idx_model)
    put(play_notify, 4, 0, 0, 0, 0)
    # 1-byte Property(0) = 0 in test stub: [0x104, 0, 0, val_ptr, 0], with val_ptr storing 1 byte
    pa_vals = ram + 0x12600
    put(pa_vals, 0, 1, 2, 0)                    # [0]=0 (Drum), [4]=1 (Scale), [8]=2 (Chromatic)
    # Note: 0x437e reads [model+0xc] -> ptr, returns ptr + prop_idx.
    # For pa_track_idx_model prop0 = 1 (Scale track by default)
    put(pa_track_idx_model, 0x104, 0, 0, pa_vals + 4)
    for t_i, t_addr in enumerate(pa_track_props):
        # Model properties are 4-byte aligned slots (0x4390: add.w r0, r0, r1, lsl #2): prop0=0, prop1=track_type
        t_type = 0 if t_i == 0 else (2 if t_i == 2 else 1)
        put(pa_vals + 0x20 + 8 * t_i, 0, t_type)
        put(t_addr, 0x104, 0, 0, pa_vals + 0x20 + 8 * t_i)
        put(pa_tracks_arr + 4 * t_i, t_addr)

    # Setup PerformancePadView (Sequencer Play Area view)
    put(perf_led_holder, perf_leds)
    u.mem_write(pa_vals + 0x60, b'\x00' * 48)
    put(pa_vals + 0x90, 2)                       # track_mode_prop != 0 -> skips playing wait unless cleared
    put(perf_step_model, 0x104, 0, 0, pa_vals + 0x60)
    put(perf_mode_model, 0x104, 0, 0, pa_vals + 0x90)
    put(perf_view_step_en, 0x104, 0, 0, pa_vals + 0x60)
    put(perf_pat_model, 0x104, 0, 0, pa_vals + 0x60)
    put(perf_playing_model, 0x104, 0, 0, perf_playing_bits)
    put(perf_playing_bits, 0, 0, 0, 0, 0)
    for t_i in range(4):
        base_t = perf_tracks + t_i * 0x20
        put(base_t + 0x08, perf_step_model)
        put(base_t + 0x0C, perf_pat_model)
        put(base_t + 0x10, perf_mode_model)
        put(base_t + 0x18, perf_playing_model)
        put(base_t + 0x1C, perf_mode_model)
    put(perf_view + 0x04, perf_led_holder)
    put(perf_view + 0x28, 0x20)                 # track entry stride
    put(perf_view + 0x2C, 4)                    # num_tracks
    put(perf_view + 0x30, perf_tracks)
    put(perf_view + 0x44, pa_track_idx_model)
    put(perf_view + 0x48, play_area)
    u.mem_write(perf_view + 0x54, b'\x00')
    put(perf_view + 0x58, perf_view_step_en)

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

    print('OK: Note Mode coloring (Native, Degree, Interval, ROLI Rainbow) + press/release verified')

    # ------------------------------------------------------------------
    # 5. Sequencer Play Area Coloring (PerformancePadView 0x100c + redraw callers)
    # ------------------------------------------------------------------
    def paint_play_area(track_idx: int) -> tuple[list[int], list[int], bytes]:
        u.mem_write(pa_vals + 4, bytes([track_idx]))
        execute(0x4B50, 0x6FFF0, play_area, scale_model)
        u.mem_write(perf_leds, b'\x00' * (224 * 3))
        # Drive the full-grid PerformancePadView redraw loop at 0x0386..0x03da with r4=0, r6=perf_view
        u.reg_write(UC_ARM_REG_R4, 0)
        u.reg_write(UC_ARM_REG_R6, perf_view)
        u.reg_write(UC_ARM_REG_SP, stack)
        u.reg_write(UC_ARM_REG_LR, BASE + 0x6FFF1)
        u.emu_start(BASE + 0x0386 + 1, BASE + 0x03DA, count=500000)
        grid = list(u.mem_read(play_area + 0x24, 0xE0))
        dup = list(u.mem_read(play_area + 0x19B, 0xE0))
        leds_out = u.mem_read(perf_leds, 224 * 3)
        return grid, dup, leds_out

    # 5a. Scale track (track 1) with Native color_mode = 0 -> stock 0x23 (non-root) / 0x24 (root) mode 0
    assert not send(protocol.encode_palette(protocol.COLOR_NATIVE))
    assert not send(protocol.encode(0, (0, 2, 4, 5, 7, 9, 11)))
    u.mem_write(pa_vals + 0x90, b'\x02')
    u.mem_write(perf_playing_bits, pack('<5I', 0, 0, 0, 0, 0))
    grid, dup, pa_leds = paint_play_area(1)
    assert any(grid[i] != 0 and dup[i] != 0xFF for i in range(8, 224))
    for pad in range(8, 224):
        note = grid[pad]
        triple = pa_leds[3 * pad:3 * pad + 3]
        if note == 0:
            assert triple == bytes([0x2F, 0, 0])
        elif note < 0x0C or note > 0x8B:
            assert triple == bytes([0x2D, 0, 0])
        elif dup[pad] != 0xFF:
            assert triple == bytes([0x24, 0, 0])
        else:
            assert triple == bytes([0x23, 0, 0])

    # 5b. Scale track (track 1) with By Scale Degree (mode 1): C Major, C Lydian, C Whole Tone, C Messiaen 7
    assert not send(protocol.encode_palette(protocol.COLOR_BY_DEGREE, pal_deg))
    for s_steps in (
        (0, 2, 4, 5, 7, 9, 11),
        (0, 2, 4, 6, 7, 9, 11),
        (0, 2, 4, 6, 8, 10),
        (0, 1, 2, 3, 5, 6, 7, 8, 9, 11),
    ):
        assert not send(protocol.encode(0, s_steps))
        grid, dup, pa_leds = paint_play_area(1)
        for pad in range(8, 224):
            note = grid[pad]
            triple = pa_leds[3 * pad:3 * pad + 3]
            if note == 0:
                assert triple == bytes([0x2F, 0, 0])
            elif note < 0x0C or note > 0x8B:
                assert triple == bytes([0x2D, 0, 0])
            else:
                deg = s_steps.index(note % 12)
                assert triple == bytes([pal_deg[deg], 0, 4]), f'PlayArea pad={pad} note={note} deg={deg} got {list(triple)}'
                if dup[pad] != 0xFF:
                    d = dup[pad]
                    assert pa_leds[3 * d:3 * d + 3] == bytes([pal_deg[deg], 0, 4])

    # 5c. Playing / pressed feedback & out-of-range must NEVER be overwritten in color_mode = 1
    assert not send(protocol.encode(2, (0, 2, 3, 5, 7, 9, 10)))  # D Dorian
    # Enable playing_bitmap check by clearing track_mode_prop to 0 and setting bit for pad 16's note
    grid, dup, _ = paint_play_area(1)
    test_pad = next(i for i in range(40, 80) if grid[i] != 0 and dup[i] == 0xFF and 0x0C <= grid[i] + 2 <= 0x8B)
    playing_note = grid[test_pad]
    u.mem_write(pa_vals + 0x90, b'\x00')
    bmp = [0] * 5
    bmp[playing_note >> 5] = 1 << (playing_note & 31)
    u.mem_write(perf_playing_bits, pack('<5I', *bmp))
    assert execute(0x100C, 0x6FFF0, perf_view, test_pad) == 0x2A
    u.mem_write(perf_playing_bits, pack('<5I', 0, 0, 0, 0, 0))
    u.mem_write(pa_vals + 0x90, b'\x02')
    # Single-pad caller 0x032d0..0x0331c writes packed color into perf_leds[pad] (+ dup if present)
    u.mem_write(perf_leds, b'\x00' * (224 * 3))
    u.reg_write(UC_ARM_REG_R5, perf_view)
    u.reg_write(UC_ARM_REG_R7, test_pad)
    u.reg_write(UC_ARM_REG_SP, stack)
    u.reg_write(UC_ARM_REG_LR, BASE + 0x6FFF1)
    u.emu_start(BASE + 0x32D0 + 1, BASE + 0x331C, count=100000)
    expected_deg = (0, 2, 3, 5, 7, 9, 10).index(playing_note % 12)
    assert u.mem_read(perf_leds + 3 * test_pad, 3) == bytes([pal_deg[expected_deg], 0, 4])

    # 5d. By Semitone Interval (mode 2) on D Dorian Scale track
    assert not send(protocol.encode_palette(protocol.COLOR_BY_INTERVAL, pal_int))
    assert not send(protocol.encode(2, (0, 2, 3, 5, 7, 9, 10)))
    grid, dup, pa_leds = paint_play_area(1)
    for pad in range(8, 224):
        note = grid[pad]
        if note != 0 and 0x0C <= note + 2 <= 0x8B:
            assert pa_leds[3 * pad:3 * pad + 3] == bytes([pal_int[note % 12], 0, 4])

    # 5e. Absolute Pitch Class / ROLI Rainbow (mode 3) on D Major Scale track (root=2)
    assert not send(protocol.encode_palette(protocol.COLOR_BY_PITCH_CLASS, pal_roli))
    assert not send(protocol.encode(2, (0, 2, 4, 5, 7, 9, 11)))
    grid, dup, pa_leds = paint_play_area(1)
    for pad in range(8, 224):
        note = grid[pad]
        if note != 0 and 0x0C <= note + 2 <= 0x8B:
            assert pa_leds[3 * pad:3 * pad + 3] == bytes([pal_roli[(note + 2) % 12], 0, 4])

    # 5f. Chromatic Sequencer track (track 2) in color_mode = 1 (D Major): in-scale colored, out-of-scale stock
    d_maj = (0, 2, 4, 5, 7, 9, 11)
    assert not send(protocol.encode_palette(protocol.COLOR_BY_DEGREE, pal_deg))
    assert not send(protocol.encode(2, d_maj))
    grid, dup, pa_leds = paint_play_area(2)
    saw_in = saw_out = False
    for pad in range(8, 224):
        note = grid[pad]
        if note == 0 or not (0x0C <= note + 2 <= 0x8B):
            continue
        rel = note % 12
        triple = pa_leds[3 * pad:3 * pad + 3]
        if rel in d_maj:
            assert triple == bytes([pal_deg[d_maj.index(rel)], 0, 4])
            saw_in = True
        else:
            assert triple == bytes([0x25, 0, 0])
            saw_out = True
    assert saw_in and saw_out

    # 5g. Drum track (track 0) in color_mode = 1 MUST remain 100% stock (mode 0)
    grid, _, drum_leds = paint_play_area(0)
    assert any(grid[i] != 0 for i in range(0x2C * 4))
    for pad in range(0x2C * 4):
        if grid[pad] != 0 and 0x0C <= grid[pad] <= 0x8B:
            assert drum_leds[3 * pad:3 * pad + 3] == bytes([0x21, 0, 0])

    print('OK: Sequencer Play Area coloring (Scale, Chromatic, Drum preservation, dup_map, feedback) verified')

    # ------------------------------------------------------------------
    # 6. Simulated Launchpad_Extended Remote Script -> V2 Firmware integration
    # ------------------------------------------------------------------
    import types
    stub_pkg = types.ModuleType('Launchpad_Pro_MK3')
    stub_mod = types.ModuleType('Launchpad_Pro_MK3.launchpad_pro_mk3')

    class _StubTrack:
        def __init__(self, color=0x1A6BFF):
            self.color = color

    class _StubView:
        def __init__(self, track):
            self.selected_track = track

    class _StubSong:
        scale_mode = True
        root_note = 0
        scale_intervals = (0, 2, 4, 5, 7, 9, 11)

        def __init__(self):
            self.view = _StubView(_StubTrack())

    class _StubBase:
        def __init__(self, c_instance=None):
            self.song = _StubSong()
            self.tx = []

        def on_identified(self, midi_bytes):
            pass

        def port_settings_changed(self):
            pass

        def process_midi_bytes(self, midi_bytes, midi_processor):
            pass

        def update_display(self):
            pass

        def _send_midi(self, midi_bytes):
            self.tx.append(bytes(midi_bytes))
            return True

    stub_mod.Launchpad_Pro_MK3 = _StubBase
    sys.modules['Launchpad_Pro_MK3'] = stub_pkg
    sys.modules['Launchpad_Pro_MK3.launchpad_pro_mk3'] = stub_mod
    pkg_dir = Path(__file__).resolve().parent / 'Launchpad_Extended'
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        'Launchpad_Extended',
        pkg_dir / '__init__.py',
        submodule_search_locations=[str(pkg_dir)],
    )
    rs_mod = importlib.util.module_from_spec(spec)
    sys.modules['Launchpad_Extended'] = rs_mod
    spec.loader.exec_module(rs_mod)
    prefs_tmp = tempfile.TemporaryDirectory()
    rs_mod.LaunchpadExtended.PREFS_PATH = Path(prefs_tmp.name) / 'prefs.json'

    assert not send(protocol.encode_palette(protocol.COLOR_NATIVE))
    surface = rs_mod.create_instance(None)
    assert surface.COLOR_MODE == protocol.COLOR_TRACK
    surface.on_identified(b'\xF0\x7E\x7F\x06\x02\xF7')
    surface.update_display()  # tick 1 -> sends LPS\x03 track color only (default PLAY_MODE_NATIVE lets Launchpad keep NAFFS state)
    assert surface.tx[0] == protocol.encode_track_palette(0x1A6BFF)
    assert len(surface.tx) == 1
    surface.update_display()  # tick 2 -> stable scale TX (LPS\x01 C Major), no duplicate palette TX
    assert len(surface.tx) == 2 and surface.tx[1] == protocol.encode_v1(0, (0, 2, 4, 5, 7, 9, 11))
    surface.update_display()  # tick 3 -> no duplicate TX
    assert len(surface.tx) == 2

    # Changing selected_track.color updates LPS\x03 immediately across Red/Yellow/Green/Pink/White/Dark Grey
    track_samples = (0xFF3636, 0xFFF034, 0x1AFF2F, 0xFF3F8F, 0xFFFFFF, 0x3C3C3C)
    for rgb in track_samples:
        surface.song.view.selected_track.color = rgb
        surface.update_display()
        assert surface.tx[-1] == protocol.encode_track_palette(rgb)
        count_before = len(surface.tx)
        surface.update_display()
        assert len(surface.tx) == count_before  # no duplicate when unchanged

    # Feed all 35 Live 13 scales through simulated Remote Script into Unicorn V2 firmware
    for s_name, s_steps in sm.LIVE13_SCALES:
        surface.song.root_note = 5 if len(s_steps) != 7 else 2
        surface.song.scale_intervals = s_steps
        surface.update_display()
        surface.update_display()
    # Reconnect resets state and re-sends both LPS\x03 track color and current scale
    before_reconnect = len(surface.tx)
    surface.song.view.selected_track.color = 0x1AFF2F  # Green -> (114, 22)
    surface.port_settings_changed()
    surface.on_identified(b'\xF0\x7E\x7F\x06\x02\xF7')
    surface.update_display()
    surface.update_display()
    assert surface.tx[before_reconnect] == protocol.encode_track_palette(0x1AFF2F)

    # Replay all emitted frames in Unicorn V2 firmware -> confirms color_mode=1 + green track palette + Note/PlayArea LEDs
    tx_frames.clear()
    for pkt in surface.tx:
        assert not send(pkt), f'Unexpected passthrough for Remote Script packet {pkt.hex()}'
    assert tx_frames == []  # host updates never echo LPS\x04 back!
    assert u.mem_read(sb_ptr + 0x28, 1) == bytes([protocol.COLOR_BY_DEGREE])
    root_led, scale_led = protocol.track_color_pair(0x1AFF2F)
    assert (root_led, scale_led) == (114, 22)
    final_steps = surface.song.scale_intervals
    final_root = surface.song.root_note
    assert {i for i in range(12) if execute(0x5088, 0x6FFF0, ctrl + 0xC, 36 + i)} == set(final_steps)
    assert u.mem_read(mirror, 1)[0] == final_root

    # Render Note Mode Scale & Sequencer Play Area (Scale track) -> root_led (114) on root, scale_led (22) on other notes
    u.mem_write(note_settings_vals, pack('<4I', 0xFF, 1, 0, 3))
    execute(0x2AEAC, 0x6FFF0, note_view)
    n_notes = list(u.mem_read(note_view + 0x14, 64))
    n_leds = u.mem_read(note_leds, 192)
    for pad_idx, note in enumerate(n_notes):
        if note != 0:
            exp_col = root_led if (note - final_root) % 12 == 0 else scale_led
            assert n_leds[3 * pad_idx:3 * pad_idx + 3] == bytes([exp_col, 0, 4])

    grid, _, pa_leds = paint_play_area(1)
    for pad in range(8, 224):
        note = grid[pad]
        if note != 0 and 0x0C <= note + final_root <= 0x8B:
            exp_col = root_led if note % 12 == 0 else scale_led
            assert pa_leds[3 * pad:3 * pad + 3] == bytes([exp_col, 0, 4])

    print('OK: Simulated Launchpad_Extended ROLI-style COLOR_TRACK + Note/PlayArea 35-scale V2 playback verified')

    # ------------------------------------------------------------------
    # 7. Bidirectional Sync: Hardware TX (LPS\x04 / LPS\x05) & Closed-Loop Live -> ROLI
    # ------------------------------------------------------------------
    # 7a. Native manual Root press (0x2e010) emits LPS\x04 once; repeat press emits nothing
    tx_frames.clear()
    assert not send(protocol.encode_v1(0, (0, 2, 4, 5, 7, 9, 11)))  # C Major
    assert tx_frames == []
    execute(0x2E010, 0x6FFF0, root_view, ROOT_PAD_OFFSETS[2])  # press D pad
    assert len(tx_frames) == 1 and tx_frames[0][0] == 0x10
    assert protocol.decode_state(tx_frames[0][1]) == (2, 1, (0, 2, 4, 5, 7, 9, 11))
    execute(0x2E010, 0x6FFF0, root_view, ROOT_PAD_OFFSETS[2])  # repeat press -> no change, no TX
    assert len(tx_frames) == 1

    # 7b. Manual Root press while on custom scale preserves custom_active=1 and emits scale_idx=None (0x7F)
    lydian_steps = (0, 2, 4, 6, 7, 9, 11)
    assert not send(protocol.encode(0, lydian_steps))  # C Lydian
    tx_frames.clear()
    execute(0x2E010, 0x6FFF0, root_view, ROOT_PAD_OFFSETS[7])  # press G pad
    assert u.mem_read(sb_ptr + 0x14, 1) == b'\x01'
    assert len(tx_frames) == 1 and protocol.decode_state(tx_frames[0][1]) == (7, None, lydian_steps)

    # 7c. Manual Scale press (0x2df32) clears custom_active and emits LPS\x04
    cur_idx = u.mem_read(mirror + 1, 1)[0]
    tx_frames.clear()
    execute(0x2DF32, 0x6FFF0, type_view, cur_idx)  # same underlying index clears custom -> native
    assert u.mem_read(sb_ptr + 0x14, 1) == b'\x00'
    assert len(tx_frames) == 1 and protocol.decode_state(tx_frames[0][1])[1] == cur_idx

    for s_idx, expected_steps in (
        (2, (0, 2, 3, 5, 7, 9, 10)),    # Dorian
        (8, (0, 3, 5, 6, 7, 10)),       # Minor Blues
        (10, (0, 2, 3, 6, 7, 8, 11)),   # Hungarian Minor
        (11, (0, 2, 3, 6, 7, 9, 10)),   # Dorian #4
        (12, (0, 1, 4, 6, 7, 9, 11)),   # Marva (Launchpad-only)
        (15, (0, 2, 3, 7, 8)),          # Hirajoshi
    ):
        tx_frames.clear()
        execute(0x2DF32, 0x6FFF0, type_view, s_idx)
        assert len(tx_frames) == 1
        assert protocol.decode_state(tx_frames[0][1]) == (7, s_idx, expected_steps)

    # 7d. Host LPS\x05 query returns current native and custom states via LPS\x04
    tx_frames.clear()
    assert not send(protocol.encode_query())
    assert len(tx_frames) == 1 and protocol.decode_state(tx_frames[0][1]) == (7, 15, (0, 2, 3, 7, 8))
    assert not send(protocol.encode(5, (0, 1, 2, 3, 5, 6, 7, 8, 9, 11)))  # F Messiaen 7
    tx_frames.clear()
    assert not send(protocol.encode_query())
    assert len(tx_frames) == 1 and protocol.decode_state(tx_frames[0][1]) == (5, None, (0, 1, 2, 3, 5, 6, 7, 8, 9, 11))
    assert send(bytes([240, 125, 76, 80, 83, 5, 0, 247]))  # invalid len=8 LPS\x05 rejected

    # 7e. Closed-loop Launchpad <-> Launchpad_Extended -> simulated ROLI for Live
    name_to_steps = dict(sm.LIVE13_SCALES)
    roli_events = []

    class _ClosedLoopSong:
        scale_mode = True

        def __init__(self):
            self._root = 0
            self._scale_name = 'Major'
            self.scale_intervals = name_to_steps['Major']
            self.view = _StubView(_StubTrack(0x1A6BFF))

        @property
        def root_note(self):
            return self._root

        @root_note.setter
        def root_note(self, val):
            self._root = int(val) % 12
            roli_events.append(('root', self._root))

        @property
        def scale_name(self):
            return self._scale_name

        @scale_name.setter
        def scale_name(self, name):
            self._scale_name = name
            self.scale_intervals = name_to_steps[name]
            roli_events.append(('scale', name))

    rs_bi = rs_mod.create_instance(None)
    rs_bi.song = _ClosedLoopSong()
    rs_bi.on_identified(b'\xF0\x7E\x7F\x06\x02\xF7')
    rs_bi.update_display()
    rs_bi.update_display()
    # Sync firmware with initial Live C Major state
    for p in rs_bi.tx:
        assert not send(p)
    rs_bi.tx.clear()
    roli_events.clear()

    # User manually selects Dorian (2), Minor Blues (8), Hungarian Minor (10), Dorian #4 (11), Hirajoshi (15) on Launchpad
    for lp_idx, live_name in (
        (2, 'Dorian'),
        (8, 'Minor Blues'),
        (10, 'Hungarian Minor'),
        (11, 'Dorian #4'),
        (15, 'Hirajoshi'),
    ):
        tx_frames.clear()
        execute(0x2DF32, 0x6FFF0, type_view, lp_idx)
        assert len(tx_frames) == 1
        # Live 13 delivers SysEx via receive_midi_chunk -> process_midi_bytes; also keep receive_midi working.
        if lp_idx % 2 == 0:
            rs_bi.process_midi_bytes(tx_frames[0][1], lambda r, d: None)
        else:
            rs_bi.receive_midi(tx_frames[0][1])
        assert rs_bi.song.scale_name == live_name
        assert ('scale', live_name) in roli_events
        roli_events.clear()
        # 5 ticks must emit ZERO loopback scale TX packets!
        rs_bi.tx.clear()
        for _ in range(5):
            rs_bi.update_display()
        assert rs_bi.tx == [], f'Loopback TX detected after {live_name}: {rs_bi.tx}'

    # User switches to Launchpad-only scale Marva (12) -> Live & Launchpad stay stable without overwriting Marva
    tx_frames.clear()
    execute(0x2DF32, 0x6FFF0, type_view, 12)
    rs_bi.receive_midi(tx_frames[0][1])
    assert rs_bi.song.scale_name == 'Hirajoshi'  # unchanged
    for _ in range(5):
        rs_bi.update_display()
    assert rs_bi.tx == []

    # Subsequent change in Live (F# Messiaen 7) immediately syncs back Live -> Launchpad
    rs_bi.song.root_note = 6
    rs_bi.song.scale_name = 'Messiaen 7'
    rs_bi.update_display()
    rs_bi.update_display()
    assert len(rs_bi.tx) == 1 and not send(rs_bi.tx[-1])
    # Now user presses root pad B (11) while custom F# Messiaen 7 is active -> ROLI/Live updates root=11!
    tx_frames.clear()
    execute(0x2E010, 0x6FFF0, root_view, ROOT_PAD_OFFSETS[11])
    rs_bi.receive_midi(tx_frames[0][1])
    assert rs_bi.song.root_note == 11
    rs_bi.tx.clear()
    for _ in range(5):
        rs_bi.update_display()
    assert rs_bi.tx == []

    # Verify sync modes: SYNC_LIVE_MASTER, SYNC_LAUNCHPAD_MASTER, SYNC_LOCKED
    rs_live = rs_mod.create_instance(None)
    rs_live.SYNC_MODE = protocol.SYNC_LIVE_MASTER
    rs_live.song = _ClosedLoopSong()
    rs_live.on_identified(b'\xF0\x7E\x7F\x06\x02\xF7')
    rs_live.update_display()
    rs_live.update_display()
    rs_live.receive_midi(tx_frames[0][1])
    assert rs_live.song.root_note == 0  # ignored Launchpad RX

    rs_lp = rs_mod.create_instance(None)
    rs_lp.SYNC_MODE = protocol.SYNC_LAUNCHPAD_MASTER
    rs_lp.song = _ClosedLoopSong()
    rs_lp.on_identified(b'\xF0\x7E\x7F\x06\x02\xF7')
    rs_lp.update_display()
    assert rs_lp.tx[-1] == protocol.encode_query()
    tx_frames.clear()
    assert not send(protocol.encode_query())
    rs_lp.receive_midi(tx_frames[0][1])
    assert rs_lp.song.root_note == 11

    rs_lock = rs_mod.create_instance(None)
    rs_lock.SYNC_MODE = protocol.SYNC_LOCKED
    rs_lock.song = _ClosedLoopSong()
    rs_lock.on_identified(b'\xF0\x7E\x7F\x06\x02\xF7')
    rs_lock.song.root_note = 4
    rs_lock.update_display()
    rs_lock.update_display()
    # Only palette sent (default PLAY_MODE_NATIVE), zero scale packets or queries
    assert all(p[5] == 3 for p in rs_lock.tx)
    rs_lock.receive_midi(tx_frames[0][1])
    assert rs_lock.song.root_note == 4

    print('OK: Bidirectional firmware TX (LPS\\x04/LPS\\x05), closed-loop ROLI sync & mode locks verified')

    # ------------------------------------------------------------------
    # 8. Boot/Reconnect & On-Device NAFFS Chromatic/Scale Play-Mode Memory
    # ------------------------------------------------------------------
    # 8a. Firmware capture hook at 0x2a54c already captured note_settings during boot setup above
    assert word(sb_ptr + 0x38) == note_settings

    def cur_play_mode() -> int:
        return u.mem_read(execute(0x437E, 0x6FFF0, note_settings, 1), 1)[0]

    def cur_scale_overlap() -> int:
        return u.mem_read(execute(0x437E, 0x6FFF0, note_settings, 2), 1)[0]

    def cur_chrom_overlap() -> int:
        return u.mem_read(execute(0x437E, 0x6FFF0, note_settings, 3), 1)[0]

    def force_boot_play_mode(val: int, scale_ov: int = 3, chrom_ov: int = 3) -> None:
        put(note_settings, 4, 0, 0, note_settings_vals, 0)
        u.mem_write(note_settings_vals, pack('<8I', 0xFF, val, scale_ov, chrom_ov, 0xFF, val, scale_ov, chrom_ov))

    # 8b. Host LPS\x06 sets Chromatic (0) / Scale (1) cleanly in RAM with ZERO NAFFS writes or LPS\x07 echo
    force_boot_play_mode(0)  # simulated Chromatic boot default (mode=0, scale_ov=3, chrom_ov=3)
    tx_frames.clear()
    naffs_writes.clear()
    assert not send(protocol.encode_play_mode(1))
    assert cur_play_mode() == 1
    assert word(note_settings + 8) == 0
    assert tx_frames == []
    assert naffs_writes == []
    assert not send(protocol.encode_play_mode(0))
    assert cur_play_mode() == 0
    assert tx_frames == []
    assert naffs_writes == []
    assert send(bytes([240, 125, 76, 80, 83, 6, 2, 247]))  # invalid mode=2 rejected
    assert send(bytes([240, 125, 76, 80, 83, 6, 247]))     # invalid len=7 rejected

    # 8c. v3 persistence: saves Play Mode, Overlaps, Root, and Native/Custom Scale (from both hardware & Live)
    ns_view = ram + 0x16000
    put(ns_view + 0xC, note_settings)
    # Normalize musical state to C Major before clearing mocked NAFFS store
    assert not send(protocol.encode_v1(0, (0, 2, 4, 5, 7, 9, 11)))
    naffs_store.clear()
    naffs_writes.clear()
    tx_frames.clear()

    def expected_v3(mode: int, s_ov: int, c_ov: int, root: int, custom: int, s_idx: int, mask12: int) -> bytes:
        mlo = (mask12 & 0xFF) if custom else 0
        mhi = ((mask12 >> 8) & 0x0F) if custom else 0
        idx = 0 if custom else (s_idx & 0x0F)
        csum = 0xB6 ^ mode ^ s_ov ^ c_ov ^ root ^ custom ^ idx ^ mlo ^ mhi
        return bytes([0x53, 0x42, 0x03, mode, s_ov, c_ov, root, custom, idx, mlo, mhi, csum])

    execute(0x2E470, 0x6FFF0, ns_view, 7)  # Chromatic(0)->Scale(1), C Major
    assert cur_play_mode() == 1 and cur_scale_overlap() == 3 and cur_chrom_overlap() == 3
    assert word(note_settings + 8) == 0
    assert len(tx_frames) == 1 and tx_frames[0][0] == 0x10 and protocol.decode_play_mode(tx_frames[0][1]) == 1
    assert len(naffs_writes) == 1
    w1_type, w1_idx, w1_src, w1_data, w1_app, w1_cb, w1_ctx = naffs_writes[0]
    assert (w1_type, w1_idx, w1_app, w1_cb, w1_ctx) == (0x53, 0, 0, 0, 0)
    assert w1_src in (sb_ptr + 0x60, sb_ptr + 0x70)
    assert w1_data == expected_v3(1, 3, 3, 0, 0, 1, 0)  # Scale=1, Ov=(3,3), C(0) Major(lp_idx=1)
    assert u.mem_read(sb_ptr + 0x3C, 1) == b'\x01'

    # Set Scale Overlap = Off (1 row/oct = 0 via pad 0 in Scale mode) -> alternate +0x60/+0x70 ping-pong slot
    execute(0x2E470, 0x6FFF0, ns_view, 0)
    assert cur_play_mode() == 1 and cur_scale_overlap() == 0 and cur_chrom_overlap() == 3
    assert len(naffs_writes) == 2
    w2_type, w2_idx, w2_src, w2_data, w2_app, w2_cb, w2_ctx = naffs_writes[1]
    assert (w2_type, w2_idx, w2_app, w2_cb, w2_ctx) == (0x53, 0, 0, 0, 0)
    assert w2_src in (sb_ptr + 0x60, sb_ptr + 0x70) and w2_src != w1_src
    assert w2_data == expected_v3(1, 0, 3, 0, 0, 1, 0)

    # Deduplication: re-pressing Overlap pad 0, sending LPS\x03 palette, or repeat LPS\x01 -> ZERO writes!
    execute(0x2E470, 0x6FFF0, ns_view, 0)
    assert not send(protocol.encode_palette(protocol.COLOR_BY_DEGREE, [75] + [45] * 11))
    assert not send(protocol.encode_v1(0, (0, 2, 4, 5, 7, 9, 11)))
    assert len(naffs_writes) == 2

    # Switch to Chromatic (pad 7 -> 0), set Chromatic Overlap = 5 (pad 2), then switch back to Scale (pad 7 -> 1)
    execute(0x2E470, 0x6FFF0, ns_view, 7)
    assert len(naffs_writes) == 3
    assert naffs_writes[-1][3] == expected_v3(0, 0, 3, 0, 0, 1, 0)
    execute(0x2E470, 0x6FFF0, ns_view, 2)
    assert len(naffs_writes) == 4
    assert naffs_writes[-1][3] == expected_v3(0, 0, 5, 0, 0, 1, 0)
    execute(0x2E470, 0x6FFF0, ns_view, 7)
    assert len(naffs_writes) == 5
    assert naffs_writes[-1][3] == expected_v3(1, 0, 5, 0, 0, 1, 0)

    # Ableton Live sends native D Dorian (LPS\x01) -> persisted automatically!
    assert not send(protocol.encode_v1(2, (0, 2, 3, 5, 7, 9, 10)))
    assert len(naffs_writes) == 6
    assert naffs_writes[-1][3] == expected_v3(1, 0, 5, 2, 0, 2, 0)
    # Repeat identical LPS\x01 -> zero extra flash writes
    assert not send(protocol.encode_v1(2, (0, 2, 3, 5, 7, 9, 10)))
    assert len(naffs_writes) == 6

    # Manual hardware Root (A=9) + Scale (Harmonic Minor=3) presses -> persisted automatically!
    execute(0x2E010, 0x6FFF0, root_view, ROOT_PAD_OFFSETS[9])
    assert len(naffs_writes) == 7
    assert naffs_writes[-1][3] == expected_v3(1, 0, 5, 9, 0, 2, 0)
    execute(0x2DF32, 0x6FFF0, type_view, 3)
    assert len(naffs_writes) == 8
    assert naffs_writes[-1][3] == expected_v3(1, 0, 5, 9, 0, 3, 0)

    # Ableton Live sends custom F# Lydian (LPS\x02, intervals=(0,2,4,6,7,9,11), mask12=0x0AD5) -> persisted!
    lydian_mask = sum(1 << i for i in (0, 2, 4, 6, 7, 9, 11))
    assert lydian_mask == 0x0AD5
    assert not send(protocol.encode_custom(6, (0, 2, 4, 6, 7, 9, 11)))
    assert len(naffs_writes) == 9
    assert naffs_writes[-1][3] == expected_v3(1, 0, 5, 6, 1, 0, lydian_mask)
    # Identical repeat custom LPS\x02 -> zero writes
    assert not send(protocol.encode_custom(6, (0, 2, 4, 6, 7, 9, 11)))
    assert len(naffs_writes) == 9

    # 8d. Simulated STANDALONE cold reboots: 0x4d2de+0x4b148 ScaleController -> 0x4d8e0 NoteSettings -> 0x48818..0x48858!
    saved_heap_ns = heap

    def cur_root_and_scale() -> tuple[int, int, int, int]:
        rt = u.mem_read(execute(0x437E, 0x6FFF0, scale_model, 0), 1)[0]
        si = u.mem_read(execute(0x437E, 0x6FFF0, scale_model, 1), 1)[0]
        cust = u.mem_read(sb_ptr + 0x14, 1)[0]
        mask12 = unpack('<H', u.mem_read(sb_ptr + 0x16, 2))[0] & 0x0FFF
        return (rt, cust, si, mask12)

    def reboot_standalone() -> None:
        nonlocal sb_ptr, ctrl, scale_model, note_settings_vals, heap
        heap = saved_heap_ns
        put(app + 0x10C, 0)
        execute(0x4D046, 0x4D066, receiver, 0, 0, 0)
        sb_ptr = word(ram + 0x7C0)
        recv_obj = word(app + 0x1C)
        assert word(sb_ptr) == recv_obj and word(sb_ptr + 4) == sb_ptr + 8
        assert word(sb_ptr + 12) == app and word(sb_ptr + 16) == recv_obj + 4
        assert u.mem_read(sb_ptr + 0x14, 108) == b'\x00' * 108
        execute(0x4D2DE, 0x4D2EE)
        ctrl = word(app + 0x10C)
        assert ctrl != 0
        put(mirror, 0x00000000)  # stock Project 1 scale: C Major (0, 0)
        execute(0x4B148, 0x6FFF0, ctrl, mirror)
        scale_model = word(ctrl + 4)
        put(root_view + 0xC, scale_model)
        put(type_view + 0xC, scale_model)
        u.mem_write(note_settings, b'\x00' * 0x20)
        assert execute(0x4D8E0, 0x4D8E4, note_settings, 4) == note_settings
        u.mem_write(proj_ram + 0xB669, bytes([0, 3, 3]))  # Project 1 attempts Chromatic=0, Ov=3,3
        run_boot_proj_load()
        assert word(sb_ptr + 0x38) == note_settings
        assert word(note_settings + 8) == 0
        note_settings_vals = word(note_settings + 0xC)
        put(ns_view + 0xC, note_settings)

    # Cold reboot from F# Lydian v3 record: restores Mode/Overlaps AND F# Lydian with ZERO boot flash writes!
    naffs_writes.clear()
    reboot_standalone()
    assert naffs_writes == [], f'Cold boot unexpectedly triggered NAFFS writes: {naffs_writes}'
    assert cur_play_mode() == 1 and cur_scale_overlap() == 0 and cur_chrom_overlap() == 5
    assert cur_root_and_scale() == (6, 1, 0, lydian_mask)
    assert u.mem_read(sb_ptr + 0x3C, 1) == b'\x01'

    # Verify NoteModePadView & Scaler render F# Lydian with 1 row/oct (bottom row F#3=54..E#4=65)
    execute(0x2AEAC, 0x6FFF0, note_view)
    notes_after_reboot = list(u.mem_read(note_view + 0x14, 64))
    assert notes_after_reboot[56] == 54 and notes_after_reboot[48] == 66
    assert notes_after_reboot[56:64] == [54, 56, 58, 60, 61, 63, 65, 66]

    # Sending identical F# Lydian or LPS\x03 or LPS\x06 after cold reboot causes ZERO flash writes
    assert not send(protocol.encode_custom(6, (0, 2, 4, 6, 7, 9, 11)))
    assert not send(protocol.encode_palette(protocol.COLOR_BY_PITCH_CLASS, [45] * 12))
    assert not send(protocol.encode_play_mode(1))
    assert naffs_writes == []

    # Native scale cold reboot (G Dorian: root=7, scale_idx=2)
    assert not send(protocol.encode_v1(7, (0, 2, 3, 5, 7, 9, 10)))
    assert len(naffs_writes) == 1
    assert naffs_writes[-1][3] == expected_v3(1, 0, 5, 7, 0, 2, 0)
    naffs_writes.clear()
    reboot_standalone()
    assert naffs_writes == []
    assert cur_play_mode() == 1 and cur_scale_overlap() == 0 and cur_chrom_overlap() == 5
    assert cur_root_and_scale() == (7, 0, 2, 0)

    # Backward compatibility: legacy 8-byte v2 record still restores Play Mode & Overlaps and upgrades on next change
    naffs_store[(0x53, 0)] = bytes([0x53, 0x42, 0x02, 1, 0, 5, 0, 0xB6 ^ 1 ^ 0 ^ 5])
    naffs_writes.clear()
    reboot_standalone()
    assert naffs_writes == []
    assert cur_play_mode() == 1 and cur_scale_overlap() == 0 and cur_chrom_overlap() == 5
    assert u.mem_read(sb_ptr + 0x3C, 1) == b'\x00'  # not yet upgraded to v3
    assert not send(protocol.encode_v1(2, (0, 2, 3, 5, 7, 9, 10)))  # upgrades v2 -> v3
    assert len(naffs_writes) == 1 and naffs_writes[0][3] == expected_v3(1, 0, 5, 2, 0, 2, 0)
    assert u.mem_read(sb_ptr + 0x3C, 1) == b'\x01'

    # Corrupt v3 & v2 NAFFS records (bad checksum, magic, version, bounds, wrong len) are cleanly ignored
    for bad in (
        expected_v3(1, 0, 5, 2, 0, 2, 0)[:-1] + b'\x00',          # bad v3 checksum
        b'\x58' + expected_v3(1, 0, 5, 2, 0, 2, 0)[1:],           # bad magic
        bytes([0x53, 0x42, 0x01]) + expected_v3(1, 0, 5, 2, 0, 2, 0)[3:],  # bad version 1
        expected_v3(1, 0, 5, 12, 0, 2, 0),                        # root=12 OOB
        bytes([0x53, 0x42, 0x03, 1, 0, 5, 2, 2, 2, 0, 0, 0xB6 ^ 1 ^ 0 ^ 5 ^ 2 ^ 2 ^ 2]),  # custom=2
        bytes([0x53, 0x42, 0x03, 1, 0, 5, 2, 0, 16, 0, 0, 0xB6 ^ 1 ^ 0 ^ 5 ^ 2 ^ 16]),    # native idx=16 OOB
        bytes([0x53, 0x42, 0x03, 1, 0, 5, 2, 0, 2, 1, 0, 0xB6 ^ 1 ^ 0 ^ 5 ^ 2 ^ 2 ^ 1]),  # non-zero mask on native
        bytes([0x53, 0x42, 0x03, 1, 0, 5, 6, 1, 0, 0xAA, 0x05, 0xB6 ^ 1 ^ 0 ^ 5 ^ 6 ^ 1 ^ 0xAA ^ 0x05]),  # custom bit0=0
        bytes([0x53, 0x42, 0x03, 1, 0, 5, 6, 1, 0, 0xAB, 0x15, 0xB6 ^ 1 ^ 0 ^ 5 ^ 6 ^ 1 ^ 0xAB ^ 0x15]),  # mask_hi > 0x0f
        bytes([0x53, 0x42, 0x02, 2, 0, 5, 0, 0xB6 ^ 2 ^ 0 ^ 5]), # v2 mode=2 invalid
        bytes([0x53, 0x42, 0x03, 1, 0, 5, 2, 0, 2]),             # wrong length (9 != 12)
    ):
        naffs_store[(0x53, 0)] = bad
        reboot_standalone()
        assert cur_play_mode() == 0 and cur_scale_overlap() == 3 and cur_chrom_overlap() == 3
        assert cur_root_and_scale() == (0, 0, 0, 0)
        assert u.mem_read(sb_ptr + 0x3C, 1) == b'\x00'

    # Restore clean state for Remote Script policy checks
    naffs_store.clear()
    force_boot_play_mode(0)

    # 8e. Remote Script all 4 PLAY_MODE policies + persistent prefs.json across fresh instances
    prefs_file = Path(prefs_tmp.name) / 'play_mode_prefs.json'

    def new_pm_surface(play_mode):
        inst = rs_mod.create_instance(None)
        if play_mode is not None:
            inst.PLAY_MODE = play_mode
        inst.PREFS_PATH = prefs_file
        inst.song = _ClosedLoopSong()
        return inst

    # Default (PLAY_MODE_NATIVE): sends zero LPS\x06 on connect so on-device NAFFS wins
    pm_nat = new_pm_surface(None)
    assert pm_nat.PLAY_MODE == protocol.PLAY_MODE_NATIVE
    pm_nat.on_identified(b'\xF0\x7E\x7F\x06\x02\xF7')
    pm_nat.update_display()
    pm_nat.update_display()
    assert not any(p[5] == 6 for p in pm_nat.tx)

    # Always Scale: sends LPS\x06(1) once; does NOT override manual Chromatic toggle until reconnect
    pm_as = new_pm_surface(protocol.PLAY_MODE_ALWAYS_SCALE)
    pm_as.on_identified(b'\xF0\x7E\x7F\x06\x02\xF7')
    pm_as.update_display()
    assert [p for p in pm_as.tx if p[5] == 6] == [protocol.encode_play_mode(1)]
    pm_as.tx.clear()
    pm_as.process_midi_bytes(bytes([240, 125, 76, 80, 83, 7, 0, 247]), lambda r, d: None)
    pm_as.song.root_note = 5
    for _ in range(5):
        pm_as.update_display()
    assert not any(p[5] == 6 for p in pm_as.tx)  # NEVER forces user back mid-session
    pm_as.port_settings_changed()
    pm_as.on_identified(b'\xF0\x7E\x7F\x06\x02\xF7')
    pm_as.update_display()
    assert [p for p in pm_as.tx if p[5] == 6] == [protocol.encode_play_mode(1)]

    # Always Chromatic: sends LPS\x06(0) once
    pm_ac = new_pm_surface(protocol.PLAY_MODE_ALWAYS_CHROMATIC)
    pm_ac.on_identified(b'\xF0\x7E\x7F\x06\x02\xF7')
    pm_ac.update_display()
    assert [p for p in pm_ac.tx if p[5] == 6] == [protocol.encode_play_mode(0)]

    # Remember Last: persists across fresh Native instances / power-cycles via prefs.json
    if prefs_file.exists():
        prefs_file.unlink()
    pm_r1 = new_pm_surface(protocol.PLAY_MODE_REMEMBER_LAST)
    pm_r1.on_identified(b'\xF0\x7E\x7F\x06\x02\xF7')
    pm_r1.update_display()
    assert [p for p in pm_r1.tx if p[5] == 6] == [protocol.encode_play_mode(1)]  # initial default Scale
    # Simulate hardware Chromatic toggle (from Scale=1 -> Chromatic=0) and feed LPS\x07(0) into Live
    force_boot_play_mode(1)
    tx_frames.clear()
    execute(0x2E470, 0x6FFF0, ns_view, 7)
    assert cur_play_mode() == 0
    pm_r1.tx.clear()
    pm_r1.process_midi_bytes(tx_frames[0][1], lambda r, d: None)
    for _ in range(5):
        pm_r1.update_display()
    assert not any(p[5] == 6 for p in pm_r1.tx)
    assert json.loads(prefs_file.read_text(encoding='utf8'))['last_scale_mode'] == 0

    # Brand new instance simulates Live/USB restart -> Launchpad boots Chromatic(0), script restores Chromatic(0)
    pm_r2 = new_pm_surface(protocol.PLAY_MODE_REMEMBER_LAST)
    pm_r2.on_identified(b'\xF0\x7E\x7F\x06\x02\xF7')
    pm_r2.update_display()
    assert [p for p in pm_r2.tx if p[5] == 6] == [protocol.encode_play_mode(0)]
    # User switches hardware to Scale(1) -> persists 1
    tx_frames.clear()
    execute(0x2E470, 0x6FFF0, ns_view, 7)
    pm_r2.process_midi_bytes(tx_frames[0][1], lambda r, d: None)
    assert json.loads(prefs_file.read_text(encoding='utf8'))['last_scale_mode'] == 1

    # Fresh Launchpad reboot: firmware starts Chromatic(0), new Native instance restores Scale(1) in Unicorn!
    force_boot_play_mode(0)
    pm_r3 = new_pm_surface(protocol.PLAY_MODE_REMEMBER_LAST)
    pm_r3.on_identified(b'\xF0\x7E\x7F\x06\x02\xF7')
    pm_r3.update_display()
    restored_pkt = next(p for p in pm_r3.tx if p[5] == 6)
    assert restored_pkt == protocol.encode_play_mode(1)
    assert not send(restored_pkt)
    assert cur_play_mode() == 1

    prefs_tmp.cleanup()

    # ROM immutability check
    assert u.mem_read(BASE, len(v2_bin)) == v2_bin
    assert not assert_hits
    assert len(stock_bin) == len(v2_bin)
    print('OK: Boot/reconnect Chromatic/Scale play-mode memory (LPS\\x06/LPS\\x07 & 4 policies) verified')

    test_real_naffs_nor_flash(v2_bin, offs)


def test_real_naffs_nor_flash(v2_bin: bytes, offs: dict[str, int]) -> None:
    """Exercise build 483's REAL NAFFS engine (naffs_init/open/read/write/unlink/cleanup/lookup)
    against a strict 16 MB SPI NOR flash model (no 0->1 bit flips without 4KB erase).
    """
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    img = bytearray(v2_bin)
    ram = 0x20000000
    u.mem_map(BASE, len(img), UC_PROT_READ | UC_PROT_EXEC)
    u.mem_map(ram, 0x50000)

    # HAL stub page (RX) with tiny `bx lr` targets + synchronous in-CPU App_Naffs bridges
    stubs = 0x30000000
    u.mem_map(stubs, 0x1000, UC_PROT_READ | UC_PROT_EXEC)
    u.mem_write(stubs, b'\x70\x47' * 16)

    # Replace App_Naffs wrapper wait loops (0x4280e, 0x427a0, 0x42e34) with synchronous single-CPU NAFFS calls
    bridge_size = asm_at(
        """
        push {r4, lr}
        sub sp, #8
        mov r2, sp
        bl 0x0801c320
        cmp r0, #0
        ite eq
        ldreq r0, [sp]
        movne r0, #0
        add sp, #8
        pop {r4, pc}
        """,
        0x4280E,
    )
    assert len(bridge_size) <= (0x4285A - 0x4280E)
    img[0x4280E:0x4280E + len(bridge_size)] = bridge_size

    bridge_read = asm_at(
        """
        push {r4, r5, r6, r7, lr}
        sub sp, #12
        mov r4, r2
        mov r5, r3
        ldr r6, [sp, #32]
        movs r2, #0
        bl 0x0801b980
        mov r7, r0
        cmp r7, #0
        blt br_err
        mov r1, r4
        bl 0x0801c4b8
        cbnz r0, br_close_err
        mov r0, r7
        mov r1, r5
        mov r2, r6
        add r3, sp, #4
        bl 0x0801bfd2
        mov r4, r0
        mov r0, r7
        bl 0x0801bc66
        mov r0, r4
        add sp, #12
        pop {r4, r5, r6, r7, pc}
    br_close_err:
        mov r0, r7
        bl 0x0801bc66
    br_err:
        movs r0, #1
        add sp, #12
        pop {r4, r5, r6, r7, pc}
        """,
        0x427A0,
    )
    assert len(bridge_read) <= (0x4280E - 0x427A0)
    img[0x427A0:0x427A0 + len(bridge_read)] = bridge_read

    bridge_write = asm_at(
        """
        push {r4, r5, r6, r7, r8, lr}
        sub sp, #8
        mov r4, r0
        mov r5, r1
        mov r6, r2
        mov r7, r3
        ldr r0, [sp, #32]
        cbnz r0, bw_append
        mov r0, r4
        mov r1, r5
        mov r2, sp
        bl 0x0801c320
        cbnz r0, bw_open_create
        mov r0, r4
        mov r1, r5
        bl 0x0801c100
    bw_open_create:
        movs r2, #2
        b bw_do_open
    bw_append:
        movs r2, #1
    bw_do_open:
        mov r0, r4
        mov r1, r5
        bl 0x0801b980
        mov r8, r0
        cmp.w r8, #0
        blt bw_err
        mov r1, r6
        mov r2, r7
        bl 0x0801bd6c
        mov r4, r0
        mov r0, r8
        bl 0x0801bc66
        mov r0, r4
        add sp, #8
        pop {r4, r5, r6, r7, r8, pc}
    bw_err:
        movs r0, #1
        add sp, #8
        pop {r4, r5, r6, r7, r8, pc}
        """,
        0x42E34,
    )
    assert len(bridge_write) <= (0x42E92 - 0x42E34)
    img[0x42E34:0x42E34 + len(bridge_write)] = bridge_write
    u.mem_write(BASE, bytes(img))

    # Strict 16 MB SPI NOR flash (4096 sectors x 4096 bytes, initialized erased = 0xFF)
    FLASH_SIZE = 4096 * 4096
    nor = bytearray(b'\xff' * FLASH_SIZE)

    def hal_init(cpu, pc, size, user):
        cpu.reg_write(UC_ARM_REG_R0, 0)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def hal_erase(cpu, pc, size, user):
        addr = cpu.reg_read(UC_ARM_REG_R0)
        assert addr % 4096 == 0 and addr + 4096 <= FLASH_SIZE, f'Invalid erase addr {hex(addr)}'
        nor[addr:addr + 4096] = b'\xff' * 4096
        cpu.reg_write(UC_ARM_REG_R0, 0)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def hal_read(cpu, pc, size, user):
        dst = cpu.reg_read(UC_ARM_REG_R0)
        addr = cpu.reg_read(UC_ARM_REG_R1)
        length = cpu.reg_read(UC_ARM_REG_R2)
        assert addr + length <= FLASH_SIZE, f'OOB NOR read {hex(addr)}+{length}'
        u.mem_write(dst, bytes(nor[addr:addr + length]))
        cpu.reg_write(UC_ARM_REG_R0, 0)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def hal_write(cpu, pc, size, user):
        src = cpu.reg_read(UC_ARM_REG_R0)
        addr = cpu.reg_read(UC_ARM_REG_R1)
        length = cpu.reg_read(UC_ARM_REG_R2)
        assert addr + length <= FLASH_SIZE, f'OOB NOR write {hex(addr)}+{length}'
        data = bytes(u.mem_read(src, length))
        for k, b in enumerate(data):
            old = nor[addr + k]
            # Strict NOR rule: bits can ONLY transition 1 -> 0 without sector erase!
            assert (old & b) == b, f'NOR bit-flip violation at {hex(addr+k)}: old=0x{old:02x} new=0x{b:02x}'
            nor[addr + k] = b
        cpu.reg_write(UC_ARM_REG_R0, 0)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    hal_addrs = [stubs + 0, stubs + 4, stubs + 8, stubs + 12]
    for fn, addr in zip((hal_init, hal_erase, hal_read, hal_write), hal_addrs):
        u.hook_add(UC_HOOK_CODE, fn, begin=addr, end=addr)

    for a in (0x40EA, 0x5770):
        def _trap(cpu, pc, size, user, src=hex(a)):
            lr = cpu.reg_read(UC_ARM_REG_LR)
            raise AssertionError(f'Firmware/RTOS assert {src} hit from LR={hex(lr - BASE)}')
        u.hook_add(UC_HOOK_CODE, _trap, begin=BASE + a, end=BASE + a)

    # Suppress USB MIDI TX (both 0x55606 and 0x65606 USB SysEx TX)
    def _noop_ret(cpu, pc, size, user):
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))
    u.hook_add(UC_HOOK_CODE, _noop_ret, begin=BASE + 0x55606, end=BASE + 0x55606)
    u.hook_add(UC_HOOK_CODE, _noop_ret, begin=BASE + 0x65606, end=BASE + 0x65606)

    write_audit = []

    def _audit_enqueue(cpu, pc, size, user):
        sp = cpu.reg_read(UC_ARM_REG_SP)
        append, cb, ctx = unpack('<III', u.mem_read(sp, 12))
        ftype = cpu.reg_read(UC_ARM_REG_R0) & 0xFF
        fidx = cpu.reg_read(UC_ARM_REG_R1) & 0xFFFF
        length = cpu.reg_read(UC_ARM_REG_R3)
        assert cb == 0 and ctx == 0, f'Expected NULL callback/ctx, got cb={hex(cb)} ctx={hex(ctx)}'
        write_audit.append((ftype, fidx, length))

    u.hook_add(UC_HOOK_CODE, _audit_enqueue, begin=BASE + 0x42E34, end=BASE + 0x42E34)

    heap = ram + 0x9000

    def alloc(cpu, pc, size, user):
        nonlocal heap
        n = cpu.reg_read(UC_ARM_REG_R0)
        cpu.reg_write(UC_ARM_REG_R0, heap)
        heap += (n + 7) & ~7
        assert heap < ram + 0xB000
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    for a in (0x3E38, 0x3ED4, 0x3F22):
        u.hook_add(UC_HOOK_CODE, alloc, begin=BASE + a, end=BASE + a)

    stack = ram + 0x8000
    app = ram + 0x1000
    receiver = ram + 0x2000
    ns_obj = ram + 0x3000
    ns_view = ram + 0x3400
    root_view = ram + 0x3800
    type_view = ram + 0x3C00
    hal_cfg = ram + 0x4000
    mirror = ram + 0x4400
    msg_buf = ram + 0x5000
    scratch = ram + 0x20000  # for large project writes/reads

    def call(addr: int, *args: int) -> int:
        for i, val in enumerate(args):
            u.reg_write(UC_ARM_REG_R0 + i, val)
        u.reg_write(UC_ARM_REG_SP, stack)
        u.reg_write(UC_ARM_REG_LR, BASE + 0x6FFF1)
        u.reg_write(UC_ARM_REG_R4, app)
        u.emu_start(BASE + addr + 1, BASE + 0x6FFF0, count=2000000)
        assert u.reg_read(UC_ARM_REG_PC) == BASE + 0x6FFF0
        return u.reg_read(UC_ARM_REG_R0)

    def exec_range(start: int, end: int, *args: int) -> None:
        for i, val in enumerate(args):
            u.reg_write(UC_ARM_REG_R0 + i, val)
        u.reg_write(UC_ARM_REG_SP, stack)
        u.reg_write(UC_ARM_REG_LR, BASE + 0x6FFF1)
        u.reg_write(UC_ARM_REG_R4, app)
        u.emu_start(BASE + start + 1, BASE + end, count=2000000)
        assert u.reg_read(UC_ARM_REG_PC) == BASE + end

    def mount_naffs() -> None:
        # HAL struct: [0]=init, [4]=erase, [8]=0, [0xC]=read, [0x10]=write, [0x14]=0, [0x18]=0, [0x1C]=0
        u.mem_write(hal_cfg, pack('<8I', hal_addrs[0] + 1, hal_addrs[1] + 1, 0, hal_addrs[2] + 1, hal_addrs[3] + 1, 0, 0, 0))
        rc = call(0x0B748, hal_cfg)
        assert rc == 0, f'naffs_init returned {rc}'

    mount_naffs()

    # Pre-populate realistic Novation files on SPI NOR flash using real naffs_open/write/close
    novation_files = {
        (0, 0): bytes((i * 13 + 7) & 0xFF for i in range(44)),       # GlobalSettings (44B)
        (1, 0): bytes((i * 29 + 3) & 0xFF for i in range(49136)),    # Project 1 (49,136B)
        (1, 63): bytes((i * 41 + 9) & 0xFF for i in range(49136)),   # Project 64 (49,136B)
        (2, 0): bytes((i * 17 + 1) & 0xFF for i in range(512)),      # Custom Mode 1 (512B)
        (3, 0): bytes((i * 53 + 5) & 0xFF for i in range(336)),      # Metadata (336B)
    }
    for (ftype, fidx), payload in novation_files.items():
        u.mem_write(scratch, payload)
        fd = call(0x0B980, ftype, fidx, 2)
        assert fd < 0x80000000, f'naffs_open create ({ftype},{fidx}) failed: {fd}'
        rc = call(0x0BD6C, fd, scratch, len(payload))
        assert rc == 0, f'naffs_write ({ftype},{fidx}) failed: {rc}'
        call(0x0BC66, fd)

    proj_ctrl = ram + 0x17000
    proj_ram = ram + 0x32000

    def boot_app_and_note_settings() -> tuple[int, int, int, int, int, int, int]:
        nonlocal heap
        heap = ram + 0x9000
        u.mem_write(app, b'\x00' * 0x200)
        u.mem_write(ns_obj, b'\x00' * 0x40)
        u.mem_write(proj_ctrl, b'\x00' * 0xC0)
        u.mem_write(proj_ctrl + 0x10, pack('<I', proj_ram))
        u.mem_write(proj_ctrl + 0xA4, pack('<I', ns_obj))
        u.mem_write(proj_ram + 0xB669, bytes([0, 3, 3]))  # Project 1 defaults (Chromatic=0, Ov=3,3)
        u.mem_write(ram + 0xE940, b'\x01')                # port 2 filter active
        # Genuine ProjectController::ctor sequence: sb_init -> ScaleController::ctor/bind -> NoteSettings::ctor -> 0x48818..0x4885c
        exec_range(0x4D046, 0x4D066, receiver, 0, 0, 0)
        sb_boot = unpack('<I', u.mem_read(ram + 0x7C0, 4))[0]
        recv_boot = unpack('<I', u.mem_read(app + 0x1C, 4))[0]
        assert unpack('<IIII', u.mem_read(sb_boot, 4) + u.mem_read(sb_boot + 4, 4) + u.mem_read(sb_boot + 12, 4) + u.mem_read(sb_boot + 16, 4)) == (
            recv_boot, sb_boot + 8, app, recv_boot + 4
        )
        exec_range(0x4D2DE, 0x4D2EE)
        ctrl = unpack('<I', u.mem_read(app + 0x10C, 4))[0]
        assert ctrl != 0
        u.mem_write(mirror, b'\x00' * 8)                  # stock Project 1 C Major (0, 0)
        call(0x4B148, ctrl, mirror)
        scale_model = unpack('<I', u.mem_read(ctrl + 4, 4))[0]
        u.mem_write(root_view + 0xC, pack('<I', scale_model))
        u.mem_write(type_view + 0xC, pack('<I', scale_model))
        exec_range(0x4D8E0, 0x4D8E4, ns_obj, 4)
        assert u.reg_read(UC_ARM_REG_R0) == ns_obj
        u.reg_write(UC_ARM_REG_R6, proj_ctrl)
        u.reg_write(UC_ARM_REG_SP, stack)
        u.reg_write(UC_ARM_REG_LR, BASE + 0x6FFF1)
        u.emu_start(BASE + 0x48818 + 1, BASE + 0x4885C, count=200000)
        u.mem_write(ns_view + 0xC, pack('<I', ns_obj))
        return read_cur()

    def read_cur() -> tuple[int, int, int, int, int, int, int]:
        sb_ptr_cur = unpack('<I', u.mem_read(ram + 0x7C0, 4))[0]
        ctrl = unpack('<I', u.mem_read(app + 0x10C, 4))[0]
        scale_model = unpack('<I', u.mem_read(ctrl + 4, 4))[0]
        m, so, co = (u.mem_read(call(0x437E, ns_obj, p), 1)[0] for p in (1, 2, 3))
        rt = u.mem_read(call(0x437E, scale_model, 0), 1)[0]
        cust = u.mem_read(sb_ptr_cur + 0x14, 1)[0]
        si = 0 if cust else u.mem_read(call(0x437E, scale_model, 1), 1)[0]
        mask12 = (unpack('<H', u.mem_read(sb_ptr_cur + 0x16, 2))[0] & 0x0FFF) if cust else 0
        return (m, so, co, rt, cust, si, mask12)

    def send_midi(payload: bytes) -> None:
        u.mem_write(msg_buf, payload)
        exec_range(0x56DA4, 0x56EA2, 16, 0, msg_buf, len(payload))

    # Boot 1: empty ScaleBridge file -> stock defaults (0, 3, 3, root=0, custom=0, scale=0, mask=0)
    assert boot_app_and_note_settings() == (0, 3, 3, 0, 0, 0, 0)

    lyd_mask = sum(1 << i for i in (0, 2, 4, 6, 7, 9, 11))
    super_loc_mask = sum(1 << i for i in (0, 1, 3, 4, 6, 8, 10))
    # Mixed realistic operations: manual NoteSettings, Ableton LPS\x01/LPS\x02, manual Root/Scale, + no-ops
    steps = [
        (('ns', 7), (1, 3, 3, 0, 0, 0, 0), True),
        (('ns', 0), (1, 0, 3, 0, 0, 0, 0), True),
        (('ns', 0), (1, 0, 3, 0, 0, 0, 0), False),  # redundant NoteSettings press -> 0 writes
        (('midi', protocol.encode_v1(2, (0, 2, 3, 5, 7, 9, 10))), (1, 0, 3, 2, 0, 2, 0), True),  # Live D Dorian
        (('midi', protocol.encode_v1(2, (0, 2, 3, 5, 7, 9, 10))), (1, 0, 3, 2, 0, 2, 0), False), # repeat Live -> 0 writes
        (('midi', protocol.encode_palette(protocol.COLOR_BY_DEGREE, [75] + [45] * 11)), (1, 0, 3, 2, 0, 2, 0), False),  # LPS\x03 -> 0 writes
        (('ns', 7), (0, 0, 3, 2, 0, 2, 0), True),
        (('ns', 2), (0, 0, 5, 2, 0, 2, 0), True),
        (('midi', protocol.encode_play_mode(1)), (1, 0, 5, 2, 0, 2, 0), False),  # LPS\x06 -> 0 writes
        (('midi', protocol.encode_play_mode(0)), (0, 0, 5, 2, 0, 2, 0), False),  # LPS\x06 -> 0 writes
        (('ns', 7), (1, 0, 5, 2, 0, 2, 0), True),  # prop[1] now 1 != cached 0 -> writes (1,0,5,2,0,2,0)
        (('midi', protocol.encode_custom(6, (0, 2, 4, 6, 7, 9, 11))), (1, 0, 5, 6, 1, 0, lyd_mask), True),  # Live F# Lydian
        (('midi', protocol.encode_custom(6, (0, 2, 4, 6, 7, 9, 11))), (1, 0, 5, 6, 1, 0, lyd_mask), False), # repeat -> 0 writes
        (('root', 9), (1, 0, 5, 9, 1, 0, lyd_mask), True),  # Manual A keeps custom Lydian mask
        (('scale', 3), (1, 0, 5, 9, 0, 3, 0), True),        # Manual Harmonic Minor clears custom mask
        (('ns', 4), (1, 3, 5, 9, 0, 3, 0), True),
        (('midi', protocol.encode_custom(4, (0, 1, 3, 4, 6, 8, 10))), (1, 3, 5, 4, 1, 0, super_loc_mask), True),  # E Super Locrian
        (('ns', 0), (1, 0, 5, 4, 1, 0, super_loc_mask), True),
    ]
    expected_writes = 0
    for step_idx, ((kind, arg), expected_state, should_write) in enumerate(steps):
        if kind == 'ns':
            call(0x2E470, ns_view, arg)
        elif kind == 'midi':
            send_midi(arg)
        elif kind == 'root':
            call(0x2E010, root_view, ROOT_PAD_OFFSETS[arg])
        elif kind == 'scale':
            call(0x2DF32, type_view, arg)
        if should_write:
            expected_writes += 1
        assert len(write_audit) == expected_writes, f'Step {step_idx} write mismatch: {len(write_audit)} != {expected_writes}'
        assert read_cur() == expected_state, f'Step {step_idx} state mismatch: {read_cur()} != {expected_state}'
        if step_idx in (7, 13, len(steps) - 1):
            # Trigger real NAFFS garbage-collection / sector erase cleanup + full SRAM wipe + cold remount!
            assert call(0x0C7FC, 0) == 0
            u.mem_write(ram, b'\x00' * 0x50000)  # total power-off wipe of all SRAM (including NAFFS FAT/FDs!)
            mount_naffs()                        # remount purely from SPI NOR flash bytes
            before_boot_writes = len(write_audit)
            restored = boot_app_and_note_settings()
            assert len(write_audit) == before_boot_writes, 'Cold remount unexpectedly triggered NAFFS writes!'
            assert restored == expected_state, f'Cold remount mismatch after step {step_idx}: {restored} != {expected_state}'

    # Exactly 12 deduplicated writes across 18 operations, all type=0x53 idx=0 len=12 with NULL callback
    assert len(write_audit) == 12 and all(item == (0x53, 0, 12) for item in write_audit)

    # Verify ALL 5 Novation files on NOR flash remained 100% byte-for-byte untouched!
    for (ftype, fidx), expected_bytes in novation_files.items():
        u.mem_write(scratch, pack('<I', 0))
        assert call(0x0C320, ftype, fidx, scratch) == 0
        got_len = unpack('<I', u.mem_read(scratch, 4))[0]
        assert got_len == len(expected_bytes)
        fd = call(0x0B980, ftype, fidx, 0)
        assert fd < 0x80000000
        u.mem_write(scratch + 0x100, b'\x00' * len(expected_bytes))
        assert call(0x0BFD2, fd, scratch + 0x100, len(expected_bytes), scratch) == 0
        call(0x0BC66, fd)
        assert bytes(u.mem_read(scratch + 0x100, len(expected_bytes))) == expected_bytes, (
            f'Novation NAFFS file ({ftype},{fidx}) corrupted!'
        )

    print('OK: Real build 483 NAFFS v3 + strict 16MB SPI NOR flash (18 ops -> 12 deduped writes, cleanup, 3 cold remounts, Novation files intact)')


if __name__ == '__main__':
    run_suite()
