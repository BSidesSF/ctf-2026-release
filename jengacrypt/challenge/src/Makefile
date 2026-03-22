NAME=jengacrypt

all: ${NAME}

${NAME}: ${NAME}.c
	# gcc -o ${NAME} -Os -Wall -Wextra -no-pie ${NAME}.c bits.o bytes.o
	gcc -o ${NAME} -Os -Wall -Wextra -no-pie ${NAME}.c
	strip ${NAME}
	gcc -o ${NAME}-solution -DSOLUTION -Os -Wall -Wextra -no-pie ${NAME}.c

clean:
	rm -f *.o ${NAME} ${NAME}-solution
