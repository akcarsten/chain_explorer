# Bitcoin Footnotes: developer and agent guide

This repository contains the `chainexplorer` Python library and the separate
Bitcoin Footnotes static website. The site explains messages, images and other
records in Bitcoin transactions. Its public address is
<https://bitcoinfootnotes.com/>. The GitHub repository is
<https://github.com/akcarsten/chain_explorer>.

The detailed build and editorial workflow is in
[chainmessages/README.md](chainmessages/README.md). This guide records the
site's production setup and the decisions needed to maintain it.

## Local development and publication

- Activate the repository's `venv` in each shell invocation before running
  project commands. On Windows PowerShell, from the repository root, use
  `. .\venv\Scripts\Activate.ps1`. If execution policy blocks it, use a
  process-only bypass before activation; do not change the persistent policy.
- `chainmessages/build_site.py` generates the site; `chainmessages/stories/`
  contains story fragments. `chainmessages/allowlist.json` identifies reviewed
  images. See the site README for the data pipeline and story placeholders.
- The raw CSV, `chainmessages/data/`, `chainmessages/review/`, and generated
  `chainmessages/site/` are local working material, not the public deployment.
  Do not commit or publish private inputs. The site deliberately excludes the
  unreviewed archive and its message JSON.
- Public, reviewed output lives in `chainmessages/published/`, with hashes in
  `chainmessages/published-manifest.json`. CI cannot rebuild it from a clean
  checkout because the private inputs are not in Git.
- After changing site sources, stories, allowlist or media, on a machine with
  the required inputs run:

  ```powershell
  python -m chainmessages.publish_snapshot refresh
  python -m chainmessages.publish_snapshot check
  ruff check .
  pytest -m "not network" -q
  ```

  Review the entire generated snapshot diff, including images and source-code
  pages, before committing. `refresh` rebuilds `chainmessages/site/` and
  replaces the reviewed snapshot; it is not a read-only command.
- `master` is the production source of truth. The
  [CI workflow](.github/workflows/ci.yml) tests the commit and checks snapshot
  freshness, then deploys `chainmessages/published/` to Cloudflare Pages on a
  push to `master`. Pull requests run checks without deploying. Obtain the
  owner's approval for the specific production publication before pushing.
  Verify the CI deploy job and the live site; a successful push alone is not
  proof of deployment. Do not deploy a local build directly.
- The legacy `chainmessages/deploy.ps1` targets S3/CloudFront and is not the
  production deployment path.

## Cloudflare and email

- Cloudflare Pages project: `bitcoin-footnotes`; production branch: `master`.
  The apex domain `bitcoinfootnotes.com` is attached to the Pages project. As of
  2026-12-20, its custom-domain TLS was active and `www` was not configured.
- The apex DNS record routes the site to Pages. Existing MX, SPF and DKIM
  records support Cloudflare Email Routing; preserve them when changing DNS.
  The Google Search Console verification TXT record must also remain in place
  to preserve domain verification. Obtain explicit owner approval before DNS,
  account-access or credential changes.
- The public contact address is `contact@bitcoinfootnotes.com`. Cloudflare Email
  Routing forwards mail to the owner's Gmail inbox. Test routing after relevant
  changes without disclosing private messages.
  The shared site footer displays this address as a clickable email link on
  every page; it reuses `LEGAL_EMAIL` from the site builder.
- GitHub Actions uses `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` secrets.
  Keep their values out of the repository, logs and chat. Review the required
  token permissions and get owner approval before changing credentials.
- Audience measurement uses free Cloudflare Web Analytics, configured through
  Workers & Pages -> `bitcoin-footnotes` -> Metrics -> Web Analytics. Enabling
  it adds Cloudflare's beacon on the next Pages deployment; do not add a second
  copy in the builder. The committed snapshot and local previews do not contain
  this deployment-managed script. The privacy notice describes the service.
  Enabled with owner approval on 2026-12-21, effective on the next deployment.
  Verify the setting and live beacon after deployment.
- No advertising scripts, social embeds or tracking cookies/storage are added.
  Changes to analytics, ads or embeds need a review of their actual data flows
  and matching privacy wording.

## Search and promotion

### Readership experiment

