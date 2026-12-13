push {r4,r5,r6,lr}
mov r4,r0
mov r5,r1
mov r6,r2
cmp r1,#2
bne original
ldr r1,[r6]
cmp r1,#9
bne original
ldr r0,[r6,#4]
ldrb r3,[r0,#1]
cmp r3,#125
bne original
ldr r2,[r4,#4]
cbz r2,original
ldr.w r2,[r2,#0x10c]
cbz r2,original
ldr r3,[r2,#8]
cbz r3,original
ldr r2,[r2,#4]
cbz r2,original
adr r3,api_links
bl pair_entry
cmp r0,#1
beq consumed
original:
ldr r0,[r4,#8]
mov r1,r5
mov r2,r6
ldr r3,[r0]
ldr r3,[r3]
pop.w {r4,r5,r6,lr}
bx r3
consumed:
pop {r4,r5,r6,pc}
.align 2
api_links:
.word 0x0801437f,0x0801448f,0x08014267
pair_entry:
