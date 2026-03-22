## kitty -- a "kitty graphics" image for kitty enabled terminal emulators

This challenge is trivially solvable if you use either [kitty](https://sw.kovidgoyal.net/kitty/) or [Ghostty](https://ghostty.org/) which also supports kitty's [terminal graphics protocol](https://sw.kovidgoyal.net/kitty/graphics-protocol/)

```
$ cat flag.kitty

<you will see an image here in a supported terminal>
```

If you can't get a kitty-enabled terminal, you can decode the stream yourself.

After the initial terminal escapes, there are a series of base64 chunks separated by some bytes and short b64 that must be skipped.

Extract out each chunk, base64 decode them one after another into a file. zlib inflate the file to produce raw 24-bit RGB data:

`$ cat flag.kitty | egrep -o '[a-zA-Z0-9+/=]+' | egrep '^.{50}' | while read LINE; do echo $LINE | base64 -d; done | perl -MCompress::Zlib -0777 -ne 'print uncompress($_)' | magick -size 800x427 -depth 8 rgb:- flag.png`
