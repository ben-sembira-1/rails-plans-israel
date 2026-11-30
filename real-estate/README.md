# Real-estate harvester

Harvests **every real-estate listing for rent and for sale** in Israel from **Yad2**, **Madlan** and
**Facebook** (public groups + Marketplace) into one SQLite database. It keeps the history: when each
listing appeared, every price change, when it was removed and whether it came back. It runs as a
scheduled GitHub Actions job.

| Source   | How                                                                                  | Coverage per run                                                         | Anti-bot                                                                                                                                                                                                 | Cost                                            |
| -------- | ------------------------------------------------------------------------------------ | ------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------- |
| Yad2     | Yad2's own JSON API (`gw.yad2.co.il/realestate-feed/...`), region by region          | Whole country, rent + sale                                               | Radware Bot Manager: handled by [israel-scraping](https://github.com/Lomchat/israel-scraping) (Chrome TLS fingerprint via `curl_cffi`, site headers, session renewal, refusal detection, fallback proxy) | Free                                            |
| Madlan   | Madlan's GraphQL API (`/api2`), up to 1,000 listings per request                     | Whole country, rent + sale                                               | Cloudflare + PerimeterX guard the website, but the API only needs the site's headers                                                                                                                     | Free                                            |
| Facebook | Apify actors (`apify/facebook-groups-scraper`, `apify/facebook-marketplace-scraper`) | The groups and Marketplace URLs you list in `config.yaml`, incrementally | Apify runs them on residential proxies, with no Facebook account                                                                                                                                         | ~$2.6 per 1,000 posts/listings, capped per call |

## Setup

The workflow is [`.github/workflows/real-estate-harvest.yml`](../.github/workflows/real-estate-harvest.yml), with its
tests in [`real-estate-ci.yml`](../.github/workflows/real-estate-ci.yml). It only runs on `master`, so set it up after
merging.

1. **Add the secret `HARVEST_PASSPHRASE`** (Settings → Secrets and variables → Actions): a long random string,
   for example from `openssl rand -base64 32`. Keep a copy. This repository is public, and release assets and run
   artifacts of a public repository can be downloaded by anyone, so the workflow encrypts everything it stores
   with this passphrase. It refuses to run without it.
