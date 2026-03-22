NAME=ran-somewhere
MAIN_DEPS=main.o symtbl.o estr.o strs.o
CC=clang
CFLAGS=-g -Wall -Wextra -Wpedantic -Wno-asm -Wno-language-extension-token -flto -O0
LDFLAGS=-ldl

.PHONY: all
all: ${NAME}

${NAME}: ${NAME}.dbg
	strip -o $@ $<

${NAME}.dbg: $(MAIN_DEPS)
	$(CC) $(CFLAGS) -o $@ $^ $(LDFLAGS)

clean:
	rm -f *.o ${NAME} ${NAME}.dbg symtool strtool

syms.h: syms.txt symtool
	./symtool $< $@

%.o: %.c
	$(CC) $(CFLAGS) -c -o $@ $<

$(MAIN_DEPS): syms.h rapidhash.h ransomewhere.h strs.h

symtool: symtool.o
	$(CC) $(CFLAGS) -o $@ $^

strs.h strs.c &: strs.txt strtool
	./strtool $< strs.c strs.h

estrlite.o: estr.c
	$(CC) $(CFLAGS) -c -DESTR_LITE -o $@ $<

strtool: strtool.o estrlite.o
	$(CC) $(CFLAGS) -o $@ $^