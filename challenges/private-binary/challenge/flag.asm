BITS 64
org 0x10000

_start:
    ; syscall: sys_write (1)
    mov eax, 1
    ; arg 1: stdout (1)
    mov edi, 1
    ; arg 2: pointer to string
    lea rsi, [rel flag_str]
    ; arg 3: length of string
    mov edx, flag_len
    syscall

    ; syscall: sys_exit (60)
    mov eax, 60
    ; arg 1: exit code (0)
    xor edi, edi
    syscall

flag_str:
    db 'CTF{fl4t_b1n4r13s_4r3_m3t4_c00l}', 10
flag_len equ $ - flag_str
