"""Build the static "Bitcoin Footnotes" site from the extracted data.

Usage: python -m chainmessages.build_site
Output: chainmessages/site/ (open index.html or serve with
``python -m http.server -d chainmessages/site``).
"""

from __future__ import annotations

import ast
import json
import os
import re
from pathlib import Path
from shutil import copytree

from chainmessages import gallery
from chainmessages.extract import YEAR_START_HEIGHTS
from chainmessages.gallery import esc

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
STORIES_DIR = ROOT / "stories"
STORY_MEDIA_DIR = ROOT / "story-media"
SITE_DIR = ROOT / "site"
HIDDEN_FILE = ROOT / "hidden.txt"

SITE_NAME = "Bitcoin Footnotes"
SITE_URL = "https://bitcoinfootnotes.com"
EXPLORER_BLOCK_URL = "https://mempool.space/block/{}"
LEGAL_NAME = "Carsten Klein"
LEGAL_CARE_OF = "POSTFLEX PFX-622-815"
LEGAL_STREET = "Emsdettener Straße 10"
LEGAL_POSTAL_ADDRESS = "48268 Greven"
LEGAL_EMAIL = "contact@bitcoinfootnotes.com"
READER_CTA = """
<section class="reader-cta" aria-labelledby="reader-cta-title">
  <p class="eyebrow">Keep following the evidence</p>
  <h2 id="reader-cta-title">Don't miss the next story.</h2>
  <p>Follow Bitcoin Footnotes on X for new case files, remarkable details and the records behind them.</p>
  <a class="button" href="https://x.com/btcfootnotes" rel="noopener">Follow @btcfootnotes on X</a>
</section>
"""
# Deep-dive code links. By default the referenced source files are published
# with the site under code/, so the links always match the built code. Set e.g.
# CHAINMESSAGES_CODE_URL=https://github.com/akcarsten/chain_explorer/blob/master/{}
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

COLLECTIONS = [
    {
        "slug": "words",
        "title": "Words left behind",
        "intro": "Messages written by miners and strangers: prayers, proposals, poems and arguments.",
        "stories": [
            "genesis", "eligius-prayers", "haobtc-guestbook", "countdowns",
            "scaling-war", "patch-in-satoshis-name", "rickroll-on-chain",
        ],
    },
    {
        "slug": "artifacts",
        "title": "Images & hidden files",
        "intro": "Pictures, books, poems and other files smuggled into payment data.",
        "stories": [
            "on-chain-images", "whitepaper", "address-library", "trump-47",
            "ordinals-wizard", "what-is-in-there",
        ],
    },
    {
        "slug": "puzzles",
        "title": "Puzzles & mysteries",
        "intro": "Open challenges, disputed identities and clues that may never resolve.",
        "stories": [
            "puzzles-and-bounties", "puzzle-transaction", "satoshi-dice",
            "firsts-and-fortunes", "patch-in-satoshis-name",
        ],
    },
    {
        "slug": "turning-points",
        "title": "Turning points",
        "intro": "The accidents, crises and protocol arguments that left marks in the ledger.",
        "stories": [
            "value-overflow", "duplicate-coinbases", "mt-gox-messages",
            "counterparty-burn", "eater-address", "op-return-wars", "scaling-war",
            "illegal-primes",
        ],
    },
]

EDITOR_PICKS = [
    "genesis", "trump-47", "whitepaper", "puzzles-and-bounties", "mt-gox-messages", "on-chain-images",
]

# Dates identify the milestone, not the publication date of the story.
TIMELINE = [
    ("2009-01-03", "3 Jan 2009", "The first headline", "A newspaper line appears in block zero.", "genesis"),
    ("2009-01-09", "9 Jan 2009", "Six days of silence end", "Block 1 follows the Genesis block.", "genesis"),
    ("2009-01-12", "12 Jan 2009", "The first payment", "Satoshi sends Hal Finney ten bitcoin.", "firsts-and-fortunes"),
    ("2010-05-22", "22 May 2010", "Pizza for bitcoin", "A 10,000 BTC payment becomes part of Bitcoin folklore.", "firsts-and-fortunes"),
    ("2010-08-15", "15 Aug 2010", "The block that was erased", "An overflow creates billions of coins; a replacement chain leaves them behind.", "value-overflow"),
    ("2010-11-14", "14 Nov 2010", "The duplicate rewards", "Two pairs of identical coinbases make 100 BTC unspendable.", "duplicate-coinbases"),
    ("2011-05-13", "13 May 2011", "An image inside payments", "A Bitcoin logo is encoded using a format familiar from Usenet.", "on-chain-images"),
    ("2011-07-30", "30 Jul 2011", "A tribute in ASCII", "A memorial to Len Sassaman carries an ASCII portrait of Ben Bernanke.", "on-chain-images"),
    ("2011-08-05", "5 Aug 2011", "The miners begin to pray", "Eligius starts a Latin litany, one block at a time.", "eligius-prayers"),
    ("2011-11", "Nov 2011", "Half a million coins move", "A single transaction transfers 550,000 BTC without a fee.", "firsts-and-fortunes"),
    ("2011-11", "Late 2011", "The address library", "Literature and dedications hide in human-readable addresses.", "address-library"),
    ("2012", "2012", "The scaling signals begin", "Miners write /P2SH/ into their coinbases to signal support.", "scaling-war"),
    ("2012", "2012", "The blockchain becomes a casino", "Satoshi Dice turns bets and replies into Bitcoin transactions.", "satoshi-dice"),
    ("2013-04-06", "6 Apr 2013", "The first forbidden prime", "A number becomes a protest about publishing code.", "illegal-primes"),
    ("2013-04-06", "6 Apr 2013", "The white paper comes home", "A complete PDF is hidden in fake public keys.", "whitepaper"),
    ("2013-04-28", "28 Apr 2013", "A second prime", "Another on-chain record blurs the line between numbers and programs.", "illegal-primes"),
    ("2013-08-12", "12 Aug 2013", "A patch wearing Satoshi's name", "An author field makes a claim that the chain cannot authenticate.", "patch-in-satoshis-name"),
    ("2013-11", "Nov 2013", "A permanent rickroll", "An OP_RETURN payload brings a familiar internet prank to the ledger.", "rickroll-on-chain"),
    ("2013-12", "Dec 2013", "The upload era", "Apertus uploads carry images and other files in transaction outputs.", "on-chain-images"),
    ("2014-01-02", "2 Jan 2014", "Proof of burn", "Counterparty opens its issuance window: give up BTC to receive XCP.", "counterparty-burn"),
    ("2014-02-25", "25–27 Feb 2014", "Mt. Gox goes silent", "Farewells, anger and an ASCII seal appear during the exchange's collapse.", "mt-gox-messages"),
    ("2014", "2014", "A sanctioned place for data", "Core 0.9 relays OP_RETURN messages with up to 40 data bytes.", "op-return-wars"),
    ("2014-09-15", "15 Sep 2014", "Follow the white rabbit", "An unidentified miner begins a message repeated in 143 blocks.", "countdowns"),
    ("2015-01-15", "15 Jan 2015", "256 locks", "One transaction funds a sequence of increasingly difficult puzzles.", "puzzle-transaction"),
    ("2015-06-15", "15 Jun 2015", "The Pluto countdown begins", "F2Pool records New Horizons' remaining distance in its blocks.", "countdowns"),
    ("2015-07-14", "14 Jul 2015", "New Horizons is at Pluto", "The miners' arrival marker follows the spacecraft's closest approach.", "countdowns"),
    ("2016-06", "Jun 2016", "A guest book in the blocks", "HaoBTC's coinbases fill with messages from strangers.", "haobtc-guestbook"),
    ("2016-06-14", "14 Jun 2016", "Seventeen blocks to a yes", "A HaoBTC coinbase carries a proposal; the reply arrives 17 blocks later.", "haobtc-guestbook"),
    ("2017", "2017", "The New York Agreement", "NYA tags record a scaling compromise whose block-size increase never happens.", "scaling-war"),
    ("2018", "2018", "An inventory of the hidden files", "Researchers report more than 1,600 files in the chain.", "what-is-in-there"),
    ("2019", "2019 onward", "Riddles with prizes", "Public puzzles connect off-chain clues to funded wallets.", "puzzles-and-bounties"),
    ("2020-05-11", "11 May 2020", "An answer to the first headline", "F2Pool quotes another bailout headline just before the halving.", "genesis"),
    ("2021-11", "Nov 2021", "Taproot activates", "The protocol upgrade arrives after a quieter signalling campaign.", "scaling-war"),
    ("2023-02-01", "1 Feb 2023", "The wizard that filled a block", "An Ordinals image occupies almost an entire block.", "ordinals-wizard"),
    ("2025", "2025", "A portrait in the block", "Transaction sizes and ordering form the Trump portrait in block 879,613.", "trump-47"),
    ("2025-10-10", "10 Oct 2025", "The OP_RETURN limit changes", "Core 30.0 changes its default relay policy and reignites the debate.", "op-return-wars"),
    ("", "Date unknown", "An address that eats bitcoin", "The Eater's creator and origin date remain unestablished.", "eater-address"),
]

