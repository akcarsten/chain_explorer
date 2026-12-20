import pytest

from chainmessages.publish_snapshot import inventory, verify_manifest


def test_snapshot_detects_changed_sources_and_output(tmp_path, monkeypatch):
    monkeypatch.setattr("chainmessages.publish_snapshot.REPO", tmp_path)
    source = tmp_path / "source.py"
    output = tmp_path / "index.html"
    source.write_text("first\n", encoding="utf-8")
    output.write_text("site\n", encoding="utf-8")
    sources = inventory([source])
    published = inventory([output])
    manifest = {"version": 1, "sources": sources, "output": published}
    verify_manifest(manifest, sources, published)

    source.write_text("changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="sources changed"):
        verify_manifest(manifest, inventory([source]), published)

    output.write_text("changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="differs from its manifest"):
        verify_manifest(manifest, sources, inventory([output]))


@pytest.mark.parametrize("filename", ["index.html", "sitemap.xml", "robots.txt"])
def test_snapshot_hashes_text_consistently_across_line_endings(tmp_path, monkeypatch, filename):
    monkeypatch.setattr("chainmessages.publish_snapshot.REPO", tmp_path)
    path = tmp_path / filename
    path.write_bytes(b"one\ntwo\n")
    unix_hash = inventory([path])
    path.write_bytes(b"one\r\ntwo\r\n")
    assert inventory([path]) == unix_hash
