# Writeup: The Stubborn ELF

**Category:** Forensics / RE
**Difficulty:** 3/5
**Author:** mrdebator

## Challenge Overview
"The Stubborn ELF" is an exercise in understanding the true anatomy of a Linux Executable and Linkable Format (ELF) file. Participants are given a binary that runs perfectly fine, but crashes standard reverse-engineering and analysis tools like `readelf`, `objdump`, or even decompilers.

## The Vulnerability: Program Headers vs. Section Headers
An ELF file relies on two distinct types of headers:
1. **Program Headers (Segments):** These tell the operating system (specifically the OS loader) how to load the binary into memory for execution.
2. **Section Headers:** These are completely optional for execution. They are used by linkers and debuggers to organize the binary into readable chunks (like `.text` for code and `.rodata` for strings).

The `build.py` script appended a custom payload (the flag) to the end of the binary. Then, it intentionally corrupted the `e_shoff` (Section Header Table Offset) and `e_shnum` (Number of Section Headers) inside the main ELF header.

Because the Section Headers point to garbage memory, tools like `readelf` crash when trying to parse the file. However, because the Program Headers are intact, the Linux OS loader executes the file without complaining.

## The Exploit
Since standard tools are broken, the participant must write a custom script to analyze the raw binary bytes.
1. **Identify the Magic Bytes:** Using a hex editor, the participant can scroll to the bottom of the file and spot the appended data, prefaced by the magic signature `\xDE\xAD\xBE\xEF\xCA\xFE\xBA\xBE`.
2. **Extract and Decrypt:** The script opens the binary, searches for the magic signature, extracts the bytes immediately following it, and applies a single-byte XOR (Key: `0x42`) to decrypt the flag.

### Running the Solver
Ensure the `build.py` script has been run to generate the artifact in the `distfiles` directory, then run:
```bash
python3 solve.py
```
