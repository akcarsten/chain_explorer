"""Download the coinbase input script of every block into a CSV file.

The CSV (columns: block, script as hex) is the input of ``chainmessages.extract``.
Scripts come from the public mempool.space API, three requests per block, so a
full download takes days. Re-running the command continues after the last block
already in the file.

Usage: python -m chainmessages.coinbase [END_HEIGHT]   (default: current tip)
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

from chainmessages import txdata
from chainmessages.extract import DEFAULT_CSV


def coinbase_script(height: int) -> str:
    block_hash = txdata.get(f"{txdata.API}/block-height/{height}").decode().strip()
    txid = txdata.get(f"{txdata.API}/block/{block_hash}/txid/0").decode().strip()
    return json.loads(txdata.get(f"{txdata.API}/tx/{txid}"))["vin"][0]["scriptsig"]


def last_height(path: Path) -> int:
    """Return the height in the last row of the CSV, or -1 if there is none."""
    if not path.exists():
        return -1
    with path.open("rb") as fh:
        fh.seek(0, 2)
        # A coinbase script is at most 100 bytes (200 hex characters).
        fh.seek(max(0, fh.tell() - 1024))
        lines = fh.read().splitlines()
    last = lines[-1].split(b",", 1)[0] if lines else b""
    return int(last) if last.isdigit() else -1


def drop_partial_row(path: Path) -> None:
    """Truncate a final line without a newline (an interrupted write) so it is re-downloaded."""
    with path.open("r+b") as fh:
        size = fh.seek(0, 2)
        if size == 0:
            return
        fh.seek(size - 1)
        if fh.read(1) == b"\n":
            return
        tail_start = max(0, size - 1024)
        fh.seek(tail_start)
        tail = fh.read()
        fh.truncate(tail_start + tail.rfind(b"\n") + 1)


def download(path: Path, end: int) -> None:
    if path.exists():
        drop_partial_row(path)
    start = last_height(path) + 1
    is_new = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        if is_new:
            writer.writerow(["block", "script"])
        for height in range(start, end + 1):
            writer.writerow([height, coinbase_script(height)])
            if height % 100 == 0:
                fh.flush()
                print(f"block {height:,} / {end:,}")
    print(f"{path}: blocks up to {max(end, start - 1):,}")


def main(argv: list[str]) -> None:
    end = int(argv[1]) if len(argv) > 1 else int(txdata.get(f"{txdata.API}/blocks/tip/height"))
    download(DEFAULT_CSV, end)


if __name__ == "__main__":
    main(sys.argv)
