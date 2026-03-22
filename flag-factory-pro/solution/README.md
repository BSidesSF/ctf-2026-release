`flag-factory-pro` is a classic boolean satisfiability problem. The program generates 125 bits at random, and then 250 logic gates using the bits and previous logic gates. The registration request is a base64 encoded blob of the 250 gates and their output value. `wire a`, `wire b`, `logic gate`, `value`. The wire numbers are 16-bit big-endian ints. The gate number corresponds to the logic gates AND, OR, XOR, NAND, NOR, XNOR, IMPLY, and NIMPLY respectively. The value is whether the output of the gate is 0 or 1.

The provided `solve.py` script uses the [Z3 SMT solver](https://github.com/Z3Prover/z3) to find a set of 125 bits that satisfy the 250 gate outputs.

The product key is base32 in 5 groups of 25 bits. Each 5 bits corresponds to key character.


    bmenrigh@omicron ~ $ socat STDIO,raw,echo=0,escape=0x03 TCP:localhost:10110
    
    
                                       ░▓        ░▓
                                   ░█▓█ ░▓▒░░   ▓░       ░
                       █████░▒▒░ ░░▓██      ░           ░░
                     ██     ███████░       █▓          █▓░
                    ██           ▒░▓░░░ ▒▒██▓▓░░░▒▒▒▓░░
                    ██        ████████████░▒
                   ▒██       ▓█
                   ███       ██
                   ███       ██
                   ███      ░██
                   ███      ███                          ████████
                   ███      ███                          ██     █░
                   ███      ███                         ████    █░   ████
                   ███▒     ████                       ██████   █░  ██████
                   ████     ████                       ████████ █░█ ██████
                   ████     ████      ░██████       █  ██████   ██████████
                   ████     ████      ███████       █  ██████     █ ██████
                  ▓████     ████  ███████████████   █  ██████     █ ██████
       ███      ███ ███  ███ ███  ██   █   █   ██   █  ██████   ███████████
       ███████  ██████░  ██████   ███████████████   █  ██████   ███████████
       █████████████████████████████   █   █   ████████████████████████████
       █████████████████████████████   █   █   ████████████████████████████
       ████   ██  ██   █   ██  ████████████████████████████████████████████
       ████████████████████████████████████████████████████████████████████
       ████████████████████████████████████████████████████████████████████
       ████████████████████████████████████████████████████████████████████
    
    
      ▗▄▄▄▖█ ▗▞▀▜▌  ▗▄▄▄▖▗▞▀▜▌▗▞▀▘   ■   ▄▄▄   ▄▄▄ ▄   ▄     ▗▄▄▖  ▄▄▄ ▄▄▄
      ▐▌   █ ▝▚▄▟▌  ▐▌   ▝▚▄▟▌▝▚▄▖▗▄▟▙▄▖█   █ █    █   █     ▐▌ ▐▌█   █   █
      ▐▛▀▀▘█        ▐▛▀▀▘           ▐▌  ▀▄▄▄▀ █     ▀▀▀█     ▐▛▀▘ █   ▀▄▄▄▀
      ▐▌   █     ▗▄▖▐▌              ▐▌             ▄   █     ▐▌
                ▐▌ ▐▌               ▐▌              ▀▀▀
                 ▝▀▜▌
                ▐▙▄▞▘
    
    
    WARNING: Trial Expired. Functionality Limited!
    ffpro> register
    -----BEGIN REGISTRATION REQUEST-----
    AAQAAwMBAAQABAcAAAMAAQcAAAQAAgMBAAEAAAEBAAMAAQEAAAMAAQYBAAQAAAIBAAEAAwIA
    AAAAAQYAAAUAhQEAAAgAhAAAAAcAgAEBAAgAhgQBAAUAhQQBAAcAhAYBAAkAfgAAAAYAhgEB
    AAgAgAMBAAkAhQEBAAoAjgEBAAwAigcAAAoAiQABAAwAjgMBAAsAkAMBAA4AjwYBAAsAiwYB
    AAwAiwAAAAwAjgQAAAwAjwAAABAAmAUAABEAlAQAABEAlQYBABEAkQYBABMAlAAAABAAmAAA
    ABIAlgEBABMAlAMBABMAlgIBABAAmgUAABYAmwcAABYAoQQAABYAnQUAABYAoAAAABUApAEB
    ABQAogMBABUAnwEBABcAogEBABgAoAcAABYAngEBABoArgYBAB0ApgYAAB0AqgQAABsArQMB
    ABkArAEBABwApgQBAB0ArgIAAB0ApgQAABkAqgIAAB0ApgAAAB8AsAMBAB4AtgAAACEAtAAA
    ACAAtwAAACIAtQMBACAAswcAACIArwEBACIAsAcAACEAsQYBAB8AtAQAACQAvwYBACQAwQMB
    ACcAwQcAACMAwQEBACMAuQYBACQAuQUAACMAwQEBACUAwAcAACUAwAcAACMAwAEBACwAxwYB
    ACkAyAEBACwAywEBACkAyAMBACwAygAAACoAzAUBACsAywIBACsAxgEBACkAyAYAACsAxAEB
    AC0A0wABADEA0QQAAC4AzQIBAC4A0AIBAC8A1QQBAC4A0gcAAC4A0wIBADAA1QIBAC0AzQEB
    AC0A0AIAADQA3AQBADQA2gQAADMA2gIBADIA3gQAADMA3QUAADMA1wcAADIA3QEBADIA4AcB
    ADYA3AAAADIA3AcBADoA5wUAADsA6QEBADsA5AEBADoA6AAAADcA5gUBADoA6AMBADgA5gQB
    ADsA6AIAADsA4wcAADsA5QIBAD8A8QIAAD4A8QIAADwA8AYBAD4A8wMBAD0A7AABAEAA7gIA
    AD8A8gMBADwA8AABADwA7QMAAD8A7wcAAEMA+QcAAEQA+gYAAEEA/gMBAEIA+AUBAEIA/gAA
    AEMA/QcBAEUA+wMBAEEA/AMBAEEA/QEAAEIA+gUAAEoBAwMBAEoBAgMBAEYA/wEBAEoBBwYB
    AEoA/wMBAEcBCAcBAEYBBgIAAEcBBgABAEgBAgQAAEoBAAIAAE0BCgQAAEsBEQAAAE4BEgIB
    AE0BCwIBAE0BEAMBAE8BEQUAAEwBDwUAAE4BDAYBAE4BDAEBAEwBCQIAAFQBGQcBAFMBEwUB
    AFABFgYBAFQBFAcBAFIBFAIAAFIBFQIBAFQBGAQAAFMBGAAAAFIBGwUAAFMBGQQBAFYBJgQA
    AFYBIwcBAFYBJgQAAFkBJQAAAFUBHQMAAFkBIgIBAFcBIQIAAFYBIQMBAFcBIAUAAFkBJgAA
    AFsBLQEBAFsBKQcBAF0BJwQBAF4BKQcBAF4BLAQAAFoBKAcAAFwBLQUBAFoBKQAAAF0BLQIA
    AF0BLAIBAF8BNAQAAF8BOAUAAF8BNwQAAGMBMQUAAGEBMQMBAGABNAIBAGABOQMBAGEBOgcA
    AF8BOgMAAGABMwEBAGUBQwAAAGYBPAMBAGYBQwMBAGYBQAYBAGYBRAQAAGQBPgMBAGYBOwcB
    AGgBPwUAAGYBQQEBAGgBOwYBAGsBSgYBAGkBRwMBAGsBRQMBAGoBSAcAAG0BSAQAAGwBSQAA
    AG0BRwcAAGkBSQAAAGkBRgEBAGsBTQcAAG4BVQUAAG4BVgIBAG8BWAUAAG8BVAUAAG8BVQUA
    AHEBUQABAHIBUgMBAG4BUgMBAHIBTwMBAHABTwAAAHYBWwEAAHYBWwMBAHYBYAAAAHUBWgMB
    AHcBXAQAAHUBYQcAAHUBYAQAAHUBXQYBAHYBWQUBAHcBXQYAAHwBaAIBAHgBaQYBAHwBZwUA
    AHgBZgYBAHsBbAcBAHgBaQMBAHwBagcAAHwBaAIBAHsBbAQAAHgBZgMB
    -----END REGISTRATION REQUEST-----
    Enter registration key: QJQII-RAQPT-QB4OY-LBYJQ-EA0BD
    Registration accepted. Thank you for upgrading!
    
    ffpro> makeflag
    CTF{circuit_network_combinator}
    
    ffpro> exit
    
