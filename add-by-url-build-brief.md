# Build Brief: Add a Puzzle by Store URL

Status: **backlog** (post-production-hardening). Written to be handed to Vibe as
a build brief, in the style of the phased roadmap in
[piecekeeper-jigsaw-puzzle-collection-app-build-plan.md](./piecekeeper-jigsaw-puzzle-collection-app-build-plan.md).

Related backlog items (do not build here): Puzzlemika EAN lookup provider,
IPDb bulk catalog import.

## 1. Goal

A user finds a puzzle at an online store and pastes the product URL. The app
fetches the page, extracts what it can (title, brand, piece count, artist,
dimensions, image, and — where the store publishes it — the EAN), and
**prefills the existing add-item form** as an unverified hint. The user
confirms, fixes, and adds — typically straight to `wishlist`.

This fills a different workflow than barcode scanning: scanning serves puzzles
you own; paste-a-URL serves puzzles you found. It requires no third-party
partnership, API key, or crawling program, and it composes with the existing
lookup pipeline (plan §6): when a store URL yields an EAN, that EAN runs
through the same catalog → community → providers chain a scanned barcode does.

## 2. Evidence base (research, Dec 2026)

Probed real product pages with a generic extractor (JSON-LD `Product` block →
OpenGraph tags → piece-count regex):

| Store class | Example probed | Extraction result |
| --- | --- | --- |
| Manufacturer shop | ravensburger.us product page | Full: name, brand, image, description; piece count in name ("1000 Pieces"). No EAN. |
| Specialty puzzle retailer | puzzlewarehouse.com product page | Best case: name, brand, image, sku, **EAN (`gtin: 199284899117`)** |
| General marketplaces | amazon.com, walmart.com | Bot-walls ("Robot or human?"). Out of scope; graceful miss. |
| Small puzzle shops | — (not probed) | Most run Shopify, which emits standardized server-side JSON-LD Product. Expected high hit rate. |

Working assumptions from this evidence:

- Manufacturer and specialty stores — where puzzlers actually shop — extract
  cleanly. Marketplaces will not; that is a **feature boundary**, not a bug:
  misses degrade to today's manual entry, which the architecture already
  treats as a normal outcome ("not found is normal", plan §13).
- The user pasted the URL themselves and wants that one page fetched. This is
  the same trust model as link unfurlers (chat apps, bookmarking tools) — a
  user-initiated single fetch, not crawling.

## 3. Design

### Backend: new module `app/modules/url_ingest/`

Small and stateless for the MVP (no models, no migration):

- `schemas.py` — `UrlLookupIn {url}`, `UrlLookupOut` (below).
- `service.py` — the SSRF-guarded fetch plus the parser, with all extraction
  logic as **pure functions over HTML strings** so they are unit-testable
  against checked-in fixture pages without network access.
- `router.py` — `POST /api/v1/url/lookup`, authenticated via the existing
  `current_user` dependency.

Module boundary notes: it reads nothing from other modules' tables. When an
EAN is extracted it calls the catalog module's existing lookup through its
service interface (`catalog.service.lookup_barcode`), exactly like the scan
flow does — never by importing the catalog's tables directly.

### Endpoint behavior

`POST /api/v1/url/lookup` with `{"url": "https://..."}` →

- `200 UrlLookupOut` — whatever was extracted; every field nullable except
  `url`. Partial is success: a page that yields only a title and an image is
  still a useful prefill.
- `422` — malformed/non-http(s) URL, or rejected by the SSRF guard.
- `504`-shaped miss — fetch timeout / bot-wall / non-HTML content type:
  return `UrlLookupOut` with all extraction fields null and a `reason`
  (`timeout` | `blocked` | `not_html`) so the UI can say why.

Synchronous, inside a strict total budget (~8s): the user is actively waiting
for a prefill; a worker round-trip plus polling adds UX complexity for no
benefit at one page per call. (This is deliberately different from provider
enrichment, which is async because it fans out to external APIs.)

`UrlLookupOut`:

```
url, domain, reason?
title?, brand?, piece_count?, artist?, dimensions?, image_url?, barcode?
catalog_match?: {puzzle_id, title, brand, piece_count, verified}  # existing entry if the EAN resolved in catalog/community
```

### SSRF guard (the real security work — do not shortcut this)

The API container runs inside the homelab. A naive fetcher lets any
authenticated user probe internal services. Required, in order:

1. Parse the URL; allow schemes `http`/`https` only; reject userinfo (`@`).
2. Resolve DNS **before connecting**; reject any resolved IP in private /
   loopback / link-local / CGNAT ranges (127.0.0.0/8, 10/8, 172.16/12,
   192.168/16, 169.254/16, 100.64/10, IPv6 `::1` and `fc00::/7`) and any
   resolution with zero public addresses.
3. Connect to the validated IP only (pin it; do not re-resolve).
4. Follow at most 3 redirects, re-running the full guard on each hop.
5. Cap the response at ~2 MB and stop reading beyond it; require a text/html
   or application/xhtml content type (or sniff `<html` in the first bytes).
6. Identifying User-Agent: `PieceKeeper/<version> (+https://github.com/.../piecekeeper)`.
7. Per-user rate limit (e.g. 10 lookups/minute) and a short result cache
   keyed by URL (e.g. 24h TTL, in-process dict is fine for the MVP).

### Parser layers (pure functions, in priority order)

