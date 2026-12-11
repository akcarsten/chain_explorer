"""Collect Satoshi Dice bet-address statistics from mempool.space.

Satoshi Dice published "1dice..." vanity addresses; a bet was a payment to
one of them and the payout came back in a second transaction. Counting the
transactions of these addresses shows how much of early Bitcoin's traffic
the game generated.

Usage: python -m chainmessages.dice  ->  chainmessages/data/dice.json
"""

from __future__ import annotations

import json
import string

from chainmessages import txdata

OUT = txdata.ROOT / "data" / "dice.json"
BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def prefixes() -> list[str]:
    # The API returns at most 10 matches per prefix, so walk one level deeper.
    return ["1dice"] + [f"1dice{c}" for c in BASE58]


def addresses() -> list[str]:
    found: set[str] = set()
    for prefix in prefixes():
        data = txdata.cached(f"prefix_{prefix}.json", f"{txdata.API}/address-prefix/{prefix}")
        found.update(json.loads(data))
    return sorted(a for a in found if all(c in string.ascii_letters + string.digits for c in a))


def address_stats(address: str) -> dict:
    data = json.loads(txdata.cached(f"addr_{address}.json", f"{txdata.API}/address/{address}"))
    chain = data["chain_stats"]
    return {
        "address": address,
        "tx_count": chain["tx_count"],
        "received_btc": chain["funded_txo_sum"] / 1e8,
    }


def main() -> None:
    rows = [address_stats(a) for a in addresses()]
    rows = sorted((r for r in rows if r["tx_count"] > 0), key=lambda r: -r["tx_count"])
    OUT.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    total = sum(r["tx_count"] for r in rows)
    print(f"{len(rows)} addresses, {total:,} transactions -> {OUT}")


if __name__ == "__main__":
    main()
