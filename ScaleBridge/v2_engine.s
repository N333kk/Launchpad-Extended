@ ScaleBridge V2 experimental Thumb-2 extension for Novation Pro MK3 build 483.
@ Layout at base 0x0807c000 (file offset 0x6c000):
@   sb_init (at offset 0) + dispatch table + hooks + helpers.

.syntax unified
.thumb

@ ----------------------------------------------------------------------------
@ Boot initialization (called from 0x4d060 with r0=adapter(64B), r1=port, r2=orig_iface, r4=app)
@ ----------------------------------------------------------------------------
sb_init:
    mov ip, r1                   @ preserve recv_obj ([app+0x1c]) across zero loop
    movs r3, #0
    str.w r3, [r4, #0x10c]
    str r2, [r0, #16]
    str r4, [r0, #12]
    movs r1, #0x14
sb_init_zero:
    str r3, [r0, r1]
    adds r1, #4
    cmp r1, #0x80
    bne sb_init_zero
    mov r1, ip
    adr r3, sb_methods
    str r3, [r0, #8]
    adds r2, r0, #8
    ldr ip, sb_orig_eada
    bx ip

.align 2
sb_methods:
    .word sb_midi_rx + 1
sb_global_slot:
    .word 0x200007c0
sb_api_links:
    .word 0x0801437f, 0x0801448f, 0x08014267
sb_orig_eada:
    .word 0x0805eadb
sb_popcount_fn:
    .word 0x0803a4d9
sb_scaler_table:
    .word 0x08077c4c
sb_chord_table:
    .word 0x080748e8
sb_stock_masks13:
    .hword 0x15ad, 0x1ab5, 0x16ad, 0x15ab, 0x16b5, 0x1aad, 0x19ad, 0x16b9
    .hword 0x14e9, 0x14a9, 0x19cd, 0x16cd, 0x1ad3, 0x19cb, 0x1555, 0x118d

@ ----------------------------------------------------------------------------
@ MIDI RX wrapper (r0=iface, r1=port, r2=desc)
@ ----------------------------------------------------------------------------
sb_midi_rx:
    push {r4, r5, r6, lr}
    mov r4, r0
    mov r5, r1
    mov r6, r2
    cmp r1, #2
    bne sb_rx_original
    ldr r1, [r6]
    cmp r1, #7
    beq sb_rx_len_ok
    cmp r1, #8
    beq sb_rx_len_ok
    cmp r1, #9
    beq sb_rx_len_ok
    cmp r1, #10
    beq sb_rx_len_ok
    cmp r1, #20
    bne sb_rx_original
sb_rx_len_ok:
    ldr r0, [r6, #4]
    ldrb r3, [r0, #1]
    cmp r3, #125
    bne sb_rx_original
    ldr r2, [r4, #4]
    cbz r2, sb_rx_original
    ldr.w r2, [r2, #0x10c]
    cbz r2, sb_rx_original
    ldr r3, [r2, #8]
    cbz r3, sb_rx_original
    ldr r2, [r2, #4]
    cbz r2, sb_rx_original
    subs r3, r4, #8              @ r3 = sideband base
    bl sb_handle_sysex           @ (r0=data, r1=len, r2=model, r3=sb)
    cmp r0, #1
    beq sb_rx_consumed
sb_rx_original:
    ldr r0, [r4, #8]
    mov r1, r5
    mov r2, r6
    ldr r3, [r0]
    ldr r3, [r3]
    pop.w {r4, r5, r6, lr}
    bx r3
sb_rx_consumed:
    pop {r4, r5, r6, pc}

@ ----------------------------------------------------------------------------
@ sb_handle_sysex(r0=data, r1=len, r2=model, r3=sb) -> r0 (1=consumed, 0=reject)
@ ----------------------------------------------------------------------------
sb_handle_sysex:
    push {r4, r5, r6, r7, r8, r9, r10, r11, lr}
    sub sp, #20                  @ [sp+0..11]=temp intervals, [sp+12]=new_mask13, [sp+16]=scaler_word
    mov r4, r0                   @ data
    mov r8, r1                   @ len
    mov r5, r2                   @ model
    mov r9, r3                   @ sb
    @ Check signature F0 7D L P S and trailing F7
    adr r7, sb_sysex_sig
    movs r0, #0
sb_sig_loop:
    ldrb r2, [r4, r0]
    ldrb r3, [r7, r0]
    cmp r2, r3
    bne sb_reject
    adds r0, #1
    cmp r0, #5
    bne sb_sig_loop
    subs r1, r8, #1
    ldrb r2, [r4, r1]
    cmp r2, #247
    bne sb_reject
    @ Check model not busy ([model+8] == 0)
    ldr r0, [r5, #8]
    cmp r0, #0
    bne sb_reject
    adr r6, sb_api_links         @ [0]=get, [4]=mutate, [8]=notify
    ldrb r0, [r4, #5]            @ cmd
    cmp r0, #1
    beq sb_cmd_v1
    cmp r0, #2
    beq sb_cmd_v2
    cmp r0, #3
    beq sb_cmd_v3
    cmp r0, #5
    beq sb_cmd_v5
    cmp r0, #6
    beq sb_cmd_v6
    b sb_reject

sb_cmd_v1:
    cmp r8, #9
    bne sb_reject
    ldrb r7, [r4, #6]            @ root
    cmp r7, #11
    bhi sb_reject
    ldrb r10, [r4, #7]           @ scale_idx
    cmp r10, #15
    bhi sb_reject
    ldrb.w r11, [r9, #0x14]      @ prev custom_active
    movs r0, #0
    strb.w r0, [r9, #0x14]       @ clear custom_active
    mov r0, r5
    movs r1, #0
    ldr r3, [r6]
    blx r3
    ldrb r0, [r0]
    cmp r0, r7
    beq sb_v1_scale
    mov r0, r5
    movs r1, #0
    ldr r3, [r6, #4]
    blx r3
    strb r7, [r0]
sb_v1_scale:
    mov r0, r5
    movs r1, #1
    ldr r3, [r6]
    blx r3
    ldrb r0, [r0]
    cmp r0, r10
    bne sb_v1_mutate_scale
    cmp r11, #0
    beq sb_publish
sb_v1_mutate_scale:
    mov r0, r5
    movs r1, #1
    ldr r3, [r6, #4]
    blx r3
    strb r10, [r0]
    b sb_publish

sb_cmd_v2:
    cmp r8, #10
    bne sb_reject
    ldrb r7, [r4, #6]            @ root
    cmp r7, #11
    bhi sb_reject
    ldrb r0, [r4, #7]            @ lo7
    cmp r0, #127
    bhi sb_reject
    ldrb r1, [r4, #8]            @ hi5
    cmp r1, #31
    bhi sb_reject
    orr.w r10, r0, r1, lsl #7    @ mask12
    tst.w r10, #1                @ bit 0 (root) must be set
    beq sb_reject
    @ Build intervals[12] at sp+0..11, len in r11, scaler_word in r8
    movs r11, #0                 @ len
    movs r8, #0                  @ scaler_word
    movs r0, #0                  @ semitone k=0..11
sb_v2_loop:
    movs r1, #1
    lsls r1, r0
    tst r10, r1
    beq sb_v2_not_in
    @ k is in scale: code=0, intervals[len++] = k
    mov r2, sp
    strb r0, [r2, r11]
    adds r11, #1
    b sb_v2_next
sb_v2_not_in:
    @ check (k-1) [k is always >= 1 here because bit 0 == 1]
    subs r2, r0, #1
    movs r1, #1
    lsls r1, r2
    tst r10, r1
    beq sb_v2_try_plus1
    movs r3, #1
    b sb_v2_set_code
sb_v2_try_plus1:
    adds r2, r0, #1
    cmp r2, #12
    it ge
    subge r2, #12
    movs r1, #1
    lsls r1, r2
    tst r10, r1
    beq sb_v2_try_plus2
    movs r3, #2
    b sb_v2_set_code
sb_v2_try_plus2:
    adds r2, r0, #2
    cmp r2, #12
    it ge
    subge r2, #12
    movs r1, #1
    lsls r1, r2
    tst r10, r1
    beq sb_reject                @ gap > 4 semitones -> reject
    movs r3, #3
sb_v2_set_code:
    lsls r2, r0, #1              @ 2*k
    lsls r3, r2
    orrs r8, r3
sb_v2_next:
    adds r0, #1
    cmp r0, #12
    bne sb_v2_loop
    @ Zero-pad remaining slots of intervals[len..11]
    mov r0, r11
sb_v2_pad:
    cmp r0, #12
    bhs sb_v2_pad_done
    mov r2, sp
    movs r1, #0
    strb r1, [r2, r0]
    adds r0, #1
    b sb_v2_pad
sb_v2_pad_done:
    orr.w r10, r10, #0x1000      @ mask13 = mask12 | 0x1000
    @ Compare with current sideband state
    ldrb.w r0, [r9, #0x14]       @ old custom_active
    ldrh.w r1, [r9, #0x16]       @ old mask13
    cmp r0, #1
    bne sb_v2_changed
    cmp r1, r10
    beq sb_v2_check_root
sb_v2_changed:
    movs r0, #1
    strb.w r0, [r9, #0x14]
    strb.w r11, [r9, #0x15]
    strh.w r10, [r9, #0x16]
    str.w r8, [r9, #0x18]
    movs r0, #0
sb_v2_copy_iv:
    mov r2, sp
    ldrb r1, [r2, r0]
    adds r3, r9, r0
    strb.w r1, [r3, #0x1c]
    adds r0, #1
    cmp r0, #12
    bne sb_v2_copy_iv
    @ Touch property 1 with its own clamped (0..15) value to mark dirty safely
    mov r0, r5
    movs r1, #1
    ldr r3, [r6]
    blx r3
    ldrb r0, [r0]
    and r8, r0, #0x0f
    mov r0, r5
    movs r1, #1
    ldr r3, [r6, #4]
    blx r3
    strb r8, [r0]
sb_v2_check_root:
    mov r0, r5
    movs r1, #0
    ldr r3, [r6]
    blx r3
    ldrb r0, [r0]
    cmp r0, r7
    beq sb_publish
    mov r0, r5
    movs r1, #0
    ldr r3, [r6, #4]
    blx r3
    strb r7, [r0]
    b sb_publish

sb_cmd_v3:
    cmp r8, #20
    bne sb_reject
    ldrb r7, [r4, #6]            @ color_mode 0..3
    cmp r7, #3
    bhi sb_reject
    movs r0, #0
sb_v3_val:
    adds r1, r4, r0
    ldrb r2, [r1, #7]
    cmp r2, #127
    bhi sb_reject
    adds r0, #1
    cmp r0, #12
    bne sb_v3_val
    @ Check if color_mode or any palette byte changed
    ldrb.w r0, [r9, #0x28]
    cmp r0, r7
    bne sb_v3_apply
    movs r0, #0
sb_v3_cmp:
    adds r1, r4, r0
    ldrb r2, [r1, #7]
    adds r3, r9, r0
    ldrb.w r1, [r3, #0x29]
    cmp r2, r1
    bne sb_v3_apply
    adds r0, #1
    cmp r0, #12
    bne sb_v3_cmp
    b sb_done_ok                 @ unchanged, no repaint needed
sb_v3_apply:
    strb.w r7, [r9, #0x28]
    movs r0, #0
sb_v3_copy:
    adds r1, r4, r0
    ldrb r2, [r1, #7]
    adds r3, r9, r0
    strb.w r2, [r3, #0x29]
    adds r0, #1
    cmp r0, #12
    bne sb_v3_copy
    @ Trigger property 1 notification (keeping property[1] in 0..15) so NoteModePadView repaints
    mov r0, r5
    movs r1, #1
    ldr r3, [r6]
    blx r3
    ldrb r0, [r0]
    and r8, r0, #0x0f
    mov r0, r5
    movs r1, #1
    ldr r3, [r6, #4]
    blx r3
    strb r8, [r0]
    b sb_publish

sb_cmd_v5:
    cmp r8, #7
    bne sb_reject
    mov r0, r5
    bl sb_tx_state
    b sb_done_ok

sb_cmd_v6:
    cmp r8, #8
    bne sb_reject
    ldrb r7, [r4, #6]            @ scale_mode 0=Chromatic, 1=Scale
    cmp r7, #1
    bhi sb_reject
    ldr.w r10, [r9, #0x38]       @ captured note_settings_model*
    cmp r10, #0
    beq sb_reject
    ldr.w r0, [r10, #8]          @ busy check
    cmp r0, #0
    bne sb_reject
    mov r0, r10
    movs r1, #1
    ldr r3, [r6]
    blx r3
    ldrb r0, [r0]
    cmp r0, r7
    beq sb_done_ok
    mov r0, r10
    movs r1, #1
    ldr r3, [r6, #4]
    blx r3
    strb r7, [r0]
    mov r0, r10
    ldr r3, [r6, #8]
    blx r3
    b sb_done_ok

sb_publish:
    ldr r0, [r5, #8]
    cmp r0, #0
    beq sb_done_ok
    mov r0, r5
    ldr r3, [r6, #8]
    blx r3
    ldrb r0, [r4, #5]
    cmp r0, #1
    beq sb_pub_persist
    cmp r0, #2
    bne sb_done_ok
sb_pub_persist:
    bl sb_persist_all
sb_done_ok:
    movs r0, #1
    b sb_finish
sb_reject:
    movs r0, #0
sb_finish:
    add sp, #20
    pop {r4, r5, r6, r7, r8, r9, r10, r11, pc}

.align 2
sb_sysex_sig:
    .byte 240, 125, 76, 80, 83
.align 2

@ ----------------------------------------------------------------------------
@ Helper: return sb pointer in r0 (or 0 if uninitialized)
@ ----------------------------------------------------------------------------
sb_get_sb:
    ldr r0, sb_global_slot
    ldr r0, [r0]
    bx lr

@ ----------------------------------------------------------------------------
@ Hook for Scaler::configure (0x4f96): inputs r1=scale_idx; outputs r1=scaler_word, r7=1
@ Preserves r0, r2, r3, r4, r5, r6, r8..r11
@ ----------------------------------------------------------------------------
sb_scaler_word:
    push {r0, r2, lr}
    bl sb_get_sb
    cbz r0, sb_sw_stock
    ldrb r2, [r0, #0x14]
    cbz r2, sb_sw_stock
    ldr r1, [r0, #0x18]
    b sb_sw_done
sb_sw_stock:
    ldr r0, sb_scaler_table
    and r1, r1, #0x0f
    ldr.w r1, [r0, r1, lsl #2]
sb_sw_done:
    movs r7, #1
    pop {r0, r2, pc}

@ ----------------------------------------------------------------------------
@ Hook for all 15 mask13 switches: input r0=scale_idx, output r0=mask13
@ Preserves r1..r11
@ ----------------------------------------------------------------------------
sb_get_mask13:
    push {r1, r2, lr}
    mov r2, r0
    bl sb_get_sb
    cbz r0, sb_m13_stock
    ldrb r1, [r0, #0x14]
    cbz r1, sb_m13_stock
    ldrh r0, [r0, #0x16]
    pop {r1, r2, pc}
sb_m13_stock:
    and r2, r2, #0x0f
    adr r1, sb_stock_masks13
    lsls r2, r2, #1
    ldrh r0, [r1, r2]
    pop {r1, r2, pc}

@ ----------------------------------------------------------------------------
@ Hook for NoteModePadView interval ptr (0x2b2b4): r0=scale_idx, r5=0x0807667c
@ Output: r0 = ptr to 7/12-byte interval array. Preserves r1..r11
@ ----------------------------------------------------------------------------
sb_note_interval_ptr:
    push {r1, r2, lr}
    mov r2, r0
    bl sb_get_sb
    cbz r0, sb_nip_stock
    ldrb r1, [r0, #0x14]
    cbz r1, sb_nip_stock
    adds r0, r0, #0x1c
    pop {r1, r2, pc}
sb_nip_stock:
    rsb r2, r2, r2, lsl #3
    adds r0, r5, r2
    pop {r1, r2, pc}

@ ----------------------------------------------------------------------------
@ Hook for ChordModeModelController voicing (0x2bf66): r4=scale_len
@ Sets r7=voicing_table[5], sb=0x080748e8. Preserves r0..r6, r8, sl
@ ----------------------------------------------------------------------------
sb_chord_voicing:
    ldr.w sb, sb_chord_table
    cmp r4, #5
    blo sb_cv_lt5
    cmp r4, #12
    bhi sb_cv_clamp
    subs r7, r4, #5
    b sb_cv_idx
sb_cv_lt5:
    movs r7, #8                  @ fallback linear [0,1,2,3,4]
    b sb_cv_idx
sb_cv_clamp:
    movs r7, #7                  @ len 12 -> idx 7
sb_cv_idx:
    add.w r7, r7, r7, lsl #2     @ r7 * 5
    adr r12, sb_chord_voicing_tbl
    add r7, r12
    bx lr

.align 2
sb_chord_voicing_tbl:
    .byte 0, 4, 7, 3, 6          @ len 5
    .byte 0, 4, 8, 5, 10         @ len 6
    .byte 0, 4, 9, 6, 11         @ len 7
    .byte 0, 4, 10, 6, 12        @ len 8
    .byte 0, 5, 11, 7, 13        @ len 9
    .byte 0, 6, 13, 8, 15        @ len 10
    .byte 0, 6, 14, 9, 16        @ len 11
    .byte 0, 7, 16, 10, 19       @ len 12
    .byte 0, 1, 2, 3, 4          @ len < 5
.align 2

@ ----------------------------------------------------------------------------
@ Hook for ChordModeModelController interval ptr (0x2bfae): r5=scale_idx, sb=0x080748e8
@ Output: r5 = ptr to 7/12-byte interval array. Preserves r0..r4, r6..r11
@ ----------------------------------------------------------------------------
sb_chord_interval_ptr:
    push {r0, r1, r2, lr}
    mov r2, r5
    bl sb_get_sb
    cbz r0, sb_cip_stock
    ldrb r1, [r0, #0x14]
    cbz r1, sb_cip_stock
    adds r5, r0, #0x1c
    pop {r0, r1, r2, pc}
sb_cip_stock:
    rsb r2, r2, r2, lsl #3
    add.w r5, sb, r2
    pop {r0, r1, r2, pc}

@ ----------------------------------------------------------------------------
@ Hook for ScaleTypeSelectView::onPress (0x2df44): r4=view, r5=pressed_idx, r2=cur_idx
@ Clears custom_active if active (forcing reload even if r5==r2).
@ If not custom and r5==r2, returns directly to 0x0803df5f (skip exit); else returns normally.
@ ----------------------------------------------------------------------------
sb_manual_scale_check:
    push {r0, r1, r3, lr}
    bl sb_get_sb
    cbz r0, sb_msc_cmp
    ldrb r1, [r0, #0x14]
    cbz r1, sb_msc_cmp
    movs r1, #0
    strb r1, [r0, #0x14]
    pop {r0, r1, r3, pc}
sb_msc_cmp:
    cmp r5, r2
    bne sb_msc_proceed
    ldr r0, sb_msc_skip_addr
    str r0, [sp, #12]
sb_msc_proceed:
    pop {r0, r1, r3, pc}
.align 2
sb_msc_skip_addr:
    .word 0x0803df5f

@ ----------------------------------------------------------------------------
@ Hook for Sequencer Play Area (0x4a08): r6 = PlayArea obj, [sp] = scale_len
@ Returns r0 = 0 if scale_len <= 7 (run stock loop), or r0 = 1 if handled here.
@ Preserves r4..r11 when returning 0.
@ ----------------------------------------------------------------------------
sb_playarea_hook:
    ldr r0, [sp]                 @ scale_len stored at 0x49e2 (note: caller hasn't pushed lr yet, stack top IS [sp]!)
    cmp r0, #8
    bhs sb_pa_handle
    movs r0, #0
    bx lr
sb_pa_handle:
    push {r4, r5, r7, r8, r9, r10, r11, lr}
    mov r8, r0                   @ scale_len (>= 8)
    @ Fetch active mask13 (custom or stock)
    ldr r0, [r6, #8]
    movs r1, #1
    ldr r3, sb_api_links
    blx r3
    ldrb r0, [r0]
    bl sb_get_mask13
    mov r9, r0                   @ mask13
    cmp r8, #8
    bne sb_pa_ge9
    @ --- 8-note scale: 15 rows (r7=0..14), 8 exact columns per row (bits 0..11, omit bit 12) ---
    movs r7, #0                  @ row 0..14
    movs r5, #0x90               @ base note 144 descending by 12
sb_pa8_row:
    movs r10, #0                 @ col 0..7
    movs r4, #0                  @ semitone 0..11
sb_pa8_semi:
    movs r1, #1
    lsls r1, r4
    tst r9, r1
    beq sb_pa8_next_s
    adds r0, r5, r4              @ note
    subs r2, r0, #1
    cmp r2, #0x96
    bhs sb_pa8_inc_col
    lsls r1, r7, #3
    adds r1, r1, #8              @ row*8 + 8 (matches stock r8 starting at 8)
    adds r1, r1, r10
    add.w r3, r6, #0x24
    strb r0, [r3, r1]
    adds r3, r6, r0
    ldrb.w r2, [r3, #0x104]
    cmp r2, #0xff
    it eq
    strbeq r1, [r3, #0x104]
sb_pa8_inc_col:
    adds r10, #1
sb_pa8_next_s:
    adds r4, #1
    cmp r4, #12
    blt sb_pa8_semi
    subs r5, #12
    adds r7, #1
    cmp r7, #15
    blt sb_pa8_row
    b sb_pa_done

sb_pa_ge9:
    @ --- 9..12-note scale: sequential packer across rows within 224B grid (idx 8..223) ---
    movs r10, #8                 @ grid index 8..223
    movs r5, #0x90               @ base note 144 descending by 12
sb_pa9_oct:
    movs r4, #0
sb_pa9_semi:
    movs r1, #1
    lsls r1, r4
    tst r9, r1
    beq sb_pa9_next_s
    adds r0, r5, r4
    subs r2, r0, #1
    cmp r2, #0x96
    bhs sb_pa9_next_s
    cmp r10, #0xe0
    bhs sb_pa_done
    add.w r3, r6, #0x24
    strb r0, [r3, r10]
    adds r3, r6, r0
    ldrb.w r2, [r3, #0x104]
    cmp r2, #0xff
    it eq
    strbeq r10, [r3, #0x104]
    adds r10, #1
sb_pa9_next_s:
    adds r4, #1
    cmp r4, #12
    blt sb_pa9_semi
    subs r5, #12
    cmp r5, #0
    bge sb_pa9_oct

sb_pa_done:
    movs r0, #1
    pop {r4, r5, r7, r8, r9, r10, r11, pc}

@ ----------------------------------------------------------------------------
@ Note Mode Coloring:
@   sb_note_color_packed(r0=rel_semitone, r1=raw_note, r2=scale_model) -> r0
@   If color_mode == 0: returns 3 (root) or 4 (in-scale), upper byte 0 -> mode 6
@   If color_mode 1..3: returns (palette[idx] & 0x7f) | (4 << 8) -> mode 4
@   Preserves r4..r11
@ ----------------------------------------------------------------------------
sb_note_color_packed:
    push {r4, r5, r6, r7, lr}
    mov r4, r0                   @ rel_semitone (could be signed if <0, normalize)
    mov r5, r1                   @ raw_note
    mov r6, r2                   @ scale_model
    cmp r4, #0
    bge sb_nc_norm_ok
    adds r4, #12
sb_nc_norm_ok:
    cmp r4, #12
    it ge
    subge r4, #12
    bl sb_get_sb
    mov r7, r0
    cbz r7, sb_nc_stock
    ldrb r3, [r7, #0x28]         @ color_mode
    cbz r3, sb_nc_stock
    cmp r3, #1
    beq sb_nc_degree
    cmp r3, #2
    beq sb_nc_interval
    @ color_mode == 3: absolute pitch class (raw_note % 12)
    mov r0, r5
sb_nc_mod12:
    cmp r0, #12
    blt sb_nc_mod12_done
    subs r0, #12
    b sb_nc_mod12
sb_nc_mod12_done:
    adds r1, r7, r0
    ldrb r0, [r1, #0x29]
    orr r0, r0, #0x400
    pop {r4, r5, r6, r7, pc}

sb_nc_interval:
    adds r1, r7, r4
    ldrb r0, [r1, #0x29]
    orr r0, r0, #0x400
    pop {r4, r5, r6, r7, pc}

sb_nc_degree:
    @ Need mask13: if custom_active, [r7+0x16]; else stock from scale_model property 1
    ldrb r0, [r7, #0x14]
    cbz r0, sb_nc_deg_stock
    ldrh r0, [r7, #0x16]
    b sb_nc_deg_calc
sb_nc_deg_stock:
    mov r0, r6
    movs r1, #1
    ldr r3, sb_api_links
    blx r3
    ldrb r0, [r0]
    bl sb_get_mask13
sb_nc_deg_calc:
    @ count set bits below rel_semitone: popcount(mask13 & ((1 << rel_semitone) - 1))
    movs r1, #1
    lsls r1, r4
    subs r1, #1
    ands r0, r1
    ldr r3, sb_popcount_fn
    blx r3                       @ NoteModePadView popcount
    cmp r0, #11
    it hi
    movhi r0, #11
    adds r1, r7, r0
    ldrb r0, [r1, #0x29]
    orr r0, r0, #0x400
    pop {r4, r5, r6, r7, pc}

sb_nc_stock:
    cmp r4, #0
    ite ne
    movne r0, #4
    moveq r0, #3
    pop {r4, r5, r6, r7, pc}

@ ----------------------------------------------------------------------------
@ Write packed LED color (r0=packed, r1=led_ptr). Preserves r4..r11.
@ ----------------------------------------------------------------------------
sb_write_led_packed:
    lsrs r2, r0, #8
    cbnz r2, sb_wlp_custom
    movs r2, #6
    b sb_wlp_store
sb_wlp_custom:
    and r0, r0, #0x7f
sb_wlp_store:
    ldrb r3, [r1, #2]
    strb r0, [r1]
    movs r0, #0
    strb r0, [r1, #1]
    and r3, r3, #0xfe
    strb r3, [r1, #2]
    strb r2, [r1, #2]
    bx lr

@ ----------------------------------------------------------------------------
@ Pad release / highlight restore (0x2a6cc):
@ Inputs: r0=rel_semitone, r8=NoteModePadView*, r6=pad_idx
@ Output: r5=palette_index (0..127). Preserves r4, r6, r7, r8..r11
@ ----------------------------------------------------------------------------
sb_note_release_color:
    push {r4, lr}
    add.w r1, r8, r6
    ldrb r1, [r1, #0x14]         @ raw_note
    ldr.w r2, [r8, #0x12c]       @ scale_model
    bl sb_note_color_packed
    lsrs r1, r0, #8
    cbz r1, sb_nrc_stock
    and r5, r0, #0x7f
    pop {r4, pc}
sb_nrc_stock:
    cmp r0, #3
    ite eq
    moveq r5, #94
    movne r5, #36
    pop {r4, pc}

@ ----------------------------------------------------------------------------
@ Sequencer Play Area Coloring:
@   sb_pa_idle_color(r0=is_root_dup, r1=perf_view, r2=pad_idx) -> r0
@   Returns stock theme index (< 0x100) for color_mode==0, Drum tracks (type==0),
@   or out-of-scale Chromatic track pads; returns (palette[idx] & 0x7f) | 0x400
@   for idle Scale track pads (type==1) and in-scale Chromatic pads (type==2).
@   Preserves r4..r11.
@ ----------------------------------------------------------------------------
sb_pa_idle_color:
    push {r4, r5, r6, r7, r8, lr}
    mov r4, r0                   @ is_root_dup
    mov r5, r1                   @ perf_view
    mov r6, r2                   @ pad_idx
    bl sb_get_sb
    cbz r0, sb_paic_stock
    ldrb r1, [r0, #0x28]         @ color_mode
    cbz r1, sb_paic_stock
    ldr r7, [r5, #0x48]          @ PlayArea*
    @ Resolve active track_type = get_prop(tracks_arr[track_idx * stride], 1)
    ldr r0, [r7, #0x20]
    movs r1, #0
    ldr r3, sb_pa_get_prop
    blx r3
    ldrb r0, [r0]                @ track_idx
    ldr r1, [r7, #0x14]          @ stride
    ldr r2, [r7, #0x1c]          @ tracks_arr
    muls r0, r1, r0
    ldr r0, [r2, r0]             @ track_props
    movs r1, #1
    ldr r3, sb_pa_get_prop
    blx r3
    ldrb.w r8, [r0]              @ track_type: 0=Drum, 1=Scale, 2=Chromatic
    cmp.w r8, #0
    beq sb_paic_stock
    @ Compute raw_rel = grid[pad_idx] and rel_semitone = raw_rel % 12
    add.w r1, r7, #0x24
    ldrb r1, [r1, r6]            @ raw_rel
    mov r0, r1
sb_paic_mod12:
    cmp r0, #12
    blt sb_paic_mod12_done
    subs r0, #12
    b sb_paic_mod12
sb_paic_mod12_done:
    cmp.w r8, #2
    bne sb_paic_color
    @ Chromatic Play Area: color only in-scale semitones, keep out-of-scale stock
    push {r0, r1}
    ldr r0, [r7, #8]
    movs r1, #1
    ldr r3, sb_pa_get_prop
    blx r3
    ldrb r0, [r0]
    bl sb_get_mask13
    pop {r2, r3}                 @ r2=rel_semitone, r3=raw_rel (ascending pop)
    movs r1, #1
    lsls r1, r2
    tst r0, r1
    beq sb_paic_stock
    mov r0, r2
    mov r1, r3
sb_paic_color:
    ldr r2, [r7, #0x10]          @ root_ptr
    ldrsb r2, [r2]               @ root
    adds r1, r1, r2              @ actual_note (same +12 offset as NoteModePadView)
    ldr r2, [r7, #8]             @ scale_model
    bl sb_note_color_packed
    pop {r4, r5, r6, r7, r8, pc}
sb_paic_stock:
    ldr r0, [r5, #0x44]
    movs r1, #0
    ldr r3, sb_pa_get_prop
    blx r3
    ldrb r0, [r0]
    ldr r1, sb_pa_track_colors
    cmp r4, #0
    it ne
    addne r1, r1, #4
    ldrb r0, [r1, r0]
    pop {r4, r5, r6, r7, r8, pc}

.align 2
sb_pa_get_prop:
    .word 0x0801437f
sb_pa_track_colors:
    .word 0x08011350

@ ----------------------------------------------------------------------------
@ Apply packed Play Area LED color to primary pad and duplicate pad (if != 0xff)
@ Inputs: r0=packed_color, r1=pad_idx, r2=perf_view. Preserves r4..r11.
@ ----------------------------------------------------------------------------
sb_pa_apply_led:
    push {r4, r5, r6, lr}
    lsrs r3, r0, #8
    cbnz r3, sb_paal_custom
    and r0, r0, #0xff
    movs r3, #0
    b sb_paal_write
sb_paal_custom:
    and r0, r0, #0x7f
    movs r3, #4
sb_paal_write:
    ldr r4, [r2, #4]
    ldr r4, [r4]                 @ led_buf
    add.w r5, r1, r1, lsl #1     @ pad_idx * 3
    adds r5, r4, r5
    movs r6, #0
    strb r0, [r5]
    strb r6, [r5, #1]
    strb r3, [r5, #2]
    ldr r5, [r2, #0x48]          @ PlayArea*
    addw r5, r5, #0x19b
    ldrb r1, [r5, r1]            @ dup_idx
    cmp r1, #0xff
    beq sb_paal_done
    add.w r5, r1, r1, lsl #1
    adds r5, r4, r5
    strb r0, [r5]
    strb r6, [r5, #1]
    strb r3, [r5, #2]
sb_paal_done:
    pop {r4, r5, r6, pc}

@ ----------------------------------------------------------------------------
@ Bidirectional State TX (LPS\x04) & Manual Scale/Root Notify Wrapper:
@   sb_manual_notify_tx(r0=scale_model)
@   Calls stock Model::notify(0x08014267) first, then emits 11-byte LPS\x04 state.
@ ----------------------------------------------------------------------------
sb_manual_notify_tx:
    push {r4, lr}
    mov r4, r0
    ldr r3, sb_tx_notify_fn
    blx r3
    bl sb_persist_all
    mov r0, r4
    bl sb_tx_state
    pop {r4, pc}

@ ----------------------------------------------------------------------------
@ sb_tx_state(r0=scale_model):
@   Builds F0 7D 4C 50 53 04 <root:0..11> <scale:0..15|0x7F> <mask_lo7> <mask_hi5> F7
@   inside persistent sideband buffer [sb+0x40..+0x4a] and sends via Port 3 (0x10).
@ ----------------------------------------------------------------------------
sb_tx_state:
    push {r4, r5, r6, r7, lr}
    sub sp, #8
    mov r4, r0
    bl sb_get_sb
    mov r5, r0
    cbz r5, sb_tx_done
    @ Read root (prop 0) and scale_idx (prop 1)
    mov r0, r4
    movs r1, #0
    ldr r3, sb_tx_get_prop
    blx r3
    ldrb r6, [r0]
    and r6, r6, #0x0f
    mov r0, r4
    movs r1, #1
    ldr r3, sb_tx_get_prop
    blx r3
    ldrb r7, [r0]
    and r7, r7, #0x0f
    @ Determine mask13 + scale byte (0x7F if custom_active, else 0..15)
    ldrb.w r0, [r5, #0x14]
    cbz r0, sb_tx_native
    movs r7, #0x7f
    ldrh.w r0, [r5, #0x16]
    b sb_tx_build
sb_tx_native:
    mov r0, r7
    bl sb_get_mask13
sb_tx_build:
    add.w r2, r5, #0x40
    movs r1, #240
    strb r1, [r2]
    movs r1, #125
    strb r1, [r2, #1]
    movs r1, #76
    strb r1, [r2, #2]
    movs r1, #80
    strb r1, [r2, #3]
    movs r1, #83
    strb r1, [r2, #4]
    movs r1, #4
    strb r1, [r2, #5]
    strb r6, [r2, #6]
    strb r7, [r2, #7]
    and r1, r0, #0x7f
    strb r1, [r2, #8]
    ubfx r1, r0, #7, #5
    strb r1, [r2, #9]
    movs r1, #247
    strb r1, [r2, #10]
    str r2, [sp]
    movs r1, #11
    str r1, [sp, #4]
    movs r0, #0x10
    mov r1, sp
    ldr r3, sb_tx_sysex_fn
    blx r3
sb_tx_done:
    add sp, #8
    pop {r4, r5, r6, r7, pc}

.align 2
sb_tx_notify_fn:
    .word 0x08014267
sb_tx_get_prop:
    .word 0x0801437f
sb_tx_sysex_fn:
    .word 0x08065607

@ ----------------------------------------------------------------------------
@ Capture & Restore NoteSettings Model* at ProjectController::ctor (0x48858):
@ Replaces `bl 0x08014266` right after 0x48818..0x48852 loads Project 1 defaults
@ (0xB669..0xB66B) into props 1..3. Leaves 0x4d8e0 & 0x2a54c 100% stock untouched.
@ Signature: void sb_boot_restore_note_settings(Model* note_settings)
@ ----------------------------------------------------------------------------
sb_valid_overlap:
    cmp r0, #0
    beq sb_vo_ok
    cmp r0, #3
    blo sb_vo_bad
    cmp r0, #6
    bhi sb_vo_bad
sb_vo_ok:
    movs r0, #1
    bx lr
sb_vo_bad:
    movs r0, #0
    bx lr

sb_boot_restore_note_settings:
    push {r4, r5, r6, r7, r8, r9, r10, lr}
    sub sp, #8
    mov r4, r0                   @ r4 = note_settings*
    cmp r4, #0
    beq.w sb_brns_done
    bl sb_get_sb
    mov r5, r0
    cmp r5, #0
    beq.w sb_brns_notify
    str r4, [r5, #0x38]
    @ Check NAFFS record size (type=0x53, index=0): supports v3 (12 B) and legacy v2 (8 B)
    movs r0, #0x53
    movs r1, #0
    ldr r3, sb_naffs_size_fn
    blx r3
    cmp r0, #12
    beq sb_brns_v3
    cmp r0, #8
    bne.w sb_brns_notify
sb_brns_v2:
    adds r6, r5, #0x50
    movs r0, #8
    str r0, [sp]
    movs r0, #0x53
    movs r1, #0
    movs r2, #0
    mov r3, r6
    ldr.w ip, sb_naffs_read_fn
    blx ip
    cmp r0, #0
    bne.w sb_brns_notify
    ldrb r0, [r6]
    cmp r0, #0x53
    bne.w sb_brns_notify
    ldrb r0, [r6, #1]
    cmp r0, #0x42
    bne.w sb_brns_notify
    ldrb r0, [r6, #2]
    cmp r0, #2
    bne.w sb_brns_notify
    ldrb r7, [r6, #4]            @ r7 = scale_overlap
    ldrb.w r8, [r6, #5]          @ r8 = chrom_overlap
    ldrb r6, [r6, #3]            @ r6 = scale_mode
    cmp r6, #1
    bhi.w sb_brns_notify
    mov r0, r7
    bl sb_valid_overlap
    cmp r0, #0
    beq.w sb_brns_notify
    mov r0, r8
    bl sb_valid_overlap
    cmp r0, #0
    beq.w sb_brns_notify
    adds r0, r5, #0x50
    ldrb r0, [r0, #7]
    eor r1, r6, #0xb6
    eors r1, r7
    eor r1, r1, r8
    cmp r0, r1
    bne.w sb_brns_notify
    @ Apply v2 play_mode + overlaps; leave naffs_cache_valid=0 so next change upgrades to v3
    mov r0, r4
    movs r1, #1
    ldr r3, sb_ns_mutate_fn
    blx r3
    strb r6, [r0]
    mov r0, r4
    movs r1, #2
    ldr r3, sb_ns_mutate_fn
    blx r3
    strb r7, [r0]
    mov r0, r4
    movs r1, #3
    ldr r3, sb_ns_mutate_fn
    blx r3
    strb.w r8, [r0]
    b.w sb_brns_notify
sb_brns_v3:
    @ Read 12-byte v3 record directly into cache [sb+0x50..+0x5b]
    adds r6, r5, #0x50
    movs r0, #12
    str r0, [sp]
    movs r0, #0x53
    movs r1, #0
    movs r2, #0
    mov r3, r6
    ldr.w ip, sb_naffs_read_fn
    blx ip
    cmp r0, #0
    bne.w sb_brns_notify
    ldrb r0, [r6]
    cmp r0, #0x53
    bne.w sb_brns_notify
    ldrb r0, [r6, #1]
    cmp r0, #0x42
    bne.w sb_brns_notify
    ldrb r0, [r6, #2]
    cmp r0, #3
    bne.w sb_brns_notify
    movs r1, #0xb6
    movs r2, #3
sb_brns_v3_csum:
    ldrb r0, [r6, r2]
    eors r1, r0
    adds r2, #1
    cmp r2, #11
    bne sb_brns_v3_csum
    ldrb r0, [r6, #11]
    cmp r0, r1
    bne.w sb_brns_notify
    ldrb r7, [r6, #3]            @ scale_mode
    cmp r7, #1
    bhi.w sb_brns_notify
    ldrb.w r8, [r6, #4]          @ scale_overlap
    mov r0, r8
    bl sb_valid_overlap
    cmp r0, #0
    beq.w sb_brns_notify
    ldrb.w r9, [r6, #5]          @ chrom_overlap
    mov r0, r9
    bl sb_valid_overlap
    cmp r0, #0
    beq.w sb_brns_notify
    ldrb r0, [r6, #6]            @ root
    cmp r0, #11
    bhi.w sb_brns_notify
    ldrb r1, [r6, #7]            @ custom_active
    cmp r1, #1
    bhi.w sb_brns_notify
    cmp r1, #0
    bne sb_brns_v3_chk_custom
    ldrb r0, [r6, #8]            @ native scale_idx 0..15
    cmp r0, #15
    bhi.w sb_brns_notify
    ldrb r0, [r6, #9]
    cmp r0, #0
    bne.w sb_brns_notify
    ldrb r0, [r6, #10]
    cmp r0, #0
    bne.w sb_brns_notify
    b sb_brns_v3_apply_ns
sb_brns_v3_chk_custom:
    ldrb r0, [r6, #8]
    cmp r0, #0
    bne.w sb_brns_notify
    ldrb r0, [r6, #9]            @ mask_lo must include root (bit 0)
    tst r0, #1
    beq.w sb_brns_notify
    ldrb r0, [r6, #10]
    cmp r0, #0x0f
    bhi.w sb_brns_notify
sb_brns_v3_apply_ns:
    mov r0, r4
    movs r1, #1
    ldr r3, sb_ns_mutate_fn
    blx r3
    strb r7, [r0]
    mov r0, r4
    movs r1, #2
    ldr r3, sb_ns_mutate_fn
    blx r3
    strb.w r8, [r0]
    mov r0, r4
    movs r1, #3
    ldr r3, sb_ns_mutate_fn
    blx r3
    strb.w r9, [r0]
    mov r0, r4
    ldr r3, sb_tx_notify_fn
    blx r3
    @ Restore root & scale via synthetic LPS\x01/LPS\x02 if ScaleController is bound
    ldr r0, [r5, #0x0c]          @ app*
    cmp r0, #0
    beq.w sb_brns_done
    ldr.w r0, [r0, #0x10c]       @ ScaleController*
    cmp r0, #0
    beq.w sb_brns_done
    ldr r1, [r0, #8]             @ bound
    cmp r1, #0
    beq.w sb_brns_done
    ldr.w r10, [r0, #4]          @ scale_model*
    cmp r10, #0
    beq.w sb_brns_done
    @ Populate cache before sb_handle_sysex -> sb_publish -> sb_persist_all avoids boot flash write
    movs r0, #1
    strb.w r0, [r5, #0x3c]
    add.w r2, r5, #0x40
    movs r0, #240
    strb r0, [r2]
    movs r0, #125
    strb r0, [r2, #1]
    movs r0, #76
    strb r0, [r2, #2]
    movs r0, #80
    strb r0, [r2, #3]
    movs r0, #83
    strb r0, [r2, #4]
    ldrb r3, [r6, #6]            @ root
    strb r3, [r2, #6]
    ldrb r0, [r6, #7]            @ custom_active
    cmp r0, #0
    bne sb_brns_v3_syx_custom
    movs r0, #1
    strb r0, [r2, #5]
    ldrb r0, [r6, #8]            @ scale_idx
    strb r0, [r2, #7]
    movs r0, #247
    strb r0, [r2, #8]
    mov r0, r2
    movs r1, #9
    b sb_brns_v3_syx_go
sb_brns_v3_syx_custom:
    movs r0, #2
    strb r0, [r2, #5]
    ldrb r0, [r6, #9]            @ mask_lo
    ldrb r1, [r6, #10]           @ mask_hi
    orr.w r0, r0, r1, lsl #8     @ mask12
    and r1, r0, #0x7f
    strb r1, [r2, #7]
    ubfx r1, r0, #7, #5
    strb r1, [r2, #8]
    movs r0, #247
    strb r0, [r2, #9]
    mov r0, r2
    movs r1, #10
sb_brns_v3_syx_go:
    mov r2, r10
    mov r3, r5
    bl sb_handle_sysex
    cmp r0, #0
    bne.w sb_brns_done
    movs r0, #0
    strb.w r0, [r5, #0x3c]       @ clear cache if synthetic custom mask rejected
    b sb_brns_done
sb_brns_notify:
    mov r0, r4
    ldr r3, sb_tx_notify_fn
    blx r3
sb_brns_done:
    add sp, #8
    pop {r4, r5, r6, r7, r8, r9, r10, pc}

@ ----------------------------------------------------------------------------
@ Manual NoteSettingsView::onPress notify wrapper (0x2e524):
@ Calls stock Model::notify(0x08014267), persists full v3 state if changed,
@ and sends 8-byte LPS\x07 play mode.
@ ----------------------------------------------------------------------------
sb_note_settings_notify_tx:
    push {r4, lr}
    mov r4, r0
    ldr r3, sb_tx_notify_fn
    blx r3
    bl sb_persist_all
    mov r0, r4
    bl sb_tx_play_mode
    pop {r4, pc}

@ ----------------------------------------------------------------------------
@ sb_persist_all():
@   Reads active NoteSettings (props 1..3) + ScaleModel/sideband (root, custom/scale, mask12),
@   deduplicates against cached 12-byte v3 record at [sb+0x50..+0x5b] ([sb+0x3c]=valid),
@   and enqueues a 12-byte NAFFS write (type=0x53, index=0) via 0x42e34 (cb=NULL).
@ ----------------------------------------------------------------------------
sb_persist_all:
    push {r4, r5, r6, r7, r8, lr}
    sub sp, #24
    bl sb_get_sb
    mov r4, r0                   @ r4 = sb
    cmp r4, #0
    beq.w sb_pall_done
    ldr r5, [r4, #0x38]          @ r5 = note_settings_model*
    cmp r5, #0
    beq.w sb_pall_done
    ldr r0, [r4, #0x0c]          @ app*
    cmp r0, #0
    beq.w sb_pall_done
    ldr.w r0, [r0, #0x10c]       @ ScaleController*
    cmp r0, #0
    beq.w sb_pall_done
    ldr r1, [r0, #8]             @ bound
    cmp r1, #0
    beq.w sb_pall_done
    ldr r6, [r0, #4]             @ r6 = scale_model*
    cmp r6, #0
    beq.w sb_pall_done
    add r7, sp, #12              @ r7 = candidate v3 record[12]
    mov r0, r5
    movs r1, #1
    ldr r3, sb_tx_get_prop
    blx r3
    ldrb r0, [r0]
    and r0, r0, #1
    strb r0, [r7, #3]            @ scale_mode
    mov r0, r5
    movs r1, #2
    ldr r3, sb_tx_get_prop
    blx r3
    ldrb r0, [r0]
    strb r0, [r7, #4]            @ scale_overlap
    mov r0, r5
    movs r1, #3
    ldr r3, sb_tx_get_prop
    blx r3
    ldrb r0, [r0]
    strb r0, [r7, #5]            @ chrom_overlap
    mov r0, r6
    movs r1, #0
    ldr r3, sb_tx_get_prop
    blx r3
    ldrb r0, [r0]
    cmp r0, #11
    bhi.w sb_pall_done
    strb r0, [r7, #6]            @ root
    ldrb.w r0, [r4, #0x14]       @ custom_active
    and r0, r0, #1
    strb r0, [r7, #7]
    cmp r0, #0
    bne sb_pall_custom
    mov r0, r6
    movs r1, #1
    ldr r3, sb_tx_get_prop
    blx r3
    ldrb r0, [r0]
    and r0, r0, #0x0f
    strb r0, [r7, #8]            @ scale_idx
    movs r0, #0
    strb r0, [r7, #9]            @ mask_lo = 0
    strb r0, [r7, #10]           @ mask_hi = 0
    b sb_pall_build
sb_pall_custom:
    movs r0, #0
    strb r0, [r7, #8]            @ scale_idx = 0 (canonical for custom scale)
    ldrh.w r0, [r4, #0x16]       @ mask13
    and r1, r0, #0xff
    strb r1, [r7, #9]            @ mask_lo
    ubfx r1, r0, #8, #4
    strb r1, [r7, #10]           @ mask_hi
sb_pall_build:
    movs r0, #0x53
    strb r0, [r7]
    movs r0, #0x42
    strb r0, [r7, #1]
    movs r0, #3
    strb r0, [r7, #2]
    movs r1, #0xb6
    movs r2, #3
sb_pall_csum:
    ldrb r0, [r7, r2]
    eors r1, r0
    adds r2, #1
    cmp r2, #11
    bne sb_pall_csum
    strb r1, [r7, #11]
    @ Deduplicate against [sb+0x3c] and [sb+0x50..+0x5b]
    ldrb.w r0, [r4, #0x3c]
    cmp r0, #0
    beq sb_pall_write
    add.w r5, r4, #0x50
    movs r2, #0
sb_pall_cmp:
    ldrb r0, [r7, r2]
    ldrb r1, [r5, r2]
    cmp r0, r1
    bne sb_pall_write
    adds r2, #1
    cmp r2, #12
    bne sb_pall_cmp
    b.w sb_pall_done
sb_pall_write:
    movs r0, #1
    strb.w r0, [r4, #0x3c]       @ naffs_cache_valid = 1
    add.w r5, r4, #0x50          @ update cache
    ldrb.w r6, [r4, #0x3d]
    eor r6, r6, #1
    and r6, r6, #1
    strb.w r6, [r4, #0x3d]
    lsls r6, r6, #4
    adds r6, #0x60
    add r6, r4                   @ r6 = [sb+0x60] or [sb+0x70]
    movs r2, #0
sb_pall_copy:
    ldrb r0, [r7, r2]
    strb r0, [r5, r2]
    strb r0, [r6, r2]
    adds r2, #1
    cmp r2, #12
    bne sb_pall_copy
    movs r0, #0
    str r0, [sp]
    str r0, [sp, #4]
    str r0, [sp, #8]
    movs r0, #0x53
    movs r1, #0
    mov r2, r6
    movs r3, #12
    ldr.w r8, sb_naffs_write_fn
    blx r8
sb_pall_done:
    add sp, #24
    pop {r4, r5, r6, r7, r8, pc}

.align 2
sb_naffs_size_fn:
    .word 0x0805280f
sb_naffs_read_fn:
    .word 0x080527a1
sb_naffs_write_fn:
    .word 0x08052e35
sb_ns_mutate_fn:
    .word 0x0801448f

@ ----------------------------------------------------------------------------
@ sb_tx_play_mode(r0=note_settings):
@   Builds F0 7D 4C 50 53 07 <scale_mode: 0|1> F7 at [sb+0x40..+0x47] -> Port 3
@ ----------------------------------------------------------------------------
sb_tx_play_mode:
    push {r4, r5, lr}
    sub sp, #8
    mov r4, r0
    bl sb_get_sb
    mov r5, r0
    cbz r5, sb_txpm_done
    mov r0, r4
    movs r1, #1
    ldr r3, sb_tx_get_prop
    blx r3
    ldrb r0, [r0]
    and r0, r0, #1
    add.w r2, r5, #0x40
    movs r1, #240
    strb r1, [r2]
    movs r1, #125
    strb r1, [r2, #1]
    movs r1, #76
    strb r1, [r2, #2]
    movs r1, #80
    strb r1, [r2, #3]
    movs r1, #83
    strb r1, [r2, #4]
    movs r1, #7
    strb r1, [r2, #5]
    strb r0, [r2, #6]
    movs r1, #247
    strb r1, [r2, #7]
    str r2, [sp]
    movs r1, #8
    str r1, [sp, #4]
    movs r0, #0x10
    mov r1, sp
    ldr r3, sb_tx_sysex_fn
    blx r3
sb_txpm_done:
    add sp, #8
    pop {r4, r5, pc}
