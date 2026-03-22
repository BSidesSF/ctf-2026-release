#define _GNU_SOURCE
#include <dlfcn.h>
#include <link.h>
#include <elf.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <malloc.h>
#include <stdatomic.h>

#define DECLARE_SYMS 1
#include "syms.h"
#include "rapidhash.h"

#ifndef BUCKET_BITS
#define BUCKET_BITS 8
#endif

#ifndef BUCKETS
#define BUCKETS (1 << BUCKET_BITS)
#endif

#ifndef BUCKET_MASK
#define BUCKET_MASK (BUCKETS-1)
#endif

//#define DEBUG_SYMS

__attribute__((noreturn))
void sym_abrt(void) {
#if defined(__x86_64__)
    asm("hlt");
#elif defined(__aarch64__)
    asm("brk #0");
#endif
    while(1) {};
}

typedef struct {
    uint64_t h;
    uintptr_t ptr;
} sym_entry;

static sym_entry sym_hash_tbl[BUCKETS] = {0};

static void sym_insert(uint64_t h, uintptr_t ptr) {
    int start = (int)(h & BUCKET_MASK);
    int cur = start;
    do {
        if (sym_hash_tbl[cur].ptr == 0) {
            sym_hash_tbl[cur].h = h;
            sym_hash_tbl[cur].ptr = ptr;
            return;
        }
        cur = (cur + 1) & BUCKET_MASK;
    } while(cur != start);
    sym_abrt();
}

__attribute__((always_inline))
uintptr_t sym_get(uint64_t h) {
    int start = (int)(h & BUCKET_MASK);
    int cur = start;
    do {
        if (sym_hash_tbl[cur].h == h) {
            return sym_hash_tbl[cur].ptr;
        }
        cur = (cur + 1) & BUCKET_MASK;
    } while(cur != start);
    return (uintptr_t)&sym_abrt;  
}

/* lookup routines */
__attribute__((unused))
static const char *sym_type_str(unsigned t) {
    switch (t) {
        case STT_NOTYPE:  return "NOTYPE";
        case STT_OBJECT:  return "OBJECT";
        case STT_FUNC:    return "FUNC";
        case STT_SECTION: return "SECTION";
        case STT_FILE:    return "FILE";
        case STT_COMMON:  return "COMMON";
        case STT_TLS:     return "TLS";
#ifdef STT_GNU_IFUNC
        case STT_GNU_IFUNC: return "IFUNC";
#endif
        default: return "TYPE?";
    }
}

struct dyninfo {
    ElfW(Sym)  *symtab;
    const char *strtab;
    uint32_t   *sysv_hash;   // DT_HASH
    uint32_t   *gnu_hash;    // DT_GNU_HASH
    ElfW(Addr)  base;        // lm->l_addr (load bias)
};

/* Parse lm->l_ld dynamic array to locate tables. */
static int collect_dyninfo(struct link_map *lm, struct dyninfo *out) {
    memset(out, 0, sizeof(*out));
    out->base = (ElfW(Addr))lm->l_addr;

    for (ElfW(Dyn) *d = lm->l_ld; d && d->d_tag != DT_NULL; d++) {
        switch (d->d_tag) {
            case DT_SYMTAB:
                out->symtab = (ElfW(Sym) *)d->d_un.d_ptr;
                break;
            case DT_STRTAB:
                out->strtab = (const char *)d->d_un.d_ptr;
                break;
            case DT_HASH:
                out->sysv_hash = (uint32_t *)d->d_un.d_ptr;
                break;
            case DT_GNU_HASH:
                out->gnu_hash = (uint32_t *)d->d_un.d_ptr;
                break;
            default:
                break;
        }
    }

    if (!out->symtab || !out->strtab) {
        return -1;
    }
    if (!out->sysv_hash && !out->gnu_hash) {
        // Some objects might omit both (uncommon). Then counting symbols becomes harder
        // without reading from disk.
        return -2;
    }
    return 0;
}

/*
  DT_HASH (SysV) format begins:
    nbucket, nchain, buckets[nbucket], chains[nchain]
  Symbol count is nchain.
*/
__attribute__((always_inline))
static size_t count_syms_sysv(uint32_t *sysv_hash) {
    if (!sysv_hash) return 0;
    uint32_t nchain = sysv_hash[1];
    return (size_t)nchain;
}

/*
  DT_GNU_HASH format:
    nbuckets, symoffset, bloom_size, bloom_shift,
    bloom[bloom_size], buckets[nbuckets], chain[]
  We compute an upper bound for symbol indices referenced by buckets/chains.
  Result: (max_sym_index + 1), at least symoffset.
*/
static size_t count_syms_gnu(uint32_t *gnu_hash) {
    if (!gnu_hash) return 0;

    uint32_t nbuckets    = gnu_hash[0];
    uint32_t symoffset   = gnu_hash[1];
    uint32_t bloom_size  = gnu_hash[2];
    // uint32_t bloom_shift = gnu_hash[3];

    // Pointers into the table
    ElfW(Addr) *bloom  = (ElfW(Addr) *)(gnu_hash + 4);
    uint32_t   *buckets= (uint32_t *)(bloom + bloom_size);
    uint32_t   *chain  = buckets + nbuckets;

    uint32_t max_sym = 0;

    // For each bucket, walk the chain starting at buckets[i].
    for (uint32_t b = 0; b < nbuckets; b++) {
        uint32_t si = buckets[b];
        if (si == 0) continue;
        if (si < symoffset) continue; // should not happen, but be defensive

        // chain index = si - symoffset
        uint32_t ci = si - symoffset;

        while (1) {
            uint32_t h = chain[ci];
            // LSB==1 marks end of chain for this bucket
            if (si > max_sym) max_sym = si;
            if (h & 1u) break;
            si++;
            ci++;
        }
    }

    // At minimum, the table covers [0..symoffset-1] too.
    uint32_t n = (max_sym >= symoffset) ? (max_sym + 1) : symoffset;
    return (size_t)n;
}

