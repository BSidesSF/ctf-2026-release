## `kproof` -- A Goldwasser-Micali encryption oracle

`kproof` is a simple "proof of knowledge" tool. You send some piece of information to it, it hashes that info, and gives you a certificate that you had the information you had at the time you submitted.

Where things get interesting is that you get to choose an AES key to encrypt the information you send, and you transmit the AES key to kproof. The way the AES key is transmitted is via [Goldwasser-Micali encryption](https://en.wikipedia.org/wiki/Goldwasser%E2%80%93Micali_cryptosystem) (GM).  The way GM works is that you encrypt one bit at a time using a GM public key. The receiver gets your giant GM ciphertext and using their private key they decrypt it back to your bit. The way this works is quite clever and isn't encryption and decryption so much as a clever trick with perfect squares modulo a semi-prime.

The general idea is this: without the private key it's hard to tell if a number mod `n` is a perfect square or not. But, it's trivial to generate perfect squares-- just take any number, square it, mod `n`, and that number is a square mod `n`. It's also trivial to generate non-squares if you already have a known non-square. Take any square number and multiply it with a non-square and you get a non-square result.

So the public key for GM is the modulus n, and a non-square x.

Since the receiver has the private key, they can easily test if a number is a square or non-square.

When used correctly, this is a secure (but extremely inefficient) encryption system.


### The flaw

Of course, kproof doesn't use GM securely... The problem is that if you send it 128 copies some unknown value, it will decrypt that unknown value into either a 0 or 1, 128 times. By sending ciphertext and trial decrypting it with both the all-zeros and all-ones key, you can discover the two possible plaintexts your ciphertext would decrypt to. Hash each, and you get the two sha256 values.

You were given a flag.pcap which shows a previous usage where `flag.jpg` was submitted.

If you take the first encrypted bit, replicate it 128 times, and then determine if that resulted in an all zeros or all ones AES key you've determined the first bit. Repeat this for the remaining 127 bits until you've recovered the AES key that was used.

You can make yourself a version of `transcript.txt` using Wireshark to follow the TCP stream and then export the sending side. Note that because the server is running in a terminal it echos bytes back which make looking at the server-side of the conversation rather messy.

See `solve.py` for an implementation of this.
```
$ ./solve.py --transcript transcript.txt --host 192.168.1.100 --port 3649 --out flag.jpg
[+] bit 001/128 = 1
[+] bit 002/128 = 1
[+] bit 003/128 = 0
[+] bit 004/128 = 1
[+] bit 005/128 = 1
[+] bit 006/128 = 1
[+] bit 007/128 = 0
[+] bit 008/128 = 0
[+] bit 009/128 = 0
[+] bit 010/128 = 1
[+] bit 011/128 = 1
[+] bit 012/128 = 1
[+] bit 013/128 = 1
[+] bit 014/128 = 0
[+] bit 015/128 = 1
[+] bit 016/128 = 0
[+] bit 017/128 = 0
[+] bit 018/128 = 0
[+] bit 019/128 = 0
[+] bit 020/128 = 0
[+] bit 021/128 = 0
[+] bit 022/128 = 1
[+] bit 023/128 = 1
[+] bit 024/128 = 0
[+] bit 025/128 = 1
[+] bit 026/128 = 0
[+] bit 027/128 = 0
[+] bit 028/128 = 1
[+] bit 029/128 = 0
[+] bit 030/128 = 1
[+] bit 031/128 = 1
[+] bit 032/128 = 0
[+] bit 033/128 = 0
[+] bit 034/128 = 0
[+] bit 035/128 = 1
[+] bit 036/128 = 0
[+] bit 037/128 = 1
[+] bit 038/128 = 0
[+] bit 039/128 = 1
[+] bit 040/128 = 1
[+] bit 041/128 = 0
[+] bit 042/128 = 1
[+] bit 043/128 = 0
[+] bit 044/128 = 0
[+] bit 045/128 = 1
[+] bit 046/128 = 1
[+] bit 047/128 = 1
[+] bit 048/128 = 0
[+] bit 049/128 = 1
[+] bit 050/128 = 0
[+] bit 051/128 = 0
[+] bit 052/128 = 1
[+] bit 053/128 = 0
[+] bit 054/128 = 1
[+] bit 055/128 = 0
[+] bit 056/128 = 0
[+] bit 057/128 = 0
[+] bit 058/128 = 0
[+] bit 059/128 = 0
[+] bit 060/128 = 0
[+] bit 061/128 = 1
[+] bit 062/128 = 0
[+] bit 063/128 = 0
[+] bit 064/128 = 1
[+] bit 065/128 = 0
[+] bit 066/128 = 1
[+] bit 067/128 = 1
[+] bit 068/128 = 0
[+] bit 069/128 = 0
[+] bit 070/128 = 0
[+] bit 071/128 = 0
[+] bit 072/128 = 0
[+] bit 073/128 = 1
[+] bit 074/128 = 1
[+] bit 075/128 = 0
[+] bit 076/128 = 0
[+] bit 077/128 = 1
[+] bit 078/128 = 1
[+] bit 079/128 = 1
[+] bit 080/128 = 1
[+] bit 081/128 = 1
[+] bit 082/128 = 0
[+] bit 083/128 = 0
[+] bit 084/128 = 1
[+] bit 085/128 = 0
[+] bit 086/128 = 1
[+] bit 087/128 = 0
[+] bit 088/128 = 0
[+] bit 089/128 = 1
[+] bit 090/128 = 0
[+] bit 091/128 = 1
[+] bit 092/128 = 0
[+] bit 093/128 = 0
[+] bit 094/128 = 0
[+] bit 095/128 = 1
[+] bit 096/128 = 0
[+] bit 097/128 = 0
[+] bit 098/128 = 1
[+] bit 099/128 = 0
[+] bit 100/128 = 0
[+] bit 101/128 = 0
[+] bit 102/128 = 0
[+] bit 103/128 = 1
[+] bit 104/128 = 1
[+] bit 105/128 = 0
[+] bit 106/128 = 1
[+] bit 107/128 = 0
[+] bit 108/128 = 1
[+] bit 109/128 = 1
[+] bit 110/128 = 0
[+] bit 111/128 = 0
[+] bit 112/128 = 0
[+] bit 113/128 = 1
[+] bit 114/128 = 1
[+] bit 115/128 = 1
[+] bit 116/128 = 0
[+] bit 117/128 = 1
[+] bit 118/128 = 1
[+] bit 119/128 = 0
[+] bit 120/128 = 1
[+] bit 121/128 = 0
[+] bit 122/128 = 1
[+] bit 123/128 = 0
[+] bit 124/128 = 1
[+] bit 125/128 = 1
[+] bit 126/128 = 1
[+] bit 127/128 = 0
[+] bit 128/128 = 0
[+] recovered aes key: dc7a06962b4e940960cf94a24358ed5c
[+] transcript iv: 35411baed184ad9d9890a89077f732cc
[+] wrote 298889 bytes to flag.jpg
```
