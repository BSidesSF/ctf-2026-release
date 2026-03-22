i-love-my-bf-part2 but harder!

# How to build

```sh
make i_love_my_bf_part3.bf
mv i_love_my_bf_part3.bf ../distfiles/
```

# What's the challenge?

Reverse-engineering challenge for BrainFuck, that uses a version of https://github.com/mikelmcdaniel/simple-lisp2bf-v2 to compile `i_love_my_bf_part3.py` (which is not Python but borrows some of the syntax).


# One way to solve

Unlike i-love-my-bf-part2, i-love-my-bf-part3 gathers all the user inputs and checks many at the same time so it's not as easy to crack 1 byte at a time... however, the bytes are still checked in the same order they are read.

Since the BF is compiled with an intermediate stack based assembly and no optimizations, all comparisons (used to compare the user input to the expected password) are represented the same way in BF: `<[-<->] +<[>-<[-]]>[-<+>]`
If you print the bytes on the stack when a comparison is being done, you can see *most* of the flag! If you then feed the known bytes to the program as input and output stack bytes again, you get more bytes of the flag.

help_solve.py let's you do exactly that: run the BF code with some input and outputs the 2 bytes being compared.

```
$ python3 ../solution/help_solve.py ../distfiles/i_love_my_bf_part3.bf
  inst   lhs  rhs   printable
 28399     C  C     *  flag='C'
 28515     T  T     *  flag='CT'
 28662     F  F     *  flag='CTF'
 32429     {  {     *  flag='CTF{'
 21749  \x00  y     *  flag='CTF{y'
 22033  \x00  0     *  flag='CTF{y0'
 22581  \x00  u     *  flag='CTF{y0u'
 23111  \x00  _     *  flag='CTF{y0u_'
 23473     R  \x00  *  flag='CTF{y0u_R'
 23991     e  \x00  *  flag='CTF{y0u_Re'
   181  \x02  \x02     flag='CTF{y0u_Re'
   567  \x01  \x00     flag='CTF{y0u_Re'
  1318  \x03  \x03     flag='CTF{y0u_Re'
 24430     a  \x00  *  flag='CTF{y0u_Rea'
 24717     L  \x00  *  flag='CTF{y0u_ReaL'
 24969  \x00  L     *  flag='CTF{y0u_ReaLL'
 25395     y  \x00  *  flag='CTF{y0u_ReaLLy'
 25601  \x00  _     *  flag='CTF{y0u_ReaLLy_'
 25978  \x00  k     *  flag='CTF{y0u_ReaLLy_k'
 26155  \x00  N     *  flag='CTF{y0u_ReaLLy_kN'
 26327  \x00  O     *  flag='CTF{y0u_ReaLLy_kNO'
 26663  \x00  w     *  flag='CTF{y0u_ReaLLy_kNOw'
 26813  \x00  _     *  flag='CTF{y0u_ReaLLy_kNOw_'
 26954  \x00  B     *  flag='CTF{y0u_ReaLLy_kNOw_B'
 27236  \x00  F     *  flag='CTF{y0u_ReaLLy_kNOw_BF'
 27424  \x00  }     *  flag='CTF{y0u_ReaLLy_kNOw_BF}'
```

Note that some of the comparisons have instruction pointers that are very low and are comparing non-ASCII. If you ignore those, you have the flag!
