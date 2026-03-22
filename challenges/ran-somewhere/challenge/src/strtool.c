#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <malloc.h>
#include <ctype.h>

#define BUF_SIZE 2048
#define MAX_STR 256

#define PREFIX "ESTR_"
#define PREFIX_GET "E_"

void set_gkey(uint8_t *key, size_t len);
void decrypt_str(const uint8_t *src, uint8_t *dst, size_t len);
void encrypt_str(const uint8_t *src, uint8_t *dst, size_t len);

void unescape_str(char *str) {
    char *src = str;
    char *dst = str;
    int in_escape = 0;
    while (*src) {
        if (in_escape) {
            switch (*src) {
                case 'r':
                    *dst++ = '\r';
                    break;
                case 'n':
                    *dst++ = '\n';
                    break;
                case 't':
                    *dst++ = '\t';
                    break;
                default:
                    *dst++ = *src;
            }
            in_escape = 0;
        } else {
            if (*src == '\\') {
                in_escape = 1;
            } else {
                *dst++ = *src;
            }
        }
        src++;
    }
    *dst = '\0';
}

typedef struct {
    uint8_t *encval;
    size_t enclen;
    char *name;
} e_str_t;

void fprinthex(FILE *out, uint8_t *val, size_t len) {
    size_t per_line = 16;
    for(size_t i=0; i<len; i++) {
        if (i % per_line == 0) {
            fprintf(out, "\t");
        }
        fprintf(out, "%#02x,", val[i]);
        if (i % per_line == (per_line - 1) || i == (len-1)) {
            fprintf(out, "\n");
        }
    }
}

int process_strfile(FILE *strfile, FILE *cfile, FILE *hfile) {
    char linebuf[BUF_SIZE];
    char dstbuf[BUF_SIZE];
    e_str_t evals[MAX_STR];
    int nl = 0;
    int maxlen = 0;

    // first read everything
    while (!feof(strfile)) {
        if (!fgets(linebuf, sizeof(linebuf), strfile)) {
            if (feof(strfile)) {
                break;
            }
            perror("fgets");
            return 3;
        }
        if (strlen(linebuf) == 0)
            continue;
        // todo: read "symbol linedata", process escapes, then encrypt
        int first_space = strcspn(linebuf, " \t\r\n");
        linebuf[first_space] = '\0';
        char *line_begin = &linebuf[first_space+1];
        while(isspace(*line_begin)) {
            line_begin++;
        }
        int line_len = strlen(line_begin);
        if (!line_len)
            return 4;
        char *tail = &line_begin[line_len-1];
        while(*tail && (*tail == '\r' || *tail == '\n')) {
            tail--;
            line_len--;
        }
        tail[1] = '\0';
        unescape_str(line_begin);
        int line_bytes = line_len+1;
        encrypt_str((uint8_t *)line_begin, (uint8_t *)dstbuf, line_bytes);
        if (line_bytes > maxlen)
            maxlen = line_bytes;
        evals[nl].encval = malloc(line_bytes);
        memcpy(evals[nl].encval, dstbuf, line_bytes);
        evals[nl].name = strdup(linebuf);
        evals[nl].enclen = line_bytes;
        nl++;
    }

    // now build output
    fprintf(hfile, "#pragma once\n\n");
    fprintf(hfile, "#include <stdint.h>\n#include <stddef.h>\n\ntypedef struct {\n\tconst uint8_t *val;\n\tsize_t len;\n\t} estr;\n\n");
    fprintf(hfile, "char *estr_get_static(size_t idx);\n\n");
    fprintf(hfile, "#define MAX_ESTR_LEN %d\n#define NUM_ESTR %d\n\n", maxlen, nl);
    fprintf(cfile, "#include \"strs.h\"\n\n");

    // print the literals
    for (int i=0;i<nl;i++) {
        fprintf(cfile, "static const uint8_t eval_%04x[] = {\n", i);
        fprinthex(cfile, evals[i].encval, evals[i].enclen);
        fprintf(cfile, "};\n");
    }

    // print the index and generate header
    fprintf(cfile, "const estr estrs_all[] = {\n");
    for (int i=0;i<nl;i++) {
        fprintf(cfile, "\t{.val = eval_%04x, .len=%ld},\n", i, evals[i].enclen);
        fprintf(hfile, "#define " PREFIX "%s %d\n#define " PREFIX_GET "%s estr_get_static(%d)\n", evals[i].name, i, evals[i].name, i);
    }
    fprintf(cfile, "};\n\n");
    return 0;
}

int main(int argc, char **argv) {
    int rv;
    if (argc < 4) {
        fprintf(stderr, "Usage: %s strs.txt cfile hfile\n", argv[0]);
        return 1;
    }
    const char *strfname = argv[1];
    const char *cfname = argv[2];
    const char *hfname = argv[3];
    FILE *strfile = fopen(strfname, "r");
    if (!strfile) {
        perror("fopen");
        return 2;
    }
    FILE *cfile = fopen(cfname, "w");
    if (!cfile) {
        perror("fopen");
        return 2;
    }
    FILE *hfile = fopen(hfname, "w");
    if (!hfile) {
        perror("fopen");
        return 2;
    }
    set_gkey((uint8_t *)"root", 4);
    rv = process_strfile(strfile, cfile, hfile);
    fclose(cfile);
    fclose(strfile);
    return rv;
}
