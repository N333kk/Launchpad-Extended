push {r4,r5,r6,r7,lr}
sub sp,#4
cmp r1,#9
bne reject
mov r4,r0
mov r5,r2
mov r6,r3
adr r7,signature
movs r1,#0
loop:
ldrb r2,[r4,r1]
ldrb r3,[r7,r1]
cmp r2,r3
bne reject
adds r1,#1
cmp r1,#6
bne loop
ldrb r2,[r4,#8]
cmp r2,#247
bne reject
ldrb r2,[r4,#6]
cmp r2,#11
bhi reject
ldrb r4,[r4,#7]
cmp r4,#15
bhi reject
mov r7,r2
ldr r0,[r5,#8]
cmp r0,#0
bne reject
mov r0,r5
movs r1,#0
ldr r3,[r6]
blx r3
ldrb r0,[r0]
cmp r0,r7
beq scale
mov r0,r5
movs r1,#0
ldr r3,[r6,#4]
blx r3
strb r7,[r0]
scale:
mov r0,r5
movs r1,#1
ldr r3,[r6]
blx r3
ldrb r0,[r0]
cmp r0,r4
beq publish
mov r0,r5
movs r1,#1
ldr r3,[r6,#4]
blx r3
strb r4,[r0]
publish:
ldr r0,[r5,#8]
cmp r0,#0
beq done
mov r0,r5
ldr r3,[r6,#8]
blx r3
done:
movs r0,#1
b finish
reject:
movs r0,#0
finish:
add sp,#4
pop {r4,r5,r6,r7,pc}
.align 2
signature:
.byte 240,125,76,80,83,1

