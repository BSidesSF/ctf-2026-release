## `image-progress` -- a Progressive JPEG XL using the group ordering feature to store the flag

This challenge uses a feature of progressive JPEG XLs where the large blocks (256x256 pixel "groups") can be store in order in a file such that the most important portions of the image load first. Google has a blog post [Using Saliency in progressive JPEG XL images](https://opensource.googleblog.com/2021/09/using-saliency-in-progressive-jpeg-xl-images.html) that describes this.

The flag image is a 4096x4096 image which is enough room to store 256 separate 256x256 groups. The printable ASCII character corresponding to each group is in the image data.

`libjxl` was modified to accept a custom group order (see `order_enc.diff`). The order was set to store the blocks corresponding to CTF{... first.

In principle, with a progressive decoder and intentionally slowing down the decode process, it would be possible to see the flag spelled out as the image groups are loaded during the AC pass of the progressive decode. I'm not aware of any progressive decoders for JPEG XL yet so I don't think this is a real option currently.

To solve, use the supplied `order_dec.diff` patch against `libjxl` which modifies `djxl` to print the group ordering:

```
$ ./libjxl/build/tools/djxl --output_format=PNG --print_group_order flag.jxl - > /dev/null
JPEG XL decoder v0.12.0 8ce9537c [_AVX2_,SSE4,SSE2] {GNU 15.2.1}
group_order: stream_order toc_entries=1 num_groups=1 num_passes=1
group_order: toc=0 DC_GLOBAL
group_order: stream_order toc_entries=7 num_groups=4 num_passes=1
group_order: toc=0 DC_GLOBAL
group_order: toc=1 DC_GROUP=0
group_order: toc=2 AC_GLOBAL
group_order: toc=3 AC_PASS=0 AC_GROUP=0 AC_GROUP_CHAR=
group_order: toc=4 AC_PASS=0 AC_GROUP=1 AC_GROUP_CHAR=
group_order: toc=5 AC_PASS=0 AC_GROUP=2 AC_GROUP_CHAR=
group_order: toc=6 AC_PASS=0 AC_GROUP=3 AC_GROUP_CHAR=
group_order: stream_order toc_entries=262 num_groups=256 num_passes=1
group_order: toc=0 DC_GLOBAL
group_order: toc=1 DC_GROUP=0
group_order: toc=2 DC_GROUP=1
group_order: toc=3 DC_GROUP=2
group_order: toc=4 DC_GROUP=3
group_order: toc=5 AC_GLOBAL
group_order: toc=6 AC_PASS=0 AC_GROUP=67 AC_GROUP_CHAR=C
group_order: toc=7 AC_PASS=0 AC_GROUP=84 AC_GROUP_CHAR=T
group_order: toc=8 AC_PASS=0 AC_GROUP=70 AC_GROUP_CHAR=F
group_order: toc=9 AC_PASS=0 AC_GROUP=123 AC_GROUP_CHAR={
group_order: toc=10 AC_PASS=0 AC_GROUP=109 AC_GROUP_CHAR=m
group_order: toc=11 AC_PASS=0 AC_GROUP=97 AC_GROUP_CHAR=a
group_order: toc=12 AC_PASS=0 AC_GROUP=116 AC_GROUP_CHAR=t
group_order: toc=13 AC_PASS=0 AC_GROUP=114 AC_GROUP_CHAR=r
group_order: toc=14 AC_PASS=0 AC_GROUP=105 AC_GROUP_CHAR=i
group_order: toc=15 AC_PASS=0 AC_GROUP=120 AC_GROUP_CHAR=x
group_order: toc=16 AC_PASS=0 AC_GROUP=98 AC_GROUP_CHAR=b
group_order: toc=17 AC_PASS=0 AC_GROUP=108 AC_GROUP_CHAR=l
group_order: toc=18 AC_PASS=0 AC_GROUP=111 AC_GROUP_CHAR=o
group_order: toc=19 AC_PASS=0 AC_GROUP=99 AC_GROUP_CHAR=c
group_order: toc=20 AC_PASS=0 AC_GROUP=107 AC_GROUP_CHAR=k
group_order: toc=21 AC_PASS=0 AC_GROUP=115 AC_GROUP_CHAR=s
group_order: toc=22 AC_PASS=0 AC_GROUP=125 AC_GROUP_CHAR=}
group_order: toc=23 AC_PASS=0 AC_GROUP=168 AC_GROUP_CHAR=
group_order: toc=24 AC_PASS=0 AC_GROUP=101 AC_GROUP_CHAR=e
group_order: toc=25 AC_PASS=0 AC_GROUP=210 AC_GROUP_CHAR=
group_order: toc=26 AC_PASS=0 AC_GROUP=119 AC_GROUP_CHAR=w
group_order: toc=27 AC_PASS=0 AC_GROUP=102 AC_GROUP_CHAR=f
group_order: toc=28 AC_PASS=0 AC_GROUP=3 AC_GROUP_CHAR=
```

Here the flag can be seen: `CTF{matrixblocks}`

