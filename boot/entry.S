/* SPDX-License-Identifier: GPL-3.0-or-later
 * Minimal attached-image entry, OPD2404. No peripheral accesses or EL change.
 * The ABI is the BL linkage used by kShimC's src/arch/arm64/startup.S.
 */
.section .text.boot, "ax"
.global _start
_start:
    b run
    nop
    .quad 0
    .quad 0x10000
    .quad 0
    .quad 0
    .quad 0x4000
    .quad 0
    .ascii "ARM\x64"
    .long 0
run:
    mov x19,x0
    mov x20,x1
    mov x21,x2
    mov x22,x3
    mov x23,x30
    mov x24,sp
    adr x9,_start
    add x9,x9,#0x10,lsl #12
    mov sp,x9
    sub x0,x23,#4
    mov x1,x19
    adr x2,_start
    bl opd_route
    cbz x0,1f
    mov x23,x0
    mov x19,x1
    mov x20,xzr
    mov x21,xzr
    mov x22,xzr
1:
    dsb sy
    isb
    mov sp,x24
    mov x0,x19
    mov x1,x20
    mov x2,x21
    mov x3,x22
    mov x30,xzr
    /* Return to the unchanged branch instruction at BaseImage+4. */
    br x23
