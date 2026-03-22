#pragma once

#include <stdint.h>
#include <unistd.h>

void set_gkey(uint8_t *key, size_t len);
void decrypt_str(const uint8_t *src, uint8_t *dst, size_t len);
void encrypt_str(const uint8_t *src, uint8_t *dst, size_t len);
void init_symtbl(int early);
uintptr_t sym_get(uint64_t h);
char *estr_get_static(size_t idx);
char *estr_dup(size_t idx);

#define rs_BIO_flush(b) (int)rs_BIO_ctrl(b, BIO_CTRL_FLUSH, 0, NULL)
