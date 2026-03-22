BUILD?=$(shell basename `pwd`)-build

all:
	docker buildx build . --platform linux/amd64 --progress=plain -t ${BUILD} -f Dockerfile.build
	docker run --privileged --rm -v ${PWD}:/src --env UID=$(shell id -u) --env GID=$(shell id -g) -ti ${BUILD}
	mv src/encrypted.bin .

clean:
	cd src && make clean
	rm -f encrypted.bin src/encrypted.bin

# This runs inside Docker, customize this part!
indocker:
	cd src && make
	# echo "CHOWN to $(UID) : $(GID)"
	echo 'CTF{a-scary-teetering-algorithm}' | src/jengacrypt take-a-block-from-the-bottom-and-put-it-on-top encrypt > src/encrypted.bin
	chown -R $(UID):$(GID) src/
