# Bitcoin Footnotes

`chainmessages` builds a static website exploring text, images, files and
historical events recorded in Bitcoin. The output is plain HTML, CSS and
JavaScript; it can be served by any static web host.

This project is separate from the installable `chainexplorer` library and is
not included in its PyPI package. Run commands below from the repository root.

## Requirements and generated files

- Python 3.9 or newer.
- Internet access for the data-fetching steps, through the public mempool.space
  API.
- Pillow is needed by the artifact extraction step to inspect images and make
  a contact sheet. Other site generation steps use the Python standard library.

Install the tools from the repository root:

```bash
python -m pip install -e ".[site,dev]"
```

The full coinbase-script CSV and working files under `chainmessages/data/`,
`chainmessages/review/` and `chainmessages/site/` are intentionally not
distributed or committed. The reviewed public output is committed separately
under `chainmessages/published/`. The initial full-chain download is large and can
take days: it makes three API requests per block. You can run the extractor on
a smaller height range first to try the workflow.

## Build the site

Run each step from the repository root. Steps 1 and 2 are required for a
complete message archive. Steps 3 and 4 populate optional artifact and Dice
content; step 5 refreshes independent fact-check data. Step 6 renders the site.

```bash
# 1. Download coinbase scripts to the repository-root CSV.
#    With no argument, download through the current chain tip.
python -m chainmessages.coinbase

# 2. Extract messages and statistics from that CSV.
python -m chainmessages.extract

# 3. Decode known transaction files and local Apertus payloads.
#    Requires Pillow; writes files to the private review/ directory.
python -m chainmessages.artifacts

# 4. Collect Satoshi Dice address statistics.
python -m chainmessages.dice

# 5. Optionally refresh the chain-data checks used for the oddities stories.
python -m chainmessages.oddities

# 6. Build the static site.
python -m chainmessages.build_site

# Preview it locally.
python -m http.server 8765 -d chainmessages/site
```

Open <http://localhost:8765> to preview the site. The builder requires
`chainmessages/data/messages.json` and `chainmessages/data/stats.json`, which
step 2 creates. Steps 3 and 4 provide reviewed images, file details and Satoshi
Dice charts; without their generated data, corresponding optional visuals may
be empty. Step 5 writes `oddities.json` for fact-checking and is not read by
the site builder.

### Download and extract options

`python -m chainmessages.coinbase [END_HEIGHT]` writes
`coinbase_input_scripts.csv` at the repository root. For example,
`python -m chainmessages.coinbase 1000` downloads through block 1,000. The
downloader resumes after the last complete row in an existing CSV and removes
an incomplete final row before retrying that block. It does not repair missing
or incorrect rows earlier in the file.

`python -m chainmessages.extract [CSV_PATH]` reads the root CSV by default.
Passing a path lets you use another CSV. It writes
`chainmessages/data/messages.json` and `stats.json`.

The extractor identifies printable text heuristically, removes known pool tags,
miner signatures, URLs and protocol signals from candidate messages, and
deduplicates messages case-insensitively. It also records pool-tag counts,
protocol signals and unidentified text runs. Results are not a complete or
authoritative transcription of every coinbase script. Pool attribution is
based on text tags, not payout addresses. The year-to-block lookup currently
contains boundaries through 2023; extend `YEAR_START_HEIGHTS` in `extract.py`
before using it to report accurate years for later blocks.

The artifacts, Dice and oddities steps cache API responses under
`chainmessages/data/cache/`. Re-running them reuses cached responses; remove
that cache manually if you need to fetch those records again.

## Review on-chain content before publishing

The archive contains unmoderated messages written by anonymous users. Some
could include offensive content or personal information. Before publishing,
review the generated archive and story content.

`chainmessages/hidden.txt` is an optional local filter and is ignored by Git.
Create it yourself if needed, with one case-insensitive substring per line;
blank lines and lines whose first character is `#` are ignored. Matching
extracted messages are removed from the generated archive and from message
lookups used by story quote placeholders. This filter does not remove text
written directly into story HTML, so review those pages separately.

Decoded files are written to `chainmessages/review/`, alongside a contact
sheet. **Nothing in that folder is published automatically.** Review each
image and add only approved image SHA-256 prefixes to `allowlist.json`; the
builder copies only allow-listed images into the site. Do not publish private
photos of identifiable people, sensitive material, or material you do not have
permission to redistribute. The white paper PDF and uploader scripts are
described by their hashes and excerpts; they are not rehosted.

## Edit stories and add visuals

Stories are HTML fragments in `chainmessages/stories/`. The first comments
provide `title`, `summary` and numeric `order` metadata. An optional `seo_title`
comment supplies the browser and search-result title
without changing the story's displayed heading. Each build also writes
`robots.txt` and `sitemap.xml` for the public Cloudflare Pages site, using its
extensionless canonical URLs. The sitemap covers the homepage, main discovery
pages and stories; source-code and legal pages remain linked but are not listed.

The story body may use these placeholders:

