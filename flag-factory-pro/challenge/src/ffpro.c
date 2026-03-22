#include <ctype.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int licensed = 0;
static int debug_enabled = 0;
static FILE *urandom_fp = NULL;

enum GateType {
    GATE_AND = 0,
    GATE_OR,
    GATE_XOR,
    GATE_NAND,
    GATE_NOR,
    GATE_XNOR,
    GATE_IMPLY,
    GATE_NIMPLY
};

struct GateConfig {
    uint16_t wire1;
    uint16_t wire2;
    uint8_t gate;
};

static int rand_int(int n) {
    if (n <= 0) {
        return 0;
    }

    unsigned int mask = 1;
    while (mask < (unsigned int)n) {
        mask <<= 1;
    }
    mask -= 1;

    for (;;) {
        uint16_t value = 0;
        if (fread(&value, 1, sizeof(value), urandom_fp) != sizeof(value)) {
            fprintf(stderr, "Failed to read randomness\n");
            return 0;
        }

        unsigned int sample = value & mask;
        if (sample < (unsigned int)n) {
            return (int)sample;
        }
    }
}

static uint8_t apply_gate(uint16_t wire1, uint16_t wire2, uint8_t gate, const uint8_t *wires) {
    uint8_t a = wires[wire1] ? 1 : 0;
    uint8_t b = wires[wire2] ? 1 : 0;

    switch (gate) {
        case GATE_AND:
            return (uint8_t)(a & b);
        case GATE_OR:
            return (uint8_t)(a | b);
        case GATE_XOR:
            return (uint8_t)(a ^ b);
        case GATE_NAND:
            return (uint8_t)(!(a & b));
        case GATE_NOR:
            return (uint8_t)(!(a | b));
        case GATE_XNOR:
            return (uint8_t)(!(a ^ b));
        case GATE_IMPLY:
            return (uint8_t)((!a) | b);
        case GATE_NIMPLY:
            return (uint8_t)(a & (!b));
        default:
            return 0;
    }
}

static void generate_circuit(uint8_t *wire_values, struct GateConfig *gates) {
    for (int i = 0; i < 125; i++) {
        wire_values[i] = (uint8_t)rand_int(2);
    }

    for (int batch = 0; batch < 25; batch++) {
        int base_wire = 125 + (batch * 10);
        int gate_base = batch * 10;
        int input_group_start = batch * 5;
        int input_group_end = input_group_start + 5;
        int prev_batch_start = 125 + ((batch - 1) * 10);

        for (int i = 0; i < 10; i++) {
            uint16_t wire1 = 0;
            uint16_t wire2 = 0;

            if (batch == 0) {
                wire1 = (uint16_t)rand_int(5);
                wire2 = (uint16_t)rand_int(5);
            } else {
                wire1 = (uint16_t)(input_group_start + rand_int(input_group_end - input_group_start));
                wire2 = (uint16_t)(prev_batch_start + rand_int(10));
            }

            uint8_t gate = (uint8_t)rand_int(8);
            gates[gate_base + i].wire1 = wire1;
            gates[gate_base + i].wire2 = wire2;
            gates[gate_base + i].gate = gate;

            wire_values[base_wire + i] = apply_gate(wire1, wire2, gate, wire_values);
        }
    }
}

static char *base64_encode(const uint8_t *data, size_t len, size_t *out_len) {
    static const char table[] =
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    size_t encoded_len = 4 * ((len + 2) / 3);
    char *out = (char *)malloc(encoded_len + 1);
    if (!out) {
        return NULL;
    }

    size_t i = 0;
    size_t j = 0;
    while (i + 2 < len) {
        uint32_t val = ((uint32_t)data[i] << 16) | ((uint32_t)data[i + 1] << 8) | data[i + 2];
        out[j++] = table[(val >> 18) & 0x3f];
        out[j++] = table[(val >> 12) & 0x3f];
        out[j++] = table[(val >> 6) & 0x3f];
        out[j++] = table[val & 0x3f];
        i += 3;
    }

    if (i < len) {
        uint32_t val = (uint32_t)data[i] << 16;
        out[j++] = table[(val >> 18) & 0x3f];
        if (i + 1 < len) {
            val |= (uint32_t)data[i + 1] << 8;
            out[j++] = table[(val >> 12) & 0x3f];
            out[j++] = table[(val >> 6) & 0x3f];
            out[j++] = '=';
        } else {
            out[j++] = table[(val >> 12) & 0x3f];
            out[j++] = '=';
            out[j++] = '=';
        }
    }

    out[j] = '\0';
    if (out_len) {
        *out_len = j;
    }
    return out;
}

