<div align="center">

<img src="docs/banner.png" alt="gamedex" width="100%">

[![build](https://img.shields.io/github/actions/workflow/status/zdiemer/gamedex/build.yml?style=flat-square&label=build)](https://github.com/zdiemer/gamedex/actions/workflows/build.yml)
![License](https://img.shields.io/github/license/zdiemer/gamedex?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.141-009688?style=flat-square&logo=fastapi&logoColor=white)
![Vanilla JS](https://img.shields.io/badge/Vanilla%20JS-no%20build-F7DF1E?style=flat-square&logo=javascript&logoColor=black)
![IGDB](https://img.shields.io/badge/IGDB-metadata-9147FF?style=flat-square&logo=igdb&logoColor=white)
![k3s](https://img.shields.io/badge/k3s-self--hosted-FFC61C?style=flat-square&logo=k3s&logoColor=black)

**[games.diemer.codes](https://games.diemer.codes)**

</div>

# gamedex

A tiny, unauthenticated webapp that mirrors the **Games Master List** workbook
from Dropbox and makes it searchable with facets. Whenever the spreadsheet is
edited on any machine, the change flows through to the site on the next poll.

- **Source:** a Dropbox **shared link** (folder or file). The app polls it on an
  interval and re-parses only when the file content changes.
- **Sheets:** `Games` (played + backlog), `Finished Games` (completed, with the
  long-form reviews), and `Games On Order` (preorders).
- **Privacy:** the order sheet's **Address on Order**, **Order #**, and
  **Tracking #** columns are stripped server-side and never sent to the browser.
- **UI:** three tabs, a faceted sidebar (platform, region, publisher, developer,
  franchise, genre, year, format, status, boolean toggles, and — with IGDB —
  genre/theme/game-mode), full-text search, **table or cover-grid views**, a
  page-size selector (25–500), multi-key sorting, and a click-through detail
  drawer with rich IGDB metadata.

Served publicly at **https://games.zachd.duckdns.org** via Traefik + DuckDNS, and
at **https://games.diemer.codes** via the shared Cloudflare tunnel — matching the
ingress pattern used by the rest of the cluster.

This repo is self-contained: the app *and* its Helm chart live here together, and
`./build.sh` + `./upgrade.sh` deploy it. It runs on the k3s cluster described in
[zdiemer/selfhosted](https://github.com/zdiemer/selfhosted), which tracks this repo
as a submodule at `games/gamedex/` pinned to the deployed commit.

## Screenshots

Shot from the live site, which is unauthenticated by design. The order sheet's
address, order and tracking columns are stripped server-side and never reach
the browser, so they cannot appear here either.

<table>
<tr>
<td width="50%"><img src="docs/shots/home.jpg" alt="The home dashboard"><br>
<sub><b>Home</b> — continue playing, and what you'd probably love next.</sub></td>
<td width="50%"><img src="docs/shots/games.jpg" alt="The games grid"><br>
<sub><b>My Games</b> — the collection as a cover wall, faceted.</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/shots/shelf.jpg" alt="The shelf view"><br>
<sub><b>Shelf</b> — browse the collection on a virtual shelf.</sub></td>
<td width="50%"><img src="docs/shots/drawer.jpg" alt="The detail drawer"><br>
<sub><b>Detail</b> — the click-through drawer with IGDB metadata.</sub></td>
</tr>
</table>

The shelf, recommendations and phone layouts are in
[`docs/shots/`](docs/shots/); re-capture with
[`docs/capture/capture.py`](docs/capture/capture.py).

## Lineage

Two earlier repos of mine solved most of these problems first, and much of the
logic here is ported from them — in places near-verbatim. Both are pinned as
read-only submodules under `reference/`, so the originals stay one `cd` away:

- **[zdiemer/GamesMaster](https://github.com/zdiemer/GamesMaster)**
  (`reference/GamesMaster`) — Python scripts that turned this same workbook into a
  database. The **domain model and the title matcher** come straight from it:
  `src/excel_game.py` copies its `ExcelPlatform` enum verbatim, `src/match_validator.py`
  and `src/constants.py` port `MatchValidator` (normalization, roman numerals,
  article/subtitle handling, platform aliases), `src/notes.py` ports
  `ExcelGame.__process_notes` early-return order and all, and `src/parse.py`'s
  coded-column labels mirror its enums. Its `src/clients/` tree — ~30 metadata
  scrapers — is the ancestor of `src/igdb.py`, `src/metacritic.py`, `src/gameye.py`,
  `src/vndb.py`, `src/vgchartz.py`, `src/cooptimus.py` and `src/arcadedb.py`.
- **[zdiemer/GamePicker](https://github.com/zdiemer/GamePicker)**
  (`reference/GamePicker`) — utilities for picking what to play next and dividing the
  to-play list into groupings. Its `src/game_selectors/` tree is where the
  **analytical** half of the UI comes from: `validations/` (`potential_duplicates`,
  `missing_playtime`, `completed_ordering`, `misspellings`, …) became the Data health
  tab in `static/health.js`, and `statistics/` (`longest_playthroughs`,
  `most_concurrent_playthroughs`, `average_playtime_per_day`, …) became the pacing and
  overlap sections of `static/stats.js`. The "one per X" challenges in
  `static/challenges.js` are a port of its challenge selectors, `CHALLENGE_START` and
  all.

Where a file carries ported logic it says so at the top; this section is the map, not
the attribution. Nothing under `reference/` is imported, built, or deployed — it is
excluded from the image (`.dockerignore`) and from the chart (`.helmignore`, where
GamePicker's 189 MB `exclusives/` dump would blow the 1 MB release-secret cap on its
own). The submodules are **optional**: every checkout below works without them, and
nothing in `src/` or `static/` reads from that directory.

```sh
# Clone with them:
git clone --recurse-submodules git@github.com:zdiemer/gamedex.git

# Or add them to a checkout that predates them:
git submodule update --init reference/GamesMaster reference/GamePicker
```

## How it works

```
Dropbox shared link ──poll(600s)──▶ DataStore (in-memory)
   folder → zip, extract xlsx           │
   file   → xlsx bytes                  ▼
        sha256 diff → re-parse   FastAPI  ── /api/data (gzipped JSON) ─▶ static UI
                                          ── /api/health (503 until first load)
```

**The spreadsheet is the only source of the collection itself** — the whole dataset
(~17k rows) lives in memory and is re-fetched on boot and every
`refreshIntervalSeconds`, so a pod restart self-heals. Faceting and search run
client-side over the JSON payload (~1 MB gzipped), which is plenty fast at this
scale. The PVC holds only things derived from or layered on top of that: the
enrichment and catalogue caches, uploaded box art, prefs, and the staged edits
(see **Editing from the web**).

Key files:
- `src/parse.py` — xlsx → normalized JSON (Excel-serial dates, 0–1 ratings, 0/1
  booleans, decimal-hour times; PII stripped). Column schemas live here.
- `src/poller.py` — Dropbox fetch loop, folder-zip/file detection, hash diffing.
- `src/app.py` — FastAPI: `/api/data`, `/api/counts` (row totals), `/api/health`, enrichment endpoints, UI.
- `src/igdb.py` — IGDB client (Twitch auth, one nested request per title) + matcher.
- `src/enrich.py` — lazy, host-cached enrichment (SQLite on the PVC).
  `src/enrich_store.py` holds its SQLite persistence and `src/enrich_backfills.py` its
  version-stamped one-shot backfills; both are mixins `Enricher` inherits.
- `src/pcgamingwiki.py`, `src/wikidata.py` — the two **exact-join, bulk** sources. They
  do no per-game fetching at all: each pulls its whole dataset once (Cargo API / SPARQL),
  caches it on the PVC, and every lookup is a dict hit. PCGamingWiki joins on the Steam
  appid (ultrawide, 4K, HDR, ray tracing, D3D/Vulkan, 64-bit, controller); Wikidata joins
  on the IGDB slug and brings the composer, the director, a Wikipedia article and a
  MobyGames id. Because both key on an id rather than a title, neither can mismatch.
- `src/edits.py` — writes from the web, staged (see **Editing from the web** below).
- `src/matchkey.py` — a row's identity (`normalize(title)|platform|year`). One
  function, because everything keyed on a row — every provider cache, the staged
  edits, the platform-library joins — has to agree about what "the same game" is.
- `src/match_validator.py`, `src/constants.py`, `src/excel_game.py` — title
  matcher ported near-verbatim from [zdiemer/GamesMaster](https://github.com/zdiemer/GamesMaster).
- `static/` — `index.html`, `style.css`, and ~30 plain `.js` files (no build step, no
  bundler, no modules). They are classic scripts that share globals, so the only thing
  holding them together is the `<script>` order in `index.html` — which is therefore
  load-bearing. `app.js` is the spine (which tab is showing, the URL, boot); `core.js`
  through `chrome.js` are the rest of what used to be one 5,500-line `app.js`; the
  files after them (`home.js`, `shelf.js`, …) are self-contained tabs and features.
  A new file must be added to BOTH `index.html` and the `SHELL_URLS` list in `sw.js`,
  or it will work online and be missing offline.

## IGDB metadata enrichment

Set `igdb.clientId`/`igdb.clientSecret` (Twitch app, in `values.local.yaml`) to
enable cover art + rich metadata. It's **lazy and host-cached**:

- Only games you actually browse get matched — the frontend requests IGDB data
  for the ~50 rows on screen, they resolve at IGDB's 4 req/s limit (~12s/page),
  and results are cached in a SQLite file on the PVC (`/data`) **forever**.
- Matching reuses the GamesMaster `MatchValidator` (normalization, roman
  numerals, article/subtitle handling, platform aliases) scored against
  platform + release year. **Blank on low confidence** — an uncertain title is
  left un-enriched rather than shown a wrong cover.
- The detail drawer shows cover, IGDB rating, summary, genres/themes/modes,
  dev/publisher, screenshots, similar games, and an IGDB link (attribution
  required by IGDB's terms).

Optional **backfill** (`igdb.backfill: true`) slowly enriches *every* game in the
background to build a complete dataset — off by default to respect rate limits.

Endpoints: `POST /api/enrichment` (batch of matchKeys → light covers/facets),
`GET /api/enrichment/detail?key=` (full detail for the drawer),
`GET /api/enrichment/stats`. Each served row carries a `_k` matchKey.

## Editing from the web

The spreadsheet is still the source of truth. Signed in as the admin you can also
write from the site, and those writes are **staged**: they land in SQLite on the
PVC (`/data/edits.sqlite`, `EDITS_DB`) and are overlaid onto the parsed rows on
the way out. Nothing is ever written to Dropbox — a server write racing whatever
machine has the workbook open in Excel produces conflicted copies, not backups.

**Box art, one face at a time.** The drawer's edit mode opens with the box's art slots:
front, spine, back and the full scan. Each face can come from ScreenScraper (and any other
printing they have of it), the Cover Project wrap, the game's own cover, a stand-in (the
platform's standard spine, the blurred front), or a picture you upload, and goes back to
automatic in one click. A pick is a file in the covers volume's `uploads/` directory
(`picks.json`), sits above every other source in `shelf.face()`, and a picked front becomes
the game's cover everywhere. The full-scan slot opens the existing wrap editor.

**The library database** (`src/library.py`, issue #49) is the collection as tables keyed on
IGDB: `games` (id = the IGDB id; custom games from 1,000,000,000), and your `entries`,
`playthroughs` and `orders`, each with a `user_id`, its cells, and the cells as the
spreadsheet last had them (`base`). It runs in **shadow**: every poll imports what is being
served into `library.sqlite`, renders it back and records whether the two agree
(`GET /api/library`, admin). Nothing serves from it yet. Once parity has held, serving flips
to the database and the workbook becomes an import source whose changed cells are merged in.
Replicated by Litestream like the other stores; `LIBRARY_SHADOW=false` turns it off.

Two kinds of write:

- **Quick log** (the drawer): status, priority, owned/completed/wishlisted,
  rating, hours, started/finished dates. One cell at a time, from the allowlist in
  `edits.py` — all personal facts about your copy.
- **Edit mode** (the drawer's Edit switch): every column the quick log has, plus the
  game's genre, developer, publisher and franchise. The sheet's cell for those is
  your word on top of IGDB's (facets read both), so each field says whether it
  matches IGDB or is yours, with an undo back to IGDB's value. The change can carry to
  your other copies of the same game. All of it is staged like any other edit until
  the spreadsheet agrees. Every other column is editable there too (release region,
  critic scores, file size, MAME romset), and each logged playthrough has an Edit form
  of its own, addressed as `<match key>@<finish date>` so one run of a game doesn't
  rewrite the others. Only identity (title, platform, year, a playthrough's finish
  date) stays in the spreadsheet.
- **On Order**: an order row has the same Edit switch (vendor, status, format, price,
  dates), and **Add an order** (nav → Admin, or the command palette) is the Add a game
  dialog with an order's columns.
- **Add a game** (nav → Admin, or the command palette): searches IGDB, fills the
  release date, genre, franchise, publisher and developer from the record you pick,
  and asks you only for the columns that are yours (platform, format, condition,
  what you paid). The chosen IGDB record is **pinned as a manual override** on the
  new row's match key, so the one thing a fuzzy matcher gets wrong is settled by
  hand once — then the row is handed to the enricher like any other and HLTB,
  Metacritic, prices, PCGamingWiki and the rest match themselves from it.

A staged value carries a dot in the drawer, and **Pending edits** lists everything
that hasn't been keyed into the workbook yet, with the code to type into each cell
(the sheet stores `3`, the site shows "Want to Play").

The part that makes this safe to leave running is **retirement**. Every staged edit
records what the sheet said when it was made, and each fresh parse re-judges it:

| the sheet now says | what happens |
|---|---|
| the same as your edit | retired — you keyed it in, the overlay is dropped |
| something else entirely | **conflict** — the sheet wins, your value stops being applied, both are shown |
| still the old value | the edit keeps applying |

Added rows retire the same way: once a real sheet row shares the match key, the
staged copy steps aside instead of showing the game twice. Without this an overlay
would outlive the edit it describes and shadow the spreadsheet forever — including
over a *later* edit made in Excel.

Known limits of this phase (see [issue #48](https://github.com/zdiemer/gamedex/issues/48) for where it's going): a row's identity
is its match key, so the title, platform and release year can't be edited and a
second copy of the same game on the same platform has to go in the spreadsheet;
and the overlay is part of the dataset everyone gets, so a staged value is visible
to the public like any other cell.

Endpoints (all admin-only): `POST/DELETE /api/edits`, `GET /api/edits`,
`GET /api/igdb/search?q=`, `POST /api/games`, `PATCH/DELETE /api/games/{rowId}`.
`tools/tests/edits.py` exercises the retirement rules — run it after touching
`edits.py`.

## Hardware: consoles, accessories and PCs

The **Hardware** tab tracks the collection that isn't games. It is site-only: items
live in `/data/hardware.sqlite` (`HARDWARE_DB`, `src/hardware.py`) and never touch the
workbook. Anyone can browse it; only the admin adds, edits or removes items.

- **Linked items** are picked from Gameye's systems (`cat=1`) or accessories (`cat=2`)
  by search or a pasted encyclopedia link, with each candidate's photo so colour
  variants can be told apart. Nothing is auto-matched. They are priced like games:
  the condition's price, falling back to loose, where a loose item with its box or
  manual adds those parts' own prices, times the quantity.
- **Custom items** (not on Gameye) carry a value set by hand and the date it was set.
  They are shown, labelled as manual, but never added to a total. Linking one later
  replaces the manual value, and unlinking brings it back.

Prices are refreshed after the weekly game scrape has drained, through the same
Gameye client and its 500/hour limiter, so hardware can't hold up a game's price. The
daily value snapshot records hardware in its own `hardware` column beside `total`, so
the game figure stays comparable with every row recorded before hardware existed.

### PC builds and parts

PCs are modelled as **builds** (named machines: desktop, laptop, handheld PC or
server, with notes and a built date) made of **parts**. A part is a hardware item of
kind `part` with a part kind (CPU, GPU, motherboard, RAM, storage, PSU, case, cooling,
monitor, peripheral, other), make, model, free-form specs and a quantity, installed in
one build or in none (a spare). Moving a part is one edit, and every move is appended
to the part's own log (`build_log`), so its history goes with it.

Parts are never on Gameye and are valued by hand only, with the date the value was
set. They are excluded from every total and from the value history: the snapshot's
`hardware` column is consoles and accessories alone. A build's value is the sum of its
parts' manual values, shown as a manual estimate with how many parts are unvalued.
Removing a build asks whether its parts move to spares (each move logged) or are
removed with it.

**Market prices** (#149, `src/pcprice.py`): a part can be linked to one of
[pcprice.watch](https://www.pcprice.watch/methodology)'s ~250 tracked models, picked
from a list filtered by its kind (GPU, CPU, motherboard chipset, RAM, PSU, monitor).
Nothing is matched automatically. The part is then valued at the model's eBay **sold**
median in the US over 30 days (90 days when 30 has fewer than 5 sales), times its
quantity, converted from EUR at the ECB's daily reference rate. Linked parts are
re-priced weekly after the Gameye hardware pass. A model with no recent sales, or an
unlinked part, falls back to the value set by hand. The data is CC BY-NC 4.0, so
every market value on the page carries the "Price data: pcprice.watch" credit link,
and the part's detail links to its model's page. Market values are still PC
estimates: shown on the part and summed per build, split from the by-hand figures,
and never counted in a total or the value history. `igdb.pcprice: false`
(`PCPRICE_ENABLED`) turns the client off. The research behind the choice is on #144.

Endpoints: `GET /api/hardware` (public; returns `items`, `builds` and `totals`, with
the PC figures under `totals.pc`), `GET /api/hardware/gameye?q=&kind=`,
`POST /api/hardware`, `PUT/DELETE /api/hardware/{id}`, `POST /api/hardware/{id}/move`,
`POST /api/hardware/builds`, `PUT /api/hardware/builds/{id}`,
`DELETE /api/hardware/builds/{id}?parts=spare|delete` and
`GET /api/hardware/market/models` (admin). Tests: `tools/tests/hardware_tracking.py`,
`tools/tests/pc_market_prices.py`.

## The IGDB catalogue

Enrichment asks IGDB one question per spreadsheet row — *what is **this** game?* With
`igdb.catalogue: true` the app also asks the other one: *what games **are** there?*
**369,802** of them, mirrored to `/data/catalogue.sqlite` by `src/catalogue.py`. The
sheet's 14.7k is four percent of that. This is what lets the app talk about a game you
**don't** own — a recommendation you could act on, rather than a re-ranking of the
backlog you already have.

- **It's cheap.** ~740 requests at `limit 500` for pass 1 and ~170 for pass 2, all at
  IGDB's 4 req/s — measured end to end at **7 minutes** for the whole table, **76 MB**
  on the volume. It runs **weekly**, with a **daily `updated_at` pass** in between. The
  weekly sweep isn't redundant: `updated_at` can report an edit but never a
  **deletion**, and IGDB's own answer to that is a webhook — which a public,
  unauthenticated app has no business growing. Bulk CSV dumps would beat all of this
  and are Data-Partner-only.
- **Two passes, because most of IGDB is unrecommendable.** Of the 264,542 main games
  that have cover art, only **34,248** have any rating at all — no player score, no
  critic score, nothing. The predicted-rating model's strongest features by a distance
  are those two outside opinions, so for the other 231,000 it would hand back your
  global mean and call it a recommendation. Pass 1 takes cheap flat columns for all
  369,802 — that's what makes *"does IGDB know this game?"* answerable, and what the
  delete sweep needs. Pass 2 takes the nested tags (genres, themes, keywords,
  companies) only for the 34,248 worth ranking. Asking for nested fields on every game
  would multiply the crawl's bytes by an order of magnitude to describe games nothing
  will ever rank.
- **Keyset, not offset.** `where id > N; sort id asc`. v4 doesn't document an offset
  ceiling, but v3 capped it at 10,000 and an undocumented cap isn't an absent one —
  and a moving offset can skip or double-count rows when IGDB inserts mid-crawl.
- **The generation gates everything.** It advances only when a full crawl finishes
  *both* passes, so the payload can never name a half-built catalogue.

`GET /api/catalogue?g=<generation>` serves the scoreable set in **2.23 MB gzipped**
(6.3 MB raw), **interned** — a vocabulary per tag namespace plus int arrays; 23 genres
cover all 34k games — and **columnar** (arrays, not objects: at this size, repeating
twenty key names per row *is* the payload). `g` is a cache key, not a selector: the
current generation is always what you get, and the body says which one it is.

It knows **nothing about the spreadsheet**, deliberately. The in-sheet/not-in-sheet
join happens in the browser against the live enrichment map, because that's the only
copy that's never stale — enrichment lands asynchronously for minutes after boot, and
a manual override can move a row from one IGDB id to another without changing any
count the server could cache against. Filtering here would also be **one-way**: a game
excluded server-side could never come *back* into the pool client-side, because it was
never sent. The reward for that ignorance is that the response is a pure function of
the crawl — byte-identical for every visitor all day — so `?g=` makes it immutable and
the service worker keeps it. It costs ~30% more rows than a filtered payload and buys
a once-a-day download instead of a once-a-session one. The generation rides along on
`/api/data`'s `meta.catalogue`, since the client can't learn it from the cached URL it
is trying to build.

The join itself is on **`igdbId`** (`catalogue.js`) — an integer comparison that cannot
mismatch, the same rule that makes PCGamingWiki and Wikidata trustworthy. Its one blind
spot is a sheet row the matcher never resolved, which has no id to join on; `NO_MATCH`
names exactly those, and `_k` already carries their normalized title, computed by the
same Python normalizer that made the catalogue's `norm` — so there's no JS port to drift.
That net is scoped to those rows on purpose: applied to the whole sheet it would hide the
2019 *Resident Evil 2* because you own the 1998 one.

## Recommendations

A top-level tab (`recs.js`): the ~25k IGDB games that **aren't on your sheet**, ranked by
what you'd probably score them. Everything else here recommends out of the backlog, which
can only re-rank what you already bought.

Two independent voices, crossed. The **model** (`predict.js`) has an opinion about
everything and is off by 9.1 points; **`similar_games`** only speaks up for games actually
adjacent to your favourites, but when it does it can say *why* — "because you liked Yakuza
0" is an argument in a way that "87%" isn't. `recommend.py` runs both arms off the same
seeds and the same IDF weighting; the catalogue arm has no `_related()` gate, because that
gate compares two *sheet* rows on the sheet's own columns and a catalogue entry has none.

The tab quotes the **catalogue model's own error**, not the backlog model's, and it says
which games it's unsure about — 70% of the catalogue has under ten voters, where the model
is barely better than guessing. Dismissals live in `prefs` (`dismissed`), so "not that one"
follows you between browsers.

Signed-in users also get a **Swipe** view over that same ranking. Drag or press left to
dismiss a recommendation, or right to stage it as a wishlisted, Want-to-Play row. Every
swipe is saved in `prefs` (`swiped`), so acted-on games stay out of the deck across reloads
and devices. Every real sheet row is excluded too, including tracked games whose `owned`
flag is false. Deck settings are saved there too and can narrow the pool by release years,
genres, platforms, predicted score and model confidence. The chosen platform is always
visible on the card before it can be accepted; IGDB platform names are converted through
the same conservative mapping as Add a game, and ambiguous ones require a choice.
Accepted games land in **Pending edits** and retire when the matching row appears in the
workbook, exactly like games added through the form.

**Pick** grows the same pool behind an "In the sheet" field that every preset seeds with
*On the sheet* — a real, visible, deletable criterion rather than a hidden default, so Pick
still answers "what do I play tonight" out of the box. Delete the chip or tick *Not on the
sheet* and it becomes "what should I buy". A catalogue game's card has no drawer (no match
key, nothing to fetch) and no launch button — it links to IGDB and says *Not on your sheet*.

## Local asset cache

The UI pulls a *lot* of assets from third parties — IGDB covers/screenshots/artwork
above all, plus GameTDB disc & box scans, VNDB covers, the Arcade Database's
cabinet/marquee art, the IGN/GameSpot fallback covers, and the Internet Archive's
PDF instruction manuals. Each is a fresh cross-origin round-trip that keeps a
skeleton shimmering until the bytes arrive, and it repeats for every visitor on
every device.

With `imageCache.enabled` / `manualCache.enabled` (both default on), the frontend
points every one of those requests at **`/api/img?u=<url>`** (images) or
**`/api/manual?u=<url>`** (PDF manuals) instead of the source server. The first
request fetches the asset and stores it under `/data/imgcache` or
`/data/manualcache`; every request after — from any browser — is a local read off
the PVC. Each cache is keyed by the sha256 of the source URL and **bounded**: once
it passes its `maxMb` it evicts the least-recently-served files, so it can't fill
the volume. The service worker keeps a browser-side copy on top of that, so a
repeat view costs neither a source fetch nor a round-trip to the pod.

The **manuals** were the slowest thing in the app: the drawer used to embed the
Archive's BookReader, which boots over the network every time you open a booklet.
When the Archive item has a PDF, the reader now pages through our cached copy in
the browser's own viewer — instant on a repeat open, and it works offline. Items
with no PDF still fall back to the BookReader embed.

Everything **fails open**: if a URL is unsafe, the source is down, or the body
isn't the type we expected, the endpoint 302s to the original so the asset still
loads — caching is an optimisation, never a gate. An **SSRF guard** only fetches
public http(s) hosts (private/loopback/link-local/metadata addresses are refused)
and only stores bytes that actually sniff to the advertised type (image, or PDF),
each under a per-item size cap.

**Not cached, on purpose:** YouTube thumbnails (already fast and Google-cached)
and the drawer videos (ArcadeDB shortplays, Thumby title cards) — those are few,
large, and would bloat the volume.

## Enlarging the volume

The PVC rides **truenas-iscsi**, a CSI driver with `allowVolumeExpansion: true`,
so the claim **can be resized in place** and the expansion is **online** — the
pod keeps running and nothing needs to be restarted:

```bash
kubectl -n games patch pvc gamedex-data \
  -p '{"spec":{"resources":{"requests":{"storage":"10Gi"}}}}'
```

The claim's `status.capacity` catches up within a few seconds (if it briefly
reports a `FileSystemResizePending` condition, that is kubelet growing the ext4
on top of the enlarged zvol; it clears on its own). Then set the same value in
`persistence.size` so the next `helm upgrade` doesn't try to shrink it back.

> **Historical note.** This volume used to ride the k3s **local-path**
> provisioner, which is not a CSI driver (`allowVolumeExpansion: false`). Back
> then an existing claim could not be resized in place and the only data-safe
> route was a one-time Retain → recreate migration with the pod scaled to zero.
> That no longer applies — don't do the migration dance.

## Getting the Dropbox link

**Prefer a direct file link.** In Dropbox, right-click
`Games Master List - Final.xlsx` → **Copy link**. You'll get
`https://www.dropbox.com/scl/fi/<id>/Games-Master-List-Final.xlsx?rlkey=<key>&dl=0`.
Paste it into `values.local.yaml` as `dropbox.url`. The app rewrites
`dl=0`→`dl=1` and downloads only the ~2.5 MB workbook each poll.

A **folder link** (`…/scl/fo/…`) also works: the app downloads the folder as a
zip and extracts the workbook by name (set `dropbox.filename` if the folder
holds more than one `.xlsx`). It's simpler to share but pulls the *entire*
folder on every poll — for a large folder that's a lot of wasted bandwidth, so
the file link is preferred.

The link is unguessable but public — anyone with it can read the file. Since the
sensitive columns are stripped and the rest is low-sensitivity game data, that's
an acceptable trade for zero-OAuth setup.

## Install

```bash
kubectl create namespace games                   # once (shared with romm)

cp values.local.yaml.example values.local.yaml
$EDITOR values.local.yaml                        # paste the Dropbox link

docker login registry.zachd.duckdns.org -u zdiemer                  # PAT with write:packages
./build.sh                                       # build + push to registry.zachd.duckdns.org/zdiemer/gamedex
#   https://github.com/users/zdiemer/packages/container/gamedex/settings
./upgrade.sh                                     # helm upgrade --install + rollout
```

The cluster is multi-node with no in-cluster registry, so the image ships via
the **in-cluster registry** (`selfhosted/infra/registry`) rather than being side-loaded into each node's
containerd — that lets the single replica schedule onto any node and pull
anonymously.

Then browse **https://games.zachd.duckdns.org**. First paint waits a few seconds
while the pod pulls the workbook (the UI shows "Fetching spreadsheet from
Dropbox…"). `/api/health` returns `503` until that first load completes.

## Upgrading

- Changed **app code / Dockerfile / static assets** → bump `image.tag` in
  `values.yaml` (and `Chart.yaml` `appVersion`), then `./build.sh` (build +
  push to the registry) and `./upgrade.sh`. Bumping the tag guarantees every node pulls
  the new image; reusing a tag can leave nodes on a cached layer.
- Changed **only chart values** (e.g. the Dropbox link, refresh interval) →
  `./upgrade.sh` alone.

## Configuration (`values.yaml` / `values.local.yaml`)

| Key | Where | Default | Notes |
|---|---|---|---|
| `dropbox.url` | local | — (required) | Shared folder (or file) link |
| `dropbox.filename` | either | `Games Master List - Final.xlsx` | Workbook name inside a shared folder |
| `refreshIntervalSeconds` | either | `600` | Poll cadence; re-parses only on change |
| `igdb.clientId` / `igdb.clientSecret` | local | — | Twitch app creds; enables enrichment |
| `igdb.backfill` | either | `false` | Slowly enrich every game in the background |
| `screenscraper.devId` / `screenscraper.devPassword` | local | — | Developer key (granted per app on their forum). Without it the whole feature is off |
| `screenscraper.user` / `screenscraper.password` | local | — | ScreenScraper account: higher daily quota, higher-res media |
| `screenscraper.rate` | either | `1` | Requests/second for the boot-time box-art warm crawl |
| `imageCache.enabled` | either | `true` | Cache hotlinked covers/screenshots/art on the PVC via `/api/img` |
| `imageCache.maxMb` | either | `500` | On-disk cap for the image cache; oldest-served files evicted past it |
| `manualCache.enabled` | either | `true` | Cache Internet Archive PDF manuals on the PVC via `/api/manual` |
| `manualCache.maxMb` | either | `1024` | On-disk cap for the manual cache; oldest-served files evicted past it |
| `persistence.size` | either | `10Gi` | PVC for the SQLite IGDB cache, shelf cuts, and asset caches (see *Enlarging the volume*) |
| `ingress.host` | either | `games.zachd.duckdns.org` | Public hostname |
| `image.tag` | either | `0.2.0` | registry image tag `build.sh` pushes |

## Troubleshooting

- **Stuck on "Fetching spreadsheet…"** — check the pod logs:
  `kubectl -n games logs deploy/gamedex`. A `poll failed:` line points at the
  cause (bad link, folder has no `.xlsx`, network). `/api/data` and
  `/api/health` report the last error in `meta.lastError`.
- **Edits not showing** — the poller only re-parses when the file's bytes change;
  wait up to `refreshIntervalSeconds`. Lower it temporarily to test.
- **A new spreadsheet column isn't typed right** — add it to the relevant schema
  list in `src/parse.py` (`_GAMES` / `_COMPLETED` / `_ON_ORDER`); unmapped
  columns pass through as plain text.

### Epic wishlist sync

Epic wishlist sync uses the Store platform REST endpoint
`/api/v2/private/account/wishlist` with the linked account's existing launcher
OAuth token. The current store frontend uses this endpoint; the legacy GraphQL
wishlist resolver returns `notLoggedIn` for this integration. The existing
`curl_cffi` dependency supplies browser-compatible TLS, which avoids the
Cloudflare challenge plain `requests` receives. No browser cookies or separate
website login are stored. Offer titles come from Epic's catalog API.

A complete, validated snapshot is required before replacing cached entries.
HTTP errors, malformed responses, duplicate offers, incomplete or inconsistent
pagination, and failed title resolution preserve the previous wishlist and
report a wishlist-stage error on the linked-account card. A successful empty
snapshot still clears the wishlist. Library and playtime sync remain separate.
The platform endpoint currently ignores requested pagination in live checks;
if Epic returns a partial page, sync fails safely instead of truncating the
cache. Validation on 2026-10-19 fetched all 10 account wishlist entries and
resolved every title.

Regression tests (with application dependencies installed):
`PYTHONPATH=src python tools/tests/epic_wishlist.py`.

### Performance metrics and tracing

Browser Web Vitals are available locally through `gamedexPerf.snapshot()`;
open `/?perf=1` for detailed render and resource traces. API responses include
`Server-Timing` and request IDs for slow-request log correlation. See
[performance diagnostics](docs/performance.md) for export, configuration and
the repeatable browser audit. Keep run-specific measurements and reports outside
the repository; they are session artifacts.

## UI component library

Use the [component library](docs/components.md) for shared UI primitives, existing
feature components, and theme conventions. Open **Menu → Admin → Component library**
(`/components.html`) for searchable examples, app previews, and source references
across the site (or serve `static/` locally for isolated examples). Repository agent instructions in
[AGENTS.md](AGENTS.md), also imported by Claude, require reuse or extension of
existing components before introducing new ones.