PALETTE = [
    "#f7931a", "#4e79a7", "#59a14f", "#e15759", "#76b7b2", "#edc948",
    "#b07aa1", "#ff9da7", "#9c755f", "#86bc86", "#bab0ac", "#5b5b5b",
]

CSS = """
:root{color-scheme:dark;--bg:#11110f;--fg:#f0e9dc;--muted:#aaa397;--accent:#e89b4b;
--card:#1b1a17;--line:#37332b;--soft:#24221d;--serif:Georgia,"Times New Roman",serif}
*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:90px}
body{margin:0;background:var(--bg);color:var(--fg);
font:16px/1.65 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
body:before{content:"";position:fixed;inset:0;pointer-events:none;z-index:-1;opacity:.13;
background-image:linear-gradient(rgba(232,155,75,.08) 1px,transparent 1px),
linear-gradient(90deg,rgba(232,155,75,.08) 1px,transparent 1px);background-size:52px 52px;
mask-image:linear-gradient(to bottom,black,transparent 70%)}
a{color:var(--accent);text-underline-offset:3px}
a:hover{color:#ffd39e}header{position:sticky;top:0;z-index:10;
background:color-mix(in srgb,var(--bg) 90%,transparent);backdrop-filter:blur(16px);
border-bottom:1px solid var(--line)}
nav{max-width:1180px;margin:auto;padding:12px 28px;display:flex;gap:26px;align-items:center;flex-wrap:wrap}
nav .brand{font-weight:700;color:var(--fg);text-decoration:none;margin-right:auto;letter-spacing:-.02em}
nav a{text-decoration:none;font-size:.92rem;color:var(--muted)}
nav a:hover,nav a[aria-current=page]{color:var(--fg)}
.theme-toggle{border:1px solid var(--line);background:var(--card);color:var(--fg);border-radius:99px;
padding:5px 11px;font-size:.82rem;cursor:pointer}
main{max-width:1180px;margin:auto;padding:36px 28px 88px}
h1,h2,h3{letter-spacing:-.035em;line-height:1.15}
h1{font-size:clamp(2.5rem,6vw,5.6rem);font-weight:600;line-height:.98;margin:.3em 0}
h2{font-size:clamp(1.7rem,3vw,2.4rem);margin:0 0 1rem}
h3{font-size:1.35rem}
p{margin:.8rem 0 1.15rem}
.lead{color:var(--muted);font-size:clamp(1.08rem,1.8vw,1.35rem);max-width:720px}
.eyebrow,.kicker{color:var(--accent);font:600 .76rem/1.4 ui-monospace,Consolas,monospace;
letter-spacing:.13em;text-transform:uppercase}
.section-head{display:flex;align-items:end;justify-content:space-between;gap:20px;margin:5rem 0 1.4rem}
.section-head h2{margin:0}.section-head a{white-space:nowrap}
.hero{min-height:540px;display:grid;grid-template-columns:minmax(0,1.15fr) minmax(300px,.85fr);
gap:4vw;align-items:center;padding:56px 0 68px;position:relative}
.hero h1{max-width:720px}
.hero .lead{max-width:610px;margin:24px 0 30px}
.hero-actions{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.button{display:inline-flex;align-items:center;justify-content:center;min-height:46px;padding:10px 18px;
border:1px solid var(--accent);border-radius:5px;background:var(--accent);color:#17130d;
font-weight:700;text-decoration:none;transition:transform .2s,background .2s}
.button:hover{color:#17130d;background:#f6b66e;transform:translateY(-2px)}
.button.secondary{background:transparent;color:var(--fg);border-color:var(--line)}
.hero-art{position:relative;min-height:390px;display:grid;place-items:center;isolation:isolate}
.hero-art:before{content:"";position:absolute;width:min(34vw,390px);aspect-ratio:1;border-radius:50%;
background:radial-gradient(circle,rgba(232,155,75,.18),rgba(232,155,75,.03) 56%,transparent 72%);
filter:blur(8px);z-index:-1}
.block-card{width:min(100%,390px);padding:21px;border:1px solid #62503a;border-radius:8px;
background:linear-gradient(145deg,#28241d,#171715 76%);box-shadow:0 28px 90px #0008;
transform:rotate(2deg);animation:float-card 8s ease-in-out infinite}
.block-label{display:flex;justify-content:space-between;color:var(--muted);
font:11px ui-monospace,Consolas,monospace;letter-spacing:.08em;margin-bottom:16px}
.block-hash{color:#c7bca9;font:11px/1.6 ui-monospace,Consolas,monospace;overflow-wrap:anywhere;
border-top:1px solid var(--line);padding-top:12px;margin-top:12px}
.mosaic{display:grid;grid-template-columns:repeat(12,1fr);gap:4px;aspect-ratio:1.15}
.mosaic i{display:block;background:#53422c;border-radius:1px;opacity:.3;animation:tile-glow 4.8s ease-in-out infinite}
.mosaic i:nth-child(7n){background:#e89b4b;opacity:.9}.mosaic i:nth-child(11n){background:#f0e9dc;opacity:.72}
.mosaic i:nth-child(5n){background:#8c6740;opacity:.7}.mosaic i:nth-child(3n){animation-delay:-2.2s}
.mosaic i:nth-child(4n){animation-delay:-1s}
.art-caption{color:var(--muted);font:11px/1.5 ui-monospace,Consolas,monospace;margin-top:13px}
.proof-strip{display:grid;grid-template-columns:repeat(4,1fr);border-top:1px solid var(--line);
border-bottom:1px solid var(--line);margin:0 0 5.5rem}
.proof{padding:18px 22px;border-right:1px solid var(--line)}.proof:last-child{border:0}
.proof b{display:block;color:var(--fg);font:1.5rem var(--serif)}
.proof span{font-size:.78rem;color:var(--muted)}
.footer-links{display:block;margin-top:8px}.footer-links a{color:var(--muted)}
.reader-cta{max-width:900px;margin:48px auto;padding:clamp(22px,4vw,36px);
border:1px solid var(--accent);border-radius:7px;background:var(--card)}
.reader-cta h2{margin:.4rem 0}.reader-cta p:not(.eyebrow){color:var(--muted)}
.reader-cta .button{max-width:100%;text-align:center}
.cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}
.card{position:relative;display:flex;flex-direction:column;min-height:205px;overflow:hidden;
background:linear-gradient(145deg,var(--card),color-mix(in srgb,var(--card) 65%,var(--bg)));
border:1px solid var(--line);border-radius:7px;padding:22px;text-decoration:none;color:var(--fg);
transition:transform .24s,border-color .24s,background .24s}
.card:hover{transform:translateY(-4px);border-color:#957149;color:var(--fg)}
.card .card-top{display:flex;justify-content:space-between;gap:12px;align-items:center}
.card .card-index{color:var(--muted);font:11px ui-monospace,Consolas,monospace}
.card .card-arrow{color:var(--accent);font-size:1.2rem}
.card h3{margin:1.35rem 0 .45rem}.card p{color:var(--muted);margin:.2rem 0 0;font-size:.94rem}
.card .card-tag{font:10px ui-monospace,Consolas,monospace;text-transform:uppercase;
letter-spacing:.1em;color:var(--accent)}
.collection-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}
.collection-card{position:relative;display:flex;flex-direction:column;min-height:230px;padding:20px;
border:1px solid var(--line);border-radius:7px;background:var(--soft);text-decoration:none;color:var(--fg);
transition:transform .2s,border-color .2s}
.collection-card:hover{transform:translateY(-3px);border-color:var(--accent);color:var(--fg)}
.collection-card .collection-no{color:var(--accent);font:12px ui-monospace,Consolas,monospace}
.collection-card h3{margin:auto 0 8px}.collection-card p{color:var(--muted);font-size:.9rem;margin:0}
.collection-card .count{color:var(--muted);font:11px ui-monospace,Consolas,monospace;margin-top:16px}
.feature-story{display:grid;grid-template-columns:1fr 1fr;min-height:330px;
border:1px solid var(--line);border-radius:8px;overflow:hidden;background:var(--card)}
.feature-visual{min-height:300px;display:grid;place-items:center;position:relative;overflow:hidden;
background:radial-gradient(ellipse at 48% 55%,#6b4525 0,#30251a 30%,#171715 72%)}
.feature-visual:before{content:"";position:absolute;inset:0;opacity:.35;background:
linear-gradient(115deg,transparent 40%,#e89b4b55 41%,transparent 42%),
repeating-linear-gradient(0deg,transparent 0 18px,#e89b4b18 19px 20px),
repeating-linear-gradient(90deg,transparent 0 18px,#e89b4b18 19px 20px)}
.feature-visual strong{position:relative;color:#f0e9dc;font:clamp(2.5rem,6vw,5rem)/.9 var(--serif);
text-shadow:0 4px 35px #000;transform:rotate(-8deg)}
.feature-copy{align-self:center;padding:clamp(24px,4vw,48px)}
.feature-copy h2{font:clamp(2rem,4vw,3rem)/1.05 var(--serif);margin:12px 0}
.feature-copy p{color:var(--muted)}
.timeline{position:relative;display:grid;grid-auto-flow:column;grid-auto-columns:220px;
gap:12px;overflow-x:auto;padding:20px 2px 12px}
.timeline:before{content:"";position:absolute;top:33px;left:8px;right:8px;height:1px;background:var(--line)}
.timeline-item{position:relative;padding-top:35px;text-decoration:none;color:var(--fg);min-width:150px}
.timeline-item:before{content:"";position:absolute;top:8px;left:0;width:10px;height:10px;border-radius:50%;
background:var(--accent);box-shadow:0 0 0 5px var(--bg),0 0 18px var(--accent)}
.timeline-item time,.timeline-item .timeline-date{color:var(--accent);font:12px ui-monospace,Consolas,monospace}
.timeline-item b{display:block;margin:7px 0;font:1.1rem var(--serif)}
.timeline-item span{display:block;color:var(--muted);font-size:.85rem}
.quote-reel{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.card{border-radius:7px}
.explore-intro{max-width:760px;margin:0 auto 3rem;text-align:center}
.collection-section{padding:30px 0 22px;border-top:1px solid var(--line)}
.collection-section h2{margin:.4rem 0}.collection-section .lead{font-size:1rem}
.timeline-page{max-width:900px;margin:40px auto}
.timeline-page .timeline-item{display:grid;grid-template-columns:130px minmax(0,1fr);gap:20px;
border-left:1px solid var(--line);padding:0 0 30px 28px}
.timeline-page .timeline-item>div{min-width:0}
.timeline-page .timeline-item .timeline-description{margin-top:7px}
.timeline-page .timeline-item:before{top:5px;left:-6px}
.timeline-page .timeline-item b{margin:0}
.story-head{max-width:900px;margin:28px auto 42px}
.story-head h1{font:clamp(2.7rem,6vw,5.1rem)/.98 var(--serif);max-width:850px;margin:.45em 0}
.story-meta{display:flex;gap:14px;align-items:center;flex-wrap:wrap;color:var(--muted);
font:11px ui-monospace,Consolas,monospace;text-transform:uppercase;letter-spacing:.08em}
.story-meta span+span:before{content:"·";margin-right:14px;color:var(--accent)}
article{max-width:760px;margin:0 auto}
article>h1{display:none}
article>p.lead{font:clamp(1.35rem,2.3vw,1.7rem)/1.5 var(--serif);color:var(--fg);
max-width:680px;margin:0 0 2.4rem}
article p,article li{max-width:720px}
article p{font-size:1.04rem;line-height:1.85}
article p code{overflow-wrap:anywhere}
article h2{font:2rem/1.2 var(--serif);margin:3rem 0 1rem}
article h3{font:1.35rem var(--serif);margin:2.3rem 0 .7rem}
.story-layout{display:grid;grid-template-columns:minmax(0,760px) 170px;gap:42px;justify-content:center}
.story-rail{position:sticky;top:108px;align-self:start;padding-top:10px;color:var(--muted);font-size:.8rem}
.story-rail a{display:block;padding:7px 0;border-bottom:1px solid var(--line);text-decoration:none;color:var(--muted)}
.story-rail a:hover{color:var(--accent)}
.story-end{max-width:760px;margin:50px auto 0;border-top:1px solid var(--line);padding-top:24px}
.story-end a{text-decoration:none}
.dd-jump{display:flex;gap:8px;flex-wrap:wrap;font-size:.86rem;margin:22px 0 28px}
.dd-jump a{display:inline-block;padding:8px 12px;border:1px solid var(--line);border-radius:4px;text-decoration:none}
.dd-jump a:hover{border-color:var(--accent)}
.stats{scroll-margin-top:100px}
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
footer.site div{max-width:1180px;margin:auto;padding:24px 28px}
.gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:14px}
.home-gallery{align-items:start}
.gallery figure{margin:0}figure.tile img{width:100%;height:auto;max-height:320px;object-fit:contain;
background:#fff;border-radius:6px}
.story-plate,.story-diagram{margin:1.8rem 0;padding:clamp(12px,3vw,24px)}
.story-plate .plate-image{display:grid;place-items:center;padding:14px;background:var(--soft);border-radius:6px}
.story-plate .plate-image img{display:block;width:auto;max-width:100%;height:auto;max-height:520px;
object-fit:contain;background:none;border-radius:3px}
.story-plate figcaption{margin-top:12px;overflow-wrap:anywhere}
.story-plate figcaption b,.story-diagram figcaption b{color:var(--fg)}
.story-plate .plate-image img.editorial-image{width:100%;max-height:none}
.headline-exhibit .paper-slip{background:#f2e8d1;color:#30251a;border-radius:3px;
padding:clamp(16px,4vw,38px);box-shadow:inset 0 0 35px #58341422}
.paper-slip header{display:flex;align-items:baseline;justify-content:space-between;gap:8px 18px;
flex-wrap:wrap;padding-bottom:8px;border-bottom:3px double #755e47}
.paper-slip cite{font:700 1.2rem var(--serif)}
.paper-slip time{font:.82rem ui-monospace,Consolas,monospace}
.paper-slip blockquote{font:700 clamp(1.85rem,4.4vw,3.2rem)/1.04 var(--serif);
margin:.55em 0 .15em}
.headline-exhibit figcaption a{display:inline-block;margin-top:7px;font-weight:650}
.story-plates{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:1.8rem 0}
.story-plates .story-plate{margin:0;padding:12px;min-width:0}
.story-plates .plate-image{aspect-ratio:4/3;padding:8px}
.story-plates .plate-image img{max-height:100%;min-height:0}
.source-post{display:block;width:100%;max-width:550px;min-height:625px;aspect-ratio:2/3;
margin:auto;border:0;border-radius:6px;color-scheme:normal}
.story-diagram figcaption{margin:0 0 14px}
.story-steps{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;
list-style-position:inside;padding:0;margin:0}
.story-steps li{border:1px solid var(--line);border-radius:6px;background:var(--soft);padding:12px;
font-size:.88rem;overflow-wrap:anywhere}
.story-steps li::marker{color:var(--accent);font:600 .8rem ui-monospace,Consolas,monospace}
.story-steps b{color:var(--fg);margin-left:.25em}
.story-steps span{display:block;margin-top:5px;color:var(--muted)}
.story-bars{margin:0;padding:0 0 0 1.65em}
.story-bars li{padding-left:4px;margin:0 0 11px}
.story-bars li:last-child{margin-bottom:0}
.bar-label{display:flex;gap:4px 12px;justify-content:space-between;flex-wrap:wrap;font-size:.88rem}
.bar-track,.bar-track span{display:block;height:9px;border-radius:5px;background:var(--soft)}
.bar-track span{background:var(--accent)}
.pluto-replay{--replay-line:var(--line)}
.pluto-journey{display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;
gap:12px;padding:20px 16px;background:var(--soft);border-radius:7px;
font:600 .78rem ui-monospace,Consolas,monospace;text-transform:uppercase;letter-spacing:.07em}
.pluto-track{position:relative;height:2px;background:var(--replay-line)}
.pluto-track-progress{position:absolute;inset:0 auto 0 0;width:0;background:var(--accent);
transition:width .18s ease}
.pluto-craft{position:absolute;top:50%;left:0;transform:translate(-50%,-55%);
color:var(--accent);font-size:1.2rem;line-height:1;transition:left .18s ease}
.pluto-reading{min-height:126px;padding:20px 6px 12px}
.pluto-message{margin:0 0 14px!important;font:clamp(1.25rem,3vw,1.9rem)/1.4 ui-monospace,Consolas,monospace;
overflow-wrap:anywhere}
.pluto-reading-meta{display:flex;justify-content:space-between;gap:8px 18px;flex-wrap:wrap;
align-items:baseline;color:var(--muted);font-size:.86rem}
.pluto-reading-meta a{color:var(--fg);text-underline-offset:3px}
.pluto-controls{display:grid;grid-template-columns:auto minmax(90px,1fr) auto;
align-items:center;gap:14px}
.pluto-buttons{display:flex;gap:6px}
.pluto-buttons button{padding:7px 10px}
.pluto-slider{width:100%;margin:0;accent-color:var(--accent)}
.pluto-position{min-width:76px;text-align:right;font: .78rem ui-monospace,Consolas,monospace;
color:var(--muted)}
.pluto-note{margin:13px 0 0!important;font-size:.85rem!important;color:var(--muted)}
.story-table{overflow-x:auto}
pre.ascii{font:12px/1.15 ui-monospace,Consolas,monospace;overflow-x:auto;margin:0}
code{font-family:ui-monospace,Consolas,monospace}
section.deepdive{margin-top:3rem;border-top:2px solid var(--accent);padding-top:.5rem}
section.deepdive h2{margin-top:1.2rem}section.deepdive h2:first-child::before{content:"⚙ ";color:var(--accent)}
section.deepdive pre{overflow-x:auto;font-size:.88rem}
.story-sources{border-top:1px solid var(--line);margin-top:3rem;padding-top:1.2rem}
.story-sources h2{margin:0 0 .8rem}
.story-sources ul{padding-left:1.2rem}
.story-sources li{font-size:.95rem;color:var(--muted);margin:.55rem 0;overflow-wrap:anywhere}
#deep-dive,#sources{scroll-margin-top:118px}
a.code{overflow-wrap:anywhere}a.code code{background:var(--card);border:1px solid var(--line);
border-radius:4px;padding:1px 6px;font-size:.88rem}
pre.source{font:13px/1.45 ui-monospace,Consolas,monospace;overflow-x:auto;background:var(--card);
border:1px solid var(--line);border-radius:6px;padding:.5rem 0}
pre.source span{display:block;padding:0 1rem 0 0;white-space:pre}
pre.source a{display:inline-block;width:3.5em;text-align:right;margin-right:1em;color:var(--muted);
text-decoration:none;user-select:none}pre.source span.hl{background:rgba(247,147,26,.15)}
.reveal{opacity:0;transform:translateY(16px);transition:opacity .7s ease,transform .7s ease}
.motion-ready .reveal.is-visible{opacity:1;transform:none}
.story-head,.hero-copy{animation:rise-in .65s ease both}
.light-theme{color-scheme:light;--bg:#f4efe6;--fg:#211e18;--muted:#70695e;--accent:#9c571c;
--card:#fffaf1;--line:#d8cdbd;--soft:#ebe3d6}
.light-theme body:before{opacity:.22}
.light-theme .block-card{background:linear-gradient(145deg,#f9ecd9,#fffaf1 76%);box-shadow:0 28px 80px #49300d22}
.light-theme .block-hash{color:#514538}
.light-theme .feature-visual{background:radial-gradient(ellipse at 48% 55%,#d89a56 0,#f0dfc8 35%,#e6dccd 72%)}
.light-theme .feature-visual strong{color:#211e18}
.light-theme .button{color:#fffaf1}
.light-theme .button.secondary{color:var(--fg)}
@keyframes rise-in{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}
@keyframes float-card{0%,100%{transform:translateY(0) rotate(2deg)}50%{transform:translateY(-9px) rotate(1deg)}}
@keyframes tile-glow{0%,100%{filter:brightness(.7)}50%{filter:brightness(1.45)}}
@media(max-width:850px){
 nav{gap:15px;padding-inline:20px}main{padding:25px 20px 65px}
 .hero{grid-template-columns:1fr .75fr;gap:20px;min-height:460px}
 .hero-art{min-height:300px}.cards{grid-template-columns:repeat(2,minmax(0,1fr))}
 .collection-grid{grid-template-columns:repeat(2,minmax(0,1fr))}
 .story-layout{display:block}.story-rail{display:none}
}
@media(max-width:620px){
 nav{padding:10px 16px;gap:10px 15px}
 nav .brand{width:100%;margin-bottom:2px}
 nav a{font-size:.84rem}
 main{padding:16px 18px 54px}
 .hero{display:flex;flex-direction:column;align-items:stretch;padding:46px 0 42px;gap:5px;min-height:0}
 .hero-art{min-height:270px;order:-1}.block-card{width:min(80%,320px);padding:16px}
 .hero h1{font-size:clamp(2.8rem,13vw,4.2rem)}
 .proof-strip{grid-template-columns:repeat(2,1fr);margin-bottom:4rem}
 .proof:nth-child(2){border-right:0}.proof:nth-child(-n+2){border-bottom:1px solid var(--line)}
 .cards,.collection-grid,.feature-story,.quote-reel{grid-template-columns:1fr}
 .feature-visual{min-height:230px;order:-1}
 .section-head{margin-top:3.5rem;align-items:start}
 .collection-card{min-height:180px}
 .timeline{grid-auto-columns:200px}
 .timeline-page .timeline-item{grid-template-columns:85px minmax(0,1fr);gap:10px;padding-left:18px}
 .story-plates,.story-steps{grid-template-columns:1fr}
 .story-plates .plate-image{aspect-ratio:auto;min-height:145px}
 .pluto-controls{grid-template-columns:minmax(0,1fr) auto;gap:10px}
 .pluto-range{grid-column:1/-1;grid-row:1}
 article>p.lead{font-size:1.35rem}
 #deep-dive,#sources{scroll-margin-top:145px}
}
@media(prefers-reduced-motion:reduce){
 *,*:before,*:after{scroll-behavior:auto!important;animation-duration:.01ms!important;
 animation-iteration-count:1!important;transition-duration:.01ms!important}
 .reveal{opacity:1;transform:none}
}
"""

