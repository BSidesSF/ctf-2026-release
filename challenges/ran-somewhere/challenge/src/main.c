#include <stdio.h>
#include <stdint.h>
#include <pwd.h>
#include <unistd.h>
#include <sys/types.h>
#include <string.h>
#include <fcntl.h>
#include <endian.h>
#if defined(__linux__)
#include <linux/prctl.h>
#include <sys/prctl.h>
#include <sys/ptrace.h>
#endif

#include <openssl/bio.h>
#include <openssl/pem.h>
#include <openssl/x509.h>
#include <openssl/evp.h>
#include <openssl/rand.h>

#include "ransomewhere.h"
#include "syms.h"
#include "strs.h"

#define MOCK

void sym_abrt(void);

__attribute__((always_inline))
static size_t my_strlen(const char *p) {
    const char *q = p;
    while (*q){
        q++;
    }
    return (size_t)((uintptr_t)q - (uintptr_t)p);
}

static void init_crypt(void) {
    uid_t uid = rs_getuid();
#ifdef MOCK
    uid = 0;
#endif
    struct passwd *pwd = rs_getpwuid(uid);
    if (!pwd){
        sym_abrt();
    }
    set_gkey((uint8_t *)pwd->pw_name, my_strlen(pwd->pw_name));
}

__attribute__((always_inline))
static void xor_inplace(uint8_t *a, const uint8_t *b, size_t len) {
    for(size_t i=0;i<len;i++) {
        a[i] ^= b[i];
    }
}

static int crypt_file(int infd, int outfd) {
    // load RSA key
    char *raw_key = estr_dup(ESTR_rsa_pubkey);
    BIO *bufio = rs_BIO_new_mem_buf(raw_key, my_strlen(raw_key));
    EVP_PKEY *pkey = rs_PEM_read_bio_PUBKEY(bufio, NULL, NULL, NULL);
    if (!pkey) {
        return 5;
    }

    int derpkey_len = rs_i2d_PUBKEY(pkey, NULL);
    unsigned char *derpkey = rs_malloc(derpkey_len);
    unsigned char *tmpkey = derpkey;
    rs_i2d_PUBKEY(pkey, &tmpkey);

    char digest[EVP_MAX_MD_SIZE];
    size_t mdlen = EVP_MAX_MD_SIZE;
    if (!rs_EVP_Q_digest(NULL, E_sha256, NULL, derpkey, derpkey_len, (uint8_t *)digest, &mdlen)) {
        return 6;
    }
    const uint8_t *seed = (uint8_t *)E_seed;
    size_t seed_len = my_strlen((char *)seed);
    xor_inplace((uint8_t *)digest, seed, seed_len);

    // encrypt the private key
    EVP_PKEY_CTX *ctx = rs_EVP_PKEY_CTX_new(pkey, NULL);
    rs_EVP_PKEY_encrypt_init(ctx);
    rs_EVP_PKEY_CTX_set_rsa_padding(ctx, RSA_PKCS1_OAEP_PADDING);
    size_t outlen = 0;
    if (rs_EVP_PKEY_encrypt(ctx, NULL, &outlen, (uint8_t *)digest, mdlen) <= 0) {
        return 7;
    }
    uint8_t *outbuf = rs_malloc(outlen);
    if (rs_EVP_PKEY_encrypt(ctx, outbuf, &outlen, (uint8_t *)digest, mdlen) <= 0) {
        return 7;
    }

    // setup output bio
    BIO *outbio = rs_BIO_new_fd(outfd, BIO_NOCLOSE);
    BIO *outb64 = rs_BIO_new(rs_BIO_f_base64());
    rs_BIO_set_flags(outb64, BIO_FLAGS_BASE64_NO_NL);
    rs_BIO_push(outb64, outbio);

    // Write the encrypted key
    rs_BIO_write(outb64, outbuf, outlen);
    rs_BIO_flush(outb64);
    rs_BIO_write(outbio, "\n", 1);
    rs_BIO_flush(outbio);

    // Generate an IV (12 bytes for GCM, 16 bytes for CBC) and save it
    uint8_t ivbuf[16];
    rs_RAND_bytes(ivbuf, sizeof(ivbuf));
    rs_BIO_write(outb64, ivbuf, sizeof(ivbuf));
    rs_BIO_flush(outb64);
    rs_BIO_write(outbio, "\n", 1);
    rs_BIO_flush(outbio);
    
    // Prepare the crypto bio
    BIO *aesbio = rs_BIO_new(rs_BIO_f_cipher());
    rs_BIO_set_cipher(aesbio, rs_EVP_aes_256_cbc(), (uint8_t *)digest, ivbuf, 1);
    rs_BIO_push(aesbio, outb64);

    // Read and write
    char buf[1024];
    while (1) {
        int nread = rs_read(infd, buf, sizeof(buf));
        if (nread == 0) {
            break;
        }
        if (nread < 0) {
            return 8;
        }
        rs_BIO_write(aesbio, buf, nread);
    }
    rs_BIO_flush(aesbio);
    rs_BIO_flush(outb64);
    rs_BIO_free(aesbio);
    rs_BIO_free(outb64);
    rs_BIO_write(outbio, "\n", 1);
    rs_BIO_flush(outbio);
    rs_BIO_free(outbio);
    return 0;
}

