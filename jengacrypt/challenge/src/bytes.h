#ifndef __BYTES_H__
#define __BYTES_H__

#include <stdint.h>
#include <stdio.h>
#include <string.h>

// #include "bits.h"

void move_byte_to_end(uint8_t *message, size_t byte_offset, size_t byte_length);
void move_byte_from_end(uint8_t *message, size_t byte_offset, size_t byte_length);

void encrypt(uint8_t *data, int64_t data_length, uint8_t *key, int64_t key_length);
void decrypt(uint8_t *data, int64_t data_length, uint8_t *key, int64_t key_length);

#endif
