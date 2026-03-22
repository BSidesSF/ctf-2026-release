## `turn-back-the-clock` -- a BTRFS subvolume "forensics" challenge

First decompress with `xz -d clock.bin.xz` and then see what it is:
```
$ file clock.bin
clock.bin: BTRFS Filesystem sectorsize 4096, nodesize 16384, leafsize 16384, UUID=667cc5a3-d859-4b42-8f91-14b1b9fd7be4, 9498624/536870912 bytes used, 1 devices
```

Okay it's a BTRFS filesystem. If we mount it:
```
$ sudo mount -o loop clock.bin mnt/
```

Then we see:
```
$ ls mnt/
Alien Civilization2.jpg    Reflection Lake2.jpg      globe.jpg
Crome Planet.jpg           Reflection lakeredo2.jpg  globe2.jpg
Floating Cities.jpg        SmoothLagoon.jpg          hightechmountainpass.jpg
Fog-Mountain.jpg           SpectacularOcean2.jpg     icyechain2[3200x2400].jpg
Frozen Valley2.jpg         Torus Lake.jpg            metal lake4.jpg
Frozen Valley3.jpg         Tree Dawn.jpg             nmw3.jpg
IceRiver.jpg               WaterChain2.jpg           nmw4.jpg
Iceotopia3.jpg             acid factory 2.jpg        nmw6.jpg
Industrial water.jpg       chain planet.jpg          rainbowmountains.jpg
Industry2.jpg              clawlane.jpg              shapebubble.jpg
Light Water.jpg            coneworld4.jpg            shapebubbleenhanced.jpg
Lunar Eclips2.jpg          coneworld6.jpg            water chain.jpg
Metalicy.jpg               desert mirage2.jpg        water protrusion.jpg
MountainLake.jpg           eveningmountainlake.jpg   water protrusion2.jpg
MyanDream.jpg              eveningmountainlake2.jpg  watergloberings.jpg
Pastel Lake of Globes.jpg  eveningmountainlake3.jpg
```

The flag isn't among these files.

The `turn-back-the-clock` name is a hint that there may be a backup we can restore from. BTRFS makes this possible via subvolume snapshots.  We can list all the subvolumes like so:

```
$ sudo btrfs subvolume list mnt/
ID 256 gen 2142 top level 5 path @root
ID 257 gen 2140 top level 5 path @backup
```

And we can see the default is `@root`:
```
$ sudo btrfs subvolume get-default mnt/
ID 256 gen 2142 top level 5 path @root
```

So all we need to do is mount volume id 257 instead:
```
$ sudo mount -o loop,subvolid=257 clock.bin mnt/
```

Now we see the flag file:
```
$ ls -lan mnt/flag.tiff
-rw-r--r-- 1 1000 1000 1920299 Feb 19 07:46 mnt/flag.tiff
```


