# Messages in the Chain (MVP)

A static website about the text and artifacts embedded in Bitcoin: coinbase
messages, transaction-stored files, block-visualization art, an on-chain library,
the white paper, puzzles, famous transactions, stories, a searchable message
archive, and charts of pool tags and protocol votes.

## Build

The site build uses only the Python standard library; `artifacts` needs Pillow and network access to the mempool.space API. Run from the repository root:

```
python -m chainmessages.extract      # ~2 min: coinbase_input_scripts.csv -> data/*.json
python -m chainmessages.artifacts    # fetch txs (cached in data/cache/), carve files -> review/, data/artifacts.json
python -m chainmessages.dice         # Satoshi Dice address stats -> data/dice.json
python -m chainmessages.build_site   # data/*.json + stories/*.html + allow-listed images -> site/
python -m http.server 8765 -d chainmessages/site   # preview at http://localhost:8765
```

`site/` is plain static HTML/CSS/JS and can be uploaded to any static host
(e.g. S3 + CloudFront, GitHub Pages, Netlify).

The generated site includes a discovery-led home page, story collections on
`explore.html`, and a historical timeline covering every story on `timeline.html`.
The home-page timeline uses the same milestones. Add dated events to `TIMELINE`
in `build_site.py` when adding stories; leave the date empty for an unestablished
origin rather than guessing. There is no separate Data/dashboard page; charts
that explain a story remain inside that story. Story
pages pair the narrative with a technical deep dive and links to the relevant
source code. The layout is responsive, with an optional light reading theme
and reduced-motion support.

## How it works

- `extract.py` scans each coinbase script for readable UTF-8 runs (skipping the
  BIP34 height push and push-length bytes), attributes pool tags, counts protocol
  signals per difficulty period, removes tags/signatures/URLs and keeps runs that
  look like natural language. Messages are de-duplicated by text.
  `data/stats.json` also lists the most common unidentified text runs, which
  helps extend `POOL_TAGS`.
- `build_site.py` renders the pages. All on-chain text is HTML-escaped or inserted
  with `textContent`; messages are never rendered as links.
- Stories are HTML fragments in `stories/` with `title`, `summary` and `order`
  comments. `{{quote:substring}}` inserts the first matching message;
  `{{signals_chart}}` inserts the protocol-signalling chart.

## Review before publishing

Messages are extracted automatically. Before a public launch, review the archive
and add lines to `hidden.txt` (case-insensitive substrings) for anything
offensive or personal — some messages contain names and birth dates of private
individuals.

## Files and images

- `txdata.py` fetches raw transactions from mempool.space (cached in `data/cache/`)
  and decodes the storage methods: fake multisig keys (the 2013 uploader format:
  length, CRC32, data), fake P2PKH addresses, OP_RETURN, and yEnc.
- `artifacts.py` decodes the white paper, the uploader/downloader scripts, the
  Bitcoin logo and the Len Sassaman tribute, and carves files from the Apertus
  payloads in `atomsea/` (by filename header, else by image signature). Every
  decoded file is written to `review/` with `review/contact_sheet.png`.
- **Nothing in `review/` is published automatically.** Only images listed in
  `allowlist.json` (by SHA-256 prefix, after a manual review) are copied to
  `site/files/`. Excluded on purpose: private photos of identifiable people,
  press/celebrity photos and logos of third parties, archives (WikiLeaks), keys.
  `review/` and `data/cache/` are git-ignored.
- The white paper PDF and the uploader scripts are not rehosted; the site shows
  their hashes, short excerpts and how to decode them.
- Story placeholders: `{{image:<sha prefix>}}` for a single reviewed image,
  `{{images:<prefix>,<prefix>,...}}` for a responsive group, `{{tribute}}`,
  `{{whitepaper}}`, `{{dice_chart}}`, `{{dice_table}}`, and
  `{{pluto_replay}}` for the extracted Pluto countdown message sequence.
  Image placeholders only use files already published by the hash allow-list.
- Some stories show explicit, source-hosted previews (MARA’s post and the
  Taproot Wizards collection); those images are not copied into the site.
  Captions link to the source and chain record if a reader blocks remote media.
- `story-media/` contains editorial images cleared for redistribution. The
  build copies this directory to `site/story-media/` without fetching anything;
  reference it from a story as `../story-media/<filename>`. Use captions to
  state whether a visual is on-chain evidence or historical context, and give
  the original source, credit, and rights status. Link out to scans that aren't
  cleared for reuse; a typeset headline is not a facsimile.
- Place curated references after the deep dive in
  `<section class="story-sources" id="sources">` with a `Sources &amp; references`
  heading. Say what each link establishes: chain records show bytes and
  amounts, while historical attributions and outside counts need their own
  sources. The build adds a jump link when the section exists.

## Hosting

`deploy.ps1` syncs `site/` to an S3 bucket and invalidates a CloudFront
distribution. Create the bucket (private, with Origin Access Control) and the
distribution first; the script does not create AWS resources.
## Code links in deep dives

`{{code:file.py:function}}` in a story links to that function's lines. By default
the build publishes each referenced source file under `site/code/` (with line
anchors), so the links work in the preview and on any host. After the code is
pushed, set `CHAINMESSAGES_CODE_URL=https://github.com/<owner>/<repo>/blob/<branch>/{}`
before building to link to GitHub instead.