SITE_JS = r"""
if ('IntersectionObserver' in window) {
  document.documentElement.classList.add('motion-ready');
  const reveal = new IntersectionObserver(entries => {
    for (const entry of entries) if (entry.isIntersecting) {
      entry.target.classList.add('is-visible');
      reveal.unobserve(entry.target);
    }
  }, {threshold: 0.12});
  document.querySelectorAll('.reveal').forEach(el => reveal.observe(el));
}
const toggle = document.querySelector('.theme-toggle');
if (toggle) {
  const setTheme = light => {
    document.documentElement.classList.toggle('light-theme', light);
    toggle.setAttribute('aria-pressed', String(light));
    toggle.textContent = light ? 'Reading: light' : 'Reading: dark';
  };
  toggle.addEventListener('click', () => {
    const light = !document.documentElement.classList.contains('light-theme');
    setTheme(light);
  });
}
const surprise = document.querySelector('[data-surprise]');
if (surprise) surprise.addEventListener('click', event => {
  event.preventDefault();
  const links = JSON.parse(surprise.dataset.stories);
  location.href = links[Math.floor(Math.random() * links.length)];
});
const replay = document.querySelector('[data-pluto-replay]');
if (replay) {
  const messages = JSON.parse(replay.querySelector('.pluto-data').textContent);
  const slider = replay.querySelector('.pluto-slider');
  const play = replay.querySelector('[data-play]');
  const previous = replay.querySelector('[data-previous]');
  const next = replay.querySelector('[data-next]');
  const message = replay.querySelector('[data-message]');
  const block = replay.querySelector('[data-block-link]');
  const distance = replay.querySelector('[data-distance]');
  const repetition = replay.querySelector('[data-repetition]');
  const counter = replay.querySelector('.pluto-position');
  const progress = replay.querySelector('.pluto-track-progress');
  const craft = replay.querySelector('.pluto-craft');
  let timer = null;
  const stop = () => {
    if (timer !== null) window.clearInterval(timer);
    timer = null;
    play.textContent = 'Play';
    play.setAttribute('aria-label', 'Play the countdown');
    play.setAttribute('aria-pressed', 'false');
  };
  const render = () => {
    const index = Number(slider.value);
    const current = messages[index];
    message.textContent = current.text;
    block.href = 'https://mempool.space/block/' + current.first_block;
    block.textContent = 'Open block ' + current.first_block.toLocaleString('en') + ' ↗';
    const km = current.text.match(/([\d,]+)\s*km\s+to Pluto/i);
    distance.textContent = km
      ? 'Reported distance: ' + Number(km[1].replace(/,/g, '')).toLocaleString('en') + ' km'
      : /at Pluto/i.test(current.text) ? 'Arrival marker' : '';
    repetition.textContent = current.count > 1
      ? 'Seen in ' + current.count + ' blocks · ' +
        current.first_block.toLocaleString('en') + '–' +
        current.last_block.toLocaleString('en')
      : '';
    counter.textContent = (index + 1).toLocaleString('en') + ' / ' +
      messages.length.toLocaleString('en');
    slider.setAttribute('aria-valuetext',
      'Message ' + (index + 1) + ' of ' + messages.length +
      ', block ' + current.first_block.toLocaleString('en'));
    const percent = index / Math.max(1, messages.length - 1) * 100;
    progress.style.width = percent + '%';
    craft.style.left = percent + '%';
    previous.disabled = index === 0;
    next.disabled = index === messages.length - 1;
  };
  slider.addEventListener('input', () => { stop(); render(); });
  previous.addEventListener('click', () => {
    stop();
    slider.value = String(Number(slider.value) - 1);
    render();
  });
  next.addEventListener('click', () => {
    stop();
    slider.value = String(Number(slider.value) + 1);
    render();
  });
  play.addEventListener('click', () => {
    if (timer !== null) { stop(); return; }
    if (Number(slider.value) === messages.length - 1) slider.value = '0';
    play.textContent = 'Pause';
    play.setAttribute('aria-label', 'Pause the countdown');
    play.setAttribute('aria-pressed', 'true');
    render();
    timer = window.setInterval(() => {
      if (Number(slider.value) >= messages.length - 1) {
        stop();
        return;
      }
      slider.value = String(Number(slider.value) + 1);
      render();
    }, 1000);
  });
  render();
}
"""

