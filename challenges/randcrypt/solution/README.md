## `randcrypt` -- a weak rng-based block cipher in output feedback mode (OFB)

If you squint your eyes you'll see that `randcrypt` is equivalent to a weak block cipher in OFB mode with a static key. What the program calls the key is essentially an IV.

Upon careful analysis, it should be apparent that if you knew a 16-byte block of plaintext, then using rng_next() you could recover all plaintext after that point. Just XOR the known plaintext against the ciphertext to recover the rng state for that block, and then run rng_next() to recover the remaining rng state to decrypt the subsequent blocks.

What may be less obvious, is that rng_next() is invertible. Given a state, you can find the previous state.

JPEG XL was chosen since it's less "predictable" (smaller header fields) and so gives much less known plaintext. The first 16 bytes of PNG are essentially static so you could trivially recover the whole encryption just by running forward from the first block.

The encryption process has been designed to intentionally leak 128 bits of plaintext near the end:

```C
    int done = 0;
    while (!done) {
        n = read_block(in, &block, buf);

        if (n < 0) {
            return -1;
        }

        total_len += (u128)n;

        /* The actual encrypt/decrypt step */
        block ^= state;

        if (n > 0) {
            last_block = block;
            have_last = 1;
        }

        if (write_block(out, block) != 0) {
            return -1;
        }

        /* Securely evolve the state for the next block */
        state = rng_next(state);

        if (n == 0) {
            done = 1;
        }
    }
```


Notice the `if (n == 0) {` check to set the done flag happen after the block has already been encrypted and written. This means (thanks to read_block padding with zeros) that the block was all zeros.  This all-zero block is the second to last block in the ciphertext (the last block is the length of the plaintext).

To solve, fetch the second to last block which is the rng state for that block thanks to the XOR with zeros. Run it forward with rng_next() to decrypt the last block to get the file length. Run it backwards by inverting rng_next to get the previous rng states to decrypt the previous blocks backwards towards the start of the file.

See `solve.py` for more details about how the rng_next() inversion is done.
