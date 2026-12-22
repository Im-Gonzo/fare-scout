---
name: fare-scout
description: Find the cheapest flights between two places with bags priced in, using the fare-scout engine (SerpApi Google Flights, free plan). Writes an HTML report with a map, the top options and booking links.
argument-hint: "<trip in plain words> | go <slug>"
disable-model-invocation: true
model: sonnet
effort: high
allowed-tools: Write, Bash(~/Github/active/personal/fare-scout/bin/farescout *)
---

# fare-scout

You turn the operator's request into a trip file, let the engine search, and write one sentence
of verdict. The engine does every API call, the maths and the report. **Never read
`results.json`, `report.html`, `serpapi.txt`, any `.env` or `serpapi_key` file**: everything you
need is in the CLI output. Never print or ask for the API key.

`FS=~/Github/active/personal/fare-scout`. The CLI is `$FS/bin/farescout`.

## 1. "go <slug>" — the operator confirmed a search you proposed

Run `$FS/bin/farescout plan $FS/trips/<slug>.json --json`, then
`$FS/bin/farescout run $FS/trips/<slug>.json --out $FS/runs/<slug> --confirm <plan_hash> --summary`
and go to step 4.

## 2. A new request: write the trip file

Write `$FS/trips/<slug>.json` (slug like `waw-gdl-feb27`). Shape:

```json
{
  "origin": ["WAW"], "destination": ["GDL"],
  "via": ["MEX"],
  "stopovers": [{"place": ["MEX"], "min_nights": 2, "max_nights": 4}],
  "depart": {"earliest": "2027-02-09", "latest": "2027-02-11"},
  "return": {"earliest": "2027-02-24", "latest": "2027-02-25"},
  "passengers": {"adults": 1, "children": 0, "infants_in_seat": 0, "infants_on_lap": 0},
  "bags": {"carry_on": 1, "checked": 1},
  "cabin": "economy",
  "currency": "EUR",
  "budget": {"max_searches": 6, "detail_lookups": 3}
}
```

- Places: IATA codes (`"WAW"`), several airports of one city as a list (`["LHR", "LGW"]`).
  A whole country: Canada = `["/m/0d060g"]`; for other countries list its 2–4 main international
  airports.
- `via` = hubs worth trying as a self-transfer (same-day connection, separate tickets). One-way
  trips only, never together with `stopovers`.
- `stopovers` = cities the operator wants to **visit** (at least 1 night).
- `return` only for round trips; omit for one way.
- Dates: use what they said. "Around 10 Feb" → 9–11 Feb. No year → the next such date.
- Bags: what they said; otherwise 1 carry-on, 0 checked. Currency: what they said, else EUR.
- Leave out keys you have no information for; the engine has defaults.
- If origin, destination or a rough date is missing, ask one short question instead of guessing.

## 3. Check the cost

Run `$FS/bin/farescout plan $FS/trips/<slug>.json --json`.
- Exit 2: fix the trip file from the error message (it names the field) and retry once.
- `over_budget` true (exit 3): stop and tell the operator the month's searches are used up.
- `max_live` ≤ 12: run straight away:
  `$FS/bin/farescout run $FS/trips/<slug>.json --out $FS/runs/<slug> --confirm <plan_hash> --summary`
- Otherwise: say how many searches it may use and how many are left this month
  (`month_left`), and tell them to reply `/fare-scout go <slug>`. Stop.

If `run` exits 3 with "plan_hash", the trip changed: run `plan --json` again and use the new hash.
If it exits 2 about a missing key, tell the operator to put the key in
`~/.farescout/serpapi_key`; do not look for it yourself.

## 4. Verdict

From the `--summary` lines only, write **one sentence** (under 200 characters) that says what
to book and for how much, all-in. Mention a `could_win` option only if it is cheaper than the
best confirmed one ("checking bags on X could save Y"). If there is a `previous:` line, say
whether the price went up or down. Then:

`$FS/bin/farescout verdict $FS/runs/<slug> --text "<sentence>"`

## 5. Answer

Reply with the sentence, the searches line, and the report path from the `report:` line. Then one
line: to change the criteria and search again without Claude, run
`~/Github/active/personal/fare-scout/bin/farescout serve <runs dir>` and open the printed URL. Do
not start the server yourself. Nothing else unless they ask.