__attribute__((always_inline))
static size_t count_dynsyms(const struct dyninfo *di) {
    // Prefer SysV if present (it gives an exact count directly).
    if (di->sysv_hash) return count_syms_sysv(di->sysv_hash);
    return count_syms_gnu(di->gnu_hash);
}

#ifdef DEBUG_SYMS
uint8_t *have_syms;
#endif

__attribute__((always_inline))
static int is_needed(uint64_t hval) {
    for (int i=0; i<NUM_SYMS; i++) {
        if (find_hashes[i] == hval) {
#ifdef DEBUG_SYMS
            have_syms[i] = 1;
#endif
            return 1;
        }
    }
    return 0;
}

static void enumerate_dynsyms(struct link_map *lm) {
    struct dyninfo di;
    int rc = collect_dyninfo(lm, &di);
    if (rc == -1) {
        fprintf(stderr, "Could not locate DT_SYMTAB/DT_STRTAB for: %s\n",
                lm->l_name && lm->l_name[0] ? lm->l_name : "(unnamed)");
        return;
    }
    if (rc == -2) {
        fprintf(stderr, "No DT_HASH or DT_GNU_HASH for: %s (can't count dynsyms reliably)\n",
                lm->l_name && lm->l_name[0] ? lm->l_name : "(unnamed)");
        return;
    }

    size_t nsyms = count_dynsyms(&di);

#ifdef DEBUG_SYMS
    const char *soname = (lm->l_name && lm->l_name[0]) ? lm->l_name : "(main program?)";
    printf("DSO: %s\n", soname);
    printf("  base (l_addr): 0x%" PRIxPTR "\n", (uintptr_t)di.base);
    printf("  symtab: %p  strtab: %p\n", (void*)di.symtab, (void*)di.strtab);
    printf("  using: %s  nsyms: %zu\n\n",
           di.sysv_hash ? "DT_HASH" : "DT_GNU_HASH", nsyms);
#endif

    for (size_t i = 0; i < nsyms; i++) {
        ElfW(Sym) *s = &di.symtab[i];

        // Name lookup
        const char *name = di.strtab + s->st_name;
        if (!name || !name[0]) continue;

        unsigned type = ELF64_ST_TYPE(s->st_info);

        // Skip section/file symbols
        if (type == STT_SECTION || type == STT_FILE) continue;

        // Runtime address: base + st_value for defined symbols in ET_DYN.
        uintptr_t runtime_addr = 0;
        if (s->st_shndx != SHN_UNDEF) {
            runtime_addr = (uintptr_t)(di.base + (ElfW(Addr))s->st_value);
        }

#ifdef DEBUG_SYMS
        printf("%6zu  %-40s  %-6s value=0x%08" PRIxPTR "  rt=0x%08" PRIxPTR "  size=%" PRIuPTR "\n",
               i,
               name,
               sym_type_str(type),
               (uintptr_t)s->st_value,
               runtime_addr,
               (uintptr_t)s->st_size);
#endif

        if (runtime_addr == 0 || type != STT_FUNC) {
            continue;
        }
        uint64_t hashedname = rapidhash(name, strlen(name));
        if (!is_needed(hashedname)) {
            continue;
        }
        sym_insert(hashedname, runtime_addr);
    }
}

__attribute__((always_inline))
static struct link_map *link_map_from_handle(void *h) {
    struct link_map *lm = NULL;
    if (dlinfo(h, RTLD_DI_LINKMAP, &lm) != 0) {
        fprintf(stderr, "dlinfo(RTLD_DI_LINKMAP): %s\n", dlerror());
        return NULL;
    }
    return lm;
}

static void add_symtbl_by_name(const char *name) {
    void *h = dlopen(name, RTLD_NOW|RTLD_NODELETE);
    if (!h) {
        sym_abrt();
    }
    struct link_map *lm = link_map_from_handle(h);
    enumerate_dynsyms(lm);
}

// 0 = uninit, 1 = in progress, 2 = finished
static atomic_int symtbl_state = 0;

__attribute__((always_inline))
static inline void cpu_relax(void) {
#if defined(__x86_64__) || defined(__i386__)
    __asm__ __volatile__("pause" ::: "memory");
#elif defined(__aarch64__) || defined(__arm__)
    __asm__ __volatile__("yield" ::: "memory");
#endif
}

/* Safe to call more than once */
__attribute__((always_inline))
static void init_symtbl_impl(void) {
    int state_expected = 0;
    if (atomic_compare_exchange_strong(&symtbl_state, &state_expected, 1)) {
#ifdef DEBUG_SYMS
        have_syms = calloc(NUM_SYMS, sizeof(uint8_t));
#endif
        add_symtbl_by_name("libc.so.6");
        add_symtbl_by_name("libcrypto.so.3");
        atomic_store(&symtbl_state, 2);
    } else {
        while (atomic_load(&symtbl_state) != 2) { cpu_relax(); }
    }
}

void init_symtbl(__attribute__((unused)) int early) {
    init_symtbl_impl();
#ifdef DEBUG_SYMS
    if (!early) {
        for(int i=0; i<NUM_SYMS;i++) {
            if (have_syms[i])
                continue;
            printf("Missing symbol %016lx!\n", find_hashes[i]);
        }
    }
#endif
}

#if __INTELLISENSE__
#pragma diag_suppress 1094 // The error code for "attribute does not take arguments"
#endif
__attribute__((constructor(1)))
void __early_init_symtbl(void) {
    init_symtbl(1);
}
