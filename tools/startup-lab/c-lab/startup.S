.set noreorder
.set noat
.section .vector,"ax"
    j interrupt
    nop
.section .start,"ax"
.globl _start
_start:
    lui $sp,0xa000
    ori $sp,$sp,0x7000
    la $t0,__zero
    la $t1,__end
1:  sw $zero,0($t0)
    addiu $t0,$t0,4
    bne $t0,$t1,1b
    nop
    jal boot
    nop
    lui $t0,0x9d00
    mtc0 $t0,$15,1
    lui $t0,0xbf88
    li $t1,12
    sw $t1,0x1090($t0)
    li $t1,1
    sw $t1,0x1060($t0)
    mtc0 $zero,$9
    li $t2,18000
    mtc0 $t2,$11
    mtc0 $t1,$12
    j idle
    nop
.section .idle,"ax"
idle:
    j idle
    nop
.text
# Startup Lab provides shadow registers on interrupt entry.
interrupt:
    lui $t0,0xbf88
    li $t1,1
    sw $t1,0x1034($t0)
    mfc0 $t0,$9
    addiu $t0,$t0,18000
    mtc0 $t0,$11
    jal on_timer
    nop
    eret
    nop
