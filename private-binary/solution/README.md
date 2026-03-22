# Writeup: Private Binary

**Category:** Reverse Engineering / Crypto
**Difficulty:** 4/5
**Author:** mrdebator

## Challenge Overview

"Private Binary" is an advanced reverse engineering challenge inspired by the concept of creating custom executable formats inside the Linux kernel. Participants are provided with a compiled Linux Kernel Module (`loader.ko`) and a fully encrypted, metadata-less binary payload (`flag.enc`).

Because `flag.enc` is completely flat and lacks an ELF header, standard tools like `readelf`, `objdump`, or even decompilers will fail to analyze it directly. Participants must reverse-engineer the kernel module to understand how the operating system decrypts and executes the file.

## The Vulnerability / Intended Path

### Stage 1: Reversing the Kernel Module
When the participant opens `loader.ko` in a decompiler (like Ghidra or IDA Pro), they should analyze the module initialization routines. They will see a call to `register_binfmt` (or `insert_binfmt` in newer kernels), which passes a `linux_binfmt` structure containing a callback function pointer.

Analyzing the callback function (`load_encfile_binary`) reveals the following behavior:
1.  **Memory Mapping:** The module maps the file into the user process's memory space at a fixed address (`0x10000`) using `vm_mmap`.
2.  **In-Place Decryption:** Immediately following the memory map, there is a very distinct cryptographic loop utilizing `get_user` and `put_user` to manipulate the newly mapped memory. Recognizing the Key-Scheduling Algorithm (KSA) and Pseudo-Random Generation Algorithm (PRGA) loops identifies this as RC4.
3.  **Key Extraction:** The RC4 key is hardcoded in the C code and clearly visible in the decompiled output: `BSIDES_SF_2026`.

### Stage 2: Decrypting the Payload
Armed with the RC4 key, the participant writes a script to decrypt `flag.enc`.

### Stage 3: Raw Machine Code Analysis
Even after decryption, the file is not an ELF binary. It is a completely flat sequence of raw machine code, similar to an MS-DOS `.com` file. Since there is no metadata to separate the `.text` (code) and `.data` (strings) sections, the flag is embedded directly within the executable instructions.

The participant can simply run the `strings` command on the decrypted file, or use a disassembler (`ndisasm -b 64 flag.decrypted`) to view the raw assembly instructions calling the `sys_write` and `sys_exit` syscalls, revealing the flag string.

## Running the Solver
Ensure that `flag.enc` has been generated in the `distfiles` directory, then run:
```bash
python3 solve.py
```
