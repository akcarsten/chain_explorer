"""Fetch raw Bitcoin transactions and decode data embedded in their outputs.

Raw transactions come from the public mempool.space API and are cached in
``chainmessages/data/cache`` so the pipeline only hits the network once.
"""

from __future__ import annotations

import json
import time
import urllib.request
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE_DIR = ROOT / "data" / "cache"
API = "https://mempool.space/api"


def get(url: str) -> bytes:
    """GET a URL, retrying transient network errors."""
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "chainmessages"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read()
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("unreachable")


def cached(name: str, url: str) -> bytes:
    path = CACHE_DIR / name
    if path.exists():
        return path.read_bytes()
    data = get(url)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    time.sleep(0.3)
    return data


def raw_tx(txid: str) -> bytes:
    return bytes.fromhex(cached(f"{txid}.hex", f"{API}/tx/{txid}/hex").decode().strip())


def tx_status(txid: str) -> dict:
    return json.loads(cached(f"{txid}.status.json", f"{API}/tx/{txid}/status"))


def _varint(data: bytes, i: int) -> tuple[int, int]:
    first = data[i]
    if first < 0xFD:
        return first, i + 1
    width = {0xFD: 2, 0xFE: 4, 0xFF: 8}[first]
    return int.from_bytes(data[i + 1 : i + 1 + width], "little"), i + 1 + width


def output_scripts(tx: bytes) -> list[tuple[int, bytes]]:
    """Return (value in satoshis, scriptPubKey) for each output of a raw tx."""
    i = 4
    segwit = tx[i] == 0 and tx[i + 1] == 1
    if segwit:
        i += 2
    n_in, i = _varint(tx, i)
    for _ in range(n_in):
        i += 36
        size, i = _varint(tx, i)
        i += size + 4
    n_out, i = _varint(tx, i)
    outputs = []
    for _ in range(n_out):
        value = int.from_bytes(tx[i : i + 8], "little")
        size, i = _varint(tx, i + 8)
        outputs.append((value, tx[i : i + size]))
        i += size
    return outputs


def script_pushes(script: bytes) -> list[bytes]:
    pushes, i = [], 0
    while i < len(script):
        op = script[i]
        i += 1
        if 1 <= op <= 75:
            size = op
        elif op in (76, 77, 78):
            width = {76: 1, 77: 2, 78: 4}[op]
            size = int.from_bytes(script[i : i + width], "little")
            i += width
        else:
            continue
        pushes.append(script[i : i + size])
        i += size
    return pushes


def multisig_payload(tx: bytes) -> bytes:
    """Concatenate the fake public keys of bare multisig outputs (the format
    of the 2013 'Satoshi' uploader tool)."""
    data = b""
    for _, script in output_scripts(tx):
        if script and script[-1] == 0xAE:  # OP_CHECKMULTISIG
            data += b"".join(script_pushes(script))
    return data


def uploader_file(tx: bytes) -> tuple[bytes, bool]:
    """Decode an uploader payload: 4-byte length, 4-byte CRC32, data.
    Returns the data and whether the checksum matched."""
    payload = multisig_payload(tx)
    length = int.from_bytes(payload[:4], "little")
    checksum = int.from_bytes(payload[4:8], "little")
    data = payload[8 : 8 + length]
    return data, zlib.crc32(data) == checksum


def p2pkh_payload(tx: bytes) -> bytes:
    """Concatenate 20-byte 'addresses' of P2PKH outputs, where fake addresses
    were used to store data."""
    data = b""
    for _, script in output_scripts(tx):
        if len(script) == 25 and script[:3] == b"\x76\xa9\x14" and script[-2:] == b"\x88\xac":
            data += script[3:23]
    return data


def op_return_payload(tx: bytes) -> bytes:
    data = b""
    for _, script in output_scripts(tx):
        if script[:1] == b"\x6a":
            data += b"".join(script_pushes(script[1:]))
    return data


def yenc_decode(text: bytes) -> bytes:
    """Decode a single-part yEnc block (=ybegin ... =yend)."""
    lines = text.split(b"\n")
    body = [ln.rstrip(b"\r") for ln in lines if not ln.startswith((b"=ybegin", b"=yend", b"=ypart"))]
    out, escape = bytearray(), False
    for byte in b"".join(body):
        if escape:
            out.append((byte - 64 - 42) % 256)
            escape = False
        elif byte == ord("="):
            escape = True
        else:
            out.append((byte - 42) % 256)
    return bytes(out)
