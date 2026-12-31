/* Minimal QNX Neutrino 6.5 ARMv7 entry point (_start).
 * Matches stock QNX crt1 convention: _init_libc(argc, argv, envp, auxv, exit_fn).
 */
    .syntax unified
    .arch armv7-a
    .arm
    .text
    .global _start
    .type _start, %function
_start:
    mov     r4, r0              /* r4 = atexit_fn from ldqnx.so.2 */
    ldr     r0, [sp]            /* r0 = argc */
    add     r1, sp, #4          /* r1 = argv */
    add     r2, r1, r0, lsl #2
    add     r2, r2, #4          /* r2 = envp */
    mov     r3, r2
1:
    ldr     ip, [r3], #4
    teq     ip, #0
    bne     1b                  /* r3 = auxv */
    push    {r4, r5}            /* 8-byte aligned SP; [sp] = 5th arg exit_func */
    mov     r4, r0
    mov     r5, r1
    mov     r6, r2
    bl      _init_libc
    add     sp, sp, #8
    mov     r0, r4
    mov     r1, r5
    mov     r2, r6
    bl      main
    bl      exit
2:
    b       2b
    .size _start, . - _start
