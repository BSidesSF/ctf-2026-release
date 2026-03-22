#include "bytes.h"

void move_byte_to_end(uint8_t *message, size_t byte_offset, size_t byte_length) {
  if (byte_length == 0) {
    return;
  }

  if (byte_offset >= byte_length) {
    return;
  }

  uint8_t tmp = message[byte_offset];
  // fprintf(stderr, "|%c|", tmp);

  if (byte_offset + 1 < byte_length) {
    memmove(&message[byte_offset],
            &message[byte_offset + 1],
            (byte_length - byte_offset - 1) * sizeof(uint8_t));
  }

  message[byte_length - 1] = tmp;
}

void move_byte_from_end(uint8_t *message, size_t byte_offset, size_t byte_length) {
  if (byte_length == 0) {
    return;
  }

  if (byte_offset >= byte_length) {
    byte_offset = byte_length - 1;
  }

  uint8_t tmp = message[byte_length - 1];
  // fprintf(stderr, "|%c|", tmp);

  if (byte_offset < byte_length - 1) {
    memmove(&message[byte_offset + 1],
            &message[byte_offset],
            (byte_length - byte_offset - 1) * sizeof(uint8_t));
  }

  message[byte_offset] = tmp;
}

void encrypt(uint8_t *data, int64_t data_length, uint8_t *key, int64_t key_length) {
  // fprintf(stderr, "Before: %s\n", data);
  int64_t i;
  // fprintf(stderr, "Length = %d\n", data_length);
  uint64_t end = ((data_length - 1) / 3) * 3;
  uint64_t key_bit = 0;
  for(i = 0; i < end;) {
    uint8_t bit = get_bit_from_array((uint8_t*)key, key_length, key_bit);

    // We work in groups of three bits
    // If it's a 0, move the middle bit of the three to the "top"
    // If it's a 1, move the first and third bit
    // fprintf(stderr, "(%2d) %d: ", i, bit);
    if(bit == 1) {
      // fprintf(stderr, "(%2d) |%d/%c|      -> end", key_bit, i + 1, data[i + 1]);
      // fprintf(stderr, " %s", data);
      move_byte_to_end(data, i + 1, data_length);
      i += 2;
    } else {
      // fprintf(stderr, "(%2d) |%d/%c %2d/%c| -> end", key_bit, i, data[i + 0], i + 2, data[i + 2]);
      // fprintf(stderr, " %s", data);
      move_byte_to_end(data, i + 0, data_length);
      move_byte_to_end(data, i + 1, data_length);
      i += 1;
    }
    key_bit++;

    // fprintf(stderr, " -> %s\n", data);
  }
  // fprintf(stderr, "After: %s\n", data);
}

void decrypt(uint8_t *data, int64_t data_length, uint8_t *key, int64_t key_length) {
  int64_t i;

  // Calculate the starting key_bit and offset
  uint64_t end = ((data_length - 1) / 3) * 3;
  uint64_t key_bit = 0;
  uint64_t start;
  for(i = 0; i < end;) {
    uint8_t bit = get_bit_from_array((uint8_t*)key, key_length, key_bit++);
    if(bit == 1) {
      start = i;
      i += 2;
    } else {
      start = i;
      i += 1;
    }
  }
  key_bit--; // We go one too far

  // Round down to the nearest multiple of 3
  // fprintf(stderr, "Length = %2d\n", data_length);
  for(i = start; i >= 0; ) {
    uint8_t bit = get_bit_from_array((uint8_t*)key, key_length, key_bit);

    // We work in groups of three bits
    // If it's a 0, move the middle bit of the three to the "top"
    // If it's a 1, move the first and third bit
    // fprintf(stderr, "(%2d) %2d: ", i, bit);
    if(bit == 1) {
      // fprintf(stderr, "(%2d) |%d/%c|   ", key_bit, i + 1, data[data_length - 1]);
      // fprintf(stderr, " %s", data);
      move_byte_from_end(data, i + 1, data_length);
    } else {
      // fprintf(stderr, "(%2d) |%d/%c %d/%c|", key_bit, i + 2, data[data_length - 1], i + 0, data[data_length - 2]);
      // fprintf(stderr, " %s", data);
      move_byte_from_end(data, i + 1, data_length);
      move_byte_from_end(data, i, data_length);
    }

    key_bit--;

    uint8_t last_bit = get_bit_from_array((uint8_t*)key, key_length, key_bit);
    if(last_bit == 1) {
      i -= 2;
    } else {
      i -= 1;
    }

    // fprintf(stderr, " -> %s\n", data);

    // fprintf(stderr, "%s\n", data);
  }
}
