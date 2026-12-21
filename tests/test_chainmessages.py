from __future__ import annotations

import hashlib
import io
import json
import zlib

from PIL import Image

from chainmessages import coinbase, gallery
from chainmessages.artifacts import carve_apertus, carve_signatures, image_info
from chainmessages.extract import (
    block_texts,
    is_message,
    message_text,
    pool_for,
    year_for_height,
)
from chainmessages.txdata import script_pushes, uploader_file, yenc_decode

GENESIS = (
    "04ffff001d0104455468652054696d65732030332f4a616e2f32303039204368616e63656c6c6f72"
    "206f6e206272696e6b206f66207365636f6e64206261696c6f757420666f722062616e6b73"
)


def test_genesis_headline_without_push_length_prefix():
    assert block_texts(GENESIS, 0) == [
        "The Times 03/Jan/2009 Chancellor on brink of second bailout for banks"
    ]


def test_bip34_height_push_is_skipped():
    script = "03" + "e81c07" + b"Hello from the chain".hex()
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


def test_image_info_rejects_malformed_image():
    assert image_info(b"\x89PNG\r\n\x1a\ninvalid") is None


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
    allow = {"images": [{
        "sha256": items[0]["sha256"][:10], "title": "Allowed", "height": 123,
        "date": "2009-01-03", "method": "Test", "caption": "A reviewed image.",
    }]}
    (tmp_path / "allowlist.json").write_text(json.dumps(allow))
    monkeypatch.setattr(gallery, "REVIEW", review)
    monkeypatch.setattr(gallery, "ARTIFACTS", tmp_path / "artifacts.json")
    monkeypatch.setattr(gallery, "ALLOWLIST", tmp_path / "allowlist.json")
    site = tmp_path / "site"
    site.mkdir()
    published = gallery.publish_images(site)
    assert [p["title"] for p in published] == ["Allowed"]
    assert [f.name for f in (site / "files").iterdir()] == [f"{items[0]['sha256'][:16]}.png"]

    from chainmessages.build_site import story_images

    allowed_id, private_id = (item["sha256"][:10] for item in items)
    figures = story_images(
        "{{images:" + allowed_id + "," + private_id + "}}",
        {image["sha256"][:10]: image for image in published},
    )
    assert 'class="tile story-plate"' in figures
    assert f'src="../{published[0]["file"]}"' in figures
    assert private_id not in figures
    assert "reviewed artwork is unavailable" in story_images("{{image:" + private_id + "}}", {})


def test_story_image_group_preserves_editorial_order():
    from chainmessages.build_site import story_images

    first, second = "0123456789", "abcdef1234"
    images = {
        prefix: {"file": f"files/{prefix}.png", "title": "Image", "alt": "Detail & context",
                 "width": 4, "height_px": 4, "height": 123, "date": "2009-01-03",
                 "caption": "Caption", "method": "Test", "bytes": 10, "root_tx": "aa"}
        for prefix in (second, first)
    }
    figures = story_images("{{images:0123456789,abcdef1234}}", images)
    assert figures.startswith('<div class="story-plates">')
    assert figures.count("<figure") == 2
    assert figures.index(first) < figures.index(second)
    assert 'alt="Detail &amp; context"' in figures


def test_dice_chart_ranks_counts_and_handles_no_data():
    chart = gallery.dice_chart([
        {"address": "1diceSmall", "tx_count": 250},
        {"address": "1diceLarge", "tx_count": 1000},
    ])
    assert chart.index("1diceLarge") < chart.index("1diceSmall")
    assert "1,000" in chart and "250" in chart
    assert "width:100.00%" in chart and "width:25.00%" in chart
    assert gallery.dice_chart([]) == ""


def test_story_jumps_only_link_to_present_sections():
    from chainmessages.build_site import story_jumps

    deep_dive = '<section class="deepdive" id="deep-dive"></section>'
    sources = '<section class="story-sources" id="sources"></section>'
    assert story_jumps("") == ""
    assert story_jumps(deep_dive) == '<a href="#deep-dive">Technical deep dive</a>'
    assert story_jumps(deep_dive + sources) == (
        '<a href="#deep-dive">Technical deep dive</a>'
        '<a href="#sources">Sources &amp; references</a>'
    )


def test_timeline_covers_every_story_in_date_order():
    import re

    from chainmessages.build_site import TIMELINE, load_stories, timeline_entries

    stories = load_stories()
    assert {event[4] for event in TIMELINE} == {story["slug"] for story in stories}
    markup = timeline_entries(stories)
    assert markup.count('class="timeline-item reveal"') == len(TIMELINE)
    assert len(TIMELINE) > len(stories)
    dates = re.findall(r'<time datetime="([^"]+)">', markup)
    assert dates == sorted(dates)
    assert markup.index("The first payment") < markup.index("Pizza for bitcoin")
    assert markup.index("The Pluto countdown begins") < markup.index("New Horizons is at Pluto")
    assert markup.rindex("Date unknown") > markup.rindex("<time ")
    assert '<div><b>' in markup