2. _(Optional, for Facebook)_ Create an [Apify](https://apify.com) account and add its API token as the secret
   `APIFY_TOKEN`. Then add the groups and Marketplace URLs you want to `config.yaml`. Without the token, or without
   URLs, Facebook is skipped.
3. _(Optional)_ If Yad2 refuses the GitHub runner's IP (see below), add the secret `PROXY_URL` with an Israeli
   residential proxy, e.g. `http://user:pass@host:port`.
4. Run a **smoke test**: Actions → _Real-estate harvest_ → _Run workflow_, with `max_pages = 2`. That takes 2–3
   minutes. Check the run summary: each source should show listings and no errors.
5. Run it once without `max_pages`. That first full run fills the database. The cron schedule (twice a day)
   only runs once the repository variable `REAL_ESTATE_HARVEST` is `true` (see "Privacy and terms").

**Getting the data.** The database and the latest exports are assets of the `state` pre-release (it is not an app
release and is never marked latest):

```bash
gh release download state --repo ben-sembira-1/rails-plans-israel --pattern 'listings.db.gz.enc'
HARVEST_PASSPHRASE='<your passphrase>' scripts/crypt.sh decrypt listings.db.gz.enc listings.db.gz
gunzip listings.db.gz && sqlite3 listings.db
```

Locally:

```bash
python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
python -m ilre run --max-pages 2               # smoke test
python -m ilre run                             # full harvest -> state/listings.db, out/*.csv.gz
python -m ilre run --sources madlan --deals rent
python -m ilre stats
pytest -q                                      # offline tests (fake clients)
```

## How often can I run it?

| Source   | One full run                                                                                                                                                                    | Safe frequency                                                          | Recommended |
| -------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- | ----------- |
| Madlan   | ~50 requests, ~5–6 min (measured upstream: whole country, 45k listings, 0 refusals)                                                                                             | Hourly is fine                                                          | 2–4×/day    |
| Yad2     | 40 listings per request, so a few thousand requests for the whole country. **Estimate:** 30–75 min at the default 0.75 s/request. The first run's summary gives the real number | Every 6 h. Don't go below about 3 h: the run itself takes about an hour | 1–2×/day    |
| Facebook | 1 Apify call per group/URL, incremental (`onlyPostsNewerThan` = last run − 24 h)                                                                                                | Limited by cost, not blocking                                           | 1–2×/day    |

The workflow runs **twice a day** (`17 3,15 * * *` UTC). Listings on these sites rarely change faster
than that. Limits that apply:

- **Yad2.** The upstream project measured (Nov 2026, from a datacenter IP) **0 refusals at 1 req/s
  for 29 min and at 3 req/s for 20 min**. A _session_ is refused after about 450 requests at any
  pace, so the client renews it every 300. The IP itself was refused only after bursts of about
  1,800 requests in 1–2 minutes, for up to about 20 minutes. Keep `yad2.delay` ≥ 0.4 s.
- **Madlan.** Cloudflare only reacts to bursts (about 370 requests in 10 s), and a full crawl is about 50 requests.
- **GitHub Actions.** The shortest cron interval is 5 minutes. Scheduled runs can be delayed, and
  sometimes dropped, around the top of the hour, which is why the schedule uses minute `:17`. A job
  can run for at most 6 hours. The workflow stops the harvest at 4.5 hours so that the state is always saved.
  In a public repository (like this one), standard runners cost nothing, but schedules are disabled after 60 days
  without repository activity. In a private repository on the Free plan you get about **2,000 Linux minutes a
  month**. Twice a day at about 1 h is about 3,600 min, which would be too much there.

## Anti-bot: what's going on and what to do when it breaks

**Yad2: Radware Bot Manager (ShieldSquare) plus a firewall.** `requests`, `curl`, Scrapy and
headless Playwright get a captcha (a redirect to `validate.perfdrive.com`). The JSON API is much more
lenient than the HTML pages, provided the client:

- presents a real Chrome TLS/HTTP2 fingerprint (`curl_cffi` with `impersonate="chrome"`),
- sends the site's `Origin` and `Referer`,
- renews its cookie session before about 450 requests,
- recognizes all four refusal shapes. One of them is a JSON stub (`{"_event_transid": ...}`) that would otherwise look like "0 results".

All of this is in the pinned `israel-scraping` dependency. This repo adds whole-country coverage,
completeness checks and history on top of it.

**The weak point is the IP.** GitHub-hosted runners run on Azure datacenter IPs, and their ranges
are public. Commercial Yad2 scrapers say Radware challenges datacenter IPs and that they need
Israeli residential proxies. The upstream project, however, measured zero refusals from a datacenter
IP. **I could not test from a GitHub runner.** The workflow therefore has three layers, tried in order:

1. **Direct** from the runner.
2. **Cloudflare WARP** (free). `scripts/warp-proxy.sh` starts a local SOCKS5 proxy without root.
   The client switches to it only when the direct route is refused, and comes back after 10 min.
   Turn it off with the repo variable `WARP_FALLBACK=false`.
3. **`PROXY_URL`**, a residential proxy you pay for, used as the main route when set. It is about
   $3–8 per GB, and a full Yad2 crawl is on the order of 100 MB.

If the runs still get blocked, use a **self-hosted runner** on any home machine, Raspberry Pi or
Israeli VPS: change `runs-on: ubuntu-latest` to `runs-on: self-hosted`. A residential Israeli IP is
what all these protections trust most. This repository is public, and GitHub advises against self-hosted
runners on public repositories, because a pull request from a fork could run code on them. Either restrict
the runner to this workflow with a runner group, or run the harvester from a cron job on that machine
instead (`python -m ilre run`).

**Madlan: Cloudflare + PerimeterX** on the website (a "press & hold" captcha in headless browsers).
The `/api2` GraphQL endpoint answers plain HTTPS clients that send `x-source: web` and
`x-requested-with: XMLHttpRequest`. Without these headers it answers `sorry a1`.

**Facebook.** Logged-out access from a datacenter IP shows almost nothing. Automating a logged-in
account (`c_user`/`xs` cookies plus Camoufox, as some repos do) breaks Facebook's terms. The
account typically gets checkpointed or banned, so this repo doesn't do it. Apify's maintained actors
handle the proxies and the fingerprinting. Each call has a `max_items` and a
`max_total_charge_usd` cap (`facebook.max_charge_usd_per_call`, $2 by default).

**Open-source bypass tools, in case an API path closes** (state as of late 2026):

| Tool                                                                                    | What it is                                                                                 | When                                                                          |
| --------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------- |
| [curl_cffi](https://github.com/lexiforest/curl_cffi)                                    | HTTP client with real browser TLS/HTTP2 fingerprints                                       | First choice for JSON APIs (used here)                                        |
| [Camoufox](https://github.com/daijro/camoufox)                                          | Firefox with fingerprint spoofing at the C++ level, Playwright API                         | Pages that require JS challenges; strongest against fingerprinting, but heavy |
| [nodriver](https://github.com/ultrafunkamsterdam/nodriver)                              | Chrome over raw CDP, no WebDriver/Playwright traces (successor of undetected-chromedriver) | Chromium-based stealth with low overhead                                      |
| [Patchright](https://github.com/Kaliiiiiiiiii-Vinyzu/patchright)                        | Drop-in patched Playwright                                                                 | If you already have Playwright code                                           |
| [SeleniumBase UC mode](https://github.com/seleniumbase/SeleniumBase)                    | Selenium with a stealth mode and captcha-click helpers                                     | Selenium users                                                                |
| [Scrapling](https://github.com/D4Vinci/Scrapling)                                       | Framework that combines stealth HTTP and browsers                                          | All-in-one                                                                    |
| [wgcf](https://github.com/ViRb3/wgcf) + [wireproxy](https://github.com/whyvl/wireproxy) | Free Cloudflare WARP as a user-space SOCKS5 proxy                                          | Fallback IP (used here)                                                       |

Reference projects: [Lomchat/israel-scraping](https://github.com/Lomchat/israel-scraping) (the
engine used here, MIT). [ScrapingBee/yad2-api](https://github.com/ScrapingBee/yad2-api) documents
Yad2's `__NEXT_DATA__` page structure, which is a fallback if the API closes.
[nadavelyashiv/yad2-scraper](https://github.com/nadavelyashiv/yad2-scraper) uses Camoufox plus
Facebook cookies in GitHub Actions. Its README itself warns that runners may still be challenged.

## Data

`state/listings.db` (SQLite) is restored from the `state` release before each run and uploaded back afterwards,
encrypted. Each run also publishes `listings_active.csv.gz`, `events_this_run.csv.gz` and `summary.json`
(encrypted, `.enc`) to the release and as a workflow artifact.

| Table            | Contents                                                                                                                                                                                                                                                                                                                                                                               |
| ---------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `listings`       | One row per `(source, id)`: normalized fields (deal, price, rooms, sqm, floor, city, neighborhood, street, number, lat/lon, type, seller type, description…), `extra` (JSON: Madlan price history, condition, building year, arnona…; Yad2 tags, agency, features), `raw` (zlib JSON payload, personal data removed), `status` active/removed, `first_seen`, `last_seen`, `removed_at` |
| `price_history`  | Every observed price, with a timestamp                                                                                                                                                                                                                                                                                                                                                 |
| `events`         | `new`, `price_change`, `removed`, `relisted`, per run                                                                                                                                                                                                                                                                                                                                  |
| `runs`, `crawls` | What each run did: per source/deal/region, reported total vs collected, requests, errors                                                                                                                                                                                                                                                                                               |

A listing is marked **removed** only after a _complete_ crawl of its region, meaning at least 97%
of the total the site reported. A blocked or partial run never wipes data. When a Yad2 region comes
back short, the region is re-read area by area. Facebook posts are never marked removed.

```sql
-- new rentals in the last day, Tel Aviv, 3+ rooms, all sources
SELECT source, price, rooms, street, url FROM listings
WHERE deal='rent' AND city LIKE 'תל אביב%' AND rooms >= 3 AND first_seen >= datetime('now','-1 day');
-- price drops this week
SELECT l.city, l.street, e.old_price, e.new_price, l.url FROM events e JOIN listings l USING (source, id)
WHERE e.type='price_change' AND e.new_price < e.old_price AND e.ts >= datetime('now','-7 days');
```

The same apartment often appears on several sites. Matching it across sites is left to queries
(same street, number and rooms, price within 3%), and the raw rows are kept.

Facebook group posts are free text. Deal, price, rooms, size and city are **guessed** with Hebrew
regexes (`src/ilre/fbparse.py`), the text is kept, and `extra.wanted_ad` flags "מחפש/ת" posts.

## Privacy and terms

- **Running this as it is breaks all three sites' terms.** Low volume or personal use does not change that:
  - **Yad2** (terms §7, §8): no collecting data from the site in any form, including by automated software. No
    bypassing or trying to bypass any technical measure. No copying or duplicating content. Any business-related
    use needs a signed agreement.
  - **Madlan** (terms of use): no automated means of collecting information and no circumventing security
    mechanisms. `robots.txt` also disallows `/api2/`.
  - **Facebook** (Terms of Service 3.2.3): no automated access or collection without Meta's prior permission,
    logged in or not. Running it through Apify does not make it permitted.
- To do it legitimately, get written permission or a data license from each site (Yad2: contact@yad2.co.il), or
  limit yourself to what the sites offer users: saved searches with alerts, and your own manual browsing.
  Official government data (e.g. data.gov.il datasets) comes with its own, usually more permissive, terms.
- Because of this, the scheduled runs are **off by default**. They start only once the repository variable
  `REAL_ESTATE_HARVEST` is set to `true`. Don't set it before you have permission.
- No seller names, ids or phone numbers are stored. Contact fields are never requested, phone
  numbers inside descriptions are replaced with `[phone removed]`, and Facebook authors and comments
  are dropped. Israeli privacy law still applies to what you keep.

## When something breaks

- **`blocked: ...` in the summary.** The site refused every route after waiting. Check that WARP
  started (`warp.log` in the run artifact), add `PROXY_URL`, or move to a self-hosted runner.
- **`INCOMPLETE` regions.** Fewer listings than announced, even after the area-by-area re-read.
  Nothing is removed for those regions. If it persists, the API's paging probably changed.
- **A site changed its API.** Bump the `israel-scraping` commit in `pyproject.toml` once upstream has
  fixed it, then run the smoke test.
