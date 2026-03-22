## `cdimage` -- a literal image burned into a CD

This challenge provides users two full length 16-bit PCM audio cd track (79 minutes each). However, the audio samples are not music, or even intended to be audio. Instead they've been carefully chosen such than when burned on to a CD, a visible image is produced.

### Data layout on disk
To understand how to solve this challenge, it's first important to understand how data is actually stored on a CD.

#### Logical layout

Left and right stereo samples and are interlaced, `L, R, L, R, ...`. Each sample is 16 bits. 12 samples at a time (24 bytes) are encoded as a group into a 33-byte frame:

`<24 sample bytes> <8 ECC bytes> <1 subcode byte>`

98 of these frames are grouped into a "sector" (sectors are just logical groupings, there is no sector header or other sector bytes).

75 sectors are read per second.

Multiplying these numbers out: 75 sectors * 98 frames * 6 samples per channel = 44100 samples/sec.


#### Physical layout

Unfortunately for solving (and making this challenge!), the simple logical layout is not even close to the one that actually get stored on disk.

Due to the way errors usually occur on disks (scratches), it's common to have large chucks of continuous data become unreadable (this is called a burst-error). To reduce this problem, the data from a frame is mixed in with data from a bunch of other frames and scrambled together. Then when a burst error occurs and wipes out a bunch of bytes, it wipes out a small portion of a large number of frames. A small enough portion of these frames that the error correction is usually able to fill in the gaps.

This is the so-call [Cross-Interleaved-Read-Solomon-Code](https://en.wikipedia.org/wiki/Cross-interleaved_Reed%E2%80%93Solomon_coding). The moving of bytes is called "delay" in the standard.

In short, the logical bytes are permuted from their logical positions into a new order for physical storage.

There is an implementation of this scrambling logic in [libedc part of cdrtools](https://github.com/Distrotech/cdrtools/tree/master/libedc)

Finally, the bits in the bytes are not stored directly. Instead bytes go through a 8-bit-to-14-bit expansion table (Eight-Fourteen-Modulation / EFM) and then 3 "merging bits" are inserted between the 14-bit codewords.

Once this bitstream is made, it is written in one long continuous spiral from inside to outside at a constant density. That means that each turn around the amount of bits that fit increases slightly.


### Solving the challenge

First, examining the `flag.cdda` file reveals it only has 2 byte values:

```
$ xzcat flag.cdda.xz | xxd -g 1 -p -c 1 | sort | uniq -c | sort -nr
691475380 a8
91740620 0d
```

It's reasonable to assume one of these is white, the other is black.

From here it's a matter of figuring out where each sample byte physically lives on the CD and then coloring pixels according to the physical CD coordinates.


There are two simplifications that can be made. First, no actual parity calculations are needed. Only the CIRC delay logic to permute the bytes is required to know where on disk they will live.

Second, the EFM conversion from 8 bits to 14 can be ignored. As long as you do your calculations in bytes and keep track of track lengths in bytes, the bit-level details don't matter.

Unfortunately figuring out where exactly a byte physically ends up on a disk requires detailed knowledge about the spiral. It turns out that every manufacturer does their spirals slightly differently and so a lot of careful calibration / trial & error is needed to accurately determine its characteristics.

There are some projects that do this image -> CD encoding. Specifically

[CDImage](https://github.com/arduinocelentano/cdimage) and [CD PAINT](https://undefer.narod.ru/cdpaint/index.html)

These projects have standardized on two parameters to describe the spiral:

* `tr0` -- the number of bytes that fit in the innermost spiral turn
* `dtr` -- the byte delta between turns (how much longer in bytes each turn gets compared to the previous turn)

CD PAINT helpfully lists some known values for various CDs:

```
+---------------------------+-----------------------+--------------------------+
|           CD              |           tr0         |           dtr            |
+---------------------------+-----------------------+--------------------------+
|      Verbatim CD-RW       |        22951.52       |         1.3865961        |
|     Hi-Speed 8x-10x       |        22951.07       |         1.3865958        |
|        700 MB SERL        |                       |                          |
+---------------------------+-----------------------+--------------------------+
|      eProformance         |                       |                          |
|      CD-RW 4x-10x         |        22936.085      |         1.38314          |
|        700 MB             |                       |                          |
|    Prodisk Technology Inc |                       |                          |
+---------------------------+-----------------------+--------------------------+
|    TDK CD-RW 4x-12x       |                       |                          |
|    HIGH SPEED             |        23000.145      |         1.38659775       |
|    700MB 80MIN            |                       |                          |
+---------------------------+-----------------------+--------------------------+
```


Of course, for this challenge I carefully determined my own CD-RW disk from Verbatim. It has a `tr0` of `22951.25` and a `dtr` of `1.3865961`. Fortunately these values are extremely close to the ones published in the table.

In fact, the Verbatim numbers in the table are sufficient to decode the image from the CDDA well enough that it's readable.

However, to allow players to calibrate their decoding process and exactly match my `tr0` value a `calibrate_img.cdda` audio track has been provided, along with the source image. Also, a radial line was included as a sort of "clock" that would produce a predictable signal once around every turn of the spiral.

Using `cdda_to_png.py` the flag can be decoded using the found `tr0` and `dtr` values:
`cdda_to_png.py --dtr 1.3865961 --tr0 22951.25 flag.cdda decoded_flag.png`

![decoded flag](decoded_flag.png)
