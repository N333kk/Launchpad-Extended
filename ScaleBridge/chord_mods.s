@ ----------------------------------------------------------------------------
@ ScaleBridge v1.1 Enhanced Chord Mode (Right-Column Modifiers: buttons 16..23)
@ Appended after v2_engine.s in flash (0x0807c000+); patched via ChordMode vtable.
@ Sideband RAM layout (sb + 0x80 .. sb + 0xef):
@   +0x80: cm_held_mask (bits 0..4 = Maj, Min, Sus, 7th, 9th)
@   +0x81: cm_latch_mask (bits 0..4 latched when cm_latch_en == 1)
@   +0x82: cm_inv (0..3 = Root, 1st, 2nd, 3rd)
@   +0x83: cm_voicing (0..2 = Close, Open/Spread, Drop-2)
@   +0x84: cm_latch_en (0 = Momentary, 1 = Latch)
@   +0x85: cm_btn_held_all (bits 0..7 physically held buttons 16..23)
@   +0x88..0xe7: cm_slots[8] * 12 bytes:
@     +0 active, +1 pad_id, +2 col, +3 root_note, +4 degree_idx, +5 vel,
@     +6 count, +7..+11 notes[5]
@ ----------------------------------------------------------------------------

@ ----------------------------------------------------------------------------
@ Helper: check if note r2 is in any OTHER active slot (r0=sb, r1=skip_slot_idx)
@ Output: r0 = 1 if found in another active slot, 0 otherwise. Preserves r4..r11.
@ ----------------------------------------------------------------------------
sb_cm_note_in_other_slot:
    push {r4, r5, r6, r7}
    adds r0, r0, #0x88
    movs r3, #0                  @ slot_idx 0..7
