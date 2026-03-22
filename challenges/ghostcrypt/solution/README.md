## `ghostcrypt` -- a horror themed simple substitution cipher

This challenge is an encryption tool: you give it a message and a key, and it gives you an encrypted version of the message. The encrypted message is presented as a series of lights that flash on to illuminate letters on a wall.

There is a "Summon Litany" which the tooltip provides the flag format (all lowercase, no spaces, player must add CTF{}).  Pressing the button displays a message with an unknown key: "HONHONL RNKH PQD CDZKFE".

By playing with the encryption tool using your own messages and keys, you can easily determine that the tool is just a substitution cipher. Further careful analysis of the key will also reveal that the key is simply permuting the rows and columns of the grid.

From here there are two reasonable strategies:

* Just brute force the substitution directly
* Brute force the keyspace, trying all keys until a sensible message is decrypted

Both are viable and since spaces are provided for word boundaries which make by-hand (and even tool-assisted) substitution cipher analysis very approachable.

Or, if a player has spotted that only columns and rows are permuted, they may recall that column permutations and row permutations commute, meaning it doesn't matter what order they are done in. This collapses the keyspace down to `5! * 5! = 120 * 120 = 14400` possible key.s

This is the approach the solve script uses (along with a wordlist to recognize candidate decryptions):

```
$ ./solve.py
Ciphertext: HONHONL RNKH PQD CDZKFE
MURMURS FROM THE BEYOND
```

So following the flag format tooltip, the flag is `CTF{murmursfromthebeyond}`