- The homepage and each story include a shared reader CTA linking directly to
  `https://x.com/btcfootnotes`. It is an ordinary link, not an X widget, newsletter
  subscription or paid promotion. Keep the primary story-reading links intact.
- Use the account's **Web Analytics** dashboard, not domain request analytics,
  to review readership. Filter Host to `bitcoinfootnotes.com`, select **Exclude
  Bots: Yes** and compare the same seven-day periods. This reduces known bots;
  it does not prove that every remaining visit is a person.
- Record visits, page views, top story paths, referral hosts and page views per
  visit (only when visits are nonzero). The last is an aggregate browsing signal,
  not a measured story-completion or second-story conversion rate.
- Cloudflare defines a visit by entry from another site or a direct link, not a
  persistent unique reader. This setup does not measure returning readers,
  reading completion, outbound CTA clicks or which X followers came from the
  site. Ad blockers can suppress measurement; our own production visits can
  appear in reports. Prefer local previews for development and annotate live
  smoke tests rather than claiming automatic self-traffic exclusion.
- Compare X referral traffic (often `t.co`) with campaign dates and separately
  recorded X follower totals. Referrals do not distinguish paid and organic X
  visits or prove individual campaign/UTM attribution. Use X Ads for spend and
  paid-click counts, and Search Console for search impressions and clicks.
- Measurement starts only after activation and a deployment that includes the
  beacon; there is no historical backfill. Begin with a complete seven-day
  baseline, then review weekly before increasing promotion spend.

### SEO and distribution

- `build_site.py` writes canonical links, `robots.txt` and `sitemap.xml` for
  `https://bitcoinfootnotes.com`. Cloudflare Pages redirects `.html` pages to
  extensionless URLs; use the extensionless public URLs for canonicals and
  sitemap entries. The sitemap covers the homepage, discovery pages and stories,
  but not legal or source-code pages.
- Story `seo_title` metadata can improve the HTML title without changing the
  displayed heading. Keep descriptions accurate, retain existing story URLs,
  and use the existing collection and related-story links.
- The owner's Google Search Console domain property is verified by DNS. On
  2026-12-20 Google successfully processed
  <https://bitcoinfootnotes.com/sitemap.xml> and reported 29 discovered pages.
  A live test said the homepage could be indexed, but it was not yet indexed;
  a homepage indexing request was submitted. Discovery and requests do not
  guarantee indexing or traffic. Check Search Console for current sitemap,
  indexing, queries, impressions and clicks after data has accumulated.
- The X account is [@btcfootnotes](https://x.com/btcfootnotes); it has a profile
  and an introductory post. Campaign settings and performance are managed in
  X Ads Manager, not in this repository. Do not publish posts, change ads or
  spend money without the relevant owner approval.
- [Promotion drafts](chainmessages/promotion_drafts.md) predate the curated
  launch and contain archive links that are not public. Check and update any
  draft against the live site before using it.

## Editorial, Postflex and legal context

- The owner confirmed the Postflex reception address used in the public legal
  notice and for the named responsible editor. The authoritative site text and
  contact details are generated from `chainmessages/build_site.py` and appear
  on the site's legal notice and privacy pages. Confirmation of the address is
  **not** independent confirmation that it satisfies German provider or
  responsible-editor requirements.
- The [legitimate-interests assessment](chainmessages/LEGITIMATE_INTEREST_ASSESSMENT.md)
  is a first-pass draft, not legal clearance or an item-by-item review.
  Independent German legal review remains open, including Postflex address
  sufficiency, responsible-editor eligibility, Article 9/DPIA and Article 14
  questions, provider processing/transfer terms, and copyright or image rights.
- Prefer complete, well-sourced historical stories: public availability or a
  person's name alone is not an automatic reason to omit material. Weigh
  documentary value, identifiability and likely impact, verify reuse rights,
  and distinguish transaction text from verified identity or authorship.
  Assess sensitive data about identifiable people separately; do not publish
  private photos or sensitive documents without an appropriate basis.
- Keep the private contact and objection route visible. Review published
  selections when content changes or a credible concern is raised. Ordinary
  correspondence is to be deleted within three months after resolution,
  subject to legal retention duties and unresolved matters or claims.
  The blockchain itself cannot be changed by this site.
- Update the public privacy and legal notices when processing, providers,
  contact details or retention practices change. Do not represent a draft
  assessment as legal approval.
