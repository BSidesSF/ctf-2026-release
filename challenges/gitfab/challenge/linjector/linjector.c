#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include <sys/ptrace.h>
#include <sys/wait.h>
#include <sys/user.h>

#include "proc_maps_parser/pmparser.h"

void swap_memory(int mem, uint64_t address, uint8_t *new_value, uint8_t *old_value, size_t length) {
  if(old_value) {
    printf("Reading %ld bytes from 0x%lx...\n", length, address);
    if(pread(mem, old_value, length, address) != length) {
      fprintf(stderr, "Error reading %ld bytes from 0x%lx: %d\n", length, address, errno);
      exit(1);
    }
  }

  printf("Writing %ld bytes to 0x%lx...\n", length, address);
  if(pwrite(mem, new_value, length, address) != length) {
    fprintf(stderr, "Error writing %ld bytes to 0x%lx: %d\n", length, address, errno);
    exit(1);
  }
}

uint64_t swap_64(int mem, uint64_t address, uint64_t new_value) {
  uint64_t buffer;
  swap_memory(mem, address, (uint8_t *)&new_value, (uint8_t *)&buffer, 8);

  return buffer;
}

uint32_t swap_32(int mem, uint64_t address, uint32_t new_value) {
  uint32_t buffer;
  swap_memory(mem, address, (uint8_t *)&new_value, (uint8_t *)&buffer, 2);

  return buffer;
}

uint8_t swap_8(int mem, uint64_t address, uint8_t new_value) {
  uint8_t buffer;
  swap_memory(mem, address, (uint8_t *)&new_value, (uint8_t *)&buffer, 1);

  return buffer;
}

void print_signal(int wstatus) {
  if(WIFEXITED(wstatus))
    printf("Exited: %d\n", WEXITSTATUS(wstatus));

  if(WIFSIGNALED(wstatus))
    printf("Terminated by signal %s (%d)\n", strsignal(WTERMSIG(wstatus)), WTERMSIG(wstatus));

  if(WCOREDUMP(wstatus))
    printf("Core dumped\n");

  if(WIFSTOPPED(wstatus))
    printf("%s (%d)\n", strsignal(WSTOPSIG(wstatus)), WSTOPSIG(wstatus));

  if(WIFCONTINUED(wstatus))
    printf("Continued\n");
}

void start_debugging(int pid) {
  if(ptrace(PTRACE_ATTACH, pid, 0, 0) < 0) {
    fprintf(stderr, "Error attaching: %d\n", errno);
    exit(1);
  }

  // Wait for the attach to complete
  int status;
  waitpid(pid, &status, WSTOPPED);
  print_signal(status);
}

uint64_t find_libc(int pid) {
	procmaps_iterator maps_iter = {0};
	procmaps_error_t parser_err = PROCMAPS_SUCCESS;

	parser_err = pmparser_parse(pid, &maps_iter);
	if (parser_err) {
		fprintf(stderr, "Couldn't parse /proc/%d/maps (error=%d)\n", pid, (int)parser_err);
		exit(1);
	}

	// iterate over areas
	procmaps_struct *mem_region = NULL;
	while ((mem_region = pmparser_next(&maps_iter)) != NULL) {
    if(mem_region->offset == 0 && mem_region->map_type == PROCMAPS_MAP_FILE && !strcmp(mem_region->pathname, "/usr/lib64/libc.so.6")) {
      // Don't return the free'd variable! I know how to C
      void *result = mem_region->addr_start;
	    pmparser_free(&maps_iter);

      return (uint64_t) result;
    }
	}

	pmparser_free(&maps_iter);

  fprintf(stderr, "Couldn't locate the start of /usr/lib64/libc.so.6 in the remote process!\n");
  exit(1);
}

uint64_t find_dlsym(int remote_pid) {
  uint64_t local_libc = find_libc(-1);
  uint64_t dlsym_offset = (uint64_t) dlsym(RTLD_DEFAULT, "dlsym") - local_libc;

  return ((uint64_t) find_libc(remote_pid)) + dlsym_offset;
}

int main(int argc, char *argv[]) {
  if(argc < 3) {
    fprintf(stderr, "Usage: %s <pid> <.so file>\n", argv[0]);
    exit(1);
  }

  pid_t pid = atol(argv[1]);

  start_debugging(pid);

  // Save registers
  struct user_regs_struct regs;
  ptrace(PTRACE_GETREGS, pid, NULL, &regs);
  printf("rip = %llx\n", regs.rip);

  // Open memory
  char filename[256];
  snprintf(filename, 255, "/proc/%d/mem", pid);

  int mem = open(filename, O_RDWR|O_CLOEXEC);
  if(mem < 0) {
    fprintf(stderr, "Couldn't open memory: %d\n", errno);
    exit(1);
  }

  FILE *f = fopen("trampoline.bin", "rb");
  if(!f) {
    fprintf(stderr, "Couldn't read trampoline.bin!\n");
    exit(1);
  }
  fseek(f, 0L, SEEK_END);
  long size = ftell(f);
  rewind(f);

  uint8_t *trampoline = (uint8_t*) malloc(size);
  fread(trampoline, 1, size, f);
  fclose(f);

  *((uint64_t*)(memmem(trampoline, size, "AAAAAAAA", 8))) = find_dlsym(pid);
  memcpy(memmem(trampoline, size, "BBBBBBBBBBBBBBBB", 16), argv[2], 128);

  // Swap the current instruction with a breakpoint
  uint8_t *backup = (uint8_t*) malloc(size);

  // Replace the memory at RIP with the trampoline
  swap_memory(mem, regs.rip, trampoline, backup, size);

  // Continue the process
  ptrace(PTRACE_CONT, pid, NULL, 0);

  // Wait for the breakpoint
  int status;
  waitpid(pid, &status, WSTOPPED);
  print_signal(status);

  struct user_regs_struct regs2;
  ptrace(PTRACE_GETREGS, pid, NULL, &regs2);
  printf("rip (after) = %llx\n", regs2.rip);

  // Swap memory back
  swap_memory(mem, regs.rip, backup, NULL, size);

  // Restore the registers
  ptrace(PTRACE_SETREGS, pid, NULL, &regs);

  // Detach before exiting
  ptrace(PTRACE_DETACH, pid, 0, 0);

  printf("Done!\n");

  return 0;
}
