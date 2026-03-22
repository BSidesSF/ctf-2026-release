bits 64

sub rsp, 1000

; Save these args to other non-volatile registers
mov rbx, 0x4141414141414141 ; dlsym address

call get_sofile
  db "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB",0 ; .so file
get_sofile:
  pop rbp

call get_dlopen
  db "dlopen",0
get_dlopen:
  pop rsi
  mov rdi, 0

  call rbx ; dlsym("dlopen", RTLD_DEFAULT)

mov rdi, rbp
mov rsi, 0x102 ; RTLD_NOW|RTLD_GLOBAL
call rax ; dlopen(<.so file>, RTLD_NOW|RTLD_GLOBAL)

; Indicate that we've finished
db 0xcc