def test_timeline_only_links_to_available_stories():
    from chainmessages.build_site import timeline_entries

    markup = timeline_entries([{"slug": "genesis"}])
    assert markup.count('href="stories/genesis.html"') == 3
    assert "whitepaper.html" not in markup
    assert timeline_entries([]) == ""


def test_navigation_has_no_data_dashboard():
    from chainmessages.build_site import page

    for depth in (0, 1, 3):
        markup = page("Test", "", depth=depth)
        assert "dashboard.html" not in markup
        assert ">Data</a>" not in markup
        assert "archive.html" not in markup
        assert f'href="{"../" * depth}impressum.html"' in markup
        assert f'href="{"../" * depth}privacy.html"' in markup
        footer = markup.split('<footer class="site">', 1)[1].split("</footer>", 1)[0]
        assert (
            'Contact: <a href="mailto:contact@bitcoinfootnotes.com">'
            "contact@bitcoinfootnotes.com</a>"
        ) in footer
        assert "Bitcoin Footnotes" in markup
        assert "attributions and interpretations are editorial" in markup


def test_preview_build_omits_public_message_archive(tmp_path, monkeypatch):
    import xml.etree.ElementTree as ET

    from chainmessages import build_site

    data = tmp_path / "input"
    data.mkdir()
    (data / "messages.json").write_text(json.dumps([{
        "text": "New Horizons is at Pluto", "first_block": 1, "last_block": 1,
        "count": 1, "year": 2015,
    }]), encoding="utf-8")
    (data / "stats.json").write_text(json.dumps({"total_blocks": 1}), encoding="utf-8")
    monkeypatch.setattr(build_site, "DATA_DIR", data)
    monkeypatch.setattr(build_site, "SITE_DIR", tmp_path / "site")
    monkeypatch.setattr(build_site, "HIDDEN_FILE", tmp_path / "missing-hidden.txt")
    monkeypatch.setattr(build_site, "signals_chart", lambda stats: "")
    monkeypatch.setattr(gallery, "publish_images", lambda site: [])
    monkeypatch.setattr(gallery, "load_artifacts", list)
    monkeypatch.setattr(gallery, "tribute_html", lambda: "")
    monkeypatch.setattr(gallery, "whitepaper_html", lambda: "")
    build_site.SITE_DIR.mkdir()
    (build_site.SITE_DIR / "stale").mkdir(parents=True)
    (build_site.SITE_DIR / "archive.html").write_text("stale archive", encoding="utf-8")
    (build_site.SITE_DIR / "data").mkdir()
    (build_site.SITE_DIR / "data" / "messages.json").write_text("[]", encoding="utf-8")

    build_site.build()

    assert not (build_site.SITE_DIR / "archive.html").exists()
    assert not (build_site.SITE_DIR / "data" / "messages.json").exists()
    assert not list((build_site.SITE_DIR / "data").glob("*"))
    assert not list(build_site.SITE_DIR.rglob("*.json"))
    assert (build_site.SITE_DIR / "index.html").exists()

    sitemap = ET.parse(build_site.SITE_DIR / "sitemap.xml")
    urls = {
        node.text for node in sitemap.findall(
            "{http://www.sitemaps.org/schemas/sitemap/0.9}url/"
            "{http://www.sitemaps.org/schemas/sitemap/0.9}loc"
        )
    }
    story_urls = {
        f"https://bitcoinfootnotes.com/stories/{story['slug']}"
        for story in build_site.load_stories()
    }
    assert urls == {
        "https://bitcoinfootnotes.com/",
        "https://bitcoinfootnotes.com/explore",
        "https://bitcoinfootnotes.com/timeline",
        "https://bitcoinfootnotes.com/gallery",
        "https://bitcoinfootnotes.com/about",
    } | story_urls
    for url in urls:
        path = url.removeprefix("https://bitcoinfootnotes.com")
        filename = f"{path.lstrip('/')}.html" if path != "/" else "index.html"
        markup = (build_site.SITE_DIR / filename).read_text(encoding="utf-8")
        assert f'<link rel="canonical" href="{url}">' in markup
    robots = (build_site.SITE_DIR / "robots.txt").read_text(encoding="utf-8")
    assert "Sitemap: https://bitcoinfootnotes.com/sitemap.xml" in robots
    genesis = (build_site.SITE_DIR / "stories" / "genesis.html").read_text(encoding="utf-8")
    assert "<title>Bitcoin Genesis Block: Satoshi&#x27;s Hidden Message" in genesis
    assert "<h1>The headline in block 0</h1>" in genesis
    reader_pages = [
        build_site.SITE_DIR / "index.html",
        *(build_site.SITE_DIR / "stories").glob("*.html"),
    ]
    for path in reader_pages:
        markup = path.read_text(encoding="utf-8")
        assert markup.count('class="reader-cta"') == 1
        assert 'href="https://x.com/btcfootnotes"' in markup
        assert "Follow @btcfootnotes on X</a>" in markup
        assert "platform.twitter.com" not in markup
    assert genesis.index('id="story-start"') < genesis.index('class="reader-cta"')
    assert genesis.index('class="reader-cta"') < genesis.index('id="related"')
    privacy = (build_site.SITE_DIR / "privacy.html").read_text(encoding="utf-8")
    assert "<h2>Audience measurement</h2>" in privacy
    assert "Cloudflare Web Analytics" in privacy
    assert "does not use analytics" not in privacy