SOURCE_JS = r"""
const m = location.hash.match(/^#L(\d+)(?:-L(\d+))?$/);
if (m) {
  const a = +m[1], b = +(m[2] || m[1]);
  for (let n = a; n <= b; n++) document.getElementById("L" + n)?.classList.add("hl");
  document.getElementById("L" + a)?.scrollIntoView({block: "center"});
}
"""

def page(
    title: str, body: str, depth: int = 0, description: str = "", canonical_path: str = ""
) -> str:
    prefix = "../" * depth
    desc = description or (
        "Decoded messages miners embedded in Bitcoin coinbase transactions, "
        "from the Genesis block onwards."
    )
    canonical = (
        f'<link rel="canonical" href="{esc(SITE_URL + canonical_path)}">\n'
        if canonical_path else ""
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} · {SITE_NAME}</title>
<meta name="description" content="{esc(desc)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
{canonical}<link rel="stylesheet" href="{prefix}style.css"></head><body>
<header><nav><a class="brand" href="{prefix}index.html">⛓ {SITE_NAME}</a>
<a href="{prefix}explore.html">Explore</a><a href="{prefix}timeline.html">Timeline</a>
<a href="{prefix}gallery.html">Artifacts</a>
<button class="theme-toggle" type="button" aria-pressed="false">Reading: dark</button></nav></header>
<main>{body}</main>
<footer class="site"><div>Data decoded from public Bitcoin transactions.
Messages and files were written by anonymous users and do not reflect the views of this site.
The blockchain records transactions and embedded data; attributions and interpretations are editorial.
<span class="footer-links"><a href="{prefix}about.html">About &amp; methods</a> ·
<a href="{prefix}explore.html">Explore the stories</a> ·
<a href="{prefix}impressum.html">Legal notice</a> ·
<a href="{prefix}privacy.html">Privacy</a></span>
<span class="footer-links">Contact: <a href="mailto:{esc(LEGAL_EMAIL)}">{esc(LEGAL_EMAIL)}</a></span></div></footer>
<script>{SITE_JS}</script>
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
        out.write_text(
            page(f"{rel} · source", body, depth=depth, canonical_path=f"/code/{rel}"),
            encoding="utf-8",
        )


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

