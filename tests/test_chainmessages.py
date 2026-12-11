from chainmessages.extract import (
    block_texts,
    is_message,
    message_text,
    pool_for,
    year_for_height,
)

GENESIS = (
    "04ffff001d0104455468652054696d65732030332f4a616e2f32303039204368616e63656c6c6f72"
    "206f6e206272696e6b206f66207365636f6e64206261696c6f757420666f722062616e6b73"
)


def test_genesis_headline_without_push_length_prefix():
    assert block_texts(GENESIS, 0) == [
        "The Times 03/Jan/2009 Chancellor on brink of second bailout for banks"
    ]


def test_bip34_height_push_is_skipped():
    script = "03" + "e81c07" + "Hello from the chain".encode().hex()
    assert block_texts(script, 466152) == ["Hello from the chain"]


def test_utf8_text_is_decoded():
    script = "ff" + "七彩神仙鱼".encode().hex() + "00"
    assert block_texts(script, 100) == ["七彩神仙鱼"]


def test_tags_and_noise_are_not_messages():
    assert message_text("Mined by AntPool bj6/EB1/AD6/NYA/") is None
    assert message_text("/ViaBTC/Mined by someone/") is None
    assert not is_message("dc6tapk2x8ef")


def test_message_is_extracted_from_noisy_run():
    assert message_text("WKwQv0/////Stack is innocent/////KaZMl82") == "Stack is innocent"
    assert message_text("Happy NY! Yours GHash.IO") == "Happy NY! Yours GHash.IO"


def test_pool_and_year_lookup():
    assert pool_for("/BTC.COM/") == "BTC.com"
    assert pool_for("pool.bitcoin.com") == "Bitcoin.com"
    assert pool_for("nothing here") is None
    assert year_for_height(0) == 2009
    assert year_for_height(32490) == 2010
    assert year_for_height(420000) == 2016


# --- on-chain files -------------------------------------------------------

import hashlib
import io
import json
import zlib

from PIL import Image

from chainmessages import gallery
from chainmessages.artifacts import carve_apertus, carve_signatures
from chainmessages.txdata import script_pushes, uploader_file, yenc_decode


def _png(color=(255, 0, 0)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), color).save(buf, "PNG")
    return buf.getvalue()


def _tx_with_outputs(scripts: list[bytes]) -> bytes:
    tx = (1).to_bytes(4, "little") + b"\x01" + b"\x00" * 36 + b"\x00" + b"\xff" * 4
    tx += bytes([len(scripts)])
    for script in scripts:
        tx += (1).to_bytes(8, "little") + bytes([len(script)]) + script
    return tx + b"\x00" * 4


def test_yenc_roundtrip():
    data = bytes(range(256))
    encoded = bytearray()
    for byte in data:
        value = (byte + 42) % 256
        if value in (0, 10, 13, 61):
            encoded += b"=" + bytes([(value + 64) % 256])
        else:
            encoded.append(value)
    text = b"=ybegin line=128 size=256 name=x\n" + bytes(encoded) + b"\n=yend size=256\n"
    assert yenc_decode(text) == data


def test_uploader_file_from_multisig_keys():
    data = b"hello white paper"
    payload = len(data).to_bytes(4, "little") + zlib.crc32(data).to_bytes(4, "little") + data
    payload = payload.ljust(65 * 3, b"\x00")
    keys = [payload[i : i + 65] for i in range(0, 195, 65)]
    script = b"\x51" + b"".join(b"\x41" + k for k in keys) + b"\x53\xae"
    assert script_pushes(script) == keys
    assert uploader_file(_tx_with_outputs([script])) == (data, True)


def test_carve_apertus_header_and_signature():
    png = _png()
    payload = b"\x00\x01" + f"dot.png<{len(png)}/".encode() + png + b"tail"
    assert carve_apertus(payload) == [("dot.png", png)]
    assert carve_signatures(b"xx" + png + b"yy") == [png]


def test_only_allowlisted_images_are_published(tmp_path, monkeypatch):
    review = tmp_path / "review"
    review.mkdir()
    allowed, private = _png((0, 0, 255)), _png((0, 255, 0))
    items = []
    for data in (allowed, private):
        sha = hashlib.sha256(data).hexdigest()
        (review / f"{sha[:16]}.png").write_bytes(data)
        items.append({"sha256": sha, "format": "PNG", "root_tx": "ab", "width": 4, "height": 4, "bytes": len(data)})
    (tmp_path / "artifacts.json").write_text(json.dumps(items))
    allow = {"images": [{"sha256": items[0]["sha256"][:10], "title": "Allowed"}]}
    (tmp_path / "allowlist.json").write_text(json.dumps(allow))
    monkeypatch.setattr(gallery, "REVIEW", review)
    monkeypatch.setattr(gallery, "ARTIFACTS", tmp_path / "artifacts.json")
    monkeypatch.setattr(gallery, "ALLOWLIST", tmp_path / "allowlist.json")
    site = tmp_path / "site"
    site.mkdir()
    published = gallery.publish_images(site)
    assert [p["title"] for p in published] == ["Allowed"]
    assert [f.name for f in (site / "files").iterdir()] == [f"{items[0]['sha256'][:16]}.png"]



def test_numbers_do_not_disqualify_a_sentence():
    assert is_message("New Horizons is 6948752 km to Pluto.")
    assert not is_message("8a7f 3b2c 9d1e 4f5a")


def test_code_link_resolves_function_lines(monkeypatch):
    import pytest

    from chainmessages import build_site

    monkeypatch.setattr(build_site, "CODE_URL", "")
    html = build_site.code_link("extract.py:is_message")
    assert 'href="../code/chainmessages/extract.py.html#L' in html
    assert "code/chainexplorer/apertus.py.html" in build_site.code_link("chainexplorer/apertus.py")
    with pytest.raises(ValueError):
        build_site.code_link("extract.py:no_such_function")

    monkeypatch.setattr(build_site, "CODE_URL", "https://github.com/o/r/blob/master/{}")
    assert "blob/master/chainmessages/extract.py#L" in build_site.code_link("extract.py:is_message")


def test_overflow_sum_wraps_negative():
    from chainmessages.oddities import wrap_int64

    assert wrap_int64(2 * 9_223_372_036_854_277_039) == -997_538


def test_burn_addresses_are_rebuilt_from_text():
    from chainmessages.oddities import burn_address

    assert burn_address("1CounterpartyXXXXXXXXXXXXXXX", "X") == "1CounterpartyXXXXXXXXXXXXXXXUWLpVr"
    assert burn_address("1BitcoinEaterAddressDontSend", "f") == "1BitcoinEaterAddressDontSendf59kuE"


def test_inscription_envelope_is_parsed():
    from chainmessages.oddities import inscription

    script = (
        bytes([32]) + b"k" * 32 + b"\xac"  # <pubkey> OP_CHECKSIG
        + b"\x00\x63\x03ord\x01\x01\x09image/png\x00"
        + b"\x02hi\x01!"
        + b"\x68"
    )
    assert inscription(script) == ("image/png", b"hi!")
    assert inscription(b"\x51") is None


def test_op_return_protocols():
    from chainmessages.oddities import op_return_protocol

    assert op_return_protocol(b"\x6a\x5d\x02\x00\x01") == "Runes"
    assert op_return_protocol(b"\x6a\x08omni\x00\x00\x00\x00") == "Omni (e.g. Tether)"
    assert op_return_protocol(b"\x6a\x20" + b"\x01" * 32).startswith("32-byte hash")
    assert op_return_protocol(b"\x6a\x05hello") == "readable text"
