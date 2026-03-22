## `orphan` -- a simple orphaned file on ext2 "forensics" challenge

`orphan.bin` file is XZ compressed ext2 filesystem:
```
bmenrigh@omicron /tmp $ file orphan.bin
orphan.bin: XZ compressed data, checksum CRC64
bmenrigh@omicron /tmp $ mv orphan.bin orphan.bin.xz;
bmenrigh@omicron /tmp $ xz -d orphan.bin.xz
bmenrigh@omicron /tmp $ file orphan.bin
orphan.bin: Linux rev 1.0 ext2 filesystem data, UUID=549aa1a4-8327-4d4b-af70-c3c0805e45e1 (large files)
```

Mounting the FS shows no flag:
```
bmenrigh@omicron /tmp $ mkdir mpoint
bmenrigh@omicron /tmp $ sudo mount -o loop orphan.bin mpoint/
bmenrigh@omicron /tmp $ sudo ls -laR mpoint/
mpoint/:
total 1572
drwxr-xr-x  3 bmenrigh bmenrigh    1024 Feb 21 07:08 .
drwxrwxrwt 17 root     root        4096 Feb 21 07:27 ..
drwx------  2 root     root       12288 Feb 21 06:56 lost+found
-rw-r--r--  1 bmenrigh bmenrigh 1584970 Feb 21 07:08 where.gif

mpoint/lost+found:
total 13
drwx------ 2 root     root     12288 Feb 21 06:56 .
drwxr-xr-x 3 bmenrigh bmenrigh  1024 Feb 21 07:08 ..
```

Running fsck:
```
bmenrigh@omicron /tmp $ sudo fsck.ext2 -f orphan.bin
e2fsck 1.47.3 (8-Jul-2025)
Pass 1: Checking inodes, blocks, and sizes
Pass 2: Checking directory structure
Pass 3: Checking directory connectivity
Pass 4: Checking reference counts
Unattached inode 13
Connect to /lost+found<y>? yes
Inode 13 ref count is 2, should be 1.  Fix<y>? yes
Pass 5: Checking group summary information

orphan.bin: ***** FILE SYSTEM WAS MODIFIED *****
orphan.bin: 13/2048 files (15.4% non-contiguous), 4641/8192 blocks
```

Re-mounting reveals the lost file:
```
bmenrigh@omicron /tmp $ sudo mount -o loop orphan.bin mpoint/
bmenrigh@omicron /tmp $ sudo ls -laR mpoint/
mpoint/:
total 1572
drwxr-xr-x  3 bmenrigh bmenrigh    1024 Feb 21 07:08 .
drwxrwxrwt 17 root     root        4096 Feb 21 07:27 ..
drwx------  2 root     root       12288 Feb 21 06:56 lost+found
-rw-r--r--  1 bmenrigh bmenrigh 1584970 Feb 21 07:08 where.gif

mpoint/lost+found:
total 2537
-rw-r--r-- 1 bmenrigh bmenrigh 2573106 Feb 21 07:08 '#13'
drwx------ 2 root     root       12288 Feb 21 06:56  .
drwxr-xr-x 3 bmenrigh bmenrigh    1024 Feb 21 07:08  ..
```

Which is a png:
```
$ sudo file mpoint/lost+found/\#13
mpoint/lost+found/#13: PNG image data, 1024 x 627, 8-bit/color RGBA, non-interlaced
```

This lost inode 13 is the flag:
`bmenrigh@omicron /tmp $ sudo cp mpoint/lost+found/\#13 flag.png`

