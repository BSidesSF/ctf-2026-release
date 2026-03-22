## `dodecacrypt` -- a "toy" cipher to encode base27 text into base120 dodecahedral orientations

`dodecacrypt` is a simple text cipher that uses the orientation of dodecahedra to represent the message. The "key" selects the color scheme of the 12 faces of the dodecahedra. This allows for a keyspace of 120 possible distinct keys. Note that "bad" keys that use too many duplicate colors may make the orientation of the dodecahedra ambiguous which would make the decoding infeasible or impossible.


### Getting started

Starting out, players aren't expected to know anything about how the encoding mechanism works. There are several reasonable things to try in order to get a feel for how things work:

- Encrypt the same message twice -> observe the the result stays constant
- Encrypt a very long message -> observe the number of dodecahedra increase
- Encrypt the empty string -> observe there are no dodecahedra
- Encrypt very short strings -> observer only one dodecahedron
- Encrypt the same string with several keys -> observe that the colors change but the relationship (relative orientation) between dodecahedra stay constant
- Encrypt with a wide set of characters and find out what are allowed -> observer the alphabet is " "/"\_" + A-Z

### Making progress

At this point a reasonable approach would be to estimate the amount of information stored by each dodecahedra. One way to do this is to encrypt a long string, say "A" x 128 -> "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA". This has `log(27^128)/log(2) ~= 608` bits:

![dodecacrypt on 128 As](long_msg_bit.png)

