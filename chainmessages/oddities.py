"""Verify the facts behind the "oddities" stories against the chain.

Each function backs one story's deep dive: the 2010 overflow arithmetic,
hand-made burn addresses, duplicate coinbases (BIP30), the 2015 puzzle
transaction, Ordinals inscriptions and an OP_RETURN census of one block.

Usage: python -m chainmessages.oddities  ->  chainmessages/data/oddities.json
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter

from chainmessages import txdata
from chainmessages.dice import address_stats

OUT = txdata.ROOT / "data" / "oddities.json"
BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

PUZZLE_TX = "08389f34c98c606322740c0be6a7125d9860bb8d5cb182c02f98461e5fa6cd15"
INSCRIPTION_0_TX = "6fb976ab49dcec017f1e201e84395983204ae1a7c2abf7ced0a85d692e442799"
WIZARD_BLOCK = 774_628
CENSUS_BLOCK = 900_000
BURN_ADDRESSES = {"1CounterpartyXXXXXXXXXXXXXXXUWLpVr": "X", "1BitcoinEaterAddressDontSendf59kuE": "f"}
# Pairs of blocks whose coinbase transactions have the same txid.
BIP30_PAIRS = [(91_812, 91_842), (91_722, 91_880)]


def _json(name: str, url: str):
    return json.loads(txdata.cached(name, url))


def block_hash(height: int) -> str:
    return txdata.cached(f"height_{height}.txt", f"{txdata.API}/block-height/{height}").decode().strip()


# ------------------------------------------------------------ overflow (2010)

def wrap_int64(value: int) -> int:
    """Interpret an integer as a signed 64-bit value, as C++ did in 2010."""
    value &= (1 << 64) - 1
    return value - (1 << 64) if value >= 1 << 63 else value


# -------------------------------------------------------------- burn address

def base58_decode(text: str) -> bytes:
    number = 0
    for char in text:
        number = number * 58 + BASE58.index(char)
    return number.to_bytes(25, "big")


def base58check(payload: bytes) -> str:
    data = payload + hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    number, out = int.from_bytes(data, "big"), ""
    while number:
        number, rem = divmod(number, 58)
        out = BASE58[rem] + out
    return "1" * (len(data) - len(data.lstrip(b"\0"))) + out


def burn_address(text: str, pad: str = "1") -> str:
    """Turn readable text into a valid address that was built from text, not a key.

    The text is padded to address length and decoded. Its first 21 bytes
    become the payload, and only the checksum is recomputed, which changes
    the last few characters. Different padding gives different, equally
    valid addresses. This reproduces how such addresses are made; it does not
    prove that no matching key exists, only that finding one would require a
    hash preimage.
    """
    address = base58check(base58_decode(text + pad * (34 - len(text)))[:21])
    if not address.startswith(text):
        raise ValueError(f"padding {pad!r} does not keep {text!r} intact")
    return address


# ----------------------------------------------------------------- BIP30

def coinbase_txid(height: int) -> str:
    h = block_hash(height)
    return _json(f"txids_{h}.json", f"{txdata.API}/block/{h}/txids")[0]


def duplicate_coinbases() -> list[dict]:
    return [
        {"first": a, "second": b, "txid": coinbase_txid(a), "same": coinbase_txid(a) == coinbase_txid(b)}
        for a, b in BIP30_PAIRS
    ]


# --------------------------------------------------------------- puzzle

def puzzle_status() -> dict:
    tx = _json(f"{PUZZLE_TX}.json", f"{txdata.API}/tx/{PUZZLE_TX}")
    spends = _json(f"{PUZZLE_TX}.outspends.json", f"{txdata.API}/tx/{PUZZLE_TX}/outspends")
    return {
        "outputs": len(tx["vout"]),
        "total_btc": sum(o["value"] for o in tx["vout"]) / 1e8,
        "block": tx["status"]["block_height"],
        "unspent": [i + 1 for i, s in enumerate(spends) if not s["spent"]],
    }


# -------------------------------------------------------------- ordinals

def _script_items(script: bytes):
    """Yield ('op', code) or ('push', data) for each element of a script."""
    i = 0
    while i < len(script):
        op = script[i]
        i += 1
        if 1 <= op <= 78:
            size = op
            if op >= 76:
                width = {76: 1, 77: 2, 78: 4}[op]
                size = int.from_bytes(script[i : i + width], "little")
                i += width
            yield "push", script[i : i + size]
            i += size
        else:
            yield "op", op


def inscription(tapscript: bytes) -> tuple[str, bytes] | None:
    """Parse an Ordinals envelope: OP_FALSE OP_IF "ord" <1> <type> <0> <body…> OP_ENDIF."""
    items = list(_script_items(tapscript))
    for k in range(len(items) - 2):
        if items[k] == ("op", 0) and items[k + 1] == ("op", 0x63) and items[k + 2] == ("push", b"ord"):
            content_type, body, in_body = "", b"", False
            for kind, value in items[k + 3 :]:
                if kind == "op" and value == 0x68:  # OP_ENDIF
                    return content_type, body
                if in_body and kind == "push":
                    body += value
                elif kind == "op" and value == 0:  # separates the fields from the body
                    in_body = True
                elif kind == "push" and value == b"\x01":
                    content_type = None  # the next push is the content type
                elif kind == "push" and content_type is None:
                    content_type = value.decode()
    return None


def inscription_of(tx: dict) -> tuple[str, bytes] | None:
    witness = tx["vin"][0].get("witness") or []
    return inscription(bytes.fromhex(witness[1])) if len(witness) >= 2 else None


def largest_tx(height: int) -> dict:
    h = block_hash(height)
    txs = []
    for start in range(0, _json(f"block_{h}.json", f"{txdata.API}/block/{h}")["tx_count"], 25):
        txs += _json(f"txs_{h}_{start}.json", f"{txdata.API}/block/{h}/txs/{start}")
    return max(txs, key=lambda t: t["weight"])


# ------------------------------------------------------------- OP_RETURN

_varint = txdata._varint


def block_transactions(raw: bytes) -> list[bytes]:
    """Split a raw block into its raw transactions."""
    count, i = _varint(raw, 80)
    txs = []
    for _ in range(count):
        start = i
        i += 4
        segwit = raw[i] == 0 and raw[i + 1] == 1
        if segwit:
            i += 2
        n_in, i = _varint(raw, i)
        for _ in range(n_in):
            size, i = _varint(raw, i + 36)
            i += size + 4
        n_out, i = _varint(raw, i)
        for _ in range(n_out):
            size, i = _varint(raw, i + 8)
            i += size
        if segwit:
            for _ in range(n_in):
                items, i = _varint(raw, i)
                for _ in range(items):
                    size, i = _varint(raw, i)
                    i += size
        i += 4
        txs.append(raw[start:i])
    return txs


def op_return_protocol(script: bytes) -> str:
    data = b"".join(txdata.script_pushes(script[1:]))
    if script[1:2] == b"\x5d":  # OP_13 marks a Runes message
        return "Runes"
    if data.startswith(b"omni"):
        return "Omni (e.g. Tether)"
    if data.startswith(b"DOCPROOF"):
        return "Proof of Existence"
    if len(data) == 32:
        return "32-byte hash (timestamps, commitments)"
    if data and all(32 <= b < 127 for b in data):
        return "readable text"
    return "other"


def op_return_census(height: int) -> dict:
    h = block_hash(height)
    raw = txdata.cached(f"rawblock_{h}.bin", f"{txdata.API}/block/{h}/raw")
    txs = block_transactions(raw)
    protocols, with_data = Counter(), 0
    for tx in txs:
        scripts = [s for _, s in txdata.output_scripts(tx) if s[:1] == b"\x6a"]
        with_data += bool(scripts)
        protocols.update(op_return_protocol(s) for s in scripts)
    return {"height": height, "transactions": len(txs), "with_op_return": with_data, "protocols": dict(protocols)}


def main() -> None:
    inscription_0 = inscription_of(_json(f"{INSCRIPTION_0_TX}.json", f"{txdata.API}/tx/{INSCRIPTION_0_TX}"))
    wizard = largest_tx(WIZARD_BLOCK)
    wizard_inscription = inscription_of(wizard)
    result = {
        "overflow_sum": wrap_int64(2 * 9_223_372_036_854_277_039),
        "burn_addresses": {
            a: {**address_stats(a), "rebuilt": burn_address(a[:-6], pad) == a}
            for a, pad in BURN_ADDRESSES.items()
        },
        "bip30": duplicate_coinbases(),
        "puzzle": puzzle_status(),
        "inscription_0": {"content_type": inscription_0[0], "bytes": len(inscription_0[1])},
        "wizard": {
            "txid": wizard["txid"],
            "weight": wizard["weight"],
            "size": wizard["size"],
            "content_type": wizard_inscription[0] if wizard_inscription else None,
            "bytes": len(wizard_inscription[1]) if wizard_inscription else None,
        },
        "census": op_return_census(CENSUS_BLOCK),
    }
    OUT.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
