all: linjector trampoline.bin mysolib.so

linjector: linjector.c
	gcc -Wall -o linjector linjector.c proc_maps_parser/pmparser.c

trampoline.bin: trampoline.asm
	nasm -o trampoline.bin trampoline.asm

mysolib.so: mysolib.c
	gcc -shared -fPIC -o mysolib.so mysolib.c

clean:
	rm -f *.o mysolib.so trampoline.bin linjector