This results in 88 dodecahedra, meaning each dodecahedra holds about `608 / 88 ~= 6.91` bits of information. And `2^6.91 ~= 120` states. This should immediately jump out to players as the number of orientations of a dodecahedron (allowing for mirroring). If not, the [dodecahedron Wikipedia article](https://en.wikipedia.org/wiki/Dodecahedron) says so in the first paragraph.

This analysis suggests there is almost no "wasted space" and players should seriously consider that an efficient text -> dodecahedra encoding is at play. Base 27 to Base 120 would be an extremely reasonable hypothesis at this point.


### Testing the base 27 -> 120 hypothesis

If the orientation of the dodecahedra encode information, then it should be possible to enumerate orientations by trying the first 120 possible messages. But that brings up a question of what is first? Is "A" the first value (0)? If so, what would AAAA[...] be? 0000[...]? That's just zero. So A can't be zero. If there weren't a zero character then the encoding would need to be base 28 and our information analysis would have been off. A reasonable guess is that "\_" is zero. Trying to encode "\_ABC" results in the leading "\_" being removed and the result is the same as encoding "ABC". Likely "\_" is the zero character.

Assuming "\_" -> 0, "A" -> 1, "B" -> 2, ..., "Z" -> 26 would mean the first message we can use is "A", then "B", and so on up to "Z", then "A_", "AA", "AB", and so forth. If we do so we'll see a unique orientation of the dodecahedra for each of these messages. "DK" is the 119th. Moving to "DL" should result in two dodecahedra, and it does:

![dl encrypted as 10](dl_10.png)

This should also give us the orientation for 0, as this would be "10" in base120. This also allows us to check that the "1" dodecahedron matches what we got from our "A" test:

![a encrypted as 1](a_1.png)


### Testing a bigger example

At this point a very reasonable thing to try is if a longer example encodes and decodes as expected. Using a simple script that takes a message, treats it as base27 and converts it to base 120, and then converts each base 120 digit back to base 27:

```
$ ./sanity_check.py "BIGTEST"
4 -> D
45 -> AR
62 -> BH
52 -> AY
26 -> Z
```

So "BIGTEST" should result in the dodecahedra oriented `4, 45, 62, 52, 26`, and those orientations can be checked with `"D", "AR", "BH", "AY", "Z"`:

![bigtest encrypted](bigtest.png)

![bigtest test animation](bigtest_anim.gif)

Seeing this means we basically know for certain how the encoding works.

### Solving

The big hurdle to solving is working around the fact that we don't know the key. Even if we play around with keys until we find a key that matches all the colors from the flag, the key colors could have been permuted in any of 120 ways. This means no matter what we do, we're going to have to check 120 candidate decodings to see which looks like a reasonable message.


1. Enumerate all 120 orientations in order. You can hit the API directly to do this:

```
$ curl 'http://127.0.0.1:5000/api/encrypt' -H 'Content-Type: application/json' --data-raw '{"key":"ABCDEFGHIJKL","message":"A"}'
{"count":1,"dodecahedra":[["#fabebe","#bcf60c","#ffe119","#46f0f0","#3cb44b","#e6beff","#008080","#f032e6","#e6194b","#f58231","#911eb4","#4363d8"]],"sanitized_key":"ABCDEFGHIJKL","sanitized_message":"A"}
```

Now this gives you a list of colors, but not the graphical color -> face mapping. We need to correct that.

2. Examine the graphical drawing of several differently oriented dodecahedra and compare them to the colors list to find the mapping of faces to positions in the color list.

3. Examine the 26 dodecahedra in the flag to determine the relative color scheme (which colors are opposite each other)

4. Read the colors of all 26 dodecahedra into lists that can be compared against the 120 known orientations

5. Find the relative orientations of each of the 26 dodecahedra. To do this, assume the first dodecahedron is in orientation 0. Then relative to the first's orientation, figure out the orientation number for each of the remaining 25.

6. For each of the 120 (actually 119 since the first dodecahedron can never be zero) possible true orientations of the first dodecahedron, re-orient all others to match, and then treat the result as a base 120 number, convert it to base 27, and print the candidate decoded message.


The `solve.py` script automates this whole process:

```
$ ./solve.py --known-image known_example.png --known-grid 4 --known-message THISISALONGEXAMPLE --grid 6 ../distfiles/flag.png
Detected dodecahedra: 26
Canonical colors after merge: 12

COLOR 00: rgba=(170, 255, 195, 255)
COLOR 01: rgba=(0, 0, 117, 255)
COLOR 02: rgba=(230, 25, 75, 255)
COLOR 03: rgba=(255, 225, 25, 255)
COLOR 04: rgba=(255, 216, 177, 255)
COLOR 05: rgba=(128, 0, 0, 255)
COLOR 06: rgba=(188, 246, 12, 255)
COLOR 07: rgba=(230, 190, 255, 255)
COLOR 08: rgba=(240, 50, 230, 255)
COLOR 09: rgba=(170, 0, 255, 255)
COLOR 10: rgba=(70, 240, 240, 255)
COLOR 11: rgba=(76, 175, 80, 255)

Querying service endpoint: http://127.0.0.1:5000/api/encrypt

Known example color scheme (service palette):
K00 #f032e6 -> #f032e6
K01 #911eb4 -> #911eb4
K02 #4363d8 -> #4363d8
K03 #46f0f0 -> #46f0f0
K04 #008080 -> #008080
K05 #e6beff -> #e6beff
K06 #3cb44b -> #3cb44b
K07 #fabebe -> #fabebe
K08 #ffe119 -> #ffe119
K09 #e6194b -> #e6194b
K10 #bcf60c -> #bcf60c
K11 #f58231 -> #f58231

Known message base120 orientations:
4, 108, 83, 84, 20, 66, 100, 13, 57, 62, 67, 69, 5

Service list-position mapping for sampled slots:
center       -> service_position[7]
top          -> service_position[6]
top_left     -> service_position[5]
top_right    -> service_position[11]
bottom_left  -> service_position[3]
bottom_right -> service_position[10]

Opposite face pairs (service list positions):
00 <-> 11
01 <-> 10
02 <-> 07
03 <-> 09
04 <-> 06
05 <-> 08

Relative orientation baseline (first dodecahedron fixed to 0):
0, 96, 59, 31, 48, 31, 14, 71, 32, 92, 89, 44, 108, 45, 65, 116, 60, 70, 80, 98, 95, 102, 1, 8, 61, 92

Orientation interpretations for 26 dodecahedra (119 lines; guesses 1..119):
1, 90, 58, 50, 40, 50, 15, 77, 51, 111, 65, 39, 100, 42, 70, 115, 61, 76, 87, 92, 94, 97, 2, 13, 62, 111
DYPMPOTZKEFDNCI_TII_YLUMGMXDEW_EAACI_

2, 114, 57, 45, 35, 45, 21, 83, 46, 106, 70, 33, 95, 37, 76, 119, 62, 82, 68, 111, 113, 91, 3, 19, 63, 106
HI_IM_SYMMETRIC_AND_THIS_IS_YOUR_FLAG

3, 109, 56, 42, 34, 42, 28, 85, 43, 103, 76, 52, 94, 31, 82, 118, 63, 89, 73, 106, 108, 110, 4, 20, 64, 103
KA_DRPFQUSZKLVDCABEJVBNAIQXQKJTO_GZBY

4, 101, 55, 37, 53, 37, 9, 66, 38, 98, 82, 47, 113, 50, 89, 117, 64, 65, 79, 103, 100, 105, 0, 27, 60, 98
MRBOOXGKTWIA_NFROQLJ_PAIR_TZPMUV_SHIH

5, 102, 35, 17, 33, 17, 53, 110, 18, 78, 61, 57, 93, 30, 88, 97, 65, 114, 74, 104, 101, 115, 6, 26, 66, 78
PMUMLS_MWLBEJUYXYKSMLVWMDOSVXDWHEDMNX

6, 76, 39, 22, 58, 22, 49, 106, 23, 83, 88, 40, 118, 55, 114, 96, 66, 105, 64, 78, 75, 103, 7, 52, 67, 83
RSMCMEIKWGZBUQ_SBOTXXWAMLACJVZCPTS_RE

7, 81, 38, 30, 41, 30, 10, 72, 31, 91, 114, 19, 101, 43, 105, 95, 67, 71, 86, 83, 80, 77, 8, 48, 68, 91
UQVINMEKAOGMJXUPPSEVQVLRCBJZCEPBGBAHP

8, 94, 37, 55, 15, 55, 0, 62, 56, 116, 105, 24, 75, 17, 71, 99, 68, 61, 112, 91, 93, 82, 9, 14, 69, 116
XUFSCGZLNWEJWNQSCJPACTN_OTTGPDQTQGPVQ

[...]
```


Here, the true orientation for the first dodecahedron is 2, which results in:
```
2, 114, 57, 45, 35, 45, 21, 83, 46, 106, 70, 33, 95, 37, 76, 119, 62, 82, 68, 111, 113, 91, 3, 19, 63, 106
HI_IM_SYMMETRIC_AND_THIS_IS_YOUR_FLAG
```

So the flag is `CTF{HI_IM_SYMMETRIC_AND_THIS_IS_YOUR_FLAG}`
