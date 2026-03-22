#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

// #include "bits.h"
// #include "bytes.h"

uint8_t get_bit_from_array(const uint8_t *data, size_t data_len_bytes, size_t bit_offset) {
  if (data_len_bytes == 0) {
    return 0;
  }

  size_t total_bits = data_len_bytes * 8;
  size_t wrapped = bit_offset % total_bits;

  size_t byte_index = wrapped / 8;
  size_t bit_index = 7 - (wrapped % 8);

  return (uint8_t)((data[byte_index] >> bit_index) & 0x01);
}


// void print_bits_array(const uint8_t *data, size_t len_bits) {
//   size_t len_bytes = len_bits / 8;
//   for (size_t i = 0; i < len_bytes; i++) {
//     uint8_t value = data[i];

//     for (int bit = 7; bit >= 0; bit--) {
//       uint8_t mask = (uint8_t)1u << bit;
//       fputc((value & mask) ? '1' : '0', stderr);
//     }
//   }
//   fprintf(stderr, "\n");
// }

void move_bit_to_end(uint8_t *message, size_t bit_offset, size_t bit_length) {
  if (bit_length == 0) {
    return;
  }

  /* Clamp offset to range. */
  if (bit_offset >= bit_length) {
    bit_offset = bit_length - 1;
  }

  size_t first = bit_offset;
  size_t last = bit_length - 1;

  /* Save the bit at `first`. */
  size_t first_byte = first / 8;
  size_t first_bit_in_byte = 7 - (first % 8);
  uint8_t first_bit = (uint8_t)((message[first_byte] >> first_bit_in_byte) & 0x01);

  /* Shift bits left: [first+1 .. last] -> [first .. last-1]. */
  for (size_t i = first; i < last; i++) {
    size_t src_bit = i + 1;
    size_t dst_bit = i;

    size_t src_byte = src_bit / 8;
    size_t src_bit_in_byte = 7 - (src_bit % 8);
    uint8_t src_val = (uint8_t)((message[src_byte] >> src_bit_in_byte) & 0x01);

    size_t dst_byte = dst_bit / 8;
    size_t dst_bit_in_byte = 7 - (dst_bit % 8);

    message[dst_byte] &= (uint8_t)~(1u << dst_bit_in_byte);
    message[dst_byte] |= (uint8_t)(src_val << dst_bit_in_byte);
  }

  /* Write saved bit at `last`. */
  size_t last_byte = last / 8;
  size_t last_bit_in_byte = 7 - (last % 8);

  message[last_byte] &= (uint8_t)~(1u << last_bit_in_byte);
  message[last_byte] |= (uint8_t)(first_bit << last_bit_in_byte);
}

void encrypt_bits(uint8_t *data, int64_t data_length, uint8_t *key, int64_t key_length) {
  int64_t i;
  // fprintf(stderr, "Length = %d\n", data_length);
  uint64_t end = ((data_length - 1) / 3) * 3;
  uint64_t key_bit = 0;

  // fprintf(stderr, "Before: ");
  // print_bits_array(data, data_length);
  for(i = 0; i < end;) {
    uint8_t bit = get_bit_from_array((uint8_t*)key, key_length, key_bit);

    // We work in groups of three bits
    // If it's a 0, move the middle bit of the three to the "top"
    // If it's a 1, move the first and third bit
    // fprintf(stderr, "(%2d) %d: ", i, bit);
    if(bit == 1) {
      // fprintf(stderr, "(%2d) |%d  | ", key_bit, i + 1);
      move_bit_to_end(data, i + 1, data_length);
      i += 2;
    } else {
      // fprintf(stderr, "(%2d) |%d %d| ", key_bit, i, i + 2);
      move_bit_to_end(data, i + 0, data_length);
      move_bit_to_end(data, i + 1, data_length);
      i += 1;
    }
    key_bit++;
    // fprintf(stderr, "\n");
  }

  // fprintf(stderr, "After:  ");
  // print_bits_array(data, data_length);
}

