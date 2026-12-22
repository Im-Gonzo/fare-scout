# fare-scout — backend contract (v2)

Finds the cheapest way to fly A → B (optionally through self-transfer hubs, or visiting
stopover cities, optionally returning), prices **bags in**, and writes a `results.json` that
the HTML report renders. Stdlib-only Python ≥ 3.11. Tests: `python3 -m unittest discover -s tests -t .`

Free SerpApi plan = **250 searches / month**. Every live call is scarce: the run has a hard
budget, the client caches on disk, every call is written to one account-wide ledger, and a
monthly reserve is never spent.

## Verified API facts (live calls, 2026-12-21 — fixtures in `tests/fixtures/raw/`)

- `price` on an itinerary is the **party total**, not per person (1 adult 580 → 2 adults 1159).
- Round trip (`type=1`) outbound results carry the **round-trip total** and a `departure_token`,
  no `booking_token`. Searching the same params + `departure_token` returns the return options
  (`e2e/roundtrip_return_legs.json`), each with a `booking_token` and the round-trip total.
  The original search params + that `booking_token` return booking options
  (`e2e/roundtrip_booking.json`). Multi-city (`type=3`) works the same way, one leg at a time.
- The `bags` search param did **not** change any price (`oneway_waw_gdl.json` with bags=1 vs
  `e2e/oneway_waw_gdl_nobags.json` with bags=0: identical). v2 never sends `bags`; bag costs come
  only from booking options, so a carry-on fee can never be counted twice.
- Booking options differ by seller **and fare class**: KLM 1411 vs agency 605 vs search 580 for
  the same flights; United Basic Economy 815 + "1st checked bag: 169" vs Economy 980 with
  "1st checked bag free". The cheapest option must be chosen on fare + bags.
- Booking options carry `booking_request: {url, post_data}` (a POST to google.com).
- Responses carry `search_metadata.google_flights_url` (the fixtures keep only that key).
- A country kgmid works as a place: `arrival_id=/m/0d060g` (Canada) returned YYZ, YUL, YWG.
- `GET https://serpapi.com/account.json?api_key=…` returns `this_month_usage`,
  `searches_per_month`, `plan_searches_left`, and does not consume a search.
- An empty result is returned as `{"error": "Google Flights hasn't returned any results for this query."}`.

## Modules and public interfaces

All dataclasses are `frozen=True`. Money values are numbers in the trip currency.
`farescout.bags` and `farescout.cost` are unchanged from v1 (see their tests).

### `farescout.trip`
- `TripSpecError(ValueError)` — message names the offending field.
- `TripSpec.from_dict(d)`. Input shape (v1 plus `via`):
  ```json
  {
    "origin": ["WAW"], "destination": ["GDL"],
    "via": ["MEX", "CUN"],
    "stopovers": [{"place": ["MEX"], "min_nights": 2, "max_nights": 4}],
    "depart": {"earliest": "2027-02-09", "latest": "2027-02-11"},
    "return": {"earliest": "2027-02-24", "latest": "2027-02-25"},
    "passengers": {"adults": 1, "children": 0, "infants_in_seat": 0, "infants_on_lap": 0},
    "bags": {"carry_on": 1, "checked": 1},
    "cabin": "economy", "max_stops": null,
    "currency": "EUR", "hl": "en", "gl": "us",
    "budget": {"max_searches": 10, "detail_lookups": 3},
    "min_self_transfer_minutes": 180
  }
  ```
  v1 defaults and validation still hold. New:
  - `via`: list of place codes (same pattern as other places), default `[]`, at most
    `MAX_VIA = 6` entries. **Self-transfer hubs to try**, never required.
  - `via` with any `stopovers` → `TripSpecError` naming `via`. `via` with a `return` →
    `TripSpecError` naming `via` (round-trip hubs are out of scope for v2).
  - Stopovers are **places the traveller visits**: `min_nights >= 1`, else `TripSpecError` naming
    `stopovers[i].min_nights` (a same-day connection is a `via` hub).
