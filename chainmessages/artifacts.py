"""Carve files embedded on-chain into a private review folder.

Nothing produced here is published automatically. Decoded files are written to
``chainmessages/review`` (gitignored) together with a contact sheet. Only files
whose SHA-256 is listed in ``allowlist.json`` are copied into the site by
``build_site.py``. Blockchain data is known to contain abusive and private
material, so every image must be reviewed by a human before it is allow-listed.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import zlib
from pathlib import Path

from PIL import Image, ImageDraw

from chainmessages import txdata

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
REVIEW = ROOT / "review"
ARTIFACTS_JSON = ROOT / "data" / "artifacts.json"

# Apertus payloads: "<filename><sep><size><sep>" followed by the file bytes,
# e.g. "ouroboros.png<15119/" or "Vincent.jpg|3314*".
APERTUS_HEADER = re.compile(
    rb"([\w\-.&' ]{1,80}\.(?:png|jpe?g|gif|bmp|webp|txt|html?|zip|mp3|pdf))[<?|](\d{1,8})[/|*?]", re.IGNORECASE
)
SIGNATURES = ((b"\x89PNG\r\n\x1a\n", b"IEND\xaeB`\x82"), (b"\xff\xd8\xff", b"\xff\xd9"), (b"GIF8", b"\x00;"))
IMAGE_TYPES = {"PNG", "JPEG", "GIF", "BMP", "WEBP"}

WHITEPAPER_TX = "54e48e5f5c656b26c3bca14a8c95aa583d07ebe84dde3b7dd4a78f4e4186e713"
WHITEPAPER_SHA256 = "b1674191a88ec5cdd733e4240a81803105dc412d6c6708d53ab94fc248f4f553"
UPLOADER_TX = "4b72a223007eab8a951d43edc171befeabc7b5dca4213770c88e09ba5b936e17"
DOWNLOADER_TX = "6c53cd987119ef797d5adccd76241247988a0a5ef783572a9972e7371c5fb0cc"
LOGO_TXS = (
    "ceb1a7fb57ef8b75ac59b56dd859d5cb3ab5c31168aa55eb3819cd5ddbd3d806",
    "9173744691ac25f3cd94f35d4fc0e0a2b9d1ab17b4fe562acc07660552f95518",
)
TRIBUTE_TX = "930a2114cdaa86e1fac46d15c74e81c09eee1d4150ff9d48e76cb0697d8e1d72"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def image_info(data: bytes) -> tuple[str, int, int] | None:
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            if im.format in IMAGE_TYPES:
                return im.format, im.width, im.height
    except (OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError):
        return None
    return None


def carve_apertus(payload: bytes) -> list[tuple[str, bytes]]:
    """Return (filename, data) for every Apertus file header in a payload."""
    files = []
    for match in APERTUS_HEADER.finditer(payload):
        size = int(match.group(2))
        start = match.end()
        data = payload[start : start + size]
        if len(data) == size and size > 0:
            files.append((match.group(1).decode("latin1"), data))
    return files


def carve_signatures(payload: bytes) -> list[bytes]:
    """Carve images by magic bytes up to the last end marker that still
    yields a decodable image (for payloads without a usable header)."""
    found = []
    for start_sig, end_sig in SIGNATURES:
        start = payload.find(start_sig)
        while start >= 0:
            end = payload.rfind(end_sig)
            while end > start:
                data = payload[start : end + len(end_sig)]
                if image_info(data):
                    found.append(data)
                    break
                end = payload.rfind(end_sig, start, end)
            start = payload.find(start_sig, start + 1)
    return found


def apertus_candidates() -> list[dict]:
    results = []
    for raw in sorted((REPO / "atomsea").glob("*/rawdata.txt")):
        root_tx = raw.parent.name
        try:
            payload = bytes.fromhex(raw.read_text().strip())
        except ValueError:
            continue
        headed = carve_apertus(payload)
        for name, data in headed:
            results.append({"source": "apertus", "root_tx": root_tx, "name": name, "data": data})
        if not any(image_info(data) for _, data in headed):
            for data in carve_signatures(payload):
                results.append({"source": "apertus", "root_tx": root_tx, "name": "untitled", "data": data})
    return results


def chain_candidates() -> list[dict]:
    """Well-documented files decoded directly from transactions."""
    found = []

    data, ok = txdata.uploader_file(txdata.raw_tx(WHITEPAPER_TX))
    if ok and sha256(data) == WHITEPAPER_SHA256:
        found.append({"source": "uploader", "root_tx": WHITEPAPER_TX, "name": "bitcoin.pdf", "data": data})

    for tx, name in ((UPLOADER_TX, "satoshi-uploader.py"), (DOWNLOADER_TX, "satoshi-downloader.py")):
        data, ok = txdata.uploader_file(txdata.raw_tx(tx))
        if ok:
            found.append({"source": "uploader", "root_tx": tx, "name": name, "data": data})

    yenc = b"".join(txdata.p2pkh_payload(txdata.raw_tx(tx)) for tx in LOGO_TXS)
    logo = txdata.yenc_decode(yenc[: yenc.find(b"=yend")])
    crc = re.search(rb"crc32=([0-9a-f]{8})", yenc)
    if crc and zlib.crc32(logo) == int(crc.group(1), 16):
        found.append({"source": "yenc", "root_tx": LOGO_TXS[0], "name": "bitcoin.jpg", "data": logo})

    tribute = txdata.p2pkh_payload(txdata.raw_tx(TRIBUTE_TX))
    start, end = tribute.find(b"---BEGIN TRIBUTE"), tribute.find(b"----END TRIBUTE----")
    if start >= 0 and end >= 0:
        text = tribute[start : end + 20].decode("latin1")
        lines = "\n".join(text[i : i + 20] for i in range(0, len(text), 20))
        found.append({"source": "p2pkh", "root_tx": TRIBUTE_TX, "name": "len-sassaman-tribute.txt", "data": lines.encode()})
    return found


def contact_sheet(items: list[dict], path: Path, tile: int = 200) -> None:
    images = [it for it in items if it.get("format")]
    cols = 6
    rows = max(1, -(-len(images) // cols))
    sheet = Image.new("RGB", (cols * tile, rows * (tile + 30)), "white")
    draw = ImageDraw.Draw(sheet)
    for n, item in enumerate(images):
        x, y = (n % cols) * tile, (n // cols) * (tile + 30)
        with Image.open(io.BytesIO(item["data"])) as im:
            im = im.convert("RGB")
            im.thumbnail((tile - 10, tile - 10))
            sheet.paste(im, (x + 5, y + 5))
        draw.text((x + 5, y + tile), f"{item['sha256'][:10]} {item['name'][:20]}", fill="black")
    sheet.save(path)


def main() -> None:
    items = chain_candidates() + apertus_candidates()
    seen: dict[str, dict] = {}
    for item in items:
        item["sha256"] = sha256(item["data"])
        info = image_info(item["data"])
        if info:
            item["format"], item["width"], item["height"] = info
        seen.setdefault(item["sha256"], item)
    unique = list(seen.values())

    REVIEW.mkdir(exist_ok=True)
    for item in unique:
        suffix = f".{item['format'].lower()}" if item.get("format") else Path(item["name"]).suffix or ".bin"
        (REVIEW / f"{item['sha256'][:16]}{suffix}").write_bytes(item["data"])
    contact_sheet(unique, REVIEW / "contact_sheet.png")

    meta = [{k: v for k, v in item.items() if k != "data"} | {"bytes": len(item["data"])} for item in unique]
    ARTIFACTS_JSON.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    images = sum(1 for m in meta if m.get("format"))
    print(f"{len(meta)} unique files ({images} images) written to {REVIEW}")


if __name__ == "__main__":
    main()
