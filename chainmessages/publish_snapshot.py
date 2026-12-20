"""Refresh or verify the reviewed static site committed for deployment."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
SITE = ROOT / "site"
PUBLISHED = ROOT / "published"
MANIFEST = ROOT / "published-manifest.json"
TEXT_SUFFIXES = {".css", ".html", ".json", ".py", ".txt", ".xml"}


def source_files() -> list[Path]:
    return sorted([
        *ROOT.glob("*.py"),
        ROOT / "allowlist.json",
        *ROOT.glob("stories/*.html"),
        *(path for path in (ROOT / "story-media").rglob("*") if path.is_file()),
        REPO / "chainexplorer" / "apertus.py",
    ])


def inventory(paths: list[Path]) -> dict[str, str]:
    result = {}
    for path in paths:
        data = path.read_bytes()
        if path.suffix in TEXT_SUFFIXES:
            data = data.replace(b"\r\n", b"\n")
        result[path.relative_to(REPO).as_posix()] = hashlib.sha256(data).hexdigest()
    return result


def output_files() -> list[Path]:
    return sorted(path for path in PUBLISHED.rglob("*") if path.is_file())


def validate_site() -> None:
    if not (SITE / "index.html").is_file():
        raise ValueError("The generated site has no index.html.")
    if (SITE / "archive.html").exists() or (SITE / "data" / "messages.json").exists():
        raise ValueError("The unreviewed message archive must not be published.")
    expected_stories = {path.name for path in (ROOT / "stories").glob("*.html")}
    actual_stories = {path.name for path in (SITE / "stories").glob("*.html")}
    if expected_stories != actual_stories:
        raise ValueError("The generated site is missing stories or contains unexpected stories.")
    entries = json.loads((ROOT / "allowlist.json").read_text(encoding="utf-8"))["images"]
    hashes = [hashlib.sha256(path.read_bytes()).hexdigest() for path in (SITE / "files").iterdir()]
    if len(hashes) != len(entries) or any(
        sum(digest.startswith(entry["sha256"]) for digest in hashes) != 1 for entry in entries
    ):
        raise ValueError("The generated site does not contain exactly the allowlisted images.")


def verify_manifest(manifest: dict, sources: dict[str, str], output: dict[str, str]) -> None:
    if manifest.get("version") != 1:
        raise ValueError("Unrecognized snapshot manifest version.")
    if manifest.get("sources") != sources:
        raise ValueError("Site sources changed; rebuild and refresh the published snapshot.")
    if manifest.get("output") != output:
        raise ValueError("The published snapshot differs from its manifest.")


def refresh() -> None:
    subprocess.run([sys.executable, "-m", "chainmessages.build_site"], cwd=REPO, check=True)
    validate_site()
    new_files = {path.relative_to(SITE) for path in SITE.rglob("*") if path.is_file()}
    existing_files = {path.relative_to(PUBLISHED) for path in output_files()}
    if existing_files and not MANIFEST.is_file():
        raise ValueError("Existing snapshot has no manifest; refusing to replace it.")
    if existing_files:
        previous = json.loads(MANIFEST.read_text(encoding="utf-8"))
        if previous.get("version") != 1 or previous.get("output") != inventory(output_files()):
            raise ValueError("Existing snapshot was modified; inspect it before refreshing.")
        recorded = {
            Path(path).relative_to(PUBLISHED.relative_to(REPO))
            for path in previous["output"]
        }
        if existing_files != recorded:
            raise ValueError("Snapshot has unrecorded or missing files; inspect it before refreshing.")
    for relative in existing_files - new_files:
        (PUBLISHED / relative).unlink()
    shutil.copytree(SITE, PUBLISHED, dirs_exist_ok=True)
    manifest = {
        "version": 1,
        "sources": inventory(source_files()),
        "output": inventory(output_files()),
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Refreshed {len(manifest['output'])} public files in {PUBLISHED}.")


def check() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    verify_manifest(manifest, inventory(source_files()), inventory(output_files()))
    print("Published snapshot matches its manifest and site sources.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("refresh", "check"))
    args = parser.parse_args()
    if args.command == "refresh":
        refresh()
    else:
        check()


if __name__ == "__main__":
    main()
