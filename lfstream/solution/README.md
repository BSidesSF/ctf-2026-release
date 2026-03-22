## `lfstream` -- a "stream cipher" based on lfsr state

This challenge uses a linear feedback shift register (LFSR) PRNG to "encrypt" a PNG. Both the name of the challenge and the name of the flag `flag.png.enc_lfsr` are meant to hint at that.

Of course, without being told the exact details of the LFSR, how exactly this encryption was done still has to be determined. The "stream" part of the name is supposed to suggest simple XOR with the LFSR. The fact that the encrypted file is a PNG is important because PNGs have a static 16 byte header which we can use to recover the raw LFSR output for the first 16 bytes:
```
$ hexdump -vC any.png | head -n 1
00000000  89 50 4e 47 0d 0a 1a 0a  00 00 00 0d 49 48 44 52  |.PNG........IHDR|
```

And our encrypted flag has:
```
$ hexdump -vC flag.png.enc_lfsr | head -n 1
00000000  8e 11 c6 e2 8c 2a de 48  40 90 62 2c eb 80 75 52  |.....*.H@.b,..uR|
```

If you XOR those two together:
```
$ hexdump -vC xor.bin | head -n 1
00000000  07 41 88 a5 81 20 c4 42  40 90 62 21 a2 c8 31 00  |.A... .B@.b!..1.|
```

We don't know the state size of the LFSR yet but one thing we can do is look at the first 128 bit in binary looking for a pattern:
```
00000111010000011000100010100101100000010010000011000100010000100100000010010000011000100010000110100010110010000011000100000000
```

Now, written in that form maybe a repeating section of approximately `1100010001` may stand out through a visual inspection. But the intended solution is slide a copy of these 128 bits past each other at different offsets looking for when most of the bits line up:
```
00000111010000011000100010100101100000010010000011000100010000100100000010010000011000100010000110100010110010000011000100000000
                                 00000111010000011000100010100101100000010010000011000100010000100100000010010000011000100010000110100010110010000011000100000000
```

This happens at an offset of 33. Since an LFSR shifts by 1 bit each call through the PRNG, this either means it's length 32 and being shifted to the right by 1, or it's length 34 and being shifted to the left by 1.

Building a tool to try out various shifts is useful. Here is length 32:
```
$ ./view_lfsr_stream.py flag.png.enc_lfsr png_header.bin 32
00000111010000011000100010100101
10000001001000001100010001000010
^     ^ ^                  ^
01000000100100000110001000100001

10100010110010000011000100000000
^     ^ ^                  ^
```

The `^` marks are where bits have flipped in the shift, indicating where the taps are. Notice the taps are consistent. Trying other periods show very inconsistent possible tap locations:
```
$ ./view_lfsr_stream.py flag.png.enc_lfsr png_header.bin 16
0000011101000001
1000100010100101
^   ^ ^^     ^ ^
1000000100100000
^^   ^ ^ ^^^  ^
1100010001000010
^    ^  ^^ ^  ^
0100000010010000
  ^   ^ ^ ^^   ^
0110001000100001
 ^    ^  ^^ ^  ^
1010001011001000
^  ^  ^^^^ ^^
0011000100000000
 ^^      ^^  ^
 ```

An alternative to this manual inspection is to build a tool that does the sliding and tap detection all at once, trying to find a period and set of taps that fully explains the first 128 bits of data:
```
$ ./find_lfsr.py flag.png.enc_lfsr png_header.bin
Recovered keystream bytes: 16
Recovered keystream bits:  128

Best length candidates (lower is better):
len mismatch lsb1 mask_support tap_mask taps
 32 0/3=0.000000            2         2/2 0x82800010 (31, 25, 23, 4)
 40 1/2=0.500000            1         1/1 0x2364861250 (37, 33, 32, 30, 29, 26, 23, 18, 17, 12, 9, 6, 4)
 24 3/4=0.750000            1         1/1   0xeaf921 (23, 22, 21, 19, 17, 15, 14, 13, 12, 11, 8, 5, 0)
 16 6/7=0.857143            3         1/3     0x8b05 (15, 11, 9, 8, 2, 0)
  8 14/15=0.933333          6         1/6       0x42 (6, 1)
 48 1/1=1.000000            0         0/0          - -
 56 1/1=1.000000            0         0/0          - -
 64 1/1=1.000000            0         0/0          - -
 ```

This finds the same length 32 with 4 taps perfect match.

Now it's just a matter of reproducing the same LFSR and decrypting:

```
$ head lfsr_crypt.py
#!/usr/bin/env python3
import argparse

# Hardcoded Galois LFSR parameters.
LFSR_BITS = 32  # Must be a multiple of 8.
SEED = 0x074188A5
# Right-shift Galois mask: if outgoing LSB is 1 after shift, state ^= TAP_MASK.
TAP_MASK = 0x82800010
```

`$ ./lfsr_crypt.py flag.png.enc_lfsr flag.png`