static char *build_circuit_blob(const uint8_t *wire_values,
                                const struct GateConfig *gates,
                                int include_inputs,
                                size_t *out_len) {
    size_t len = (include_inputs ? 125 : 0) + (250 * 6);
    uint8_t *blob = (uint8_t *)malloc(len);
    if (!blob) {
        return NULL;
    }

    size_t offset = 0;
    if (include_inputs) {
        for (int i = 0; i < 125; i++) {
            blob[i] = wire_values[i] ? 1 : 0;
        }
        offset = 125;
    }

    for (int i = 0; i < 250; i++) {
        uint16_t w1 = gates[i].wire1;
        uint16_t w2 = gates[i].wire2;
        uint8_t gate = gates[i].gate;
        uint8_t result = wire_values[125 + i] ? 1 : 0;

        blob[offset++] = (uint8_t)((w1 >> 8) & 0xff);
        blob[offset++] = (uint8_t)(w1 & 0xff);
        blob[offset++] = (uint8_t)((w2 >> 8) & 0xff);
        blob[offset++] = (uint8_t)(w2 & 0xff);
        blob[offset++] = gate;
        blob[offset++] = result;
    }

    if (out_len) {
        *out_len = len;
    }
    return (char *)blob;
}

static void print_wrapped_base64(const char *b64, size_t len) {
    size_t offset = 0;
    while (offset < len) {
        size_t chunk = len - offset;
        if (chunk > 72) {
            chunk = 72;
        }
        fwrite(b64 + offset, 1, chunk, stdout);
        fputc('\n', stdout);
        offset += chunk;
    }
}

static int base32_value(int ch) {
    if (ch >= 'A' && ch <= 'Z') {
        return ch - 'A';
    }
    if (ch >= '0' && ch <= '5') {
        return 26 + (ch - '0');
    }
    return -1;
}

static int parse_product_key(const char *key, uint8_t *bits_out) {
    if (strlen(key) != 29) {
        return 0;
    }

    if (key[5] != '-' || key[11] != '-' || key[17] != '-' || key[23] != '-') {
        return 0;
    }

    int bit_index = 0;
    for (int i = 0; i < 29; i++) {
        if (key[i] == '-') {
            continue;
        }

        int val = base32_value(key[i]);
        if (val < 0) {
            return 0;
        }

        for (int bit = 4; bit >= 0; bit--) {
            bits_out[bit_index++] = (uint8_t)((val >> bit) & 1);
        }
    }

    return bit_index == 125;
}

static int validate_key_bits(const uint8_t *key_bits,
                             const uint8_t *wire_values,
                             const struct GateConfig *gates) {
    uint8_t user_wires[375];
    for (int i = 0; i < 125; i++) {
        user_wires[i] = key_bits[i] ? 1 : 0;
    }

    for (int i = 0; i < 250; i++) {
        uint8_t result = apply_gate(gates[i].wire1, gates[i].wire2, gates[i].gate, user_wires);
        user_wires[125 + i] = result;
        if (result != (wire_values[125 + i] ? 1 : 0)) {
            return 0;
        }
    }

    return 1;
}

static char *read_entire_file(const char *path, size_t *out_len) {
    FILE *fp = fopen(path, "rb");
    if (!fp) {
        fprintf(stderr, "Failed to open %s: %s\n", path, strerror(errno));
        return NULL;
    }

    if (fseek(fp, 0, SEEK_END) != 0) {
        fprintf(stderr, "Failed to seek %s\n", path);
        fclose(fp);
        return NULL;
    }

    long size = ftell(fp);
    if (size < 0) {
        fprintf(stderr, "Failed to tell %s\n", path);
        fclose(fp);
        return NULL;
    }

    if (fseek(fp, 0, SEEK_SET) != 0) {
        fprintf(stderr, "Failed to rewind %s\n", path);
        fclose(fp);
        return NULL;
    }

    size_t len = (size_t)size;
    char *buf = (char *)malloc(len + 1);
    if (!buf) {
        fprintf(stderr, "Out of memory reading %s\n", path);
        fclose(fp);
        return NULL;
    }

    size_t nread = fread(buf, 1, len, fp);
    if (nread != len) {
        if (ferror(fp)) {
            fprintf(stderr, "Failed to read %s\n", path);
            free(buf);
            fclose(fp);
            return NULL;
        }
    }

    buf[nread] = '\0';
    if (out_len) {
        *out_len = nread;
    }

    fclose(fp);
    return buf;
}

