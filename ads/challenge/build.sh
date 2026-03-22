#!/bin/bash

rm combo.mp4
ffmpeg -loop 1 -i flag.png -r 30000/1001 -t 60.13 -c:v libx264 -pix_fmt yuv420p flag.mp4
ffmpeg -i tv_lines.mp4 -i flag.mp4 -map 0:v:0 -map 1:v:0 -color_primaries bt709 -color_trc bt709 -colorspace bt709 -metadata:s:v:0 handler_name="CTF Trickery" -vf "scale=800:-2" -c:v libaom-av1 -crf 50 -b:v 0 -cpu-used 6 -row-mt 1 -threads 8  -disposition:v:0 default -disposition:v:1 0 combo.mp4
