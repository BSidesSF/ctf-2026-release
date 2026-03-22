#!/usr/bin/env python3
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
        print("Usage: copy_from_free.py <fat_image> <output_file>", file=sys.stderr)
        return 2

    image_path = sys.argv[1]
    output_path = sys.argv[2]
    free_map_text = sys.stdin.read()

    try:
        cluster_size, blocks = parse_free_map(free_map_text)
        bytes_out = 0
        with open(image_path, "rb") as img, open(output_path, "wb") as out:
            for c, off in blocks:
                img.seek(off)
                chunk = img.read(cluster_size)
                if len(chunk) != cluster_size:
                    raise FreeCopyError(f"Short read on cluster {c}.")
                out.write(chunk)
                bytes_out += len(chunk)

        print(f"Image: {image_path}")
        print(f"Output: {output_path}")
        print(f"Bytes copied: {bytes_out}")
        print(f"Blocks read: {len(blocks)}")
        print(f"Cluster size: {cluster_size}")
        return 0

    except (OSError, FreeCopyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