static void trim_trailing_whitespace(char *s) {
    size_t len = strlen(s);
    while (len > 0 && isspace((unsigned char)s[len - 1])) {
        s[len - 1] = '\0';
        len--;
    }
}

int main(void) {
    urandom_fp = fopen("/dev/urandom", "rb");
    if (!urandom_fp) {
        fprintf(stderr, "Failed to open /dev/urandom: %s\n", strerror(errno));
        return 1;
    }

    size_t flag_len = 0;
    char *flag_buf = read_entire_file("flag.txt", &flag_len);
    if (!flag_buf) {
        fclose(urandom_fp);
        return 1;
    }

    size_t banner_len = 0;
    char *banner_buf = read_entire_file("banner.txt", &banner_len);
    if (!banner_buf) {
        free(flag_buf);
        fclose(urandom_fp);
        return 1;
    }

    if (banner_len > 0) {
        fwrite(banner_buf, 1, banner_len, stdout);
        if (banner_buf[banner_len - 1] != '\n') {
            fputc('\n', stdout);
        }
    }

    const char *help_text =
        "Commands:\n"
        "  help  Show this help message\n"
        "  makeflag  Generate a flag (licensed only)\n"
        "  register  Enter a registration key\n"
        "  exit  Exit the program\n";

    char line[256];
    for (;;) {
        fputc('\n', stdout);
        if (!licensed) {
            puts("WARNING: Trial Expired. Functionality Limited!");
        }
        fputs("ffpro> ", stdout);
        if (!fgets(line, sizeof(line), stdin)) {
            fputc('\n', stdout);
            break;
        }

        trim_trailing_whitespace(line);
        if (line[0] == '\0') {
            continue;
        }

        if (strcmp(line, "help") == 0) {
            fputs(help_text, stdout);
            continue;
        }

        if (strcmp(line, "exit") == 0) {
            break;
        }

        if (strcmp(line, "makeflag") == 0) {
            if (licensed) {
                fputs(flag_buf, stdout);
                if (flag_len > 0 && flag_buf[flag_len - 1] != '\n') {
                    fputc('\n', stdout);
                }
            } else {
                puts("makeflag is only available to registered copies of FlagFactory Pro");
            }
            continue;
        }

        if (strcmp(line, "register") == 0) {
            if (licensed) {
                puts("This copy is already registered.");
                continue;
            }

            uint8_t wire_values[375];
            struct GateConfig gates[250];
            generate_circuit(wire_values, gates);

            size_t blob_len = 0;
            char *blob = build_circuit_blob(wire_values, gates, debug_enabled, &blob_len);
            if (!blob) {
                fprintf(stderr, "Failed to build circuit data\n");
                break;
            }

            size_t b64_len = 0;
            char *b64 = base64_encode((const uint8_t *)blob, blob_len, &b64_len);
            free(blob);
            if (!b64) {
                fprintf(stderr, "Failed to encode circuit data\n");
                break;
            }

            fputs("-----BEGIN REGISTRATION REQUEST-----\n", stdout);
            print_wrapped_base64(b64, b64_len);
            fputs("-----END REGISTRATION REQUEST-----\n", stdout);
            free(b64);

            fputs("Enter registration key: ", stdout);
            if (!fgets(line, sizeof(line), stdin)) {
                fputc('\n', stdout);
                break;
            }
            trim_trailing_whitespace(line);

            uint8_t key_bits[125];
            if (!parse_product_key(line, key_bits)) {
                puts("Invalid key format");
                continue;
            }

            if (!validate_key_bits(key_bits, wire_values, gates)) {
                puts("Invalid key");
                continue;
            }

            licensed = 1;
            puts("Registration accepted. Thank you for upgrading!");
            continue;
        }

        printf("Unknown command: %s\n", line);
    }

    free(banner_buf);
    free(flag_buf);
    fclose(urandom_fp);
    return 0;
}
