CHAL := $(shell pwd | sed -r 's/^.*\/challenges\/([^\/]+)\/.*$$/\1/')

BUILD=chal-${CHAL}-build

TEST=chal-${CHAL}-test

build:
	docker buildx build . --platform linux/amd64 --progress=plain -t ${BUILD} -f Dockerfile.build
	docker run --privileged --rm -v ${PWD}:/src --env UID=$(shell id -u) --env GID=$(shell id -g) -ti ${BUILD}

test:
	docker buildx build . --platform linux/amd64 --progress=plain -t ${TEST} -f Dockerfile
	docker run --rm -ti -p 1994:1994 ${TEST} || true

clean:
	cd src && make clean

# This runs inside Docker, customize this part!
indocker:
	cd src && make
	chown -R $(UID):$(GID) src/
