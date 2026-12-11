"""Extract human-readable text from Bitcoin coinbase input scripts.

Reads ``coinbase_input_scripts.csv`` (columns: block, script as hex) and writes
``chainmessages/data/messages.json`` (unique human messages) and
``chainmessages/data/stats.json`` (pool tags per year, upgrade signals per
difficulty epoch, totals).

Usage: python -m chainmessages.extract [path/to/coinbase_input_scripts.csv]
"""

from __future__ import annotations

import bisect
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DEFAULT_CSV = ROOT.parent / "coinbase_input_scripts.csv"

# Height of the first block in each year (from mempool.space: last block of the
# previous year + 1). 2009 starts at the Genesis block.
YEAR_START_HEIGHTS = [
    (2009, 0), (2010, 32490), (2011, 100410), (2012, 160037), (2013, 214563),
    (2014, 277996), (2015, 336861), (2016, 391182), (2017, 446033),
    (2018, 501961), (2019, 556459), (2020, 610691), (2021, 663913),
    (2022, 716599), (2023, 769787),
]
_YEAR_HEIGHTS = [h for _, h in YEAR_START_HEIGHTS]

# From this height on (BIP34), the first push of a coinbase script is the
# block height.
BIP34_HEIGHT = 227931

# Known mining-pool tags, matched case-insensitively. First match wins.
POOL_TAGS: list[tuple[str, str]] = [
    ("Eligius", r"eligius"),
    ("Slush Pool", r"slush"),
    ("BTC Guild", r"btc ?guild"),
    ("GHash.IO", r"ghash\.io"),
    ("BitMinter", r"bitminter"),
    ("ASICMiner", r"asicminer"),
    ("50BTC", r"50btc"),
    ("Ozcoin", r"ozco\.?in"),
    ("BTCC", r"/btcc/|btcchina"),
    ("KnCMiner", r"kncminer"),
    ("F2Pool (Discus Fish)", r"七彩神仙鱼|f2pool|discus ?fish"),
    ("AntPool", r"antpool"),
    ("BitFury", r"bitfury"),
    ("BW Pool", r"bw ?pool|bw\.com"),
    ("Bitcoin.com", r"pool\.bitcoin\.com"),
    ("BTC.com", r"btc\.com"),
    ("ViaBTC", r"viabtc"),
    ("BitClub", r"bitclub"),
    ("Bixin / HaoBTC", r"bixin|haobtc"),
    ("Huobi", r"huobi"),
    ("Poolin", r"poolin"),
    ("Binance Pool", r"binance"),
    ("OKEx Pool", r"okex|okkong|okpool"),
    ("1THash / 58COIN", r"1thash|58coin"),
    ("Foundry USA", r"foundry(?: usa pool)?"),
    ("Luxor", r"luxor"),
    ("MARA Pool", r"mara ?pool"),
    ("SBI Crypto", r"sbi ?crypto"),
    ("SpiderPool", r"spiderpool"),
    ("Braiins Pool", r"braiins"),
    ("BTC.TOP", r"btc\.top"),
    ("CKPool", r"ckpool"),
    ("EclipseMC", r"eclipsemc|\bemc us\d"),
    ("CoinLab", r"coinlab"),
    ("Bitparking", r"bitparking"),
    ("Lubian", r"lubian"),
    ("Bitdeer", r"bitdeer"),
    ("NovaBlock", r"novablock"),
    ("Kano", r"kano"),
]
_POOL_PATTERNS = [(name, re.compile(rx, re.IGNORECASE)) for name, rx in POOL_TAGS]

# Protocol-upgrade signals written into coinbase text, counted per difficulty
# epoch to chart the scaling debate.
SIGNALS: list[tuple[str, str]] = [
    ("P2SH (BIP16)", r"/p2sh/"),
    ("BIP100", r"bip100"),
    ("Bitcoin Unlimited (EB/AD)", r"/eb\d+/|/ad\d+/"),
    ("Big blocks / 8MB", r"big ?blocks|/8m/|bv8000000"),
    ("New York Agreement (NYA)", r"\bnya\b"),
    ("SegWit", r"segwit"),
    ("Taproot", r"taproot"),
]
_SIGNAL_PATTERNS = [(name, re.compile(rx, re.IGNORECASE)) for name, rx in SIGNALS]
EPOCH = 2016

# Tags, signals, miner signatures and URLs are removed before deciding whether
# the rest of a text run is a human message.
_BOILERPLATE = re.compile(
    "|".join(
        [rx for _, rx in POOL_TAGS]
        + [rx for _, rx in SIGNALS]
        + [
            r"mined by\s*\S*",
            r"hi from\s*\S*",
            r"\S+\.(?:com|org|net|io|top|cn|in|pl|ru)\S*",
            r"\bstratum\w*|nodestratum|poolserverj|bip\d+|/\w{1,6}/",
            r"op_eval|2av0id51pct|bebop|extblk|#dropgold",
        ]
    ),
    re.IGNORECASE,
)

MIN_RUN = 4
_WORD = re.compile(r"[^\W\d_]{2,}")
_NUMBER = re.compile(r"(?<!\w)\d[\d,.]*(?!\w)")
_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
_URL = re.compile(r"https?://|www\.|\.(com|org|net|io)\b", re.IGNORECASE)


def year_for_height(height: int) -> int:
    return YEAR_START_HEIGHTS[bisect.bisect_right(_YEAR_HEIGHTS, height) - 1][0]