#ifdef SOLUTION
void move_bit_from_end(uint8_t *message, size_t bit_offset, size_t bit_length) {
  if (bit_length == 0) {
    return;
  }

  if (bit_offset >= bit_length) {
    bit_offset = bit_length - 1;
  }

  size_t last_bit_pos = bit_length - 1;

  /* Save last bit. */
  size_t last_byte = last_bit_pos / 8;
  size_t last_bit_in_byte = 7 - (last_bit_pos % 8);
  uint8_t last_bit = (uint8_t)((message[last_byte] >> last_bit_in_byte) & 0x01);

  /* Shift bits right from (last_bit_pos - 1) down to bit_offset. */
  for (size_t i = last_bit_pos; i > bit_offset; i--) {
    size_t src_bit = i - 1;
    size_t dst_bit = i;

    size_t src_byte = src_bit / 8;
    size_t src_bit_in_byte = 7 - (src_bit % 8);
    uint8_t src_val = (uint8_t)((message[src_byte] >> src_bit_in_byte) & 0x01);

    size_t dst_byte = dst_bit / 8;
    size_t dst_bit_in_byte = 7 - (dst_bit % 8);

    message[dst_byte] &= (uint8_t)~(1u << dst_bit_in_byte);
    message[dst_byte] |= (uint8_t)(src_val << dst_bit_in_byte);
  }

  /* Write saved last bit at offset. */
  size_t off_byte = bit_offset / 8;
  size_t off_bit_in_byte = 7 - (bit_offset % 8);

  message[off_byte] &= (uint8_t)~(1u << off_bit_in_byte);
  message[off_byte] |= (uint8_t)(last_bit << off_bit_in_byte);
}

void decrypt_bits(uint8_t *data, int64_t data_length, uint8_t *key, int64_t key_length) {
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
      move_bit_from_end(data, i + 1, data_length);
    } else {
      // fprintf(stderr, "(%2d) |%d/%c %d/%c|", key_bit, i + 2, data[data_length - 1], i + 0, data[data_length - 2]);
      // fprintf(stderr, " %s", data);
      move_bit_from_end(data, i + 1, data_length);
      move_bit_from_end(data, i, data_length);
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
#endif

uint8_t *read_stdin_all(size_t *out_len) {
  uint8_t *buf = NULL;
  size_t cap = 0;
  size_t len = 0;

  if (out_len == NULL) {
    return NULL;
  }

  *out_len = 0;

  for (;;) {
    if (len == cap) {
      size_t new_cap = cap ? cap * 2 : 4096;
      uint8_t *new_buf = realloc(buf, new_cap);
      if (new_buf == NULL) {
        free(buf);
        return NULL;
      }
      buf = new_buf;
      cap = new_cap;
    }

    size_t n = fread(buf + len, 1, cap - len, stdin);
    if (n == 0) {
      break;
    }

    len += n;
  }

  if (len == 0) {
    free(buf);
    return NULL;
  }

  uint8_t *shrunk = realloc(buf, len);
  if (shrunk != NULL) {
    buf = shrunk;
  }

  *out_len = len;
  return buf;
}

int main(int argc, char *argv[]) {
  if(argc != 3) {
    printf("Usage: %s <key> <encrypt/decrypt>\n", argv[0]);
    exit(1);
  }

  char *key = argv[1];
  char *encrypt_decrypt = argv[2];

  size_t data_length;
  uint8_t *data = read_stdin_all(&data_length);


  // TODO: Rounds?
  if(!strcmp(encrypt_decrypt, "encrypt")) {
    // encrypt((uint8_t*)data, data_length, (uint8_t*)key, strlen(key));
    encrypt_bits((uint8_t*)data, data_length * 8, (uint8_t*)key, strlen(key));
    write(fileno(stdout), data, data_length);
  } else if(!strcmp(encrypt_decrypt, "decrypt")) {
#ifdef SOLUTION
    // decrypt((uint8_t*)data, data_length, (uint8_t*)key, strlen(key));
    decrypt_bits((uint8_t*)data, data_length * 8, (uint8_t*)key, strlen(key));
    write(fileno(stdout), data, data_length);
#else
    fprintf(stderr, "Sorry! Decrypt access has been lost! You're gonna have to figure it out yourself!\n");
#endif
  // } else if(!strcmp(encrypt_decrypt, "encrypt-bytes")) {
  //   encrypt((uint8_t*)data, data_length, (uint8_t*)key, strlen(key));
  //   write(fileno(stdout), data, data_length);
  // } else if(!strcmp(encrypt_decrypt, "decrypt-bytes")) {
  //   decrypt((uint8_t*)data, data_length, (uint8_t*)key, strlen(key));
  //   write(fileno(stdout), data, data_length);
  } else {
    printf("Usage: %s <key> <encrypt/decrypt>\n", argv[0]);
    exit(1);
  }

  return 0;
}
