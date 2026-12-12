"""Publish reviewed on-chain files and render the gallery-related HTML.

Only files whose SHA-256 is listed in ``allowlist.json`` are copied from the
private review folder (``chainmessages/artifacts.py`` output) into the site.
"""

from __future__ import annotations

import html
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ALLOWLIST = ROOT / "allowlist.json"
ARTIFACTS = ROOT / "data" / "artifacts.json"
REVIEW = ROOT / "review"
TX_URL = "https://mempool.space/tx/{}"
BLOCK_URL = "https://mempool.space/block/{}"


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def load_artifacts() -> list[dict]:
    if not ARTIFACTS.exists():
        return []
    return json.loads(ARTIFACTS.read_text(encoding="utf-8"))


def artifact(prefix: str) -> dict | None:
    matches = [a for a in load_artifacts() if a["sha256"].startswith(prefix)]
    return matches[0] if len(matches) == 1 else None


def review_file(item: dict) -> Path | None:
    files = list(REVIEW.glob(f"{item['sha256'][:16]}.*"))
    return files[0] if files else None


def publish_images(site_dir: Path) -> list[dict]:
    """Copy allow-listed images to ``site/files`` and return their metadata."""
    if not ALLOWLIST.exists():
        return []
    entries = json.loads(ALLOWLIST.read_text(encoding="utf-8"))["images"]
    out_dir = site_dir / "files"
    out_dir.mkdir(exist_ok=True)
    published = []
    for entry in entries:
        item = artifact(entry["sha256"])
        source = review_file(item) if item and item.get("format") else None
        if not source:
            print(f"skipping {entry['title']}: not found in review folder (run chainmessages.artifacts)")
            continue
        name = f"{item['sha256'][:16]}{source.suffix}"
        shutil.copyfile(source, out_dir / name)
        published.append(entry | {
            "file": f"files/{name}",
            "sha256": item["sha256"],
            "root_tx": item["root_tx"],
            "width": item["width"],
            "height_px": item["height"],
            "bytes": item["bytes"],
        })
    return published


def image_figure(img: dict, prefix: str = "", *, story: bool = False) -> str:
    classes = "tile story-plate" if story else "tile"
    return (
        f'<figure class="{classes}"><a class="plate-image" href="{prefix}{esc(img["file"])}">'
        f'<img src="{prefix}{esc(img["file"])}" alt="{esc(img.get("alt", img["title"]))}" loading="lazy" '
        f'width="{img["width"]}" height="{img["height_px"]}"></a>'
        f'<figcaption><b>{esc(img["title"])}</b> · '
        f'<a href="{BLOCK_URL.format(img["height"])}" rel="noopener nofollow">block {img["height"]:,}</a>'
        f' · {esc(img["date"])}<br>{esc(img["caption"])}<br>'
        f'<span class="muted">{esc(img["method"])} · {img["bytes"]:,} bytes · '
        f'<a href="{TX_URL.format(img["root_tx"])}" rel="noopener nofollow">first tx</a></span>'
        f"</figcaption></figure>"
    )


def tribute_html() -> str:
    item = artifact("deb2cf4ab1")
    source = review_file(item) if item else None
    if not source:
        return ""
    text = source.read_text(encoding="latin-1")
    return (
        f'<figure><pre class="ascii">{esc(text)}</pre><figcaption>Decoded from the 20-byte '
        f'"addresses" of <a href="{TX_URL.format(item["root_tx"])}" rel="noopener nofollow">'
        f"one transaction</a> in block 138,725 (July 2011). Each output stores one line.</figcaption></figure>"
    )


def whitepaper_html() -> str:
    item = artifact("b1674191a8")
    if not item:
        return ""
    return (
        '<table><tbody>'
        f'<tr><th>Transaction</th><td><a href="{TX_URL.format(item["root_tx"])}" rel="noopener nofollow">'
        f'{esc(item["root_tx"][:16])}…</a> (block 230,009, 6 April 2013)</td></tr>'
        f'<tr><th>Decoded size</th><td>{item["bytes"]:,} bytes</td></tr>'
        f'<tr><th>SHA-256</th><td class="text">{esc(item["sha256"])}</td></tr>'
        '<tr><th>Matches bitcoin.org</th><td>Yes, byte for byte '
        '(<a href="https://bitcoin.org/bitcoin.pdf">bitcoin.org/bitcoin.pdf</a>)</td></tr>'
        "</tbody></table>"
    )


def dice_rows(data_dir: Path) -> list[dict]:
    path = data_dir / "dice.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def dice_chart(rows: list[dict]) -> str:
    ranked = sorted(rows, key=lambda row: row["tx_count"], reverse=True)[:5]
    if not ranked or ranked[0]["tx_count"] <= 0:
        return ""
    largest = ranked[0]["tx_count"]
    bars = "".join(
        '<li><span class="bar-label">'
        f'<code>{esc(row["address"][:10])}…</code><strong>{row["tx_count"]:,}</strong></span>'
        f'<span class="bar-track" aria-hidden="true"><span style="width:{row["tx_count"] / largest:.2%}">'
        '</span></span></li>'
        for row in ranked
    )
    return (
        '<figure class="story-diagram"><figcaption><b>Most active addresses with the <code>1dice</code> prefix</b>'
        '<br>Confirmed transactions per address, including payouts and later activity.</figcaption>'
        f'<ol class="story-bars">{bars}</ol></figure>'
    )


def dice_table(rows: list[dict], top: int = 15) -> str:
    if not rows:
        return '<p class="muted">Run <code>python -m chainmessages.dice</code> to load address statistics.</p>'
    total = sum(r["tx_count"] for r in rows)
    body = "".join(
        f'<tr><td class="text"><a href="https://mempool.space/address/{esc(r["address"])}" '
        f'rel="noopener nofollow">{esc(r["address"])}</a></td>'
        f'<td>{r["tx_count"]:,}</td><td>{r["received_btc"]:,.0f}</td></tr>'
        for r in rows[:top]
    )
    return (
        f"<p>Across {len(rows)} addresses, the counts sum to <b>{total:,}</b>. A transaction can "
        "touch more than one of these addresses.</p>"
        '<div class="story-table" role="region" aria-label="Satoshi Dice address statistics" tabindex="0">'
        "<table><thead><tr><th>Address</th><th>Transactions</th><th>BTC received</th></tr></thead>"
        f"<tbody>{body}</tbody></table></div>"
    )
