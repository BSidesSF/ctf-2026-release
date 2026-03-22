#!/usr/bin/env python3
"""
Minimal FAT free-space parser.

FAT on-disk layout (logical):
1) Reserved region (starts at sector 0, includes boot sector + BPB fields)
2) FAT region(s) (usually 2 copies)
3) Root directory region (FAT12/16 only; fixed-size table of 32-byte entries)
4) Data region (cluster 2 is the first usable data cluster)

The FAT itself is an array indexed by cluster number:
- FAT[cluster] == 0 means the cluster is free.
- Non-zero usually means allocated or special marker (bad/reserved/end-of-chain).
This script only needs to identify free clusters, so it checks for value == 0.
"""

import argparse
import struct
import sys
from typing import Dict, List, Tuple


class FATParseError(Exception):
    pass


def u8(buf: bytes, off: int) -> int:
    return struct.unpack_from('<B', buf, off)[0]


def u16(buf: bytes, off: int) -> int:
    return struct.unpack_from('<H', buf, off)[0]


def u32(buf: bytes, off: int) -> int:
    return struct.unpack_from('<I', buf, off)[0]


def parse_bpb(boot: bytes) -> Dict[str, int]:
    # BPB (BIOS Parameter Block) is stored in the boot sector.
    # Offsets below are standard FAT BPB offsets.
    if len(boot) < 512:
        raise FATParseError('Boot sector is too small.')

    if boot[510:512] != b'\x55\xaa':
        raise FATParseError('Missing boot sector signature 0x55AA.')

    bps = u16(boot, 11)       # Bytes per sector (typically 512, 1024, 2048, or 4096)
    spc = u8(boot, 13)        # Sectors per cluster (cluster size = bps * spc)
    rsvd = u16(boot, 14)      # Reserved sectors before FAT region (includes boot sector)
    nfats = u8(boot, 16)      # Number of FAT copies
    root_entries = u16(boot, 17)  # FAT12/16 fixed root dir entry count (32 bytes each)
    total16 = u16(boot, 19)   # Total sectors if fits in 16-bit field; else 0
    media = u8(boot, 21)      # Media descriptor byte
    fatsz16 = u16(boot, 22)   # Sectors per FAT for FAT12/16; FAT32 may store 0 here
    total32 = u32(boot, 32)   # 32-bit total sectors if total16 == 0
    fatsz32 = u32(boot, 36)   # Sectors per FAT for FAT32
    root_cluster = u32(boot, 44)  # FAT32 root dir start cluster (usually 2)

    total_sectors = total16 if total16 != 0 else total32
    fat_size = fatsz16 if fatsz16 != 0 else fatsz32

    if bps == 0 or spc == 0 or total_sectors == 0 or fat_size == 0:
        raise FATParseError('Invalid BPB values (zero field where non-zero expected).')

    # FAT12/16 root dir is a fixed table; FAT32 root_entries is usually 0.
    root_dir_sectors = ((root_entries * 32) + (bps - 1)) // bps

    # Subtract non-data regions to find data region size.
    data_sectors = total_sectors - (rsvd + (nfats * fat_size) + root_dir_sectors)
    if data_sectors <= 0:
        raise FATParseError('Computed non-positive data region size.')

    # Number of addressable data clusters. FAT type is chosen by this count.
    cluster_count = data_sectors // spc

    if cluster_count < 4085:
        fat_type = 'FAT12'
    elif cluster_count < 65525:
        fat_type = 'FAT16'
    else:
        fat_type = 'FAT32'

    # First sector corresponding to cluster #2.
    first_data_sector = rsvd + (nfats * fat_size) + root_dir_sectors

    return {
        'bytes_per_sector': bps,
        'sectors_per_cluster': spc,
        'reserved_sectors': rsvd,
        'num_fats': nfats,
        'root_entries': root_entries,
        'total_sectors': total_sectors,
        'media': media,
        'fat_size_sectors': fat_size,
        'root_dir_sectors': root_dir_sectors,
        'data_sectors': data_sectors,
        'cluster_count': cluster_count,
        'first_data_sector': first_data_sector,
        'fat_type': fat_type,
        'root_cluster': root_cluster,
    }