def test_published_snapshot_contains_reviewed_stories():
    from pathlib import Path

    site = Path(__file__).resolve().parents[1] / "chainmessages" / "published"
    assert "Bitcoin remembers more than money." in (
        site / "index.html"
    ).read_text(encoding="utf-8")
    homepage = (site / "index.html").read_text(encoding="utf-8")
    assert len(list((site / "stories").glob("*.html"))) == 24
    haobtc = (site / "stories" / "haobtc-guestbook.html").read_text(
        encoding="utf-8"
    )
    address_library = (
        site / "stories" / "address-library.html"
    ).read_text(encoding="utf-8")
    eligius = (site / "stories" / "eligius-prayers.html").read_text(
        encoding="utf-8"
    )
    timeline = (site / "timeline.html").read_text(encoding="utf-8")
    privacy = (site / "privacy.html").read_text(encoding="utf-8")
    assert "Sun Chun Yu: Zhuang Yuan, will you marry me?" in haobtc
    assert "Zhuang Yuan: YES!" in haobtc
    assert "Block 416,236" in haobtc and "Block 416,253" in haobtc
    assert "Satoshi, I hate you" in haobtc
    assert "154,630" in address_library
    assert "Stack is innocent" in eligius
    assert "Luke-Jr" in eligius
    assert "Seventeen blocks to a yes" in timeline
    assert "Personal data is not automatically excluded" in privacy
    assert "gallery home-gallery" in homepage
    assert "Message archive not included in this preview" not in haobtc
    assert "Message archive not included in this preview" not in eligius
    for image_prefix in (
        "01c6f3c03daec4d7",
        "84b7f977b331943f",
        "d578b92492244050",
        "0dc56b4406e111d4",
    ):
        assert image_prefix in homepage
    assert not (site / "archive.html").exists()
    assert not list(site.rglob("*.json"))
    for path in site.rglob("*.html"):
        markup = path.read_text(encoding="utf-8")
        assert "archive.html" not in markup


def test_story_sources_are_not_embedded():
    from pathlib import Path

    stories_dir = Path(__file__).resolve().parents[1] / "chainmessages" / "stories"
    trump_story = (stories_dir / "trump-47.html").read_text(encoding="utf-8")
    wizard_story = (stories_dir / "ordinals-wizard.html").read_text(encoding="utf-8")

    assert "<iframe" not in trump_story
    assert "https://x.com/MARA/status/1880258376300654777" in trump_story
    assert 'src="https://taprootwizards.com/' not in wizard_story
    assert "https://taprootwizards.com/collection" in wizard_story


def test_pluto_replay_uses_block_order_and_embeds_safe_message_data():
    from chainmessages.build_site import pluto_replay

    messages = [
        {
            "text": "New Horizons is at Pluto.",
            "first_block": 200,
            "last_block": 205,
            "count": 2,
        },
        {
            "text": "New Horizons is 12,000 km to Pluto.</script><script>alert(1)</script>",
            "first_block": 100,
            "last_block": 100,
            "count": 1,
        },
        {
            "text": "</script><script>alert(1)</script>",
            "first_block": 50,
            "last_block": 50,
            "count": 1,
        },
    ]

    replay = pluto_replay(messages)

    assert 'max="1"' in replay
    assert "2 distinct messages across" in replay
    assert "3 recorded blocks" in replay
    assert replay.index("12,000 km") < replay.index("at Pluto")
    assert r"\u003c/script\u003e" in replay
    assert "alert(1)</script>" not in replay


def test_pluto_replay_requires_countdown_messages():
    import pytest

    from chainmessages.build_site import pluto_replay

    with pytest.raises(ValueError, match="No Pluto countdown messages"):
        pluto_replay([])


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


def test_coinbase_download_resumes_after_last_block(tmp_path, monkeypatch):
    monkeypatch.setattr(coinbase, "coinbase_script", lambda height: f"{height:02x}")
    path = tmp_path / "scripts.csv"
    coinbase.download(path, 2)
    with path.open("ab") as fh:
        fh.write(b"3,0")  # simulate a write cut off by a hard kill
    coinbase.download(path, 4)
    assert path.read_text() == "block,script\n0,00\n1,01\n2,02\n3,03\n4,04\n"
