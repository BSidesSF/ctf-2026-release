#!/usr/bin/env python3
import os
import re
import sys
from typing import List, Tuple


class FreeCopyError(Exception):
    pass


def parse_free_map(text: str) -> Tuple[int, List[Tuple[int, int]]]:
    cluster_size = None
    blocks: List[Tuple[int, int]] = []
    seen_clusters = set()

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue

        m = re.fullmatch(r"Cluster size:\s+(\d+)\s+bytes", line)
        if m:
            cluster_size = int(m.group(1))
            continue

        m = re.search(r"cluster=(\d+)\s+sector=\d+\s+offset=0x([0-9a-fA-F]+)", line)
        if m:
            c = int(m.group(1))
            off = int(m.group(2), 16)
            if c not in seen_clusters:
                seen_clusters.add(c)
                blocks.append((c, off))

    if cluster_size is None:
        raise FreeCopyError(
            "Missing 'Cluster size: ... bytes' in stdin. Use full output from freespace.py."
        )

    if cluster_size <= 0:
        raise FreeCopyError(f"Invalid cluster size parsed from stdin: {cluster_size}")

    if not blocks:
        raise FreeCopyError(
            "No cluster offset lines found on stdin. Do not use --ranges-only; use full freespace.py output."
        )

    return cluster_size, blocks


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: copy_to_free.py <fat_image> <input_file>", file=sys.stderr)
        return 2

    image_path = sys.argv[1]
    input_path = sys.argv[2]

    free_map_text = sys.stdin.read()

    try:
        cluster_size, blocks = parse_free_map(free_map_text)
        payload_size = os.path.getsize(input_path)
        capacity = len(blocks) * cluster_size
        if payload_size > capacity:
            raise FreeCopyError(
                f"Input file is too large ({payload_size} bytes), free capacity is {capacity} bytes."
            )

        written = 0
        used_blocks = 0
        with open(input_path, "rb") as src, open(image_path, "r+b") as img:
            for _, off in blocks:
                chunk = src.read(cluster_size)
                if not chunk:
                    break
                img.seek(off)
                img.write(chunk)
                written += len(chunk)
                used_blocks += 1

        print(f"Image: {image_path}")
        print(f"Input: {input_path}")
        print(f"Bytes written: {written}")
        print(f"Blocks used: {used_blocks}")
        print(f"Cluster size: {cluster_size}")
        return 0

    except (OSError, FreeCopyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
