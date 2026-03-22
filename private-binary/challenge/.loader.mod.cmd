savedcmd_loader.mod := printf '%s\n'   loader.o | awk '!x[$$0]++ { print("./"$$0) }' > loader.mod