| Placeholder | Result |
| --- | --- |
| `{{quote:substring}}` | First extracted message containing the substring |
| `{{image:sha-prefix}}` | One reviewed image; use its 10-character lowercase hexadecimal SHA-256 prefix |
| `{{images:prefix1,prefix2}}` | A group of reviewed images; each prefix is 10 lowercase hexadecimal characters |
| `{{signals_chart}}` | Protocol-signalling chart |
| `{{tribute}}`, `{{whitepaper}}` | Decoded tribute or white-paper details |
| `{{dice_chart}}`, `{{dice_table}}` | Satoshi Dice statistics |
| `{{pluto_replay}}` | Extracted Pluto countdown message sequence |
| `{{code:file.py:function}}` | Link to a function in a source file |

For code links, paths without a slash are relative to `chainmessages/`; paths
with a slash are relative to the repository root (for example,
`chainexplorer/apertus.py`). The function must be a top-level function or class
in that file. By default, the builder publishes linked source files under
`chainmessages/site/code/`, with line anchors. To link to a GitHub branch
instead, set `CHAINMESSAGES_CODE_URL` to a URL template containing `{}` with
the source path substituted, then rebuild. For example:

```powershell
$env:CHAINMESSAGES_CODE_URL = "https://github.com/akcarsten/chain_explorer/blob/master/{}"
python -m chainmessages.build_site
```

Set the template to the branch that contains the source being published.

Add dated milestones to `TIMELINE` in `build_site.py` when adding stories.
Dates represent the event, not the date the story was written; leave a date
empty when the event's date is not established. The timeline only renders
events whose story slug exists.

Editorial images in `story-media/` are copied to the built site. Reference them
from a story with `../story-media/<filename>`. Include a caption that
distinguishes on-chain evidence from historical context and credits the source
and reuse rights. For third-party-hosted artwork, link to the original rather
than embedding it; an embed can contact that provider whenever a reader opens
the story. Review privacy and reuse rights before adding any third-party embeds
or scripts.
For source citations, add a
`<section class="story-sources" id="sources">` after the technical deep dive
with a “Sources &amp; references” heading; explain what each reference
establishes.

## Legal and privacy pages

Each build creates `impressum.html` and `privacy.html`, linked from every
page's footer. The legal pages identify the operator, Postflex address, contact
email, Cloudflare Pages hosting, Cloudflare Email Routing and Gmail, and state
the correspondence-retention policy. The internal
[`LEGITIMATE_INTEREST_ASSESSMENT.md`](./LEGITIMATE_INTEREST_ASSESSMENT.md) records
a draft assessment and content safeguards. It is not legal clearance: owner
approval and independent German legal review remain necessary, particularly
for the Postflex address and the responsible-editor requirements.

The launch preview is curated: it includes the stories, timeline and reviewed
images, but does not publish `archive.html` or `data/messages.json`. Story
references to the unreviewed archive are replaced with a notice. The build
removes stale files from the output directory, so rebuilding also clears any
archive or message JSON generated by an older build.

The homepage and stories invite readers to follow `@btcfootnotes` through an
ordinary X profile link, without loading an X widget. Cloudflare Web Analytics
is managed in the Pages dashboard and injected on the next deployment after
activation, not bundled by the local builder. It provides aggregate readership
and performance reports without tracking cookies or browser storage; the privacy
notice describes it. Do not duplicate its beacon in the generated snapshot.
There are no advertising scripts or social embeds. See the readership experiment
in [`AGENTS.md`](../AGENTS.md) for dashboard filters, weekly metrics and limits.
Revisit the privacy notice and consent requirements before adding other services.

## Deploy

The live site is hosted on Cloudflare Pages. `master` is the source of truth
for its deployed version: the CI workflow deploys the reviewed files in
`chainmessages/published/` after tests and snapshot verification pass. Do not
deploy a local build directly; publish changes through `master`.

The full message data and private review files are not in Git, so a clean CI
runner cannot rebuild the site. On a machine with those inputs, refresh the
public snapshot after changing stories, site code, the allowlist or story media:

```powershell
python -m chainmessages.publish_snapshot refresh
python -m chainmessages.publish_snapshot check
```

Review the generated `published/` diff before committing it alongside the
source changes. The command checks for the expected stories and allowlisted
images and excludes the unreviewed archive; CI checks the source and output
fingerprints to prevent deploying a stale or incomplete snapshot.

The GitHub repository needs a `CLOUDFLARE_API_TOKEN` Actions secret with
Cloudflare Pages Edit access to the relevant account and a
`CLOUDFLARE_ACCOUNT_ID` Actions secret. See
[Cloudflare's Direct Upload CI instructions](https://developers.cloudflare.com/pages/how-to/use-direct-upload-with-continuous-integration/).
Keep the token out of Git and chat. The Pages project is `bitcoin-footnotes`,
with `bitcoinfootnotes.com` attached as its custom domain.

The legacy `deploy.ps1` script uploads to an existing S3 bucket and invalidates
CloudFront. It is not used for the Cloudflare Pages launch.
