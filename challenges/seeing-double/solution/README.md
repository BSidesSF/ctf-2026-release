## `seeing-double` -- simple image/file interlacing trickery

This challenge combines two images into one file by interlacing their bytes. This is hinted at with the file extension `ppnngg` but is most clear when looked at with hexdump:

```
$ hexdump -vC flag.ppnngg | head -n 20
00000000  89 89 50 50 4e 4e 47 47  0d 0d 0a 0a 1a 1a 0a 0a  |..PPNNGG........|
00000010  00 00 00 00 00 00 0d 0d  49 49 48 48 44 44 52 52  |........IIHHDDRR|
00000020  00 00 00 00 04 04 00 00  00 00 00 00 06 06 00 00  |................|
00000030  08 08 02 02 00 00 00 00  00 00 67 67 e0 e0 ad ad  |..........gg....|
00000040  fd fd 00 00 23 23 68 29  a5 7c 49 49 44 44 41 41  |....##h).|IIDDAA|
00000050  54 54 78 78 da da ec ec  fd fd 69 6b ac ac 2d 35  |TTxx......ik..-5|
00000060  69 69 96 76 1d 1e 86 86  ad 3d bd 6b f7 ad f7 f7  |ii.v.....=.k....|
00000070  45 ad c4 aa 19 7d ee 39  f0 97 86 ef 1c d6 2a b7  |E....}.9......*.|
00000080  33 e9 6b 9e ea 99 aa 9e  ce 1b ee 67 ae 86 22 43  |3.k........g.."C|
00000090  d9 8a 03 a4 d9 c8 ec 50  26 22 29 6d ca c9 b4 92  |.......P&")m....|
000000a0  e6 4c 81 53 b4 4a 48 24  9a c5 4d 46 d1 8c 02 d8  |.L.S.JH$..MF....|
000000b0  69 88 d8 01 12 c3 61 41  c2 22 94 05 41 46 18 e2  |i.....aA."..AF..|
000000c0  12 20 60 f9 d8 e7 82 24  64 4e da 0c 00 28 6d 09  |. `....$dN...(m.|
000000d0  03 10 12 20 65 89 5b 8d  82 04 0c 88 10 63 92 04  |... e.[......c..|
000000e0  3c 12 50 20 03 40 64 f9  0b 61 10 25 4d b2 91 2d  |<.P .@d..a.%M..-|
000000f0  96 53 48 96 8b 61 12 4a  21 56 8a 48 73 89 b3 b4  |.SH..a.J!V.Hs...|
00000100  c7 48 6a 89 76 92 75 78  75 bf d7 0c 3c a7 64 e7  |.Hj.v.uxu...<.d.|
00000110  65 d6 e6 3d 9b 7d ee fd  74 2e ce e7 89 b6 88 f7  |e..=.}..t.......|
00000120  ef ae db aa 83 f7 7f 5d  44 97 c4 fc bd a8 27 aa  |.......]D.....'.|
00000130  b3 f3 b2 9d ba af 9b 7b  93 7a dc 66 3f 28 ee 51  |.......{.z.f?(.Q|
```

Deinterlacing the files is just a matter of storing the even bytes in one file and the odd bytes in another. This can be done particularly compactly in python with the "step" argument to the `:` slice operator:

```
def deinterlace_bytes(data: bytes) -> tuple[bytes, bytes]:
    file_a = data[0::2]
    file_b = data[1::2]
    return file_a, file_b
```

See `deinterlace_bytes.py` for a full implementation.

Once the bytes are deinterlaced, the resuting image files have an additional trick: they've had their lines interlaced too. Here is the cropped center of one of them showing this line interlacing:

![interlaced center](interlace_crop.png)


The provided `deinterlace_lines.py` scrip will can take the two interlaced images and separate them into their originals. (Note this is just a link to the `interlace_lines.py` script because interlacing is an involution.)

Once the lines are deinterlaced, both images have a copy of the flag in them, but the flag is easier to see in the "white hole" image. Here shown cropped to the flag:

![flag in white hole crop](flag_crop.png)