def text_runs(data: bytes, min_len: int = MIN_RUN) -> list[str]:
    """Return runs of printable characters (UTF-8 aware) of at least min_len.

    Text in coinbase scripts is not always aligned to script pushes, so the raw
    bytes are scanned. If one of the first three characters is just the
    push-length byte of the rest of the run (e.g. 'E' = 69 before the Genesis
    headline), it and anything before it are dropped.
    """
    text = data.decode("utf-8", errors="replace")
    runs, current = [], []
    for ch in text + "\x00":
        if ch != "\ufffd" and ch.isprintable():
            current.append(ch)
            continue
        run = "".join(current)
        current = []
        for i, c in enumerate(run[:3]):
            if ord(c) == len(run[i + 1 :].encode("utf-8")):
                run = run[i + 1 :]
                break
        run = re.sub(r"\s+", " ", run).strip()
        if len(run) >= min_len:
            runs.append(run)
    return runs


def block_texts(script_hex: str, height: int) -> list[str]:
    try:
        raw = bytes.fromhex(script_hex)
    except ValueError:
        return []
    if height >= BIP34_HEIGHT and raw and 1 <= raw[0] <= 8:
        raw = raw[1 + raw[0] :]
    return text_runs(raw)


def is_message(text: str) -> bool:
    """Heuristic: does this look like natural language rather than a tag or
    random extranonce bytes?"""
    if _CJK.search(text):
        return len(_CJK.findall(text)) >= 4
    words = _WORD.findall(text)
    if text.count(" ") < 2 or len(text) < 12:
        return False
    if sum(1 for w in words if len(w) >= 3) < 2:
        return False
    letters = sum(len(w) for w in words)
    # Standalone numbers ("6948752 km") are part of a sentence, not noise.
    core = _NUMBER.sub("", text)
    return letters / len(core) >= 0.6 and max(len(w) for w in words) >= 4


def message_text(run: str) -> str | None:
    """Return the human message in a text run, or None if it is only
    boilerplate/noise. Noisy runs are split on '/' and the readable parts kept."""
    cleaned = re.sub(r"\s+", " ", _BOILERPLATE.sub(" ", run)).strip()
    # Repeated slashes separate text from padding; single slashes can be part
    # of a message (e.g. the date in the Genesis headline).
    parts = [p.strip(" /") for p in re.split(r"/{2,}", cleaned)]
    good = [p for p in parts if is_message(p)]
    if len(parts) == 1 and good:
        return run
    if not good:
        good = [p.strip() for p in cleaned.split("/") if is_message(p.strip())]
    return " / ".join(good) if good else None


def pool_for(text: str) -> str | None:
    for name, pattern in _POOL_PATTERNS:
        if pattern.search(text):
            return name
    return None


def extract(csv_path: Path) -> tuple[list[dict], dict]:
    messages: dict[str, dict] = {}
    pools_by_year: dict[int, Counter] = defaultdict(Counter)
    blocks_by_year: Counter = Counter()
    blocks_with_text_by_year: Counter = Counter()
    blocks_with_message_by_year: Counter = Counter()
    signals_by_epoch: dict[int, Counter] = defaultdict(Counter)
    blocks_by_epoch: Counter = Counter()
    unidentified: Counter = Counter()
    max_height = 0

    with csv_path.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            height = int(row["block"])
            max_height = max(max_height, height)
            year = year_for_height(height)
            epoch = height // EPOCH
            blocks_by_year[year] += 1
            blocks_by_epoch[epoch] += 1
            runs = block_texts(row["script"] or "", height)
            if runs:
                blocks_with_text_by_year[year] += 1
            joined = " ".join(runs)
            pool = pool_for(joined)
            pools_by_year[year][pool or "Unidentified"] += 1
            for name, pattern in _SIGNAL_PATTERNS:
                if pattern.search(joined):
                    signals_by_epoch[epoch][name] += 1

            has_message = False
            for run in runs:
                text = message_text(run)
                if text is None:
                    if pool is None and len(run) >= 6:
                        unidentified[run] += 1
                    continue
                has_message = True
                key = text.lower()
                entry = messages.get(key)
                if entry is None:
                    messages[key] = {
                        "text": text,
                        "first_block": height,
                        "last_block": height,
                        "count": 1,
                        "year": year,
                        "pool": pool,
                        "has_url": bool(_URL.search(text)),
                    }
                else:
                    entry["count"] += 1
                    entry["last_block"] = height
            if has_message:
                blocks_with_message_by_year[year] += 1

    stats = {
        "total_blocks": sum(blocks_by_year.values()),
        "max_block": max_height,
        "unique_messages": len(messages),
        "years": [
            {
                "year": y,
                "blocks": blocks_by_year[y],
                "blocks_with_text": blocks_with_text_by_year[y],
                "blocks_with_message": blocks_with_message_by_year[y],
                "pools": dict(pools_by_year[y].most_common()),
            }
            for y in sorted(blocks_by_year)
        ],
        "signals": [name for name, _ in SIGNALS],
        "epochs": [
            {
                "epoch": e,
                "start_block": e * EPOCH,
                "blocks": blocks_by_epoch[e],
                "signals": dict(signals_by_epoch[e]),
            }
            for e in sorted(blocks_by_epoch)
        ],
        "top_unidentified_runs": unidentified.most_common(60),
    }
    ordered = sorted(messages.values(), key=lambda m: m["first_block"])
    return ordered, stats


def main(argv: list[str]) -> None:
    csv_path = Path(argv[1]) if len(argv) > 1 else DEFAULT_CSV
    messages, stats = extract(csv_path)
    DATA_DIR.mkdir(exist_ok=True)
    (DATA_DIR / "messages.json").write_text(
        json.dumps(messages, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (DATA_DIR / "stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"blocks: {stats['total_blocks']}, unique messages: {len(messages)}")


if __name__ == "__main__":
    main(sys.argv)
