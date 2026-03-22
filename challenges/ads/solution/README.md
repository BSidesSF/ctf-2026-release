## `ads` -- a simple two stream aka "track" video

This is intended to be a very simple challenge. The mp4 video container contains two video streams. The first (and default) one is just a video of lines on a TV. The second video stream has the flag in it.

If you use VLC, you can just select "Track 2" to see the flag.

`ffprobe` from ffmpeg will show you the details:


```
$ ffprobe -hide_banner ads.mp4
Input #0, mov,mp4,m4a,3gp,3g2,mj2, from '../distfiles/ads.mp4':
  Metadata:
    major_brand     : isom
    minor_version   : 512
    compatible_brands: isomav01iso2mp41
    encoder         : Lavf61.7.100
  Duration: 00:01:00.13, start: 0.000000, bitrate: 1238 kb/s
  Stream #0:0[0x1](und): Video: av1 (libdav1d) (Main) (av01 / 0x31307661), yuv420p(tv, bt709, progressive), 800x450, 1220 kb/s, 29.97 fps, 29.97 tbr, 30k tbn (default)
      Metadata:
        handler_name    : CTF Trickery
        vendor_id       : [0][0][0][0]
        encoder         : Lavc61.19.101 libaom-av1
  Stream #0:1[0x2](und): Video: av1 (libdav1d) (Main) (av01 / 0x31307661), yuv420p(tv, bt709/bt709/iec61966-2-1, progressive), 800x450, 13 kb/s, 29.97 fps, 29.97 tbr, 30k tbn
      Metadata:
        handler_name    : VideoHandler
        vendor_id       : [0][0][0][0]
        encoder         : Lavc61.19.101 libaom-av1
```


The second stream (stream 0:1) can be copied into its own container to be viewed like so:
`ffmpeg -i ads.mp4 -map 0:1 -c copy out.mp4`


One of the thing to note is that the codec used here is av1 which still has somewhat poor support in a lot of software still. You can always get a copy of ffmpeg that supports av1 and then re-encode to something you can play.

You can even just extract the first frame from stream 0:1 like so:
`ffmpeg -i ads.mp4 -map 0:1 -frames:v 1 flag.jpg`