def read_fat_entries(image: bytes, bpb: Dict[str, int]) -> List[int]:
    bps = bpb['bytes_per_sector']
    # FAT starts right after reserved sectors.
    fat_off = bpb['reserved_sectors'] * bps
    fat_len = bpb['fat_size_sectors'] * bps
    fat = image[fat_off:fat_off + fat_len]

    if len(fat) != fat_len:
        raise FATParseError('FAT region truncated in image.')

    cluster_count = bpb['cluster_count']
    fat_type = bpb['fat_type']

    entries: List[int] = []

    # Data clusters are numbered 2..(cluster_count+1).
    # FAT[0] and FAT[1] are reserved entries, so we skip them.
    for cluster in range(2, cluster_count + 2):
        if fat_type == 'FAT12':
            # FAT12 uses 12-bit entries packed in byte stream.
            # Two entries occupy 3 bytes:
            #   bytes: [b0, b1, b2]
            #   even cluster value = b0 + ((b1 & 0x0F) << 8)
            #   odd  cluster value = (b1 >> 4) + (b2 << 4)
            # This is why offset is floor(cluster * 1.5).
            off = (cluster * 3) // 2
            if off + 1 >= len(fat):
                raise FATParseError('FAT12 entry lookup exceeds FAT size.')
            pair = fat[off] | (fat[off + 1] << 8)
            if cluster & 1:
                # Odd cluster: use high 12 bits from the 16-bit pair.
                value = (pair >> 4) & 0x0FFF
            else:
                # Even cluster: use low 12 bits from the 16-bit pair.
                value = pair & 0x0FFF
        elif fat_type == 'FAT16':
            # FAT16 has 16-bit little-endian entries.
            off = cluster * 2
            if off + 1 >= len(fat):
                raise FATParseError('FAT16 entry lookup exceeds FAT size.')
            value = u16(fat, off)
        elif fat_type == 'FAT32':
            # FAT32 stores 32-bit entries, but top 4 bits are reserved.
            off = cluster * 4
            if off + 3 >= len(fat):
                raise FATParseError('FAT32 entry lookup exceeds FAT size.')
            value = u32(fat, off) & 0x0FFFFFFF
        else:
            raise FATParseError(f'Unsupported FAT type: {fat_type}')

        entries.append(value)

    return entries


def cluster_to_sector(cluster: int, bpb: Dict[str, int]) -> int:
    # Cluster numbering begins at 2, so subtract 2 to get data-region index.
    return bpb['first_data_sector'] + (cluster - 2) * bpb['sectors_per_cluster']


def format_ranges(sorted_clusters: List[int]) -> List[Tuple[int, int]]:
    if not sorted_clusters:
        return []

    ranges: List[Tuple[int, int]] = []
    start = sorted_clusters[0]
    prev = start

    for cur in sorted_clusters[1:]:
        if cur == prev + 1:
            prev = cur
            continue
        ranges.append((start, prev))
        start = cur
        prev = cur

    ranges.append((start, prev))
    return ranges


def human_size(n: int) -> str:
    units = ['B', 'KiB', 'MiB', 'GiB', 'TiB']
    value = float(n)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            return f'{value:.2f} {unit}'
        value /= 1024.0
    return f'{n} B'


def main() -> int:
    parser = argparse.ArgumentParser(
        description='List free blocks (clusters) in a FAT filesystem image and total unused space.'
    )
    parser.add_argument('image', nargs='?', default='fat.bin', help='Path to FAT image (default: fat.bin)')
    parser.add_argument(
        '--ranges-only',
        action='store_true',
        help='Print contiguous free cluster ranges instead of every free cluster.'
    )
    args = parser.parse_args()

    try:
        with open(args.image, 'rb') as f:
            image = f.read()

        boot = image[:512]
        bpb = parse_bpb(boot)
        fat_entries = read_fat_entries(image, bpb)

        # FAT entry meaning summary (common values):
        # - 0x0000             : free cluster
        # - non-zero           : allocated or special marker
        # - bad cluster marker : 0x0FF7 (FAT12), 0xFFF7 (FAT16), 0x0FFFFFF7 (FAT32)
        # - end-of-chain range : 0x0FF8..0x0FFF, 0xFFF8..0xFFFF, 0x0FFFFFF8..0x0FFFFFFF
        # For free-space accounting, we only need value == 0.
        free_clusters = [i + 2 for i, v in enumerate(fat_entries) if v == 0]

        cluster_size = bpb['bytes_per_sector'] * bpb['sectors_per_cluster']
        free_bytes = len(free_clusters) * cluster_size

        print(f"Image: {args.image}")
        print(f"FAT type: {bpb['fat_type']}")
        print(f"Bytes/sector: {bpb['bytes_per_sector']}")
        print(f"Sectors/cluster: {bpb['sectors_per_cluster']}")
        print(f"Cluster size: {cluster_size} bytes")
        print(f"Data clusters: {bpb['cluster_count']}")
        print(f"Free blocks (clusters): {len(free_clusters)}")
        print(f"Total free space: {free_bytes} bytes ({human_size(free_bytes)})")

        if args.ranges_only:
            print('\nFree block ranges (cluster numbers, inclusive):')
            for start, end in format_ranges(free_clusters):
                if start == end:
                    print(f'  {start}')
                else:
                    print(f'  {start}-{end}')
        else:
            print('\nFree block list (cluster numbers):')
            for cluster in free_clusters:
                sector = cluster_to_sector(cluster, bpb)
                byte_off = sector * bpb['bytes_per_sector']
                print(f'  cluster={cluster} sector={sector} offset=0x{byte_off:x}')

        return 0

    except BrokenPipeError:
        return 0
    except (OSError, FATParseError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
