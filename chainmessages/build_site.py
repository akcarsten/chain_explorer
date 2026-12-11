"""Build the static "Messages in the Chain" site from the extracted data.

Usage: python -m chainmessages.build_site
Output: chainmessages/site/ (open index.html or serve with
``python -m http.server -d chainmessages/site``).
"""

from __future__ import annotations

import ast
import html
import json
import os
import re
from collections import Counter
from pathlib import Path

from chainmessages import gallery
from chainmessages.extract import YEAR_START_HEIGHTS

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
STORIES_DIR = ROOT / "stories"
SITE_DIR = ROOT / "site"
HIDDEN_FILE = ROOT / "hidden.txt"

SITE_NAME = "Messages in the Chain"
EXPLORER_BLOCK_URL = "https://mempool.space/block/{}"
# Deep-dive code links. By default the referenced source files are published
# with the site under code/, so the links always match the built code. Once the
# code is pushed, set e.g.
# CHAINMESSAGES_CODE_URL=https://github.com/akcarsten/block_explorer/blob/master/{}
# to link to GitHub instead.
CODE_URL = os.environ.get("CHAINMESSAGES_CODE_URL", "")
CODE_FILES: set[Path] = set()

# Substrings (case-insensitive) of messages to feature on the home page.
FEATURED = [
    "The Times 03/Jan/2009",
    "Benedictus Deus. Benedictum Nomen",
    "Happy NY! Yours GHash.IO",
    "Follow the white rabbit",
    "New Horizons is",
    "Welcome to 12.5 BTC blocks",
    "Having u for a mom",
    "/HaoBTC/今夕复何夕",
]

PALETTE = [
    "#f7931a", "#4e79a7", "#59a14f", "#e15759", "#76b7b2", "#edc948",
    "#b07aa1", "#ff9da7", "#9c755f", "#86bc86", "#bab0ac", "#5b5b5b",
]

CSS = """
:root{--bg:#0f1115;--fg:#e8e6e3;--muted:#9aa0a6;--accent:#f7931a;--card:#181b22;--line:#2a2f3a}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:16px/1.6 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
a{color:var(--accent)}header{border-bottom:1px solid var(--line)}
nav{max-width:1000px;margin:auto;padding:14px 20px;display:flex;gap:22px;align-items:center;flex-wrap:wrap}
nav .brand{font-weight:700;color:var(--fg);text-decoration:none;margin-right:auto}
nav a{text-decoration:none}main{max-width:1000px;margin:auto;padding:24px 20px 60px}
h1{font-size:2.1rem;line-height:1.2}h2{margin-top:2.2rem}
.lead{color:var(--muted);font-size:1.15rem}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:24px 0}
.stat,.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px}
.stat b{display:block;font-size:1.7rem;color:var(--accent)}.stat span{color:var(--muted);font-size:.9rem}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}
.card h3{margin:.2rem 0}.card p{color:var(--muted);margin:.3rem 0 0}
blockquote.msg{margin:0 0 12px;background:var(--card);border-left:3px solid var(--accent);
padding:12px 16px;border-radius:6px;font-family:ui-monospace,Consolas,monospace;word-break:break-word}
blockquote.msg footer{font-family:system-ui,sans-serif;color:var(--muted);font-size:.85rem;margin-top:6px}
.controls{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0}
input,select,button{background:var(--card);color:var(--fg);border:1px solid var(--line);
border-radius:6px;padding:8px 10px;font-size:1rem}input[type=search]{flex:1;min-width:220px}
button{cursor:pointer}table{width:100%;border-collapse:collapse;font-size:.95rem}
td,th{border-bottom:1px solid var(--line);padding:8px 6px;text-align:left;vertical-align:top}
td.text{font-family:ui-monospace,Consolas,monospace;word-break:break-word}
th{color:var(--muted);font-weight:600}.muted{color:var(--muted)}
.notice{background:#2a2112;border:1px solid #5a4317;padding:10px 14px;border-radius:8px;font-size:.92rem}
figure{margin:20px 0;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px}
figcaption{color:var(--muted);font-size:.9rem;margin-top:8px}svg{width:100%;height:auto}
.legend{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:.85rem;color:var(--muted);margin-top:8px}
.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px}
footer.site{border-top:1px solid var(--line);color:var(--muted);font-size:.85rem}
footer.site div{max-width:1000px;margin:auto;padding:18px 20px}
article p,article li{max-width:720px}
.gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:14px}
.gallery figure{margin:0}figure.tile img{width:100%;height:auto;max-height:320px;object-fit:contain;
background:#fff;border-radius:6px}
pre.ascii{font:12px/1.15 ui-monospace,Consolas,monospace;overflow-x:auto;margin:0}
code{font-family:ui-monospace,Consolas,monospace}
.dd-jump{font-size:.9rem}.dd-jump a{text-decoration:none}
section.deepdive{margin-top:3rem;border-top:2px solid var(--accent);padding-top:.5rem}
section.deepdive h2{margin-top:1.2rem}section.deepdive h2:first-child::before{content:"⚙ ";color:var(--accent)}
section.deepdive pre{overflow-x:auto;font-size:.88rem}
a.code{white-space:nowrap}a.code code{background:var(--card);border:1px solid var(--line);
border-radius:4px;padding:1px 6px;font-size:.88rem}
pre.source{font:13px/1.45 ui-monospace,Consolas,monospace;overflow-x:auto;background:var(--card);
border:1px solid var(--line);border-radius:6px;padding:.5rem 0}
pre.source span{display:block;padding:0 1rem 0 0;white-space:pre}
pre.source a{display:inline-block;width:3.5em;text-align:right;margin-right:1em;color:var(--muted);
text-decoration:none;user-select:none}pre.source span.hl{background:rgba(247,147,26,.15)}
"""

