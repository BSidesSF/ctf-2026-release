## `tokencrypt` -- a very high round modified feistel network block cipher with a periodic key schedule making it susceptible to a slide attack

### Block cipher slide attack background

With block ciphers, usually adding more rounds makes them more secure. Rounds can often compensate for other weakness. Sometimes however, the round structure itself has a periodic weakness that renders more rounds useless. The ["slide attack"](https://en.wikipedia.org/wiki/Slide_attack) is one such attack where the complexity of the attack is independent of the number of the rounds.

Some amount of subterfuge has gone into the presentation and naming of the structure of `tokencrypt` to try to hide the fact that each "chunk" of 16 rounds + the matrix multiplication are actually all effectively just one "round" (what Wikipedia calls the "F" function) that is repeated over and over.

Put another way, the cipher looks like like a lot of rounds with a complicated affine linear algebra step interspersed:


`affine(r_0 -> r_1 -> ... r_15) -> affine(r_0 -> r_1 -> ... r_15) -> ...`


But the entire `affine(r_0 -> r_1 -> ... r_15)` unit can be treated as one permutation function `F` and the cipher collapse down to `F` in the 16 round case, `F^8` in the 128 round case, and `F^64` in the 1024 round case.

If you can attack `F` (and find it's inverse `F^-1`) then you can unwrap any number of applications of `F`, one `F^-1` at a time. This is where the "slide" name comes from. You "slide" from the end to the beginning inverting each chunk.


### Understanding and attacking `F`

The underlying structure of `F` is `F(x) = y = A*x + b` where the 96 bit key is broken into 3 components, each one controlling a different part of `F`.  16 key bits scramble `x`, 56 key bits scramble `A`, and 24 key bits are `b`. Zooming on `x` a bit, `x` is actually derived from the plaintext input and a 16 bit key which scrambles the plaintext in a quite complicated way using an s-box "tweak". Directly inverting `x` through 16 rounds is hopeless. But, since the key that controls the scrambling is only 16 bits, you can simply brute-force all possible 16-bit keys to see which results in an `x` that lets you solve for `A` and `b`.

Something I haven't highlight up until now is that `x` is treated as a 24-bit vector in `GF(2)` which basically just means "binary mod 2" and addition without carry is the same thing as XOR.

You don't have 2 unknowns, A and B, you have 600 unknowns because A is a 24x24 matrix and B is a 24 bit vector. But, `x` and `y` are also 24 bit vectors so if you collect 25 `x_i -> y_i` pairs you have enough knowns to solve for all 600 unknowns.

The subtlety is that you don't directly observe `x`. Instead you choose a plaintext `P`, encrypt it, and get a ciphertext `C`.  `P` undergoes 16 rounds of scrambling with the 16 bit `s` key and is turned into `x`.

The recipe to handling this is to:

1. Gather 25 `P_i -> C_i` plaintext->ciphertext pairs
2. Guess a 16 bit `s` key
3. For each `P_i` run it through the 16 round `_c_encrypt(...)` scrambling function using `s` to get 25 `x_i` candidates
4. Setup the linear algebra using the 25 `x_i, C_i` pairs and solve for `A` and `B`.
5. Gather more `P_i -> C_i` plaintext->ciphertext pairs to check if the found `A` and `B` match for them
6. If `A` and `B` don't work for additional pairs, go back to 2. and guess a new `s` key, else:
7. F has now been found because `s`, `A`, and `B` are known
8. Construct `F^-1` by finding `A^-1`


### Attacking the full challenge

When you start the demo and run `getflag` you get the flag ciphertext encrypted with all 1024 rounds:

```
tc.ai> getflag
tc.ai(1024, [2252867, 4304900, 6553589, 12150866, 2851442, 13889914, 11984672, 15528506, 4713472, 7296706, 346993, 242842, 10707053])
```

If you use `setsecurity` you can reduce the rounds to just 16 which lets you attack a single application of `F`:

```
tc.ai> setsecurity
Security level (Fastest, Default, Paranoid) [Default]: Fastest
security set to Fastest (16 rounds)
```

Then you can gather a bunch of plaintext, ciphertext pairs:

```
tc.ai> encrypt
tokens> [100000, 100001, 100002, 100003, 100004, 100005, 100006, 100007, 100008, 100009, 100010, 100011, 100012, 100013, 100014, 100015, 100016, 100017, 100018, 100019, 100020, 100021, 100022, 100023, 100024, 100025, 100026, 100027, 100028, 100029, 100030, 100031, 100032, 100033, 100034, 100035, 100036, 100037, 100038, 100039, 100040, 100041, 100042, 100043, 100044, 100045, 100046, 100047, 100048, 100049, 100050, 100051, 100052, 100053, 100054, 100055, 100056, 100057, 100058, 100059, 100060, 100061, 100062, 100063]
tc.ai(16, [15353243, 212330, 579855, 15741385, 15989748, 2660073, 11189207, 3377772, 15571436, 14642654, 5348930, 1477047, 6548479, 11341132, 14611249, 12904699, 3708874, 16637121, 6294430, 10146601, 9014266, 12252369, 816858, 14550787, 9732651, 7813272, 7990251, 2080635, 8824826, 12610147, 6409168, 14657520, 5097420, 15372293, 2358021, 16113316, 4795353, 12900271, 5282977, 11117742, 5150070, 8094645, 14966040, 5967950, 8752215, 1552776, 1497235, 2130381, 11082565, 13107283, 3851270, 7667053, 4139963, 16075444, 757691, 6346482, 13993008, 10911719, 1681269, 14886614, 6952991, 5731393, 11362846, 5744250])
```

Now with these pairs, brute force `s` and solve for `A` and `B`. See `solve.py` for the script to run the overall attack and see `recover_round.py` for details on the brute force + linear algebra step.

Running `solve.py` with the details above yield:

```
Recovered flag tokens:
[1895, 37, 90, 13503, 70, 555, 26945, 315, 109569, 74208, 1565, 1782, 92]
```

These are GPT 5.x tokens which can be turned back into text with the OpenAI `tiktoken` library:

```
$ ./decode_tokens.py "[1895, 37, 90, 13503, 70, 555, 26945, 315, 109569, 74208, 1565, 1782, 92]"
CTF{chatgpt_slid_into_my_dms}
```
