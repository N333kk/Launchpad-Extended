"""Offline experimental V2 image builder for stock Novation LPP3 build 483.

Reads refs/protocol/483.syx (or ../refs/protocol/483.syx) and CoreFW tools
without touching MIDI ports or modifying RC1 files.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
from pathlib import Path
import struct
import sys
import tempfile

from keystone import KS_ARCH_ARM, KS_MODE_THUMB, Ks

ROOT = Path(__file__).resolve().parent
REFS = ROOT / 'refs' if (ROOT / 'refs').is_dir() else ROOT.parent / 'refs'
STOCK_SYX = REFS / 'protocol' / '483.syx'
COREFW_TOOLS = REFS / 'corefw' / 'tools'
STOCK_SHA256 = '35d5572942cd9a1d2d5099f4c3533ef888ac7eaffe5a832f6ad2977f2aa22a37'
BASE = 0x08010000
START = 0x6C000
FLASH_FREE_END = 0x6FFF8


def load_corefw_tools():
    if str(COREFW_TOOLS) not in sys.path:
        sys.path.insert(0, str(COREFW_TOOLS))
    import flash  # noqa: E402
    import syxtool  # noqa: E402
    return flash, syxtool


def decode_syx(syx_path: Path, syxtool) -> bytes:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / 'decoded.bin'
        with contextlib.redirect_stdout(io.StringIO()):
            syxtool.syxtobin(str(syx_path), str(tmp))
        return tmp.read_bytes()


def encode_syx(image: bytes, out_syx: Path, syxtool) -> None:
    product = next(p for p in syxtool.PRODUCTS if p.flag == '/lppmk3')
    with tempfile.TemporaryDirectory() as td:
        inp = Path(td) / 'v2.bin'
        inp.write_bytes(image)
        with contextlib.redirect_stdout(io.StringIO()):
            syxtool.BinToSyx(product, '483', str(inp), str(out_syx)).convert()


def asm_at(source: str, offset: int) -> bytes:
    ks = Ks(KS_ARCH_ARM, KS_MODE_THUMB)
    encoding, _ = ks.asm(source, BASE + offset)
    return bytes(encoding)


def sym_map(source: str, offset: int) -> dict[str, int]:
    """Assemble line-by-line or compute label addresses cleanly via a tiny label resolver."""
    # Parse labels cleanly by assembling with Keystone and extracting `.word` pointers or known labels.
    raise NotImplementedError


def assemble_v2(start_offset: int) -> tuple[bytes, dict[str, int]]:
    """Assemble v2_engine.s + chord_mods.s and return (machine_code, label_offsets_relative_to_flash)."""
    src = '\n'.join(
        (ROOT / 'ScaleBridge' / name).read_text(encoding='utf8')
        for name in ('v2_engine.s', 'chord_mods.s')
    )
    # Strip Keystone-incompatible `@` comments if needed; Keystone accepts `;` or `@` in ARM mode,
    # let's normalize `@` comments to `;` and remove `.syntax`/`.thumb` directives for Keystone.
    cleaned_lines = []
    labels = []
    for raw in src.splitlines():
        line = raw.split('@', 1)[0].strip()
        if not line or line in ('.syntax unified', '.thumb'):
            continue
        cleaned_lines.append(line)
        if line.endswith(':') and not line.startswith('.'):
            labels.append(line[:-1])

    # Append a temporary pointer table of all labels at the end so Keystone resolves every label offset!
    export_names = [
        'sb_init', 'sb_midi_rx', 'sb_scaler_word', 'sb_get_mask13',
        'sb_note_interval_ptr', 'sb_chord_voicing', 'sb_chord_interval_ptr',
        'sb_manual_scale_check', 'sb_playarea_hook',
        'sb_note_color_packed', 'sb_write_led_packed', 'sb_note_release_color',
        'sb_pa_idle_color', 'sb_pa_apply_led',
        'sb_tx_state', 'sb_manual_notify_tx',
        'sb_boot_restore_note_settings', 'sb_note_settings_notify_tx', 'sb_tx_play_mode',
        'sb_persist_all',
        'sb_chord_on_pad_press', 'sb_chord_on_pad_release',
        'sb_chord_on_btn_press', 'sb_chord_on_btn_release', 'sb_chord_render',
    ]
    probe_src = '\n'.join(cleaned_lines + ['.align 2'] + [f'.word {name}' for name in export_names])
    full_bytes = asm_at(probe_src, start_offset)
    table_len = 4 * len(export_names)
    code_bytes = full_bytes[:-table_len]
    # Remove any alignment padding added solely for the probe table by assembling cleaned_lines directly:
    code_only = asm_at('\n'.join(cleaned_lines), start_offset)
    assert code_bytes.startswith(code_only)
    addrs = struct.unpack_from(f'<{len(export_names)}I', full_bytes, len(code_bytes))
    offsets = {name: (addr - BASE) for name, addr in zip(export_names, addrs)}
    assert all(off % 2 == 0 for off in offsets.values()), f'Unaligned Thumb symbol: {offsets}'
    return code_only, offsets


def build(out_path: Path | None = None) -> tuple[Path, bytes, dict[str, int]]:
    if not __debug__:
        raise RuntimeError('Assertions required')
    flash, syxtool = load_corefw_tools()
    raw_stock = STOCK_SYX.read_bytes()
    if hashlib.sha256(raw_stock).hexdigest() != STOCK_SHA256:
        raise ValueError('Unexpected stock 483.syx SHA-256')
    stock_frames = flash.parse_sysex_messages(raw_stock)
    stock_bin = decode_syx(STOCK_SYX, syxtool)
    assert len(stock_bin) == 458752

    code, offs = assemble_v2(START)
    assert START + len(code) <= FLASH_FREE_END

    image = bytearray(stock_bin)

    def patch(addr: int, asm_code: str, expected_len: int | None = None) -> None:
        blob = asm_at(asm_code, addr)
        if expected_len is not None:
            assert len(blob) == expected_len, f'0x{addr:05x}: got {len(blob)} != {expected_len}'
        image[addr:addr + len(blob)] = blob

    def branch_to(addr: int, target_off: int) -> str:
        return f'bl 0x{BASE + target_off:08x}'

    # Place code into free flash
    assert image[START:START + len(code)] == b'\xff' * len(code)
    image[START:START + len(code)] = code

    # 1. Boot adapter allocation 8 -> 240 bytes (+0x40..+0x7f V2/NAFFS, +0x80..+0xef Chord Modifiers) and init hook
    assert image[0x4D04E:0x4D050] == asm_at('movs r0, #8', 0x4D04E)
    patch(0x4D04E, 'movs r0, #240', 2)
    assert image[0x4D060:0x4D064] == asm_at('bl 0x0805eada', 0x4D060)
    patch(0x4D060, branch_to(0x4D060, offs['sb_init']), 4)

    # 2. Scaler::configure (0x4f96..0x4fa0, 10 bytes)
    patch(0x4F96, f"{branch_to(0x4F96, offs['sb_scaler_word'])}\nnop\nnop\nnop", 10)

    # 3. All 15 inlined 13-bit mask switches
    m13 = offs['sb_get_mask13']
    # (patch_addr, expected_end, dest_reg, tail_target_off)
    switch_sites = [
        (0x0493E, 0x049D6, None, 0x049D6),
        (0x04A24, 0x04AB6, None, 0x04AB6),
        (0x2A600, 0x2A698, 'r4', 0x2A698),
        (0x2A740, 0x2A7D8, 'r1', 0x2A7D8),
        (0x2A7FC, 0x2A894, 'r1', 0x2A894),
        (0x2A8B6, 0x2A94E, 'r1', 0x2A94E),
        (0x2AD98, 0x2AE2C, 'fp', 0x2AE2C),
        (0x2AEE6, 0x2AF7E, 'r1', 0x2AF7E),
        (0x2AFA2, 0x2B03A, 'r1', 0x2B03A),
        (0x2B05C, 0x2B0F4, 'r1', 0x2B0F4),
        (0x2B1EA, 0x2B282, None, 0x2B282),
        (0x2B35C, 0x2B3F4, 'r8', 0x2B3F4),
        (0x2BEBE, 0x2BF56, None, 0x2BF56),
        (0x2E0AA, 0x2E13C, None, 0x2E13C),
    ]
    for paddr, _, reg, tail in switch_sites:
        lines = [branch_to(paddr, m13)]
        if reg is not None:
            lines.append(f'mov {reg}, r0')
        lines.append(f'b.w 0x{BASE + tail:08x}')
        blob = asm_at('\n'.join(lines), paddr)
        assert paddr + len(blob) <= tail, f'Overflow at 0x{paddr:05x}'
        patch(paddr, '\n'.join(lines))

    # Site 12: NoteScale div entry (0x2b334..0x2b340, 12 bytes) -> 0x2b1d0
    patch(0x2B334, f"{branch_to(0x2B334, m13)}\nb.w 0x{BASE + 0x2B1D0:08x}\nnop\nnop", 12)

    # 4. NoteModePadView Scale interval pointer (0x2b2b4, 0x2b2c0)
    patch(0x2B2B4, branch_to(0x2B2B4, offs['sb_note_interval_ptr']), 4)
    patch(0x2B2C0, 'mov r1, r0', 2)

    # 5. ChordModeModelController voicing + interval pointer
    patch(0x2BF66, f"{branch_to(0x2BF66, offs['sb_chord_voicing'])}\nb.w 0x{BASE + 0x2BF96:08x}", 8)
    patch(0x2BFAE, branch_to(0x2BFAE, offs['sb_chord_interval_ptr']), 4)
    patch(0x2BFBA, 'mov r1, r5\nnop', 4)

    # 6. Sequencer Play Area hook (0x4a08..0x4a14, 12 bytes over dead movw fp/sb/sl)
    patch(
        0x04A08,
        f"{branch_to(0x04A08, offs['sb_playarea_hook'])}\ncmp r0, #0\nbeq pa_stock\nb.w 0x{BASE + 0x04B30:08x}\npa_stock:",
        12,
    )

    # 7. ScaleTypeSelectView::onPress manual clear (0x2df44..0x2df48, 4 bytes)
    patch(0x2DF44, branch_to(0x2DF44, offs['sb_manual_scale_check']), 4)
    # Wait: sb_manual_scale_check sets Z=1 iff skip, and 0x2df44 had `cmp r5, r2; beq 0x2df5e`.
    # With 4 bytes for `bl` only, we need `beq 0x2df5e` right after! Let's check 0x2df42..0x2df48:
    # 2df42 (2B): ldrb r2, [r0]
    # 2df44 (2B): cmp r5, r2
    # 2df46 (2B): beq 0x2df5e
    # Wait: 4 bytes is `bl`, leaving 0 bytes for `beq`!
    # Look at 0x2df48..0x2df60: if we patch 0x2df44..0x2df47? No, `2df44` is only 4 bytes before `2df48`!
    # Instead, let's check `0x2df42..0x2df52` OR hook `0x2df54` / `0x2df36`!
    # Wait: if we put `bl sb_manual_scale_check` at `0x2df44` (4B), where does `beq 0x2df5e` go?
    # Look at 0x2df44..0x2df48: what if `sb_manual_scale_check` modifies `LR` when skipping so `pop {pc}` goes to `0x2df5e`?!
    # YES! When skipping (`!custom_active && r5 == r2`), `sb_manual_scale_check` simply returns to `0x0803df5f` (`0x2df5e + 1`) instead of `lr` (`0x2df48`)!
    # That uses ZERO extra bytes at 0x2df44! We will verify that in v2_engine.s right away.

    # 8. NoteModePadView Per-Note / Per-Degree / ROLI coloring
    # Chromatic build: 0x2ae62 (10B) + 0x2ae78 (20B)
    patch(
        0x2AE62,
        f"ldrb r1, [r6]\nldr.w r2, [sb, #0x12c]\n{branch_to(0x2AE68, offs['sb_note_color_packed'])}",
        10,
    )
    patch(
        0x2AE78,
        f"{branch_to(0x2AE78, offs['sb_write_led_packed'])}\n" + '\n'.join(['nop'] * 7) + '\nsubs r4, r4, #1',
        20,
    )

    # Scale build: 0x2b42c (12B) + 0x2b444 (20B)
    patch(
        0x2B42C,
        f"ldrb r1, [r5]\nldr.w r2, [sb, #0x12c]\n{branch_to(0x2B432, offs['sb_note_color_packed'])}\nnop",
        12,
    )
    patch(
        0x2B444,
        f"{branch_to(0x2B444, offs['sb_write_led_packed'])}\n" + '\n'.join(['nop'] * 7) + '\nsubs r4, r4, #1',
        20,
    )

    # Pad release / highlight restore: 0x2a6cc (10B)
    patch(
        0x2A6CC,
        f"{branch_to(0x2A6CC, offs['sb_note_release_color'])}\nb 0x{BASE + 0x2A6DC:08x}\nnop\nnop",
        10,
    )

    # 9. Sequencer Play Area Per-Note / Per-Degree / ROLI coloring (PerformancePadView)
    # Idle non-root pad: 0x01310..0x0131e (14B) -> sb_pa_idle_color(0, r5, r8)
    patch(0x01310, 'movs r0, #0\nmov r1, r5\nmov r2, r8', 6)
    patch(0x01316, branch_to(0x01316, offs['sb_pa_idle_color']), 4)
    patch(0x0131A, f'b 0x{BASE + 0x0131E:08x}\nnop', 4)

    # Idle root/dup pad: 0x0133c..0x01348 (12B) -> sb_pa_idle_color(1, r5, r8) -> 0x0131e
    patch(0x0133C, 'movs r0, #1\nmov r1, r5\nmov r2, r8', 6)
    patch(0x01342, branch_to(0x01342, offs['sb_pa_idle_color']), 4)
    patch(0x01346, f'b 0x{BASE + 0x0131E:08x}', 2)

    # All 9 callers of PerformancePadView::getColor (0x100c)
    pa_callers = [
        (0x0038E, 0x003D0, 'uxtb r1, r4', 'mov r2, r6'),
        (0x02B74, 0x02BBE, 'mov r1, r8', 'mov r2, r4'),
        (0x02C84, 0x02CCE, 'mov r1, sb', 'mov r2, r4'),
        (0x03202, 0x0324C, 'mov r1, sl', 'mov r2, r5'),
        (0x032D8, 0x0331C, 'mov r1, r7', 'mov r2, r5'),
        (0x034C4, 0x03508, 'mov r1, r7', 'mov r2, r5'),
        (0x03BA0, 0x03BEA, 'mov r1, sb', 'mov r2, r4'),
        (0x03C10, 0x03C52, 'uxtb r1, r5', 'mov r2, r4'),
        (0x03C70, 0x03CB2, 'uxtb r1, r5', 'mov r2, r4'),
    ]
    for p_start, p_end, set_r1, set_r2 in pa_callers:
        assert p_start + 12 <= p_end
        patch(p_start, f'{set_r1}\n{set_r2}', 4)
        patch(p_start + 4, branch_to(p_start + 4, offs['sb_pa_apply_led']), 4)
        patch(p_start + 8, f'b.w 0x{BASE + p_end:08x}', 4)

    # 10. Bidirectional hardware -> host state report hooks (ScaleType/Root press notify)
    assert image[0x2DF5A:0x2DF5E] == asm_at('b.w 0x08014266', 0x2DF5A)
    patch(0x2DF5A, f"b.w 0x{BASE + offs['sb_manual_notify_tx']:08x}", 4)
    assert image[0x2E040:0x2E044] == asm_at('b.w 0x08014266', 0x2E040)
    patch(0x2E040, f"b.w 0x{BASE + offs['sb_manual_notify_tx']:08x}", 4)

    # 11. NoteSettings play mode & overlap boot restore (at ProjectController::ctor 0x48858) + manual report hook
    assert image[0x48858:0x4885C] == asm_at('bl 0x08014266', 0x48858)
    patch(0x48858, branch_to(0x48858, offs['sb_boot_restore_note_settings']), 4)
    assert image[0x2E524:0x2E528] == asm_at('b.w 0x08014266', 0x2E524)
    patch(0x2E524, f"b.w 0x{BASE + offs['sb_note_settings_notify_tx']:08x}", 4)

    # 12. Enhanced Chord Mode vtable hooks (0x69398..0x693AC: right-column chord modifiers)
    chord_vt_patches = [
        (0x69398, 0x0803385D, 'sb_chord_on_pad_press'),
        (0x6939C, 0x080338EF, 'sb_chord_on_pad_release'),
        (0x693A0, 0x080339C1, 'sb_chord_on_btn_press'),
        (0x693A4, 0x080339D3, 'sb_chord_on_btn_release'),
        (0x693AC, 0x080339E5, 'sb_chord_render'),
    ]
    for vt_off, expected_word, sym_name in chord_vt_patches:
        old_bytes = struct.pack('<I', expected_word)
        assert image[vt_off:vt_off + 4] == old_bytes, f'Unexpected ChordMode vtable at 0x{vt_off:05x}'
        image[vt_off:vt_off + 4] = struct.pack('<I', BASE + offs[sym_name] + 1)

    assert START + len(code) <= FLASH_FREE_END

    folder = ROOT / 'Lab483'
    folder.mkdir(exist_ok=True)
    target = out_path or (folder / 'ScaleBridge-ProMK3-483-V2-EXP.syx')
    encode_syx(bytes(image), target, syxtool)

    rebuilt = decode_syx(target, syxtool)
    assert rebuilt[:-4] == bytes(image[:-4]) and len(rebuilt) == len(stock_bin)
    packed = target.read_bytes()
    frames = flash.parse_sysex_messages(packed)
    assert len(frames) == len(stock_frames) and b''.join(frames) == packed
    assert all(all(x < 128 for x in f[1:-1]) for f in frames)
    assert syxtool.crc32_bitwise(rebuilt[:-8]) == int.from_bytes(rebuilt[-4:], 'little')
    assert STOCK_SYX.read_bytes() == raw_stock

    changed = sum(a != b for a, b in zip(stock_bin, rebuilt))
    print(f'V2-EXP built: {target} ({len(packed)}B, {len(code)}B code, {changed} changed decoded bytes)')
    return target, rebuilt, offs


if __name__ == '__main__':
    build()