- `TripSpec.via` is a tuple; `to_dict()` includes `"via": [...]` and round-trips.

### `farescout.normalize`
v1 plus:
- `BookingOption.booking_request: dict | None` — `{"url": str, "post_data": str}` copied from the
  `together` (or, for separate tickets, `departing`) entry when both are strings, else `None`.
- `search_url(resp) -> str | None` — `resp["search_metadata"]["google_flights_url"]` when it is a
  string, else `None`.

### `farescout.client`
v1 plus:
- `SerpApiClient(..., monthly_limit=None)`. When not `None`, before every **live** call: if
  `month_usage(ledger_path, <clock() as UTC datetime>) >= monthly_limit` → raise
  `BudgetExceeded` before the transport (cache hits are unaffected).
- `DEFAULT_MONTHLY_RESERVE = 20`. `monthly_quota()` = int env `FARESCOUT_MONTHLY_QUOTA` or 250;
  `monthly_reserve()` = int env `FARESCOUT_MONTHLY_RESERVE` or 20.
- `farescout_home() -> Path` = env `FARESCOUT_HOME` or `~/.farescout`. Cache = `<home>/cache`,
  ledger = `<home>/ledger.jsonl`: one ledger and cache for the whole account, whatever the cwd.
- `AccountInfo(this_month_usage: int, searches_per_month: int | None, plan_searches_left: int | None)`.
- `fetch_account(api_key, transport=None) -> AccountInfo`. `transport(params) -> dict` receives
  `{"api_key": key}`; default = urllib GET `https://serpapi.com/account.json`, timeout 60s, same
  HTTP-error mapping as searches. A response `error`, a transport exception, or a missing/non-int
  `this_month_usage` → `SerpApiError` whose message never contains the key. Not cached, not
  ledgered.

### `farescout.planner` (pure helpers; the v1 static plan is gone)
- `primary_date(window) -> date` = `earliest + (latest - earliest).days // 2`.
- `date_order(window) -> list[date]` = primary, then earliest, then latest, then the remaining
  days ascending; no duplicates.
- `base_params(spec) -> dict`: `engine=google_flights`, `currency`, `hl`, `gl`, `travel_class`
  (economy 1 … first 4), `adults`, `children`, `infants_in_seat`, `infants_on_lap`, `sort_by=2`,
  `stops` (max_stops 0→1, 1→2, 2→3; omitted when null). **No `bags`.** All values are strings.
- `oneway_params(spec, frm, to, day)` = base + `type=2`, `departure_id`/`arrival_id`
  (comma-joined tuples), `outbound_date`.
- `through_params(spec, day, return_day=None)` = one-way origin → destination; with
  `return_day`, `type=1` and `return_date`.
- `multicity_params(spec, days)` = base + `type=3`, `multi_city_json` = JSON string of
  `[{departure_id, arrival_id, date}]` along `legs(spec)` with `days[i]`.
- `legs(spec) -> list[tuple[tuple, tuple]]` = origin → stopover places … → destination
  (→ origin when there is a return).
