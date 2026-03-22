#include <stdio.h>
#include <string.h>
#include <ctype.h>
#include <stdlib.h>

#include "rapidhash.h"

#define MAX_SYMBOLS 256

#define BUF_SIZE 2048

#define WRAPPER_PREFIX  "rs_"
#define SYM_GET         "sym_get"

int is_idchar(int c) {
    return isalnum(c) || (c == '_');
}

int extract_line(char *line, char **symname, char **prototype) {
    static char buf[BUF_SIZE];
    // find first parenthesis (index of '(')
    int paren_offset = strcspn(line, "(");
    int token_end = paren_offset - 1;
    while(token_end >= 0 && isspace(line[token_end])) {
        token_end--;
    }
    // token_end should now be the index of the last character in the name
    int token_start = token_end;
    while(token_start >= 0 && is_idchar(line[token_start])) {
        token_start--;
    }
    token_start++;
    // token_start should now be the index of the first char in the token
    int token_len = token_end-token_start+1;
    if (token_len < 0)
        return 1;
    memcpy(buf, &line[token_start], token_len);
    buf[token_len] = '\0';

    *symname = buf;
    char *poff = &buf[token_len+1];
    *prototype = poff;
    memcpy(poff, line, token_start);
    poff += token_start;
    const char *ptrflag = " (*)";
    memcpy(poff, ptrflag, strlen(ptrflag));
    poff += strlen(ptrflag);
    int tail_len = strlen(line) - paren_offset;
    memcpy(poff, &line[paren_offset], tail_len);
    poff[tail_len] = '\0';

    return 0;
}

#define NBITS_MIN 6
#define NBITS_MAX 12
#define MAX_COLL_PCT 30

int bucket_bits(const uint64_t *symbols, const int nsyms) {
    int nbits = (sizeof(nsyms)*8) - __builtin_clz(nsyms);
    if (nbits < NBITS_MIN) {
        nbits = NBITS_MIN;
    }
    do {
        if (nbits >= NBITS_MAX) {
            return nbits;
        }
        int nbuckets = (1<<nbits);
        int mask = nbuckets - 1;
        uint8_t *filter = calloc(nbuckets/8, sizeof(uint8_t));
        int collisions = 0;
        for (int i=0; i<nsyms; i++) {
            int bucket = symbols[i] & mask;
            int bucket_h = bucket >> 3;
            int bucket_l = (1 << (bucket & 0x7));
            if (filter[bucket_h] & bucket_l) {
                collisions++;
            } else {
                filter[bucket_h] |= bucket_l;
            }
        }
        free(filter);
        int coll_pct = (collisions * 100)/nsyms;
        if (coll_pct < MAX_COLL_PCT) {
            break;
        }
        nbits++;
    } while(1);
    return nbits;
}

int process_files(FILE *symfile, FILE *hdrfile) {
    uint64_t symbols[MAX_SYMBOLS];
    int symnum = 0;
    char linebuf[BUF_SIZE];
    while (!feof(symfile)) {
        if (!fgets(linebuf, sizeof(linebuf), symfile)) {
            if (feof(symfile)) {
                break;
            }
            perror("fgets");
            return 3;
        }
        int linelen = strcspn(linebuf, "\r\n");
        if (linebuf[linelen]) {
            linelen--;
            linebuf[linelen] = '\0';
        }
        char *symname = NULL;
        char *prototype = NULL;
        int rv = extract_line(linebuf, &symname, &prototype);
        if (rv)
            return rv;
        uint64_t hashed_name = rapidhash(symname, strlen(symname));
        symbols[symnum++] = hashed_name;
        fprintf(hdrfile, "#define HASH_%s %#016lx\n", symname, hashed_name);
        fprintf(hdrfile, "#define %s%s ((%s)%s(%#016lx))\n", WRAPPER_PREFIX, symname, prototype, SYM_GET, hashed_name);
    }
    fprintf(hdrfile, "\n\n#ifdef DECLARE_SYMS\n  const uint64_t find_hashes[] = {\n");
    for (int i=0; i<symnum; i++) {
        fprintf(hdrfile, "\t%#016lx,\n", symbols[i]);
    }
    int bbits = bucket_bits(symbols, symnum);
    fprintf(hdrfile, "};\n#define BUCKET_BITS %d\n#define NUM_SYMS %d\n#endif\n", bbits, symnum);
    return 0;
}

typedef struct {
    char *line;
    char *symname;
    char *prototype;
} extract_line_tc;

int selftest(void) {
    extract_line_tc cases[] = {
        {
            .line = "int foo();",
            .symname = "foo",
            .prototype = "int  (*)();",
        },
        {
            .line = "char *bar (char *a, int b);",
            .symname = "bar",
            .prototype = "char * (*)(char *a, int b);",
        }
    };
    for (size_t i=0; i<sizeof(cases)/sizeof(cases[0]); i++) {
        extract_line_tc tc = cases[i];
        char *symname;
        char *prototype;
        extract_line(tc.line, &symname, &prototype);
        if (strcmp(symname, tc.symname)) {
            fprintf(stderr, "%s != %s\n", symname, tc.symname);
            return 1;
        }
        if (strcmp(prototype, tc.prototype)) {
            fprintf(stderr, "%s != %s\n", prototype, tc.prototype);
            return 1;
        }
    }
    return 0;
}

int main(int argc, char **argv) {
    int rv;
    if ((rv = selftest()) != 0) {
        return rv;
    }
    if (argc < 3) {
        fprintf(stderr, "Usage: %s syms.txt headerfile\n", argv[0]);
        return 1;
    }
    const char *symfname = argv[1];
    const char *hdrfname = argv[2];
    FILE *symfile = fopen(symfname, "r");
    if (!symfile) {
        perror("fopen");
        return 2;
    }
    FILE *hdrfile = fopen(hdrfname, "w");
    if (!hdrfile) {
        perror("fopen");
        return 2;
    }
    rv = process_files(symfile, hdrfile);
    fclose(hdrfile);
    fclose(symfile);
    return rv;
}
