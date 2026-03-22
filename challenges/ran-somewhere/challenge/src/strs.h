#pragma once

#include <stdint.h>
#include <stddef.h>

typedef struct {
	const uint8_t *val;
	size_t len;
	} estr;

char *estr_get_static(size_t idx);

#define MAX_ESTR_LEN 461
#define NUM_ESTR 6

#define ESTR_hello_world 0
#define E_hello_world estr_get_static(0)
#define ESTR_rsa_pubkey 1
#define E_rsa_pubkey estr_get_static(1)
#define ESTR_sha256 2
#define E_sha256 estr_get_static(2)
#define ESTR_seed 3
#define E_seed estr_get_static(3)
#define ESTR_usage 4
#define E_usage estr_get_static(4)
#define ESTR_open_failed 5
#define E_open_failed estr_get_static(5)