sb_cm_nios_slot:
    cmp r3, r1
    beq sb_cm_nios_next
    ldrb r4, [r0]                @ active
    cmp r4, #0
    beq sb_cm_nios_next
    ldrb r5, [r0, #6]            @ count
    cmp r5, #5
    it hi
    movhi r5, #5
    movs r6, #0
sb_cm_nios_note:
    cmp r6, r5
    bhs sb_cm_nios_next
    adds r7, r0, r6
    ldrb r7, [r7, #7]
    cmp r7, r2
    beq sb_cm_nios_hit
    adds r6, #1
    b sb_cm_nios_note
sb_cm_nios_next:
    adds r0, #12
    adds r3, #1
    cmp r3, #8
    bne sb_cm_nios_slot
    movs r0, #0
    pop {r4, r5, r6, r7}
    bx lr
sb_cm_nios_hit:
    movs r0, #1
    pop {r4, r5, r6, r7}
    bx lr

@ ----------------------------------------------------------------------------
@ Helper: legato zero-retrigger diff apply for a slot
@ Args: r0=ChordMode, r1=sb, r2=slot_idx, r3=new_notes_ptr, [sp+0]=new_count
@ Preserves r4..r11.
@ ----------------------------------------------------------------------------
sb_cm_apply_slot_notes:
    ldr r12, [sp]                @ read caller stack arg before push
    push {r4, r5, r6, r7, r8, r9, r10, r11, lr}
    mov r4, r0                   @ ChordMode
    mov r5, r1                   @ sb
    mov r6, r2                   @ slot_idx
    mov r7, r3                   @ new_notes_ptr
    mov r8, r12                  @ new_count
    cmp r8, #5
    it hi
    movhi r8, #5
    movs r0, #12
    muls r0, r6, r0
    adds r9, r5, #0x88
    add r9, r9, r0               @ r9 = slot_ptr
    ldr.w r10, [r4, #0x23c]      @ r10 = NoteSender*
    cmp r10, #0
    beq.w sb_cm_asn_copy

    @ Step A: NoteOff for old notes absent from new_notes and not in other active slots
    ldrb.w r11, [r9, #6]         @ old_count
    cmp r11, #5
    it hi
    movhi r11, #5
    movs r4, #0                  @ i = 0..old_count-1
sb_cm_asn_off_loop:
    cmp r4, r11
    bhs sb_cm_asn_on_phase
    adds r0, r9, r4
    ldrb r2, [r0, #7]            @ old_n
    @ check if old_n in new_notes
    movs r1, #0
sb_cm_asn_chk_new:
    cmp r1, r8
    bhs sb_cm_asn_chk_other_off
    ldrb r3, [r7, r1]
    cmp r3, r2
    beq sb_cm_asn_off_next
    adds r1, #1
    b sb_cm_asn_chk_new
sb_cm_asn_chk_other_off:
    mov r0, r5
    mov r1, r6
    push {r2}
    bl sb_cm_note_in_other_slot
    pop {r2}
    cmp r0, #0
    bne sb_cm_asn_off_next
    mov r0, r10
    mov r1, r2
    ldr r3, [r10]
    ldr r3, [r3, #4]             @ NoteOff(NoteSender, note)
    blx r3
sb_cm_asn_off_next:
    adds r4, #1
    b sb_cm_asn_off_loop

sb_cm_asn_on_phase:
    @ Step B: NoteOn for new notes absent from old_notes and not in other active slots
    movs r4, #0                  @ i = 0..new_count-1
sb_cm_asn_on_loop:
    cmp r4, r8
    bhs sb_cm_asn_copy
    ldrb r2, [r7, r4]            @ new_n
    movs r1, #0
sb_cm_asn_chk_old:
    cmp r1, r11
    bhs sb_cm_asn_chk_other_on
    adds r0, r9, r1
    ldrb r3, [r0, #7]
    cmp r3, r2
    beq sb_cm_asn_on_next
    adds r1, #1
    b sb_cm_asn_chk_old
sb_cm_asn_chk_other_on:
    mov r0, r5
    mov r1, r6
    push {r2}
    bl sb_cm_note_in_other_slot
    pop {r2}
    cmp r0, #0
    bne sb_cm_asn_on_next
    mov r0, r10
    mov r1, r2
    ldrb.w r2, [r9, #5]          @ velocity
    ldr r3, [r10]
    ldr r3, [r3]                 @ NoteOn(NoteSender, note, vel)
    blx r3
sb_cm_asn_on_next:
    adds r4, #1
    b sb_cm_asn_on_loop

sb_cm_asn_copy:
    strb.w r8, [r9, #6]          @ slot.count = new_count
    movs r4, #0
sb_cm_asn_copy_loop:
    cmp r4, r8
    bhs sb_cm_asn_zero_tail
    ldrb r0, [r7, r4]
    adds r1, r9, r4
    strb r0, [r1, #7]
    adds r4, #1
    b sb_cm_asn_copy_loop
sb_cm_asn_zero_tail:
    cmp r4, #5
    bhs sb_cm_asn_done
    movs r0, #0
    adds r1, r9, r4
    strb r0, [r1, #7]
    adds r4, #1
    b sb_cm_asn_zero_tail
sb_cm_asn_done:
    pop {r4, r5, r6, r7, r8, r9, r10, r11, pc}

@ ----------------------------------------------------------------------------
@ Helper: sort count (<= 5) bytes ascending in buffer r0, len r1
@ ----------------------------------------------------------------------------
sb_cm_sort_bytes:
    cmp r1, #2
    blo sb_cm_sb_done
    push {r4, r5}
    movs r2, #0
sb_cm_sb_outer:
    subs r4, r1, #1
    cmp r2, r4
    bhs sb_cm_sb_pop
    adds r3, r2, #1
sb_cm_sb_inner:
    cmp r3, r1
    bhs sb_cm_sb_next_outer
    ldrb r4, [r0, r2]
    ldrb r5, [r0, r3]
    cmp r4, r5
    bls sb_cm_sb_no_swap
    strb r5, [r0, r2]
    strb r4, [r0, r3]
sb_cm_sb_no_swap:
    adds r3, #1
    b sb_cm_sb_inner
sb_cm_sb_next_outer:
    adds r2, #1
    b sb_cm_sb_outer
sb_cm_sb_pop:
    pop {r4, r5}
sb_cm_sb_done:
    bx lr

@ ----------------------------------------------------------------------------
@ Chord Builder: sb_cm_build_chord(r0=ChordMode, r1=sb, r2=slot_ptr, r3=out_buf_5B) -> r0=count
@ Preserves r4..r11.
@ ----------------------------------------------------------------------------
sb_cm_build_chord:
    push {r4, r5, r6, r7, r8, r9, r10, r11, lr}
    sub sp, #16                  @ [sp+0..7] temp notes, [sp+8] col, [sp+9] root_note, [sp+10] count
    mov r4, r0                   @ ChordMode
    mov r5, r1                   @ sb
    mov r6, r2                   @ slot_ptr
    mov r7, r3                   @ out_buf
    ldrb r0, [r5, #0x80]         @ cm_held_mask
    ldrb r1, [r5, #0x84]         @ cm_latch_en
    cmp r1, #0
    beq sb_cm_bc_no_latch
    ldrb r1, [r5, #0x81]         @ cm_latch_mask
    orrs r0, r1
sb_cm_bc_no_latch:
    mov r8, r0                   @ eff_mask
    and r9, r8, #7               @ qual = eff_mask & 7
    ldrb.w r10, [r5, #0x82]      @ inv (0..3)
    ldrb.w r11, [r5, #0x83]      @ voicing (0..2)
    ldrb r0, [r6, #2]            @ col
    strb r0, [sp, #8]
    ldrb r1, [r6, #3]            @ root_note
    strb r1, [sp, #9]

    @ Single-note stock fast path for cols 0..4 when eff_mask == 0
    cmp r0, #5
    bhs sb_cm_bc_chk_col5
    cmp r8, #0
    bne sb_cm_bc_have_mods
    strb r1, [sp]
    movs r0, #1
    b.w sb_cm_bc_finish_notes

sb_cm_bc_chk_col5:
    @ Stock col 5 passthrough when eff_mask == 0 && inv == 0 && voicing == 0
    cmp r8, #0
    bne sb_cm_bc_have_mods
    cmp.w r10, #0
    bne sb_cm_bc_have_mods
    cmp.w r11, #0
    bne sb_cm_bc_have_mods
    ldrb r0, [r6, #1]            @ pad_id
    lsrs r0, r0, #3              @ top_row = pad_id >> 3
    add.w r1, r0, r0, lsl #1     @ top_row * 3
    add.w r2, r4, #0x33c         @ TriadView + 0x24
    adds r2, r2, r1
    ldrb r0, [r2]
    strb r0, [sp]
    ldrb r0, [r2, #1]
    strb r0, [sp, #1]
    ldrb r0, [r2, #2]
    strb r0, [sp, #2]
    movs r0, #3
    b.w sb_cm_bc_finish_notes

sb_cm_bc_have_mods:
    cmp.w r9, #0
    bne.w sb_cm_bc_explicit

    @ --- Diatonic Mode (qual == 0) ---
    ldr r0, [r4, #0x10]          @ scale_model = [ChordMode + 0x0c + 0x04]
    cmp r0, #0
    beq.w sb_cm_bc_fallback1
    ldrb.w r12, [r4, #0x1f8]     @ scale_len = [ChordMode + 0x0c + 0x1ec]
    cmp.w r12, #0
    it eq
    moveq.w r12, #7
    cmp.w r12, #12
    it hi
    movhi.w r12, #12
    push {r0, r12}
    movs r1, #0
    ldr r3, sb_cm_get_prop
    blx r3
    ldrb r2, [r0]
    and r2, r2, #0x0f            @ r2 = scale_root
    ldr r0, [sp]                 @ scale_model
    movs r1, #1
    push {r2}
    ldr r3, sb_cm_get_prop
    blx r3
    ldrb r3, [r0]
    and r3, r3, #0x0f            @ r3 = scale_idx
    pop {r2}
    pop {r0, r12}
    @ Resolve intervals_ptr via sb_chord_interval_ptr(r5=scale_idx, sb=0x080748e8)
    push {r2, r5, r9, r12}
    mov r5, r3
    ldr r0, sb_cm_chord_tbl
    mov r9, r0
    bl sb_chord_interval_ptr
    mov r0, r5                   @ intervals_ptr
    pop {r2, r5, r9, r12}
    @ Compute rel = (root_note - 12 - scale_root) mod 12
    ldrb r1, [sp, #9]
    subs r1, #12
    subs r1, r1, r2
sb_cm_bc_mod_neg:
    cmp r1, #0
    bge sb_cm_bc_mod_pos
    adds r1, #12
    b sb_cm_bc_mod_neg
sb_cm_bc_mod_pos:
    cmp r1, #12
    blt sb_cm_bc_mod_ok
    subs r1, #12
    b sb_cm_bc_mod_pos
sb_cm_bc_mod_ok:
    @ Find pos in 0..scale_len-1 where intervals[pos] == rel
    movs r2, #0
sb_cm_bc_find_pos:
    cmp r2, r12
    bhs sb_cm_bc_pos_miss
    ldrb r3, [r0, r2]
    cmp r3, r1
    beq sb_cm_bc_pos_found
    adds r2, #1
    b sb_cm_bc_find_pos
sb_cm_bc_pos_miss:
    movs r2, #0
sb_cm_bc_pos_found:
    @ r2 = pos, r0 = intervals_ptr, r12 = scale_len
    @ Choose row index in sb_cm_diatonic_steps: <5->0, 5->1, 6->2, 7->3, 8->4, 9..12->5
    mov r1, r12
    cmp r1, #5
    blo sb_cm_bc_step_lt5
    cmp r1, #9
    it hs
    movhs r1, #9
    subs r1, #4                  @ 1..5
    b sb_cm_bc_step_row
sb_cm_bc_step_lt5:
    movs r1, #0
sb_cm_bc_step_row:
    movs r3, #5
    muls r1, r3, r1
    adr r3, sb_cm_diatonic_steps
    adds r1, r3, r1              @ r1 = steps[5] ptr
    @ Emit 3 base triad notes + optional 7th (bit 3) + optional 9th (bit 4)
    movs r3, #0                  @ out_cnt = 0
    strb r3, [sp, #10]
    ldrb r3, [r1]                @ step[0]
    push {r0, r1, r2}
    bl sb_cm_emit_dia_step
    pop {r0, r1, r2}
    ldrb r3, [r1, #1]            @ step[1]
    push {r0, r1, r2}
    bl sb_cm_emit_dia_step
    pop {r0, r1, r2}
    ldrb r3, [r1, #2]            @ step[2]
    push {r0, r1, r2}
    bl sb_cm_emit_dia_step
    pop {r0, r1, r2}
    tst.w r8, #8                 @ ext7
    beq sb_cm_bc_dia_no7
    ldrb r3, [r1, #3]
    push {r0, r1, r2}
    bl sb_cm_emit_dia_step
    pop {r0, r1, r2}
sb_cm_bc_dia_no7:
    tst.w r8, #16                @ ext9
    beq sb_cm_bc_dia_done
    ldrb r3, [r1, #4]
    push {r0, r1, r2}
    bl sb_cm_emit_dia_step
    pop {r0, r1, r2}
sb_cm_bc_dia_done:
    ldrb r0, [sp, #10]           @ note count
    b.w sb_cm_bc_inv_voice

sb_cm_bc_fallback1:
    ldrb r0, [sp, #9]
    strb r0, [sp]
    movs r0, #1
    b.w sb_cm_bc_finish_notes

sb_cm_bc_explicit:
    @ --- Explicit Quality Mode (qual = r9 in 1..7) ---
    ldrb r0, [sp, #9]            @ root_note
    strb r0, [sp]                @ note[0] = root_note
    adr r1, sb_cm_qual_3rd
    ldrb r2, [r1, r9]
    adds r2, r0, r2
    strb r2, [sp, #1]            @ note[1] = 3rd
    adr r1, sb_cm_qual_5th
    ldrb r2, [r1, r9]
    @ Override qual==3 (Maj+Min) from Aug (+8) to Dom (+7) if ext7 or ext9 is active
    cmp.w r9, #3
    bne sb_cm_bc_exp_5th_ok
    tst.w r8, #0x18
    it ne
    movne r2, #7
sb_cm_bc_exp_5th_ok:
    adds r2, r0, r2
    strb r2, [sp, #2]            @ note[2] = 5th
    movs r3, #3                  @ count = 3
    tst.w r8, #8                 @ ext7
    beq sb_cm_bc_exp_no7
    adr r1, sb_cm_qual_7th
    ldrb r2, [r1, r9]
    adds r2, r0, r2
    strb r2, [sp, r3]
    adds r3, #1
sb_cm_bc_exp_no7:
    tst.w r8, #16                @ ext9
    beq sb_cm_bc_exp_no9
    adds r2, r0, #14
    strb r2, [sp, r3]
    adds r3, #1
sb_cm_bc_exp_no9:
    mov r0, r3

sb_cm_bc_inv_voice:
    @ r0 = count (1..5), notes in [sp..sp+count-1]
    cmp r0, #3
    blo.w sb_cm_bc_finish_notes
    @ Sort before applying inversions/voicings so indices are ascending
    push {r0}
    mov r1, r0
    add r0, sp, #4
    bl sb_cm_sort_bytes
    pop {r0}
    @ Inversions: inv (r10) = 1..3
    cmp.w r10, #0
    beq sb_cm_bc_voicing
    mov r1, r10
    subs r2, r0, #1
    cmp r1, r2
    it hi
    movhi r1, r2                 @ k = min(inv, count - 1)
    mov r3, sp
    movs r2, #0
sb_cm_bc_inv_loop:
    cmp r2, r1
    bhs sb_cm_bc_inv_sort
    ldrb.w r12, [r3, r2]
    add.w r12, r12, #12
    strb.w r12, [r3, r2]
    adds r2, #1
    b sb_cm_bc_inv_loop
sb_cm_bc_inv_sort:
    push {r0}
    mov r1, r0
    add r0, sp, #4
    bl sb_cm_sort_bytes
    pop {r0}

sb_cm_bc_voicing:
    cmp.w r11, #1
    beq sb_cm_bc_voice_open
    cmp.w r11, #2
    beq sb_cm_bc_voice_drop2
    b sb_cm_bc_finish_notes

sb_cm_bc_voice_open:
    mov r3, sp
    ldrb r1, [r3, #1]
    adds r1, #12
    strb r1, [r3, #1]
    push {r0}
    mov r1, r0
    add r0, sp, #4
    bl sb_cm_sort_bytes
    pop {r0}
    b sb_cm_bc_finish_notes

sb_cm_bc_voice_drop2:
    mov r3, sp
    subs r2, r0, #2
    ldrb r1, [r3, r2]
    cmp r1, #12
    ite hs
    subhs r1, #12
    movlo r1, #0
    strb r1, [r3, r2]
    push {r0}
    mov r1, r0
    add r0, sp, #4
    bl sb_cm_sort_bytes
    pop {r0}

sb_cm_bc_finish_notes:
    @ Clamp 0x0c <= n <= 0x8b and deduplicate into out_buf (r7), return final count in r0
    mov r1, sp
    movs r2, #0                  @ read idx
    movs r3, #0                  @ out_count
sb_cm_bc_fn_loop:
    cmp r2, r0
    bhs sb_cm_bc_fn_done
    ldrb.w r12, [r1, r2]
    cmp.w r12, #0x0c
    blo sb_cm_bc_fn_next
    cmp.w r12, #0x8b
    bhi sb_cm_bc_fn_next
    movs r4, #0
sb_cm_bc_fn_dup:
    cmp r4, r3
    bhs sb_cm_bc_fn_add
    ldrb r5, [r7, r4]
    cmp r5, r12
    beq sb_cm_bc_fn_next
    adds r4, #1
    b sb_cm_bc_fn_dup
sb_cm_bc_fn_add:
    strb.w r12, [r7, r3]
    adds r3, #1
    cmp r3, #5
    bhs sb_cm_bc_fn_done
sb_cm_bc_fn_next:
    adds r2, #1
    b sb_cm_bc_fn_loop
sb_cm_bc_fn_done:
    mov r0, r3
    add sp, #16
    pop {r4, r5, r6, r7, r8, r9, r10, r11, pc}

@ Local helper for sb_cm_build_chord diatonic emission:
@ r0=intervals_ptr, r2=pos, r3=step, r12=scale_len, caller stack saved {r0, r1, r2} (+12 bytes above caller frame!)
@ Actually call via bl; caller frame sp is [sp+12]! Let's pass root_note & note_slot cleanly via r9/stack!
@ Better: use r1=root_note, [sp] not modified except lr? Wait: bl doesn't touch sp! Caller pushed 3 regs (12B),
@ so caller frame's [sp] is at [sp+12]! Let's pass out_ptr in r4? No, keep it leaf (no push!) -> sp unchanged!
@ Leaf helper: inputs r0=intervals_ptr, r2=pos, r3=step, r12=scale_len, [sp+12]=caller frame -> [sp+12+9]=root_note, [sp+12+10]=cnt.
@ Clobbers only r1, r3! Preserves r0, r2, r12, sp.
sb_cm_emit_dia_step:
    push {r4, r5}                @ now caller frame is [sp + 20]
    adds r3, r2, r3              @ idx = pos + step
    movs r4, #0                  @ oct_add
sb_cm_eds_mod:
    cmp r3, r12
    blo sb_cm_eds_mod_ok
    sub.w r3, r3, r12
    adds r4, #1
    b sb_cm_eds_mod
sb_cm_eds_mod_ok:
    movs r5, #12
    muls r4, r5, r4              @ oct_add * 12
    ldrb r5, [r0, r3]            @ intervals[rem]
    adds r4, r4, r5
    ldrb r5, [r0, r2]            @ intervals[pos]
    subs r4, r4, r5              @ semitone offset (>= 0)
    add r1, sp, #20
    ldrb r5, [r1, #9]            @ root_note
    adds r4, r4, r5
    cmp r4, #255
    it hi
    movhi r4, #255
    ldrb r5, [r1, #10]           @ count
    strb r4, [r1, r5]
    adds r5, #1
    strb r5, [r1, #10]
    pop {r4, r5}
    bx lr

.align 2
sb_cm_get_prop:
    .word 0x0801437f
sb_cm_chord_tbl:
    .word 0x080748e8
sb_cm_diatonic_steps:
    .byte 0, 1, 2, 3, 4          @ len < 5
    .byte 0, 2, 3, 4, 6          @ len = 5
    .byte 0, 2, 4, 5, 7          @ len = 6
    .byte 0, 2, 4, 6, 8          @ len = 7
    .byte 0, 2, 4, 7, 9          @ len = 8
    .byte 0, 3, 5, 8, 10         @ len = 9..12
sb_cm_qual_3rd:
    .byte 0, 4, 3, 4, 5, 2, 3, 3
sb_cm_qual_5th:
    .byte 0, 7, 7, 8, 7, 7, 6, 6
sb_cm_qual_7th:
    .byte 0, 11, 10, 10, 10, 11, 10, 9
.align 2

@ ----------------------------------------------------------------------------
@ Helper: refresh all active cm_slots (r0=ChordMode, r1=sb)
@ Preserves r4..r11.
@ ----------------------------------------------------------------------------
sb_cm_refresh_all:
    push {r4, r5, r6, r7, lr}
    sub sp, #12                  @ [sp+0]=new_count stack arg, [sp+4..8]=new_notes[5]
    mov r4, r0
    mov r5, r1
    movs r6, #0                  @ slot_idx 0..7
sb_cm_ra_loop:
    movs r0, #12
    muls r0, r6, r0
    adds r7, r5, #0x88
    adds r7, r7, r0
    ldrb r0, [r7]
    cmp r0, #0
    beq sb_cm_ra_next
    mov r0, r4
    mov r1, r5
    mov r2, r7
    add r3, sp, #4
    bl sb_cm_build_chord
    str r0, [sp]
    mov r0, r4
    mov r1, r5
    mov r2, r6
    add r3, sp, #4
    bl sb_cm_apply_slot_notes
sb_cm_ra_next:
    adds r6, #1
    cmp r6, #8
    bne sb_cm_ra_loop
    add sp, #12
    pop {r4, r5, r6, r7, pc}

@ ----------------------------------------------------------------------------
@ ChordMode::onPadPress hook (0x69398): (r0=ChordMode, r1=pad_id, r2=vel)
@ ----------------------------------------------------------------------------
sb_chord_on_pad_press:
    and r3, r1, #7
    cmp r3, #6
    blo sb_cm_pp_ours
    ldr.w r12, sb_cm_stock_pp
    bx r12
sb_cm_pp_ours:
    push {r4, r5, r6, r7, r8, r9, r10, lr}
    sub sp, #12                  @ [sp+0]=count arg, [sp+4..8]=notes[5]
    mov r4, r0                   @ ChordMode
    mov r5, r1                   @ pad_id
    mov r6, r2                   @ vel
    mov r7, r3                   @ col (0..5)
    bl sb_get_sb
    mov r8, r0                   @ sb
    cmp r8, #0
    beq.w sb_cm_pp_done

    @ Respect Fixed Velocity ([ChordMode + 8] prop 0 bit 1 -> vel = 0x60)
    ldr r0, [r4, #8]
    cmp r0, #0
    beq sb_cm_pp_vel_ok
    movs r1, #0
    ldr r3, sb_cm_get_prop2
    blx r3
    ldr r0, [r0]
    tst r0, #2
    it ne
    movne r6, #0x60
sb_cm_pp_vel_ok:
    cmp r7, #5
    beq sb_cm_pp_col5

    @ Cols 0..4: resolve degree_idx and root_note via ChordModeModelController
    ldr.w r0, [r4, #0x248]       @ OctaveModel* ([ChordMode + 0x228 + 0x20])
    cmp r0, #0
    beq.w sb_cm_pp_done
    movs r1, #0
    ldr r3, sb_cm_get_prop2
    blx r3
    ldrb r0, [r0]                @ oct
    ldrb.w r1, [r4, #0x1f8]      @ scale_len ([ChordMode + 0x0c + 0x1ec])
    lsrs r2, r5, #3
    rsbs r2, r2, #7              @ row = 7 - (pad_id >> 3)
    muls r0, r1, r0
    adds r9, r0, r2              @ degree_idx
    uxtb.w r9, r9
    add.w r0, r4, #0x0c          @ ChordModeModelController*
    mov r1, r9
    ldr r3, sb_cm_ctrl_valid
    blx r3
    cmp r0, #0
    beq.w sb_cm_pp_done
    add.w r0, r4, #0x0c
    mov r1, r7                   @ col
    mov r2, r9                   @ degree_idx
    ldr r3, sb_cm_ctrl_note
    blx r3
    mov r10, r0                  @ root_note
    b sb_cm_pp_chk_root

sb_cm_pp_col5:
    movs r9, #0
    lsrs r0, r5, #3              @ top_row
    add.w r1, r0, r0, lsl #1
    add.w r2, r4, #0x33c
    ldrb.w r10, [r2, r1]         @ stock root_note
sb_cm_pp_chk_root:
    cmp.w r10, #0x0c
    blo.w sb_cm_pp_done
    cmp.w r10, #0x8b
    bhi.w sb_cm_pp_done

    @ Find existing active slot with pad_id, or first free slot
    adds r0, r8, #0x88
    movs r1, #0                  @ idx
    movs r2, #8                  @ free_idx sentinel = 8
sb_cm_pp_find_slot:
    ldrb r3, [r0]
    cmp r3, #0
    bne sb_cm_pp_fs_active
    cmp r2, #8
    it eq
    moveq r2, r1
    b sb_cm_pp_fs_next
sb_cm_pp_fs_active:
    ldrb r3, [r0, #1]
    cmp r3, r5
    beq sb_cm_pp_slot_found
sb_cm_pp_fs_next:
    adds r0, #12
    adds r1, #1
    cmp r1, #8
    bne sb_cm_pp_find_slot
    cmp r2, #8
    beq.w sb_cm_pp_done
    mov r1, r2
    movs r3, #12
    muls r3, r1, r3
    adds r0, r8, #0x88
    adds r0, r0, r3
sb_cm_pp_slot_found:
    @ r0 = slot_ptr, r1 = slot_idx
    ldrb r2, [r0]
    cmp r2, #0
    bne sb_cm_pp_slot_hdr
    movs r2, #0
    strb r2, [r0, #6]            @ reset count for newly claimed slot
sb_cm_pp_slot_hdr:
    movs r2, #1
    strb r2, [r0]                @ active = 1
    strb r5, [r0, #1]            @ pad_id
    strb r7, [r0, #2]            @ col
    strb.w r10, [r0, #3]         @ root_note
    strb.w r9, [r0, #4]          @ degree_idx
    strb r6, [r0, #5]            @ velocity
    push {r1}
    mov r2, r0
    mov r0, r4
    mov r1, r8
    add r3, sp, #8               @ sp + 4 (stack arg +4 from push {r1}) = sp+4 after pop
    bl sb_cm_build_chord
    pop {r1}                     @ r1 = slot_idx, r0 = new_count
    str r0, [sp]
    mov r0, r4
    mov r2, r1
    mov r1, r8
    add r3, sp, #4
    bl sb_cm_apply_slot_notes

sb_cm_pp_done:
    add sp, #12
    pop {r4, r5, r6, r7, r8, r9, r10, pc}

@ ----------------------------------------------------------------------------
@ ChordMode::onPadRelease hook (0x6939C): (r0=ChordMode, r1=pad_id)
@ ----------------------------------------------------------------------------
sb_chord_on_pad_release:
    and r3, r1, #7
    cmp r3, #6
    blo sb_cm_pr_ours
    ldr.w r12, sb_cm_stock_pr
    bx r12
sb_cm_pr_ours:
    push {r4, r5, r6, r7, lr}
    sub sp, #12
    mov r4, r0                   @ ChordMode
    mov r5, r1                   @ pad_id
    bl sb_get_sb
    mov r6, r0
    cmp r6, #0
    beq sb_cm_pr_done
    adds r7, r6, #0x88
    movs r2, #0                  @ slot_idx
sb_cm_pr_find:
    ldrb r0, [r7]
    cmp r0, #0
    beq sb_cm_pr_next
    ldrb r0, [r7, #1]
    cmp r0, r5
    beq sb_cm_pr_found
sb_cm_pr_next:
    adds r7, #12
    adds r2, #1
    cmp r2, #8
    bne sb_cm_pr_find
    b sb_cm_pr_done
sb_cm_pr_found:
    movs r0, #0
    str r0, [sp]                 @ new_count = 0
    mov r0, r4
    mov r1, r6
    add r3, sp, #4
    bl sb_cm_apply_slot_notes
    movs r0, #0
    strb r0, [r7]                @ slot.active = 0
sb_cm_pr_done:
    add sp, #12
    pop {r4, r5, r6, r7, pc}

@ ----------------------------------------------------------------------------
@ ChordMode::onButtonPress hook (0x693A0): (r0=ChordMode, r1=btn_id)
@ ----------------------------------------------------------------------------
sb_chord_on_btn_press:
    subs r2, r1, #16
    cmp r2, #8
    blo sb_cm_bp_ours
    ldr.w r12, sb_cm_stock_bp
    bx r12
sb_cm_bp_ours:
    push {r4, r5, r6, lr}
    mov r4, r0                   @ ChordMode
    mov r5, r2                   @ idx 0..7
    bl sb_get_sb
    mov r6, r0
    cmp r6, #0
    beq sb_cm_bp_done
    movs r0, #1
    lsls r0, r5
    ldrb.w r1, [r6, #0x85]       @ cm_btn_held_all
    orrs r1, r0
    strb.w r1, [r6, #0x85]
    cmp r5, #5
    bhs sb_cm_bp_special
    @ idx 0..4: set bit in cm_held_mask; if Latch ON, toggle bit in cm_latch_mask
    ldrb.w r1, [r6, #0x80]
    orrs r1, r0
    strb.w r1, [r6, #0x80]
    ldrb.w r2, [r6, #0x84]
    cmp r2, #0
    beq sb_cm_bp_refresh
    ldrb.w r1, [r6, #0x81]
    eors r1, r0
    strb.w r1, [r6, #0x81]
    b sb_cm_bp_refresh
sb_cm_bp_special:
    cmp r5, #5
    beq sb_cm_bp_inv
    cmp r5, #6
    beq sb_cm_bp_voicing
    @ idx == 7: Latch toggle
    ldrb.w r0, [r6, #0x84]
    eors r0, #1
    strb.w r0, [r6, #0x84]
    cmp r0, #0
    beq sb_cm_bp_latch_off
    ldrb.w r1, [r6, #0x80]       @ lock currently held modifiers on Latch ON
    strb.w r1, [r6, #0x81]
    b sb_cm_bp_done
sb_cm_bp_latch_off:
    movs r1, #0
    strb.w r1, [r6, #0x81]
    b sb_cm_bp_refresh
sb_cm_bp_inv:
    ldrb.w r0, [r6, #0x82]
    adds r0, #1
    and r0, r0, #3
    strb.w r0, [r6, #0x82]
    b sb_cm_bp_refresh
sb_cm_bp_voicing:
    ldrb.w r0, [r6, #0x83]
    adds r0, #1
    cmp r0, #3
    it hs
    movhs r0, #0
    strb.w r0, [r6, #0x83]
sb_cm_bp_refresh:
    mov r0, r4
    mov r1, r6
    bl sb_cm_refresh_all
sb_cm_bp_done:
    pop {r4, r5, r6, pc}

@ ----------------------------------------------------------------------------
@ ChordMode::onButtonRelease hook (0x693A4): (r0=ChordMode, r1=btn_id)
@ ----------------------------------------------------------------------------
sb_chord_on_btn_release:
    subs r2, r1, #16
    cmp r2, #8
    blo sb_cm_br_ours
    ldr.w r12, sb_cm_stock_br
    bx r12
sb_cm_br_ours:
    push {r4, r5, r6, lr}
    mov r4, r0                   @ ChordMode
    mov r5, r2                   @ idx 0..7
    bl sb_get_sb
    mov r6, r0
    cmp r6, #0
    beq sb_cm_br_done
    movs r0, #1
    lsls r0, r5
    ldrb.w r1, [r6, #0x85]
    bics r1, r0
    strb.w r1, [r6, #0x85]
    cmp r5, #5
    bhs sb_cm_br_done
    ldrb.w r1, [r6, #0x80]
    bics r1, r0
    strb.w r1, [r6, #0x80]
    mov r0, r4
    mov r1, r6
    bl sb_cm_refresh_all
sb_cm_br_done:
    pop {r4, r5, r6, pc}

@ ----------------------------------------------------------------------------
@ ChordMode::render hook (0x693AC): (r0=ChordMode) -> canvas_ptr
@ ----------------------------------------------------------------------------
sb_chord_render:
    push {r4, r5, r6, r7, lr}
    mov r4, r0                   @ ChordMode
    ldr r3, sb_cm_stock_render
    blx r3
    mov r5, r0                   @ canvas_ptr
    bl sb_get_sb
    mov r6, r0
    cmp r6, #0
    beq.w sb_cm_ren_done

    @ Highlight active col-5 pressed pads in white [0x7e, 0, 0]
    adds r0, r6, #0x88
    movs r1, #0
sb_cm_ren_col5:
    ldrb r2, [r0]
    cmp r2, #0
    beq sb_cm_ren_c5_next
    ldrb r2, [r0, #2]            @ col
    cmp r2, #5
    bne sb_cm_ren_c5_next
    ldrb r2, [r0, #1]            @ pad_id
    lsrs r2, r2, #3              @ top_row
    movs r3, #0x18
    muls r2, r3, r2
    adds r2, #0x90
    adds r2, r5, r2
    movs r3, #0x7e
    strb r3, [r2]
    movs r3, #0
    strb r3, [r2, #1]
    strb r3, [r2, #2]
sb_cm_ren_c5_next:
    adds r0, #12
    adds r1, #1
    cmp r1, #8
    bne sb_cm_ren_col5

    @ Compute eff_mask and held_all
    ldrb.w r7, [r6, #0x80]
    ldrb.w r0, [r6, #0x84]       @ cm_latch_en
    cmp r0, #0
    beq sb_cm_ren_no_latch
    ldrb.w r0, [r6, #0x81]
    orrs r7, r0
sb_cm_ren_no_latch:
    ldrb.w r4, [r6, #0x85]       @ cm_btn_held_all
    @ Paint idx 0..4 (canvas + 0x30 + idx*3)
    movs r0, #0
sb_cm_ren_mod_leds:
    movs r1, #1
    lsls r1, r0
    tst r4, r1
    beq sb_cm_ren_mod_not_held
    movs r2, #3                  @ white while physically held
    b sb_cm_ren_mod_write
sb_cm_ren_mod_not_held:
    tst r7, r1
    beq sb_cm_ren_mod_dim
    adr r3, sb_cm_led_bright
    ldrb r2, [r3, r0]
    b sb_cm_ren_mod_write
sb_cm_ren_mod_dim:
    adr r3, sb_cm_led_dim
    ldrb r2, [r3, r0]
sb_cm_ren_mod_write:
    add.w r3, r0, r0, lsl #1
    adds r3, #0x30
    adds r3, r5, r3
    strb r2, [r3]
    movs r1, #0
    strb r1, [r3, #1]
    movs r1, #4
    strb r1, [r3, #2]
    adds r0, #1
    cmp r0, #5
    bne sb_cm_ren_mod_leds

    @ Paint idx 5 (Inv): canvas + 0x3f
    tst r4, #0x20
    beq sb_cm_ren_inv_state
    movs r2, #3
    b sb_cm_ren_inv_write
sb_cm_ren_inv_state:
    ldrb.w r0, [r6, #0x82]
    and r0, r0, #3
    adr r3, sb_cm_led_inv
    ldrb r2, [r3, r0]
sb_cm_ren_inv_write:
    movs r1, #0
    movs r0, #4
    strb r2, [r5, #0x3f]
    strb r1, [r5, #0x40]
    strb r0, [r5, #0x41]

    @ Paint idx 6 (Voicing): canvas + 0x42
    tst r4, #0x40
    beq sb_cm_ren_voice_state
    movs r2, #3
    b sb_cm_ren_voice_write
sb_cm_ren_voice_state:
    ldrb.w r0, [r6, #0x83]
    cmp r0, #2
    it hi
    movhi r0, #0
    adr r3, sb_cm_led_voice
    ldrb r2, [r3, r0]
sb_cm_ren_voice_write:
    movs r1, #0
    movs r0, #4
    strb r2, [r5, #0x42]
    strb r1, [r5, #0x43]
    strb r0, [r5, #0x44]

    @ Paint idx 7 (Latch): canvas + 0x45
    ldrb.w r0, [r6, #0x84]
    cmp r0, #0
    ite ne
    movne r2, #5                 @ bright red if Latch ON
    moveq r2, #1                 @ dim gray if Latch OFF
    movs r1, #0
    movs r0, #4
    strb r2, [r5, #0x45]
    strb r1, [r5, #0x46]
    strb r0, [r5, #0x47]

sb_cm_ren_done:
    mov r0, r5
    pop {r4, r5, r6, r7, pc}

.align 2
sb_cm_get_prop2:
    .word 0x0801437f
sb_cm_ctrl_getnote:
sb_cm_ctrl_note:
    .word 0x0803be53
sb_cm_ctrl_valid:
    .word 0x0803be7b
sb_cm_stock_pp:
    .word 0x0803385d
sb_cm_stock_pr:
    .word 0x080338ef
sb_cm_stock_bp:
    .word 0x080339c1
sb_cm_stock_br:
    .word 0x080339d3
sb_cm_stock_render:
    .word 0x080339e5
sb_cm_led_dim:
    .byte 47, 51, 11, 23, 35
sb_cm_led_bright:
    .byte 45, 53, 9, 21, 33
sb_cm_led_inv:
    .byte 1, 13, 9, 5
sb_cm_led_voice:
    .byte 1, 37, 57
.align 2
