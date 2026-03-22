from pwnlib import elf
import os
import sys
import math

def round_pg_down(n):
    return math.floor(n/4096) * 4096
def round_pg_up(n):
    return math.ceil(n/4096) * 4096

elfpath = sys.argv[1]
patchname = f'{elfpath}.patched'
shellcode = open(sys.argv[2], 'rb').read()

binary = elf.ELF(elfpath)
bindata = bytearray(binary.data)
entry = binary.entrypoint
phoff = binary['e_phoff']
phsize = binary['e_phentsize']
for i in range(binary.num_segments()):
    seg = binary.get_segment(i)
    if seg['p_vaddr'] <= entry and entry < (seg['p_vaddr'] + seg['p_filesz']):
        code_seg_n = i
        code_seg = seg
        break
else:
    print('No code segment found')
    sys.exit(1)

print(seg.header)
hdr_start = phoff + i * phsize
hdr_bytes = binary.structs.Elf_Phdr.build(seg.header)
if bindata[hdr_start:hdr_start+len(hdr_bytes)] != hdr_bytes:
    print('Header offset wrong?!')
    sys.exit(2)
#print(binary.structs.Elf_Phdr.build(seg.header))

# pad the file out to a page length
end_pad_len = 4096 - (len(bindata) % 4096)
end_pad = b'A' * end_pad_len
bindata += end_pad
orig_len_padded = len(bindata)

# now pad out until the entrypoint
start_pad_len = entry % 4096
start_pad = b'\x90' * start_pad_len
bindata += start_pad
sc_paddr = len(bindata)
bindata += shellcode

# finally round out to a whole number of pages
end_pad_len = 4096 - (len(bindata) % 4096)
end_pad = b'C' * end_pad_len
bindata += end_pad

# Path A: shift load virtual address and increase p_filesz to include tail
# only possible when filesz < round_pg_down(entrypoint)
if orig_len_padded <= round_pg_down(entry):
    # TODO
    pass

# Path B: shift physical addr and adjust p_filesz
else:
    new_header = seg.header.copy()
    new_header['p_offset'] = orig_len_padded
    new_header['p_filesz'] = len(bindata) - orig_len_padded
    new_header['p_memsz'] = new_header['p_filesz']
    new_header['p_vaddr'] = round_pg_down(entry)
    new_header['p_paddr'] = round_pg_down(entry)
    print(new_header)
    bindata[hdr_start:hdr_start+len(hdr_bytes)] = binary.structs.Elf_Phdr.build(new_header)

with open(patchname, 'wb') as fp:
    fp.write(bindata)
os.chmod(patchname, 0o755)