SOURCE_JS = r"""
const m = location.hash.match(/^#L(\d+)(?:-L(\d+))?$/);
if (m) {
  const a = +m[1], b = +(m[2] || m[1]);
  for (let n = a; n <= b; n++) document.getElementById("L" + n)?.classList.add("hl");
  document.getElementById("L" + a)?.scrollIntoView({block: "center"});
}
"""

ARCHIVE_JS = r"""
const PAGE = 100;
let all = [], view = [], shown = 0;
const $ = (id) => document.getElementById(id);
function cell(tr, text, cls) {
  const td = document.createElement('td');
  if (cls) td.className = cls;
  td.textContent = text;
  tr.appendChild(td);
  return td;
}
function render(reset) {
  const tbody = $('rows');
  if (reset) { tbody.replaceChildren(); shown = 0; }
  for (const m of view.slice(shown, shown + PAGE)) {
    const tr = document.createElement('tr');
    const td = document.createElement('td');
    const a = document.createElement('a');
    a.href = 'https://mempool.space/block/' + m.first_block;
    a.rel = 'noopener nofollow';
    a.textContent = m.first_block.toLocaleString('en');
    td.appendChild(a);
    tr.appendChild(td);
    cell(tr, m.year);
    cell(tr, m.text, 'text');
    cell(tr, m.count > 1 ? m.count + '×' : '');
    cell(tr, m.pool || '');
    tbody.appendChild(tr);
  }
  shown = Math.min(shown + PAGE, view.length);
  $('count').textContent = view.length.toLocaleString('en') + ' messages';
  $('more').hidden = shown >= view.length;
}
function apply() {
  const q = $('q').value.trim().toLowerCase();
  const year = $('year').value;
  const sort = $('sort').value;
  view = all.filter(m => (!q || m.text.toLowerCase().includes(q) || (m.pool || '').toLowerCase().includes(q))
    && (!year || String(m.year) === year));
  if (sort === 'count') view.sort((a, b) => b.count - a.count || a.first_block - b.first_block);
  else view.sort((a, b) => a.first_block - b.first_block);
  render(true);
}
fetch('data/messages.json').then(r => r.json()).then(data => {
  all = data;
  const years = [...new Set(all.map(m => m.year))].sort();
  for (const y of years) { const o = document.createElement('option'); o.value = o.textContent = y; $('year').appendChild(o); }
  const params = new URLSearchParams(location.search);
  if (params.get('q')) $('q').value = params.get('q');
  apply();
});
for (const id of ['q', 'year', 'sort']) $(id).addEventListener('input', apply);
$('more').addEventListener('click', () => render(false));
"""


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def page(title: str, body: str, depth: int = 0, description: str = "") -> str:
    prefix = "../" * depth
    desc = description or (
        "Decoded messages miners embedded in Bitcoin coinbase transactions, "
        "from the Genesis block onwards."
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} · {SITE_NAME}</title>
<meta name="description" content="{esc(desc)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<link rel="stylesheet" href="{prefix}style.css"></head><body>
<header><nav><a class="brand" href="{prefix}index.html">⛓ {SITE_NAME}</a>
<a href="{prefix}index.html#stories">Stories</a><a href="{prefix}gallery.html">Files &amp; images</a>
<a href="{prefix}archive.html">Archive</a>
<a href="{prefix}dashboard.html">Dashboard</a><a href="{prefix}about.html">About</a></nav></header>
<main>{body}</main>
<footer class="site"><div>Data decoded from public Bitcoin transactions.
Messages and files were written by anonymous users and do not reflect the views of this site.</div></footer>
</body></html>"""


def code_link(spec: str, depth: int = 1) -> str:
    """Render ``file.py`` or ``file.py:function`` as a link to its source, either
    a page published under ``code/`` or GitHub (see ``CODE_URL``).
    Paths are relative to ``chainmessages/``, or to the repository root if they
    contain a slash (e.g. ``chainexplorer/apertus.py``)."""
    file, _, name = spec.partition(":")
    path = (ROOT.parent if "/" in file else ROOT) / file
    if not path.is_file():
        raise ValueError(f"unknown code reference: {spec}")
    rel = path.relative_to(ROOT.parent).as_posix()
    if CODE_URL:
        url = CODE_URL.format(rel)
    else:
        CODE_FILES.add(path)
        url = f"{'../' * depth}code/{rel}.html"
    label = file
    if name:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        node = next(
            (n for n in tree.body
             if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == name),
            None,
        )
        if node is None:
            raise ValueError(f"unknown code reference: {spec}")
        url += f"#L{node.lineno}-L{node.end_lineno}"
        label = f"{file} · {name}()"
    return f'<a class="code" href="{esc(url)}" rel="noopener"><code>{esc(label)}</code></a>'


def write_code_pages() -> None:
    """Publish each referenced source file as a page with line anchors (#L12,
    #L12-L30) so deep-dive links work without the code being on GitHub."""
    for path in sorted(CODE_FILES):
        rel = path.relative_to(ROOT.parent).as_posix()
        lines = path.read_text(encoding="utf-8").splitlines()
        source = "".join(
            f'<span id="L{n}"><a href="#L{n}">{n}</a>{esc(line)}</span>'
            for n, line in enumerate(lines, 1)
        )
        depth = rel.count("/") + 1
        body = (
            f"<h1><code>{esc(rel)}</code></h1>"
            '<p class="muted">Source code used to build this site. '
            "Highlighted lines are the part a story links to.</p>"
            f'<pre class="source">{source}</pre><script>{SOURCE_JS}</script>'
        )
        out = SITE_DIR / "code" / f"{rel}.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page(f"{rel} · source", body, depth=depth), encoding="utf-8")


def message_quote(m: dict, depth: int = 0) -> str:
    link = EXPLORER_BLOCK_URL.format(m["first_block"])
    seen = f" · seen in {m['count']:,} blocks" if m["count"] > 1 else ""
    pool = f" · {esc(m['pool'])}" if m.get("pool") else ""
    return (
        f'<blockquote class="msg">{esc(m["text"])}<footer>'
        f'<a href="{link}" rel="noopener nofollow">Block {m["first_block"]:,}</a>'
        f" · {m['year']}{pool}{seen}</footer></blockquote>"
    )


# ---------------------------------------------------------------- charts

def bar_chart(labels: list, values: list[float], height: int = 260, fmt=str) -> str:
    width, pad_l, pad_b, pad_t = 900, 50, 30, 20
    vmax = max(values) or 1
    bw = (width - pad_l - 10) / len(values)
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img">']
    for frac in (0, 0.5, 1):
        y = height - pad_b - frac * (height - pad_b - pad_t)
        parts.append(
            f'<line x1="{pad_l}" x2="{width}" y1="{y:.1f}" y2="{y:.1f}" stroke="#2a2f3a"/>'
            f'<text x="{pad_l - 6}" y="{y + 4:.1f}" fill="#9aa0a6" font-size="12" '
            f'text-anchor="end">{esc(fmt(vmax * frac))}</text>'
        )
    for i, (label, v) in enumerate(zip(labels, values)):
        h = v / vmax * (height - pad_b - pad_t)
        x = pad_l + i * bw
        parts.append(
            f'<rect x="{x + 3:.1f}" y="{height - pad_b - h:.1f}" width="{bw - 6:.1f}" '
            f'height="{h:.1f}" fill="#f7931a"><title>{esc(label)}: {esc(fmt(v))}</title></rect>'
            f'<text x="{x + bw / 2:.1f}" y="{height - 10}" fill="#9aa0a6" font-size="12" '
            f'text-anchor="middle">{esc(label)}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def stacked_chart(labels: list, series: dict[str, list[float]], height: int = 320) -> str:
    width, pad_l, pad_b, pad_t = 900, 50, 30, 10
    n = len(labels)
    bw = (width - pad_l - 10) / n
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img">']
    for frac in (0, 0.5, 1):
        y = height - pad_b - frac * (height - pad_b - pad_t)
        parts.append(
            f'<line x1="{pad_l}" x2="{width}" y1="{y:.1f}" y2="{y:.1f}" stroke="#2a2f3a"/>'
            f'<text x="{pad_l - 6}" y="{y + 4:.1f}" fill="#9aa0a6" font-size="12" '
            f'text-anchor="end">{int(frac * 100)}%</text>'
        )
    for i in range(n):
        x = pad_l + i * bw
        y = height - pad_b
        for j, (name, values) in enumerate(series.items()):
            h = values[i] * (height - pad_b - pad_t)
            y -= h
            parts.append(
                f'<rect x="{x + 3:.1f}" y="{y:.1f}" width="{bw - 6:.1f}" height="{h:.1f}" '
                f'fill="{PALETTE[j % len(PALETTE)]}"><title>{esc(labels[i])} · {esc(name)}: '
                f"{values[i]:.0%}</title></rect>"
            )
        parts.append(
            f'<text x="{x + bw / 2:.1f}" y="{height - 10}" fill="#9aa0a6" font-size="12" '
            f'text-anchor="middle">{esc(labels[i])}</text>'
        )
    parts.append("</svg>")
    return "".join(parts) + legend(list(series))


def line_chart(xs: list[int], series: dict[str, list[float]], x_ticks: dict[int, str],
               height: int = 320) -> str:
    width, pad_l, pad_b, pad_t = 900, 50, 30, 10
    xmin, xmax = min(xs), max(xs)
    sx = lambda x: pad_l + (x - xmin) / (xmax - xmin or 1) * (width - pad_l - 10)
    sy = lambda v: height - pad_b - v * (height - pad_b - pad_t)
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img">']
    for frac in (0, 0.5, 1):
        parts.append(
            f'<line x1="{pad_l}" x2="{width}" y1="{sy(frac):.1f}" y2="{sy(frac):.1f}" stroke="#2a2f3a"/>'
            f'<text x="{pad_l - 6}" y="{sy(frac) + 4:.1f}" fill="#9aa0a6" font-size="12" '
            f'text-anchor="end">{int(frac * 100)}%</text>'
        )
    for x, label in x_ticks.items():
        parts.append(
            f'<text x="{sx(x):.1f}" y="{height - 10}" fill="#9aa0a6" font-size="12" '
            f'text-anchor="middle">{esc(label)}</text>'
        )
    for j, (name, values) in enumerate(series.items()):
        pts = " ".join(f"{sx(x):.1f},{sy(v):.1f}" for x, v in zip(xs, values))
        parts.append(
            f'<polyline points="{pts}" fill="none" stroke="{PALETTE[j % len(PALETTE)]}" '
            f'stroke-width="2"><title>{esc(name)}</title></polyline>'
        )
    parts.append("</svg>")
    return "".join(parts) + legend(list(series))


def legend(names: list[str]) -> str:
    items = "".join(
        f'<span><i style="background:{PALETTE[j % len(PALETTE)]}"></i>{esc(n)}</span>'
        for j, n in enumerate(names)
    )
    return f'<div class="legend">{items}</div>'


def signals_chart(stats: dict) -> str:
    epochs = stats["epochs"]
    xs = [e["start_block"] for e in epochs]
    series = {
        name: [e["signals"].get(name, 0) / e["blocks"] for e in epochs]
        for name in stats["signals"]
    }
    ticks = {
        h: str(year) for year, h in YEAR_START_HEIGHTS if h <= xs[-1] and year % 2 == 1
    }
    return line_chart(xs, series, ticks)


def pools_chart(stats: dict, top: int = 10) -> str:
    years = [y for y in stats["years"] if y["year"] >= 2011]
    totals: Counter = Counter()
    for y in years:
        for name, c in y["pools"].items():
            if name != "Unidentified":
                totals[name] += c
    names = [n for n, _ in totals.most_common(top)]
    series: dict[str, list[float]] = {n: [] for n in names + ["Other tagged", "No known tag"]}
    for y in years:
        pools = y["pools"]
        for n in names:
            series[n].append(pools.get(n, 0) / y["blocks"])
        other = sum(c for n, c in pools.items() if n not in names and n != "Unidentified")
        series["Other tagged"].append(other / y["blocks"])
        series["No known tag"].append(pools.get("Unidentified", 0) / y["blocks"])
    return stacked_chart([y["year"] for y in years], series)


# ---------------------------------------------------------------- pages

def load_hidden() -> list[str]:
    if not HIDDEN_FILE.exists():
        return []
    lines = HIDDEN_FILE.read_text(encoding="utf-8").splitlines()
    return [ln.strip().lower() for ln in lines if ln.strip() and not ln.startswith("#")]


def load_stories() -> list[dict]:
    stories = []
    for path in sorted(STORIES_DIR.glob("*.html")):
        text = path.read_text(encoding="utf-8")
        meta = dict(re.findall(r"<!--\s*(\w+):\s*(.*?)\s*-->", text))
        stories.append({
            "slug": path.stem,
            "title": meta.get("title", path.stem),
            "summary": meta.get("summary", ""),
            "order": int(meta.get("order", "99")),
            "body": text,
        })
    return sorted(stories, key=lambda s: s["order"])


def build() -> None:
    messages = json.loads((DATA_DIR / "messages.json").read_text(encoding="utf-8"))
    stats = json.loads((DATA_DIR / "stats.json").read_text(encoding="utf-8"))
    hidden = load_hidden()
    messages = [m for m in messages if not any(h in m["text"].lower() for h in hidden)]
    stories = load_stories()

    # Delete old files but keep directories (they may be locked by a running
    # preview server or by Google Drive sync on Windows).
    if SITE_DIR.exists():
        for path in SITE_DIR.rglob("*"):
            if path.is_file():
                path.unlink()
    (SITE_DIR / "data").mkdir(parents=True, exist_ok=True)
    (SITE_DIR / "stories").mkdir(exist_ok=True)
    (SITE_DIR / "style.css").write_text(CSS.strip(), encoding="utf-8")
    public = [
        {k: m[k] for k in ("text", "first_block", "count", "year", "pool")} for m in messages
    ]
    (SITE_DIR / "data" / "messages.json").write_text(
        json.dumps(public, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )

    per_year = Counter(m["year"] for m in messages)
    first_human = next((m for m in messages if m["first_block"] > 0), None)
    images = gallery.publish_images(SITE_DIR)
    images_by_prefix = {img["sha256"][:10]: img for img in images}
    dice = gallery.dice_rows(DATA_DIR)
    charts = {
        "signals_chart": signals_chart(stats),
        "pools_chart": pools_chart(stats),
        "messages_chart": bar_chart(
            [y["year"] for y in stats["years"]],
            [per_year.get(y["year"], 0) for y in stats["years"]],
            fmt=lambda v: f"{v:,.0f}",
        ),
    }
    blocks = {
        "tribute": gallery.tribute_html(),
        "whitepaper": gallery.whitepaper_html(),
        "dice_table": gallery.dice_table(dice),
    }

    def by_substring(sub: str) -> dict | None:
        return next((m for m in messages if sub.lower() in m["text"].lower()), None)

    def quote_tag(match: re.Match) -> str:
        m = by_substring(match.group(1))
        return message_quote(m) if m else ""

    # Home
    featured = [m for m in (by_substring(s) for s in FEATURED) if m]
    story_cards = "".join(
        f'<a class="card" href="stories/{s["slug"]}.html" style="text-decoration:none;color:inherit">'
        f'<h3>{esc(s["title"])}</h3><p>{esc(s["summary"])}</p></a>'
        for s in stories
    )
    home = f"""
<h1>Messages hidden in the Bitcoin blockchain</h1>
<p class="lead">Every block starts with a coinbase transaction, and its input script can hold
up to 100 bytes of arbitrary data. Satoshi used it for a newspaper headline. Miners have used it
since for pool names, prayers, poems, love letters and votes on the future of Bitcoin. Others
went further and stored whole files: images, the Bitcoin white paper and the tools to read them.</p>
<div class="stats">
<div class="stat"><b>{stats['total_blocks']:,}</b><span>blocks scanned (0–{stats['max_block']:,})</span></div>
<div class="stat"><b>{len(messages):,}</b><span>unique human-readable messages</span></div>
<div class="stat"><b>{first_human['first_block']:,}</b><span>first message after Genesis</span></div>
<div class="stat"><b>{len(images)}</b><span>reviewed on-chain images</span></div>
</div>
<h2 id="stories">Stories</h2><div class="cards">{story_cards}</div>
<h2>Stored in the chain</h2><div class="gallery">{''.join(gallery.image_figure(i) for i in images[:3])}</div>
<p><a href="gallery.html">All files and images →</a></p>
<h2>Found in the chain</h2>{''.join(message_quote(m) for m in featured)}
<p><a href="archive.html">Browse all {len(messages):,} messages →</a></p>
"""
    (SITE_DIR / "index.html").write_text(page("Messages hidden in the Bitcoin blockchain", home),
                                        encoding="utf-8")

    # Archive
    archive = f"""
<h1>Message archive</h1>
<p class="lead">Every human-readable message found in coinbase transactions, de-duplicated.
Block numbers link to the block on mempool.space.</p>
<p class="notice">Extracted automatically and not individually reviewed. Messages are
written by anonymous miners; links and claims in them are not endorsed.</p>
<div class="controls"><input id="q" type="search" placeholder="Search messages or pools…" aria-label="Search">
<select id="year" aria-label="Year"><option value="">All years</option></select>
<select id="sort" aria-label="Sort"><option value="block">Oldest first</option>
<option value="count">Most repeated</option></select></div>
<p class="muted" id="count"></p>
<table><thead><tr><th>Block</th><th>Year</th><th>Message</th><th>Seen</th><th>Pool tag</th></tr></thead>
<tbody id="rows"></tbody></table><p><button id="more" hidden>Show more</button></p>
<script>{ARCHIVE_JS}</script>
"""
    (SITE_DIR / "archive.html").write_text(page("Message archive", archive), encoding="utf-8")

    # Dashboard
    dashboard = f"""
<h1>Dashboard</h1>
<p class="lead">What miners wrote into the chain, year by year.</p>
<figure>{charts['signals_chart']}<figcaption>Share of blocks per difficulty period (2,016 blocks)
whose coinbase text carries a protocol vote. <a href="stories/scaling-war.html">The story behind it →</a>
</figcaption></figure>
<figure>{charts['pools_chart']}<figcaption>Share of blocks per year by pool tag in the coinbase text.
Untagged blocks include solo miners and pools that did not sign their blocks.</figcaption></figure>
<figure>{charts['messages_chart']}<figcaption>Unique human-readable messages first seen per year.</figcaption></figure>
"""
    (SITE_DIR / "dashboard.html").write_text(page("Dashboard", dashboard), encoding="utf-8")

    # Files & images
    excluded = sum(1 for a in gallery.load_artifacts() if a.get("format")) - len(images)
    files_page = f"""
<h1>Files &amp; images stored in Bitcoin</h1>
<p class="lead">Bitcoin has no field for files, so people disguised them: as fake addresses,
as fake public keys in multisig outputs, and later in OP_RETURN outputs. These are files decoded
from those transactions.</p>
<p class="notice">Every image below was reviewed by hand before publishing. {excluded} further
decoded images are not shown because they are private photos of identifiable people or
third-party press and celebrity photos. Decoded data is never published automatically.</p>
<h2>Images</h2><div class="gallery">{''.join(gallery.image_figure(i) for i in images)}</div>
<h2>The Bitcoin white paper</h2>
<p>Satoshi's nine-page PDF is stored in a single transaction with 946 multisig outputs, each hiding
data in fake public keys. <a href="stories/whitepaper.html">How it got there →</a></p>
{blocks['whitepaper']}
<h2>A tribute in ASCII art</h2>
<p>Dan Kaminsky and Travis Goodspeed stored this tribute to the cryptographer Len Sassaman,
including an ASCII portrait of Ben Bernanke, in 2011.</p>
{blocks['tribute']}
"""
    (SITE_DIR / "gallery.html").write_text(
        page("Files & images stored in Bitcoin", files_page,
             description="Images, the Bitcoin white paper and other files decoded from Bitcoin transactions."),
        encoding="utf-8",
    )

    # About
    about = """
<h1>About</h1>
<p>This site decodes the free-form data in the coinbase input script of every Bitcoin block.
The text is extracted by scanning the script bytes for readable UTF-8 runs, removing pool
tags, protocol votes, miner signatures and URLs, and keeping what reads like natural language.</p>
<p>The heuristics miss some messages and keep some noise. Pool attribution is based only on
tags in the text, not on payout addresses.</p>
<p>Files are decoded from transaction outputs (fake addresses, fake multisig keys and the
Apertus/AtomSea format). Decoded files go to a private review folder first; only reviewed
images are published. Raw transactions come from the
<a href="https://mempool.space/docs/api">mempool.space API</a>.</p>
<p>If something here identifies you and you want it removed, open an issue on the project
repository.</p>
<p>Built with the open-source <a href="https://github.com/akcarsten/chain_explorer">Chain Explorer</a>
Python package.</p>
"""
    (SITE_DIR / "about.html").write_text(page("About", about), encoding="utf-8")

    # Stories
    def image_tag(match: re.Match) -> str:
        img = images_by_prefix.get(match.group(1))
        return gallery.image_figure(img, prefix="../") if img else ""

    for s in stories:
        body = re.sub(r"\{\{quote:(.*?)\}\}", quote_tag, s["body"])
        body = re.sub(r"\{\{image:([0-9a-f]{10})\}\}", image_tag, body)
        for key, svg in charts.items():
            body = body.replace("{{" + key + "}}", f"<figure>{svg}</figure>")
        for key, fragment in blocks.items():
            body = body.replace("{{" + key + "}}", fragment)
        body = re.sub(r"\{\{code:([\w./]+(?::\w+)?)\}\}", lambda m: code_link(m.group(1)), body)
        if 'id="deep-dive"' in body:
            body = body.replace(
                "</p>",
                '</p>\n<p class="dd-jump"><a href="#deep-dive">For the technical reader: '
                "the deep dive ↓</a></p>",
                1,
            )
        (SITE_DIR / "stories" / f"{s['slug']}.html").write_text(
            page(s["title"], f"<article>{body}</article>", depth=1, description=s["summary"]),
            encoding="utf-8",
        )
    write_code_pages()

    print(f"site: {SITE_DIR} ({len(messages)} messages, {len(stories)} stories)")


if __name__ == "__main__":
    build()