def line_chart(xs: list[int], series: dict[str, list[float]], x_ticks: dict[int, str],
               height: int = 320) -> str:
    width, pad_l, pad_b, pad_t = 900, 50, 30, 10
    xmin, xmax = min(xs), max(xs)
    def sx(x: float) -> float:
        return pad_l + (x - xmin) / (xmax - xmin or 1) * (width - pad_l - 10)

    def sy(v: float) -> float:
        return height - pad_b - v * (height - pad_b - pad_t)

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
            "seo_title": meta.get("seo_title", meta.get("title", path.stem)),
            "summary": meta.get("summary", ""),
            "order": int(meta.get("order", "99")),
            "body": text,
        })
    return sorted(stories, key=lambda s: s["order"])


def story_images(body: str, images_by_prefix: dict[str, dict]) -> str:
    def image_figures(match: re.Match) -> str:
        prefixes = (match.group(1) or match.group(2)).split(",")
        figures = [
            gallery.image_figure(images_by_prefix[prefix], prefix="../", story=True)
            for prefix in prefixes if prefix in images_by_prefix
        ]
        if not figures:
            return '<p class="muted">The reviewed artwork is unavailable in this build.</p>'
        if len(figures) > 1:
            return f'<div class="story-plates">{"".join(figures)}</div>'
        return "".join(figures)

    return re.sub(
        r"\{\{(?:image:([0-9a-f]{10})|images:([0-9a-f]{10}(?:,[0-9a-f]{10})+))\}\}",
        image_figures, body,
    )