1. **JSON-LD `Product`** — walk all `application/ld+json` blocks for
   `@type` in (`Product`, `ProductGroup`), including nested. Take `name`,
   `brand` (object or string), `image` (string or array), `sku`, and the
   GTIN family (`gtin`, `gtin12`, `gtin13`, `gtin14`).
2. **OpenGraph fallback** — `og:title`, `og:image`, `og:site_name` as a weak
   brand hint when JSON-LD is absent.
3. **Heuristic extraction** over title + description + og:title:
   - Piece count: multi-language regex — `(\d[\d.,]*)\s*(pieces?|pcs?|teile?|pi[eè]ces?|piezas?)`.
     Reject known traps before accepting: ages (`ages? \d+`), pack sizes
     (`2x500`, `set of \d`), prices (numbers adjacent to currency symbols),
     and suspiciously large counts (> 60,000). Prefer the smallest consistent
     match of the title's count and any structured "pieces" attribute.
   - Title cleanup: strip brand and store suffixes around `|`, trailing
     emoji, and marketing fragments ("- 1000 Pieces Puzzle", "Jigsaw Puzzle").
     The cleaned shortest segment is usually the real title ("The Bookshop").
   - Artist: attempt only from explicit patterns ("Art by X", "Artwork by X");
     leave null otherwise.
   - Dimensions: attempt `(\d+(?:[.,]\d+)?)\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*(cm|in)`
     from description; leave null otherwise.
4. **EAN composition**: if a GTIN was extracted, normalize it (digits only,
   8/12/13/14 lengths) and run it through the existing barcode pipeline
   (local catalog → community entries). A catalog/community match wins over
   the store's claims; store data only fills gaps. Provider enrichment stays
   async exactly as today (the cache warms for the next scan).

Precedence everywhere: a resolved catalog match > JSON-LD > OpenGraph >
heuristics. The result is a **hint**, never an automatic add.

### Frontend

- AddItemPage gains a collapsed "Paste a store link" input above the manual
  fields. On submit: call the endpoint, show a short loading state, then
  prefill the existing form (title, brand, pieces, artist, dimensions,
  barcode, image_url) — the same prefill pattern the scan flow uses today
  (`?barcode=` search-param prefill, plan §6 step 5).
- When a `catalog_match` is returned, use the existing catalog-match affordance
  (as after a scan) instead of raw fields.
- Default `status` to `wishlist` when the form was prefilled from a store URL
  (user can change it).
- Miss UX: inline "Could not read that page — add it manually below" with the
  `reason` mapped to a friendly sentence. Never block manual entry.

### Images

Prefill `image_url` as a **reference** to the store's CDN image. Do not ingest
image bytes into catalog storage in this feature (rights posture for
community-visible entries; users can upload their own box photo later).

### Schema changes

None required for the MVP. Optional follow-up (only if it feels right during
the build): `source_url` on `CollectionItem` ("found at" provenance for
wishlist items), one Alembic migration. If skipped, users can put the URL in
notes.

## 4. Acceptance

- Paste a manufacturer/specialty-store product URL (e.g. a Ravensburger shop
  or Puzzle Warehouse page): the add form comes back prefilled with at least
  brand, title, and piece count; where the store publishes a GTIN, the barcode
  field is filled and a catalog/community match is surfaced when one exists.
  Add as wishlist in one flow; the item appears in the collection.
- Paste an Amazon/Walmart URL: friendly "couldn't read that page" with manual
  entry unaffected.
- SSRF matrix passes: `http://localhost:8000/api/...`, `127.0.0.1`,
  `192.168.1.1`, `10.0.0.1`, `169.254.169.254`, `::1`, private-range DNS
  names, and redirects pointing at any of them are all rejected with 422.
- Existing barcode scan flow unchanged (e2e suite stays green).
- Rate limit: hammering the endpoint beyond the per-user cap returns 429.

## 5. Tests focus

- **Parser pure functions** against checked-in fixture HTML: one real snapshot
  per store class (manufacturer, specialty retailer with GTIN, a page with OG
  only, a bot-wall page, a JS-only shell page). Piece-count traps as
  parametrized cases (prices, multipacks, ages, 25000-piece absurdity).
- **SSRF guard matrix** — the acceptance list above, plus redirect re-validation.
- **Endpoint**: auth required, 422 shapes, 429 rate limit, cache behavior.
- **Composition**: extracted EAN resolves to an existing catalog entry; store
  fields fill gaps without overriding the catalog match.
- **E2E** (`e2e/tests/url-add.spec.ts`, desktop + mobile): a local fixture page
  served by the compose stack (never a real store — CI must be offline-stable)
  → paste URL → prefilled form → wishlist item visible. Plus the Amazon-miss
  path against a stubbed 403.

## 6. Out of scope

- Amazon/Walmart anti-bot evasion (accept the miss).
- Per-store adapters beyond the generic extractor; revisit only if the miss
  rate on real user traffic annoys.
- Ingesting store images into catalog storage.
- Bulk/CSV-style URL import.
- Puzzlemika provider and IPDb import (separate backlog items; this feature
  benefits from them automatically via the EAN composition path).

## 7. Open decisions at build time

- Endpoint path (`/api/v1/url/lookup` proposed) — keep symmetry with
  `/catalog/lookup` wherever it lands.
- Rate-limit numbers (proposed 10/min/user) and cache TTL (proposed 24h).
- Whether to include `source_url` on CollectionItem now or defer.
- Whether the paste box also belongs on ScanPage (the "third input mode") or
  stays on AddItemPage only for the MVP.
