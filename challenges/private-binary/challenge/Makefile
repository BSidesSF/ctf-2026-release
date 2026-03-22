# Define the object file that will become our kernel module
obj-m += loader.o

# Get the current kernel release version
kver ?= $(shell uname -r)

all:
	# Invoke the kernel's build system to compile the module
	make -C /lib/modules/$(kver)/build M=$(PWD) modules

	# Create the distfiles directory and copy our artifacts for distribution
	mkdir -p ../distfiles
	cp loader.ko ../distfiles/loader.ko

clean:
	# Clean up the kernel build artifacts
	make -C /lib/modules/$(kver)/build M=$(PWD) clean
	rm -f ../distfiles/loader.ko