def story_jumps(body: str) -> str:
    sections = (
        ("deep-dive", "Technical deep dive"),
        ("sources", "Sources &amp; references"),
    )
    return "".join(
        f'<a href="#{anchor}">{label}</a>'
        for anchor, label in sections if f'id="{anchor}"' in body
    )


def timeline_entries(stories: list[dict]) -> str:
    slugs = {story["slug"] for story in stories}
    return "".join(
        f'<a class="timeline-item reveal" href="stories/{esc(slug)}.html">'
        + (
            f'<time datetime="{date}">{esc(label)}</time>'
            if date else f'<span class="timeline-date">{esc(label)}</span>'
        )
        + f'<div><b>{esc(title)}</b><span class="timeline-description">{esc(summary)}</span></div></a>'
        for date, label, title, summary, slug in sorted(
            TIMELINE, key=lambda event: event[0] or "9999"
        )
        if slug in slugs
    )


def pluto_replay(messages: list[dict]) -> str:
    rows = sorted(
        (
            {
                key: message[key]
                for key in ("text", "first_block", "last_block", "count")
            }
            for message in messages
            if "new horizons is " in message["text"].lower()
            and "pluto" in message["text"].lower()
        ),
        key=lambda message: message["first_block"],
    )
    if not rows:
        raise ValueError("No Pluto countdown messages found in the extracted archive")

    payload = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    total_blocks = sum(message["count"] for message in rows)
    return f"""
<figure class="story-diagram pluto-replay" data-pluto-replay aria-labelledby="pluto-replay-caption">
  <figcaption id="pluto-replay-caption">
    <b>Replay the Pluto countdown.</b> {len(rows):,} distinct messages across
    {total_blocks:,} recorded blocks, in mined order.
  </figcaption>
  <div class="pluto-journey" aria-hidden="true">
    <span>Earth</span>
    <div class="pluto-track">
      <span class="pluto-track-progress"></span>
      <span class="pluto-craft">✦</span>
    </div>
    <span>Pluto</span>
  </div>
  <div class="pluto-reading" aria-live="polite" aria-atomic="true">
    <p class="pluto-message" data-message></p>
    <div class="pluto-reading-meta">
      <a data-block-link href="https://mempool.space/block/{rows[0]['first_block']}" rel="noopener">Open block</a>
      <span data-distance></span>
      <span data-repetition></span>
    </div>
  </div>
  <div class="pluto-controls">
    <div class="pluto-buttons">
      <button type="button" data-previous aria-label="Previous message">←</button>
      <button type="button" data-play aria-label="Play the countdown" aria-pressed="false">Play</button>
      <button type="button" data-next aria-label="Next message">→</button>
    </div>
    <div class="pluto-range">
      <input class="pluto-slider" type="range" min="0" max="{len(rows) - 1}" value="0"
        aria-label="Scrub through the Pluto countdown messages">
    </div>
    <output class="pluto-position">1 / {len(rows)}</output>
  </div>
  <p class="pluto-note">Use the slider to jump between messages, or play the sequence.
    Spacing shows message order, not elapsed time; gaps mean there was no matching message.</p>
  <script class="pluto-data" type="application/json">{payload}</script>
</figure>
"""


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
    (SITE_DIR / "stories").mkdir(exist_ok=True)
    copytree(STORY_MEDIA_DIR, SITE_DIR / "story-media", dirs_exist_ok=True)
    (SITE_DIR / "style.css").write_text(CSS.strip(), encoding="utf-8")

    images = gallery.publish_images(SITE_DIR)
    images_by_prefix = {img["sha256"][:10]: img for img in images}
    home_visuals = "".join(
        gallery.image_figure(images_by_prefix[prefix])
        for prefix in ("01c6f3c03d", "84b7f977b3", "d578b92492", "0dc56b4406")
        if prefix in images_by_prefix
    )
    dice = gallery.dice_rows(DATA_DIR)
    charts = {
        "signals_chart": signals_chart(stats),
    }
    blocks = {
        "tribute": gallery.tribute_html(),
        "whitepaper": gallery.whitepaper_html(),
        "dice_chart": gallery.dice_chart(dice),
        "dice_table": gallery.dice_table(dice),
        "pluto_replay": pluto_replay(messages),
    }

    def by_substring(sub: str) -> dict | None:
        return next((m for m in messages if sub.lower() in m["text"].lower()), None)

    def quote_tag(match: re.Match) -> str:
        m = by_substring(match.group(1))
        return message_quote(m) if m else ""

    stories_by_slug = {s["slug"]: s for s in stories}
    collection_for = {}
    for collection in COLLECTIONS:
        for slug in collection["stories"]:
            collection_for.setdefault(slug, collection["title"])

    def story_card(slug: str, index: int, depth: int = 0) -> str:
        story = stories_by_slug.get(slug)
        if not story:
            return ""
        prefix = "../" * depth
        tag = collection_for.get(slug, "Field notes")
        return (
            f'<a class="card reveal" href="{prefix}stories/{esc(slug)}.html">'
            f'<span class="card-top"><span class="card-tag">{esc(tag)}</span>'
            f'<span class="card-index">FILE {index:02d}</span></span>'
            f'<h3>{esc(story["title"])}</h3><p>{esc(story["summary"])}</p>'
            '<span class="card-arrow" aria-hidden="true">↗</span></a>'
        )

    def collection_card(collection: dict, index: int, depth: int = 0) -> str:
        prefix = "../" * depth
        count = sum(slug in stories_by_slug for slug in collection["stories"])
        return (
            f'<a class="collection-card reveal" href="{prefix}explore.html#{esc(collection["slug"])}">'
            f'<span class="collection-no">COLLECTION 0{index}</span>'
            f'<h3>{esc(collection["title"])}</h3><p>{esc(collection["intro"])}</p>'
            f'<span class="count">{count} selected stories →</span></a>'
        )

    def mosaic_tiles() -> str:
        return "".join("<i></i>" for _ in range(96))

    # Home: guide readers through curated stories instead of presenting every story at once.
    featured = [m for m in (by_substring(s) for s in FEATURED) if m]
    hero_story = stories_by_slug.get("trump-47", stories[0])
    hero = f"""
<section class="hero">
  <div class="hero-copy">
    <p class="eyebrow">A field guide to the Bitcoin timechain</p>
    <h1>Bitcoin Footnotes</h1>
    <p class="lead">Bitcoin remembers more than money.</p>
    <p>A newspaper headline. A portrait hidden in a block. Messages, images and puzzles left
    behind by people the chain may never identify.</p>
    <div class="hero-actions">
      <a class="button" href="explore.html">Explore the stories <span aria-hidden="true">&nbsp;→</span></a>
      <a class="button secondary" href="stories/{esc(hero_story['slug'])}.html">Start with the portrait</a>
      <a class="button secondary" href="#" data-surprise data-stories="{esc(json.dumps([f'stories/{s["slug"]}.html' for s in stories]))}">Surprise me</a>
    </div>
  </div>
  <div class="hero-art" aria-label="Animated abstract visualization of a Bitcoin block" role="img">
    <div class="block-card">
      <div class="block-label"><span>BLOCK 000000</span><span>FIELD NOTES · 01</span></div>
      <div class="mosaic" aria-hidden="true">{mosaic_tiles()}</div>
      <div class="block-hash">54 68 65 20 54 69 6d 65 73 · 03 / JAN / 2009</div>
      <div class="art-caption">WORDS BECOME BYTES. BYTES BECOME HISTORY.</div>
    </div>
  </div>
</section>
<div class="proof-strip">
  <div class="proof"><b>{stats['total_blocks']:,}</b><span>blocks scanned</span></div>
  <div class="proof"><b>{len(messages):,}</b><span>human-readable messages</span></div>
  <div class="proof"><b>{len(stories)}</b><span>investigations</span></div>
  <div class="proof"><b>{len(images)}</b><span>reviewed images</span></div>
</div>
"""
    feature = f"""
<section class="feature-story reveal">
  <a class="feature-visual" href="stories/{esc(hero_story['slug'])}.html" aria-label="Read {esc(hero_story['title'])}">
    <strong>47<br><small>BLOCK</small></strong>
  </a>
  <div class="feature-copy">
    <p class="eyebrow">Featured investigation · Block 879,613</p>
    <h2>{esc(hero_story["title"])}</h2>
    <p>{esc(hero_story["summary"])}</p>
    <a href="stories/{esc(hero_story['slug'])}.html">Open the case file →</a>
  </div>
</section>
"""
    picks = "".join(
        story_card(slug, index)
        for index, slug in enumerate(EDITOR_PICKS, 1)
        if slug != hero_story["slug"]
    )
    collection_cards = "".join(
        collection_card(collection, index)
        for index, collection in enumerate(COLLECTIONS, 1)
    )
    timeline_html = timeline_entries(stories)
    home = hero + READER_CTA + f"""
<div class="section-head"><div><p class="eyebrow">Choose your trail</p>
<h2>Start with what caught your eye.</h2></div><a href="explore.html">All collections →</a></div>
<div class="collection-grid">{collection_cards}</div>

<div class="section-head"><div><p class="eyebrow">The latest case file</p>
<h2>One block. Thousands of transactions.</h2></div></div>
{feature}

<div class="section-head"><div><p class="eyebrow">Artifacts pulled from the chain</p>
<h2>See what people left behind.</h2></div><a href="gallery.html">Browse all images →</a></div>
<p class="muted">A logo, an anonymous heart, a photograph from space and an engineer beside the
code that sent astronauts to the Moon—each exhibit links back to its block.</p>
<div class="gallery home-gallery">{home_visuals}</div>

<div class="section-head"><div><p class="eyebrow">Curated investigations</p>
<h2>Follow the evidence.</h2></div><a href="explore.html">Browse all stories →</a></div>
<div class="cards">{picks}</div>

<div class="section-head"><div><p class="eyebrow">The chain, at a glance</p>
<h2>A timeline of things left behind.</h2></div><a href="timeline.html">Open the full timeline →</a></div>
<p class="muted">Scroll across the milestones, or open the full timeline to read them in order.</p>
<div class="timeline">{timeline_html}</div>

<div class="section-head"><div><p class="eyebrow">Voices from the chain</p>
<h2>Read the messages in their own words.</h2></div></div>
<div class="quote-reel">{''.join(message_quote(m) for m in featured[:4])}</div>
"""
    (SITE_DIR / "index.html").write_text(
        page("Bitcoin Blockchain Messages, Images and Stories", home,
             canonical_path="/",
             description="A field guide to messages, images, files and mysteries left in Bitcoin."),
        encoding="utf-8",
    )

    # Collections organize stories by reader interest, not by storage mechanism.
    explore_sections = []
    for collection in COLLECTIONS:
        cards = "".join(
            story_card(slug, index)
            for index, slug in enumerate(collection["stories"], 1)
            if slug in stories_by_slug
        )
        explore_sections.append(
            f'<section class="collection-section reveal" id="{esc(collection["slug"])}">'
            f'<p class="eyebrow">Collection · {len(collection["stories"])} paths</p>'
            f'<h2>{esc(collection["title"])}</h2><p class="lead">{esc(collection["intro"])}</p>'
            f'<div class="cards">{cards}</div></section>'
        )
    explore = f"""
<div class="explore-intro"><p class="eyebrow">The field guide</p>
<h1>Choose a trail.</h1>
<p class="lead">Follow the people, artifacts and unanswered questions preserved in Bitcoin.
Every story links to the evidence—and a technical deep dive for readers who want to decode it.</p>
</div>
<div class="collection-grid">{collection_cards}</div>
{''.join(explore_sections)}
"""
    (SITE_DIR / "explore.html").write_text(
        page("Explore the stories", explore, canonical_path="/explore",
             description="Browse Bitcoin stories by collection."),
        encoding="utf-8",
    )

    # Timeline: milestones from every story, including explicitly undated records.
    timeline_page = f"""
<div class="explore-intro"><p class="eyebrow">2009 — today</p><h1>A chain of moments.</h1>
<p class="lead">Headlines, hidden files, strange transactions and turning points from all
{len(stories)} investigations. Follow each event to its story and the evidence behind it.</p></div>
<div class="timeline-page">{timeline_html}</div>
<p class="muted">Dates and attributions are explained in each story. Open the linked block
explorer from the story to inspect the chain record.</p>
"""
    (SITE_DIR / "timeline.html").write_text(
        page("A timeline of Bitcoin artifacts", timeline_page, canonical_path="/timeline",
             description="Explore a timeline of messages, hidden files and turning points in Bitcoin."),
        encoding="utf-8",
    )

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
        page("Files & images stored in Bitcoin", files_page, canonical_path="/gallery",
             description="Images, the Bitcoin white paper and other files decoded from Bitcoin transactions."),
        encoding="utf-8",
    )

    # About
    about = f"""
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
<p>If something published here identifies you and you have a concern, contact
<code>{esc(LEGAL_EMAIL)}</code> privately. Include the page URL and explain your concern.
We will review requests about copies on this site; we cannot alter the Bitcoin blockchain.</p>
<p>Built with the open-source <a href="https://github.com/akcarsten/chain_explorer">Chain Explorer</a>
Python package.</p>
"""
    (SITE_DIR / "about.html").write_text(
        page("About", about, canonical_path="/about",
             description="How Bitcoin Footnotes finds and decodes messages and files in Bitcoin."),
        encoding="utf-8",
    )

    # Legal and privacy information. Replace all bracketed values and complete
    # the hosting details after the hosting provider has been selected.
    impressum = f"""
<h1>Legal notice (Impressum)</h1>
<h2>Information under § 5 DDG</h2>
<address>{esc(LEGAL_NAME)}<br>
c/o {esc(LEGAL_CARE_OF)}<br>
{esc(LEGAL_STREET)}<br>
{esc(LEGAL_POSTAL_ADDRESS)}<br>
Email: <code>{esc(LEGAL_EMAIL)}</code></address>
<h2>Responsible for journalistic-editorial content</h2>
<p>Responsible under § 18(2) MStV:</p>
<address>{esc(LEGAL_NAME)}<br>
c/o {esc(LEGAL_CARE_OF)}<br>
{esc(LEGAL_STREET)}<br>
{esc(LEGAL_POSTAL_ADDRESS)}</address>
"""
    (SITE_DIR / "impressum.html").write_text(
        page("Legal notice (Impressum)", impressum, canonical_path="/impressum"), encoding="utf-8"
    )

    privacy = f"""
<h1>Privacy notice</h1>
<h2>Controller and contact</h2>
<p>The controller responsible for this site is {esc(LEGAL_NAME)}, c/o
{esc(LEGAL_CARE_OF)}, {esc(LEGAL_STREET)}, {esc(LEGAL_POSTAL_ADDRESS)}.
For privacy questions or requests, email
<code>{esc(LEGAL_EMAIL)}</code>.</p>
<h2>Hosting and server logs</h2>
<p>This static website is hosted and delivered through Cloudflare Pages, provided by
Cloudflare, Inc. in the United States and the Cloudflare Group. When you request a page,
Cloudflare processes technical connection data, which may include your IP address, requested
URL, referrer, browser information and routing or security data, to deliver and protect the
site. The lawful basis is our legitimate interest in reliable and secure operation (GDPR
Article 6(1)(f)). We do not receive or store visitor request logs ourselves.
Cloudflare's retention depends on the service and purpose; it retains personal data according
to its published <a href="https://www.cloudflare.com/privacypolicy/" rel="noopener">Privacy
Policy</a> and applicable legal obligations. Cloudflare may process data internationally,
including in the United States, subject to its applicable data-protection safeguards. See
Cloudflare's <a href="https://www.cloudflare.com/cloudflare-customer-dpa/" rel="noopener">Data
Processing Addendum</a>.</p>
<h2>Contacting us</h2>
<p>If you email us, we process your email address and the information in your message to
respond and handle your request. The lawful basis is our legitimate interest in responding
to correspondence (GDPR Article 6(1)(f)); where a request concerns a legal obligation, we
process it as necessary to meet that obligation (Article 6(1)(c)). Cloudflare Email Routing
forwards messages to Gmail; Cloudflare states that Email Routing does not store or access
email content. Gmail is provided in the EEA by Google Ireland Limited, Ireland. The providers
may process data internationally under their applicable data-protection terms and safeguards.
We delete ordinary correspondence within three months after the matter is resolved. We retain
only records subject to statutory retention duties for the applicable period, or records
needed for an unresolved matter or to establish, exercise or defend legal claims.</p>
<h2>Messages and files from the Bitcoin blockchain</h2>
<p>This site publishes selected text and files found in public Bitcoin transactions and
publicly available historical sources, with historical context and analysis. The source material
may include pseudonymous identifiers and messages that can be personal data. Public availability
does not make it off-limits. Personal data is not automatically excluded: we weigh a record's
historical value, identifiability and likely impact, and include names or exact references when
they help explain a verifiable event. We distinguish words written in a transaction from verified
real-world identity, avoid unsupported attribution, and do not build profiles or use this material
for marketing or decisions about individuals. Our documentary purpose may support a legitimate
interest under GDPR Article 6(1)(f) where publication is proportionate. If material would reveal
sensitive information about an identifiable person, we consider the separate GDPR conditions and
do not publish it without an applicable basis. We review the selection when it changes or when a
credible privacy concern is raised.</p>
<p>You may object to processing based on legitimate interests and may request access,
rectification, erasure or restriction of processing. We assess each request under the GDPR
and applicable exceptions. We can remove or restrict copies published on this site where
required or appropriate; we cannot change the Bitcoin blockchain itself. You may also lodge
a complaint with your competent data-protection supervisory authority.</p>
<h2>Audience measurement</h2>
<p>We use Cloudflare Web Analytics to understand which stories people visit, where visits
come from and how well pages perform. Cloudflare adds a JavaScript measurement script to the
hosted site. Your browser sends page and referrer information and performance measurements
to Cloudflare; technical connection data is processed to receive these requests.
We see aggregate reports, not individual reader profiles. According to Cloudflare, this
service does not use cookies, browser storage or fingerprinting to track readers.
Our purpose is to improve the publication and understand its readership; the lawful basis
is our legitimate interest in these limited statistics (GDPR Article 6(1)(f)).
The Cloudflare provider and international-processing information above also applies.
See <a href="https://developers.cloudflare.com/web-analytics/" rel="noopener">Cloudflare's
Web Analytics documentation</a> for details. You may object using the contact address above.</p>
<h2>Cookies and external links</h2>
<p>We do not set cookies or use browser storage for tracking, and we do not run advertising
scripts or embed social-media widgets. The follow button is an ordinary link to our X profile.
X and other linked websites receive your request only when you follow their links and process
it under their own privacy notices. Cloudflare's measurement script is loaded as described above.</p>
<h2>Retention and your rights</h2>
<p>We retain published material only while it continues to serve the documented historical
purpose, and review it when the collection changes or a privacy concern is raised. We retain
privacy correspondence only as long as needed to handle the request and meet applicable legal
obligations. For requests concerning published material, contact us using the address above and
include the relevant page URL. You may exercise the rights described above or contact your
competent supervisory authority.</p>
"""
    (SITE_DIR / "privacy.html").write_text(
        page("Privacy notice", privacy, canonical_path="/privacy"), encoding="utf-8"
    )

    # Stories
    for s in stories:
        body = re.sub(r"\{\{quote:(.*?)\}\}", quote_tag, s["body"])
        body = re.sub(
            r'<a\b[^>]*href="\.\./archive\.html(?:\?[^"]*)?"[^>]*>.*?</a>',
            '<span class="muted">Message archive not included in this preview.</span>',
            body,
            flags=re.DOTALL,
        )
        body = story_images(body, images_by_prefix)
        for key, svg in charts.items():
            body = body.replace("{{" + key + "}}", f"<figure>{svg}</figure>")
        for key, fragment in blocks.items():
            body = body.replace("{{" + key + "}}", fragment)
        body = re.sub(r"\{\{code:([\w./]+(?::\w+)?)\}\}", lambda m: code_link(m.group(1)), body)
        story_text = re.sub(r"<[^>]+>", " ", body)
        read_minutes = max(1, (len(re.findall(r"\b[\w'-]+\b", story_text)) + 219) // 220)
        category = collection_for.get(s["slug"], "Field notes")
        jumps = story_jumps(body)
        if jumps:
            body = body.replace(
                "</p>",
                f'</p>\n<div class="dd-jump" role="navigation" aria-label="Story sections">{jumps}</div>',
                1,
            )
        related = [
            slug for slug in next(
                (c["stories"] for c in COLLECTIONS if s["slug"] in c["stories"]),
                [],
            )
            if slug != s["slug"] and slug in stories_by_slug
        ][:3]
        related_html = "".join(
            story_card(slug, index, depth=1) for index, slug in enumerate(related, 1)
        )
        story_head = (
            '<div class="story-head">'
            f'<p class="kicker">{esc(category)} · Case file {s["order"]:02d}</p>'
            f'<h1>{esc(s["title"])}</h1>'
            f'<p class="lead">{esc(s["summary"])}</p>'
            f'<div class="story-meta"><span>Field notes</span><span>{read_minutes} min read</span>'
            '<span>Chain record linked in story</span></div></div>'
        )
        contents = (
            '<aside class="story-rail"><p class="eyebrow">In this story</p>'
            '<a href="#story-start">The story</a>'
            f'{jumps}'
            '<a href="#related">Related case files</a></aside>'
        )
        story_layout = (
            f'<div class="story-layout"><article id="story-start">{body}</article>{contents}</div>'
        )
        story_end = (
            '<section class="story-end" id="related"><p class="eyebrow">Keep exploring</p>'
            f'<h2>More from {esc(category.lower())}</h2><div class="cards">{related_html}</div>'
            '<p><a href="../explore.html">Browse all collections →</a></p></section>'
        )
        (SITE_DIR / "stories" / f"{s['slug']}.html").write_text(
            page(
                s["seo_title"],
                f'{story_head}{story_layout}{READER_CTA}{story_end}',
                depth=1,
                description=s["summary"],
                canonical_path=f'/stories/{s["slug"]}',
            ),
            encoding="utf-8",
        )
    write_code_pages()

    paths = ["/", "/explore", "/timeline", "/gallery", "/about"]
    paths.extend(f'/stories/{story["slug"]}' for story in stories)
    entries = "\n".join(f"  <url><loc>{esc(SITE_URL + path)}</loc></url>" for path in paths)
    (SITE_DIR / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{entries}\n</urlset>\n",
        encoding="utf-8",
    )
    (SITE_DIR / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8"
    )

    print(f"site: {SITE_DIR} ({len(messages)} messages, {len(stories)} stories)")


if __name__ == "__main__":
    build()
