.PHONY: all
all: testc.elf testgo_amd64.elf testgo_arm64.elf testc_stripped.elf

testc_stripped.elf: testc.elf
	strip -o $@ $<

testc.elf: test.c
	gcc -g -o $@ $<

testgo_amd64.elf: test.go
	GOARCH=amd64 GOOS=linux go build -o $@ $<

testgo_arm64.elf: test.go
	GOARCH=arm64 GOOS=linux go build -o $@ $<