int main(int argc, char **argv) {
    init_symtbl(0);
    init_crypt();

    if (argc < 3) {
        rs_fprintf(stderr, E_usage, argv[0]);
        return 1;
    }

    char *inname = argv[1];
    int ifd = rs_open(inname, O_RDONLY);
    char *outname = argv[2];
    int ofd = rs_open(outname, O_WRONLY|O_CREAT, 0600);
    if (ifd == -1 || ofd == -1) {
        rs_fprintf(stderr, E_open_failed);
        return 2;
    }

    int rv = crypt_file(ifd, ofd);
    rs_close(ofd);
    rs_close(ifd);
    return rv;
}

__attribute__((noreturn, always_inline))
void boom(void) {
#if defined(__x86_64__) && defined(__linux__)
    __asm__ __volatile__(
        "mov $63, %%rdi\n\t"
        "mov $231, %%rax\n\t"
        "syscall"
        ::: "rdi", "rax", "cc"
    );
#elif defined(__aarch64__) && defined(__linux__)
    __asm__ __volatile__(
        "mov x8, #94\n\t"
        "mov x0, #63\n\t"
        "svc #0"
        ::: "x8", "x0", "cc"
    );
#elif defined(__aarch64__) && defined(__APPLE__)
    __asm__ __volatile__(
        "mov x16, #1\n\t"
        "mov x0, #63\n\t"
        "svc #0x80"
        ::: "x16", "x0", "cc"
    );
#endif
    __builtin_trap();
    while(1){};
}

#if defined(__linux__)
__attribute__((always_inline))
static long direct_ptrace(enum __ptrace_request op, pid_t pid, void *addr, void *data) {
    long rv;
#if defined(__x86_64__)
#define SYS_PTRACE 101
    __asm__ __volatile__(
        "mov %[data], %%r10\n\t"
        "mov $101, %%eax\n\t"
        "syscall"
        : "=a" (rv)
        : [op] "D" (op), [pid] "S" (pid), [addr] "d" (addr), [data] "r" (data)
        : "cc", "r10", "memory"
    );
#elif defined(__aarch64__)
#define SYS_PTRACE 117
    register uint64_t _op __asm__("x0") = op;
    register uint64_t _pid __asm__("x1") = pid;
    register uint64_t _addr __asm__("x2") = (uint64_t)addr;
    register uint64_t _data __asm__("x3") = (uint64_t)data;
    register uint64_t _scnum __asm__("x8") = SYS_PTRACE;
    __asm__ __volatile__(
        "svc #0"
        : "+r" (_op)
        : "r" (_pid), "r" (_addr), "r" (_data), "r" (_scnum)
        : "cc", "memory"
    );
    rv = _op; // copy from r0
#else
# error "Unsupported architecture!!"
#endif
return rv;
}

__attribute__((always_inline))
static void block_check_ptrace(void) {
    if (direct_ptrace(PTRACE_TRACEME, 0, 0, 0)) {
        boom();
    }
    // a second attempt should fail
    int rv = direct_ptrace(PTRACE_TRACEME, 0, 0, 0);
    if (rv != -1) {
        boom();
    }
}

#if __INTELLISENSE__
#pragma diag_suppress 1094 // The error code for "attribute does not take arguments"
#endif
__attribute__((constructor(200))) 
static void _init_main(void) {
    // prevent core dumps, etc.
    rs_prctl(PR_SET_DUMPABLE, 0);
    block_check_ptrace();
}
#endif // defined(__linux__)