- `max_live(spec) = max_searches + detail_lookups` (the run's hard cap).

### `farescout.engine`
Constants: `MAX_PROPOSALS_PER_SEARCH = 5`, `MAX_PROPOSALS = 20`, `MAX_SPLIT_OPTIONS_PER_LEG = 25`,
`MAX_VIA_COMBOS = 3`, `VIA_ARRIVAL_SAMPLE = 3`, `MAX_VIA_DATES = 2`, `BOOKING_TOLERANCE = 0.03`.

`run_trip(spec, client, now) -> dict`. Two stages, each with its own cap on **live** calls
(measured as `client.live_count` deltas; cache hits are free): searches ≤ `max_searches`, then
detail lookups ≤ `detail_lookups`.

**Search stage** — run in this order, stopping when the cap is reached (note
`"Search budget exhausted"` if anything was left unrun) or the client raises `BudgetExceeded`
(same note). A `SerpApiError` is noted (its message) and the stage continues. `d0 =
primary_date(depart)`; for a return, `r0 = max(primary_date(return), d0)`.
- No stopovers:
  1. Through fare: `through_params(spec, d0, r0 or None)` → strategy `one_ticket`.
  2. If `via`: leg 1 = `oneway_params(spec, origin, via, d0)`. Leg-2 dates = the distinct
     arrival dates (`YYYY-MM-DD` of `arrival_time`) of the `VIA_ARRIVAL_SAMPLE` cheapest leg-1
     itineraries whose last arrival airport is in `via`, ascending, at most `MAX_VIA_DATES`.
     One `oneway_params(spec, via, destination, date)` search per date; their itineraries are
     pooled. → strategy `via_split`.
  3. Window edges: through fare on each remaining date of `date_order(depart)` (a return keeps
     `max(primary_date(return), date)`).
- With stopovers (dates come from **arrivals**):
  1. Split chain: leg 0 = `oneway_params` on `d0`. Leg k ≥ 1 date = the arrival date of leg
     k−1's cheapest itinerary + `min_nights` of the stopover in between; the return leg date =
     `max(primary_date(return), that arrival date)`. If a leg has no itineraries, the chain stops
     and every later date = previous date + nights (return: `max(primary_date(return), previous)`).
     → strategy `split_tickets` when every leg has itineraries.
  2. One ticket: `multicity_params(spec, <the chain's dates>)` → strategy `one_ticket`.

**Proposals** (each is a list of tickets; a ticket is a list of leg itineraries):
- `one_ticket`: the `MAX_PROPOSALS_PER_SEARCH` cheapest itineraries of the response, one proposal
  each. A round-trip or multi-city ticket starts with only its first leg and the flag
  `"later legs not selected"`.
- `via_split`: pairs (leg-1, leg-2) from the `MAX_SPLIT_OPTIONS_PER_LEG` cheapest of each side
  (leg 2 = the pooled searches) where leg 2 departs from the airport leg 1 arrived at and
  ≥ `min_self_transfer_minutes` after it; the `MAX_VIA_COMBOS` cheapest by summed price (ties:
  order of `itertools.product` over the two price-sorted lists). Two one-way tickets, flag
  `"self_transfer"`.
- `split_tickets`: the minimum-sum valid combination (each leg ≥ `min_self_transfer_minutes`
  after the previous arrival; same date ⇒ same airport), one ticket per leg, flag
  `"self_transfer"`.
- Keep the `MAX_PROPOSALS` cheapest by fare (stable).

**Detail stage** (bag checks). Candidates in ascending fare order. Before each: `T` = lowest
`total.low` among confirmed proposals so far; if `T` exists and `fare * (1 - BOOKING_TOLERANCE)
>= T`, stop. A candidate needs one lookup per leg of each ticket (one-way ticket = 1, round trip
= 2, multi-city = its leg count). If its needed count exceeds the remaining detail budget, skip
it and try the next. To confirm a ticket: while the last selected itinerary has a
`departure_token` and no `booking_token`, search `{**ticket_search_params, "departure_token": t}`
and append that response's cheapest itinerary as the next leg; then search
`{**ticket_search_params, "booking_token": t}` and choose a booking option: among options with a
price, the lowest `price + bag_cost(option.baggage, spec.bags, bag_travelers, directions).low`
among those whose bag cost has no unknowns; if none is fully known, the lowest such sum overall.
`directions` = legs on that ticket. The ticket's fare becomes the chosen option's price and the
`"later legs not selected"` flag is removed. Any error, empty result or missing option → note it;
the candidate keeps its search state (nothing partial is kept).

**Cost and state** per proposal: `fare` = sum of ticket fares; `bags` = sum over tickets of
`bag_cost(chosen option's baggage or None, …)`; `total = fare + bags`. `booked` = every ticket
has a booking option. `price_state`:
- `confirmed` — booked and `total.unknown` empty;
- otherwise `T` = lowest confirmed `total.low` (if any); lower bound = `total.low` if booked,
  else `total.low * (1 - BOOKING_TOLERANCE)`; `cannot_win` if `T` exists and bound ≥ `T`, else
  `could_win`.

**Ranking**: the cheapest confirmed proposal (by `total.low`) is rank 1; every other proposal
follows ordered by `total.low`, then number of unknowns, then summed leg minutes.

**Output (`schema_version` 2)** — must be `json.dumps`-able:
- `schema_version: 2`, `spec_hash` = sha256 hex of `json.dumps(spec.to_dict(), sort_keys=True)`,
  `run_id` = `now` in UTC as `%Y%m%dT%H%M%SZ` + `-` + `spec_hash[:8]`, `generated_at`
  (`now.isoformat()`), `currency`, `trip` (`spec.to_dict()`).
- `searches`: `live`, `cached`, `max_live`, `month_used` (`month_usage(client.ledger_path, now)`),
  `month_quota`, `month_reserve`.
- `price_insights` (list of v1 dicts), `notes` (list of strings).
- `proposals`: `rank`, `strategy`, `price_state`, `fare`, `bags` and `total` (`{low, high,
  unknown}`), `flags`, `legs`, `tickets`.
  - leg: `date` (first departure date), `from`/`to` (first departure / last arrival airport id),
    `duration_min`, `stops`, `segments`, `layovers`, `google_flights_url` (`search_url` of the
    response the itinerary came from).
  - ticket: `legs` (indexes into `legs`), `fare`, `booking` = `null` or `{seller, is_airline,
    price, option_title, baggage_raw (list), booking_request}`.

### `farescout.__main__` (CLI)
`main(argv=None, *, transport=None, account_transport=None, now=None) -> int` (injectables for
tests; `now` defaults to the current UTC time and the client's clock is `now.timestamp`, so a
run's ledger lines, cache stamps and `run_id` agree). Exit codes: 0 ok, 2 bad input or missing key,
3 over budget. Ledger/cache under `farescout_home()`.
`month_left = monthly_quota() - monthly_reserve() - month_used`.
- `plan TRIP.json` — no network. Prints `max_live: N`, `month_used: U/Q`, `month_reserve: R`,
  `month_left: L`, `first_search: <json, sort_keys>` (the first search of the search stage). Exit
  3 (message containing "budget" on stderr) when `max_live > month_left`, else 0.
- `run TRIP.json --out DIR` — order: spec (2), ledger budget check (3), API key present (2,
  message names `SERPAPI_API_KEY`), `fetch_account` (failure → warning on stderr, continue with
  the ledger), `month_used = max(ledger, account)`, budget check again (3, no search made), then
  run with `monthly_limit = quota - reserve - (month_used - ledger_used)`. Writes
  `DIR/results.json`, `DIR/runs/<run_id>.json` (same content), appends one line to
  `DIR/history.jsonl`: `{run_id, spec_hash, generated_at, best_total, best_state, live}` (best =
  rank 1, `null`s when there are no proposals). Prints `run_id: …`, `live: N`, `proposals: N`,
  `best: <total.low> <currency> <price_state>` or `best: none`.

## Report (v2.1)

### `farescout.geo`
Data in `farescout/data/` (public domain, built by `tools/build_geodata.py`): `airports.csv`
(`iata,city,country,lat,lon`; OurAirports, scheduled-service airports) and `land_110m.txt`
(Natural Earth 1:110m land; first line is a `#` comment, second line is one SVG path `d` in world
coordinates, Antarctica dropped).
- `Airport(iata, city, country, lat, lon)`; `airport(iata) -> Airport | None` (loaded once).
- World map frame: `WORLD_SCALE = 4`, `WORLD_NORTH = 84`, `WORLD_SOUTH = -60`,
  `WORLD_WIDTH = 1440`, `WORLD_HEIGHT = 576`.
  `project(lat, lon) -> (x, y)` = `((lon + 180) * WORLD_SCALE, (WORLD_NORTH - lat) * WORLD_SCALE)`
  as floats (equirectangular; no clamping).
- `land_path() -> str`: the path line of `land_110m.txt` (loaded once).

### `farescout.report`
`render(results: dict, history: Sequence[dict] = ()) -> str` — one self-contained HTML document
(inline CSS + one inline `<script>`; no external script, image or stylesheet except the IBM Plex
Google Fonts stylesheet). Visual target: `design/reference/wireframe-*.png`,
`design/reference/wireframe.dc.html` and `wireframe.css`, tokens in `design/tokens.json`.
Light and dark themes come from the token values.

Safety (the data comes from a third party):
- Every string from `results`/`history` is HTML-escaped (`html.escape(..., quote=True)`).
- URLs are emitted only when `https` and host is `www.google.com` or `google.com`; otherwise the
  link/form is omitted.
- `<meta http-equiv="Content-Security-Policy">` with `default-src 'none'`, `script-src
  'unsafe-inline'`, `style-src 'unsafe-inline' https://fonts.googleapis.com`, `font-src
  https://fonts.gstatic.com`, `form-action https://www.google.com`.

Test hooks (`data-fs` attributes; markup is otherwise free):
- `data-fs="title"`: `"<origin city> → <destination city>"` (city from `geo.airport` of
  `trip.origin[0]` / `trip.destination[0]`, else the code).
- `data-fs="stamp"`: `"Prices from <D Mon>, <HH:MM>"` from `generated_at` (UTC).
- `button data-fs="theme"`: toggles `data-theme` (`light`/`dark`) on `<html>`; initial theme =
  `prefers-color-scheme`.
- `form data-fs="search"`: the trip as disabled fields (`name` = `from`, `to`, `via`, `depart`,
  `depart_to`, `return`, `return_to`, `adults`, `carry_on`, `checked`, `cabin`; `from`/`to`/`via`
  values are the comma-joined codes; `depart`/`depart_to` = the depart window's earliest/latest;
  `return`/`return_to` likewise, empty for one way; `cabin` is a `select` of the four cabins with
  the trip's selected). A `data-fs="travellers"` element inside the form shows the travellers
  text (below). No submit control in the static report (see Server v2.3 for live mode).
- `data-fs="verdict"`: `results["verdict"]` when it is a non-empty string; else, when rank 1 is
  confirmed: `"Book <airlines> through <seller>: <price> with bags included."` (airlines = distinct
  segment airlines in order joined by `" + "`); else `"No price confirmed yet."`.
- `svg data-fs="map"`: the whole world, flat — `viewBox="0 0 1440 576"`, one `path
  data-fs="land"` with `d` = `geo.land_path()` drawn as a flat fill (no stroke, no dot grid);
  every airport and route point placed with `geo.project`. `[data-fs="airport"][data-iata=X]`
  per airport (a `circle` at the projected point); one
  `path[data-route=N]` per top-3 card N through its airports in order (unknown airports skipped);
  the rank-1 route starts selected (`class` contains `is-on`). Selecting a card (opening it, or a
  `[data-fs="chip"][data-route=N]` button) selects route N.
- Focus follows the selection: exactly one card carries class `is-selected` (rank 1 at load;
  then the card whose route is selected — chip click or opening that card). Only the selected card
  gets the orange treatment (signal border, signal-tint background, rank in signal colour); every
  other card, the cheapest included, uses the neutral card style. No `fs-card--winner` class.
- `article data-fs="card"` for the first 3 proposals, with `data-rank`, `data-state`
  (`price_state`), containing:
  - `data-fs="price"`: confirmed → `"€563"`; otherwise `"€580+"`. Symbols: EUR €, USD $, GBP £;
    other currencies `"<CODE> 1,234"`. Thousands separator `,`, no decimals for whole numbers,
    else 2 decimals.
  - `data-fs="badge"` elements: `"Could beat #1"` for `could_win`, `"Self-transfer"` when the
    flags contain `self_transfer`. No other badges.
  - a `<details>` with the expanded content (open on rank 1 only), whose `<summary>` holds the
    title and the timeline.
  - timeline `data-fs="timeline"` per leg: `data-fs="tl-flight"` per segment and
    `data-fs="tl-layover"` per layover, each `style` containing `flex-grow: <minutes>`; layover
    text `"<IATA> <duration>"`; a layover ≥ 360 minutes or overnight gets class `is-long`.
  - `data-fs="segment"` per segment: departure → arrival times (`HH:MM`), route `"WAW → AMS"`,
    flight number, airline. `data-fs="layover"` per layover: `"<duration> in <city> (<IATA>)"`.
  - per ticket with a booking: `form data-fs="book"` (`method="post"`, `action` = the request url,
    `target="_blank"`, one hidden input per `post_data` pair, decoded with
    `urllib.parse.parse_qsl`), button text `"Book with <seller>"`.
  - `a data-fs="gflights"` per distinct allowed `google_flights_url`.
- `table data-fs="all"`: one `tbody tr` per proposal: rank, airlines, departs, arrives, duration,
  stops, fare, bags (`"incl."` when bags low = high = 0 and no unknowns; `"?"` with unknowns;
  else the amount), all-in (price as above).
- `data-fs="insights"` only when `price_insights` is non-empty: level and typical range.
- `data-fs="searches"`: `"<live> / <max_live>"` and `"<month_used> / <month_quota>"`.
- `data-fs="runs"`: one `li` per history entry with the same `spec_hash` as `results`, newest
  first, at most 10: `"<D Mon HH:MM> · <best_total price or —> · <live> searches"`.
Durations: `"21h 51m"`, `"3h"` when minutes are 0, `"45m"` under an hour.
Dates and days (review round 1):
- Every card shows its departure date as `"<Ddd D Mon>"` (e.g. `"Wed 10 Feb"`) in the summary,
  so two cards with the same flights on different days are distinguishable.
- An arrival on a later day than that leg's first departure carries `"+N"` (days later) in the
  timeline end time, the segment rows (relative to the leg's first departure date) and the table's
  Arrives column (e.g. `"07:46+1"`). The table's Departs column is `"<D Mon> <HH:MM>"`.
- Travellers: `"1 adult"`, `"2 adults"`, plus `", N child(ren)"`/`", N infant(s)"` when present.
- A booked ticket lists its `baggage_raw` strings joined by `" · "` under the seller.
- Map labels never overlap each other or another airport's dot (nudge them apart); the trip's
  origin and destination dots are filled.

### CLI additions
- `run` also writes `DIR/report.html` (rendered with `DIR/history.jsonl` after appending).
- `render DIR` re-renders `DIR/report.html` from `DIR/results.json` and `DIR/history.jsonl`
  (missing history = empty); missing/invalid results → exit 2. No network.

## Skill interface (v2.2)

The skill (a Sonnet-run Claude Code skill) only talks to the CLI; it never reads `results.json`
or `report.html`. Everything it needs is in these outputs.

- `plan_hash(spec) -> str` in `farescout.__main__` (or a helper it imports) = first 12 hex chars of
  sha256 of `f"{spec_hash}:{max_live}"`, where `spec_hash` is the engine's `spec_hash`.
- `plan TRIP.json --json` prints exactly one JSON object: `plan_hash`, `spec_hash`, `max_live`,
  `month_used`, `month_quota`, `month_reserve`, `month_left`, `over_budget` (bool),
  `first_search`. Exit 3 when over budget (the JSON is still printed), else 0.
- `run TRIP.json --out DIR --confirm HASH [--summary]`: `--confirm` is required. A missing or
  different hash → exit 3, stderr contains `"plan_hash <expected>"`, no network call. The hash
  check runs after spec validation and before every budget/key check.
- `--summary` replaces the four result lines with at most 30 lines:
  - `run_id: <id>`
  - `searches: <live>/<max_live> this run, <month_used>/<month_quota> this month (reserve <R>)`
  - `best: <price> <state> · <seller or "not checked"> · <airlines> · <Ddd D Mon HH:MM> → <HH:MM[+N]> · <stops> stops`
    (or `best: none`); price as `"<total.low> <CURRENCY>"`, e.g. `563 EUR`.
  - `previous: <best_total> <CURRENCY> on <D Mon HH:MM>` for the newest earlier history entry with
    the same `spec_hash` (omitted when there is none).
  - `options:` then one line per proposal for the first 8: `<rank>. <total.low> <CURRENCY>
    <state> · <strategy> · <airlines> · <Ddd D Mon> · <duration> · <stops> stops`
  - `note: <text>` per note (at most 5).
  - `report: <DIR>/report.html`
  Airlines = distinct segment airlines in order joined by `" + "`; stops = summed leg stops.
  Amounts print without decimals when whole (`508`, not `508.0`), else with 2. `"1 stop"`, `"0 stops"`,
  `"2 stops"`.
- API key: env `SERPAPI_API_KEY`, else the stripped contents of `<farescout_home()>/serpapi_key`
  (so the skill never handles the key). Neither present → exit 2 naming both. The key is never
  printed.
- `verdict DIR --text TEXT`: one line, at most 300 characters (else exit 2); stores it as
  `results["verdict"]` in `DIR/results.json` and `DIR/runs/<run_id>.json`, then re-renders
  `DIR/report.html`. Empty text removes the key. Missing results → exit 2. No network.

## Server (v2.3)

`farescout serve DIR` lets the user change the criteria in the report and search again without
Claude. Stdlib only (`http.server.ThreadingHTTPServer`). New module `farescout/server.py`.

Threat model: attacker = any web page open in the user's browser (CSRF, DNS rebinding,
clickjacking) spending the user's searches; asset = the monthly SerpApi quota and the key. The
server binds `127.0.0.1` only, never sends CORS headers, and never returns the key.

Constants (module level): `DEFAULT_PORT = 8737`, `DEFAULT_IDLE_MINUTES = 30`,
`DEFAULT_DAILY_RUNS = 10` (env `FARESCOUT_DAILY_RUNS` overrides), `MAX_BODY = 16384`.

`apply_edits(trip: dict, fields: dict) -> TripSpec` (pure): `trip` is `results["trip"]`; `fields`
maps form names (the `search` form's names) to strings; missing names keep the trip's value.
- unknown name, or a non-string value → `TripSpecError` naming it.
- `from`/`to`/`via`: split on `,`, strip, drop empties; a 3-letter alphabetic token is upper-cased,
  others (kgmids like `/m/0d060g`) kept as typed. Empty `via` → `[]`.
- `depart` sets `depart.earliest`; `depart_to` sets `depart.latest`; an empty `depart_to` means the
  same day as `depart`.
- `return` empty → one way (`return: null`, `return_to` ignored); else `{earliest: return,
  latest: return_to or return}`.
- `adults` → `passengers.adults`, `carry_on`/`checked` → `bags.*`: decimal integers, else
  `TripSpecError` naming the field. `cabin` → `cabin`.
- Everything else (stopovers, other passengers, budget, currency, hl/gl, …) is kept. The result
  goes through `TripSpec.from_dict` (so its validation errors apply).

`App(out, *, port, token, transport=None, account_transport=None, now=None, monotonic=time.monotonic,
idle_seconds=DEFAULT_IDLE_MINUTES*60)`; `handle(method, path, headers, body) -> (status, headers,
body_bytes)`; `headers` is any mapping, looked up case-insensitively. `now` (a datetime) is used
for runs when given, else the current UTC time. Every handled request updates the last-seen time;
`is_idle()` is true when `monotonic() - last_seen >= idle_seconds` (start counts as seen).

Every response carries `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`,
`Referrer-Policy: no-referrer`; never any `Access-Control-*` header.
1. `Host` must be exactly `127.0.0.1:<port>` or `localhost:<port>` → else 403 (DNS rebinding).
2. `GET /` → 200 `text/html; charset=utf-8`, header `Content-Security-Policy: frame-ancestors
   'none'`, body = `render(results, history, live={"token": token})` from `DIR` (read per request).
   Other GET paths → 404. Any other method on `/` → 405; unknown paths → 404.
3. `POST /plan` and `POST /run` (other methods → 405), checked in this order:
   `Origin` must equal `http://` + the request's `Host` (403); `Sec-Fetch-Site`, when present,
   must be `same-origin` (403); `Content-Type` must start with `application/json` (415);
   `Content-Length` over `MAX_BODY` → 413 (body not used); body must be a JSON object (400) whose
   `token` equals the server token (`hmac.compare_digest`; else 403). JSON error bodies are
   `{"error": "<message>"}` with `Content-Type: application/json`.
4. `/plan` body `{token, fields}` → `apply_edits` (400 on `TripSpecError`) → 200 with the same
   object `plan --json` prints (ledger-based, no network).
5. `/run` body `{token, fields, plan_hash}` → `apply_edits` (400) → `plan_hash` must equal
   `plan_hash(spec)` (409, error contains `"plan_hash <expected>"`, no network) → one run at a time
   (a run already in progress → 409 `busy`) → daily cap: runs in `DIR/history.jsonl` whose
   `generated_at` falls on today's UTC date ≥ the cap → 429, no network → then exactly what
   `run --out DIR` does (budget checks, key, account check, run, write results/archive/history/
   report). Over budget → 429 with "budget" in the error; missing key → 500 naming both sources;
   a `SerpApiError` that escapes the engine → 502 (the engine normally turns search failures into
   notes, so the run still answers 200); other `FareScoutError`/`ValueError` → 400. Success → 200 `{run_id, live,
   best_total, best_state}`. Error text never contains the key.

`build_server(out, *, port=DEFAULT_PORT, idle_minutes=DEFAULT_IDLE_MINUTES, token=None,
transport=None, account_transport=None, now=None) -> (httpd, app)`: binds `("127.0.0.1", port)`
(`port=0` = any free port), builds `App` with the bound port and `token or
secrets.token_urlsafe(24)`; the handler routes every request through `app.handle`, rejects a
missing/invalid `Content-Length` on POST with 411, and logs nothing. `serve_until_idle(httpd,
app)` handles requests (1 s poll) until `app.is_idle()` or Ctrl-C, then closes the server.

CLI: `serve DIR [--port N] [--idle-minutes M]` — missing/invalid `DIR/results.json` → exit 2
before binding; port in use → exit 2; prints `url: http://127.0.0.1:<port>/` (flushed), serves
until idle, exit 0. The written `report.html` stays static (fields disabled, no submit).

Report live mode — `render(results, history=(), live=None)`; `live=None` is the static report,
unchanged. With `live={"token": T}`:
- `<meta name="fs-token" content="T">`; the CSP meta adds `connect-src 'self'`.
- the `search` form's fields are enabled; it has a submit `button data-fs="plan"` ("Check cost"),
  a `data-fs="confirm"` region (`hidden` until a plan answers) holding a `button data-fs="go"`
  ("Search"), and a `data-fs="status"` element with `aria-live="polite"`.
- Script: submit → `POST /plan` `{token, fields}` (fields = every named form control) → show the
  confirm region: "Up to N searches · L left this month" (over budget: say so, `go` disabled);
  `go` → `POST /run` `{token, fields, plan_hash}`, controls disabled and status "Searching…"
  while it runs; 200 → reload; error → the `error` text in the status. Editing any field hides
  the confirm region. The static report's script must not fail without these elements.

## Out of scope for v2
Pooling every date of a window into the cheapest-path search,
exploring stopover nights above `min_nights`, hubs on round trips, lodging cost.
