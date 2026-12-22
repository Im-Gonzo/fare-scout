# fare-scout

Finds the cheapest flights from A to B (optionally via C) with carry-on and checked bags priced
in, using the SerpApi Google Flights API, and writes a self-contained HTML report: route map,
top options with layover timelines, booking links, and a run history.

Stdlib Python 3.11+, no dependencies. `SPEC.md` is the contract.

## Setup

The API key is read from `SERPAPI_API_KEY`, else from `~/.farescout/serpapi_key` (mode 600).
Cache, ledger and the monthly budget live in `~/.farescout/` (`FARESCOUT_HOME` overrides).
The free plan is assumed: 250 searches a month, 20 held in reserve
(`FARESCOUT_MONTHLY_QUOTA`, `FARESCOUT_MONTHLY_RESERVE`).

## Use

```sh
bin/farescout plan trips/my-trip.json --json          # cost check, no network; prints plan_hash
bin/farescout run trips/my-trip.json --out runs/my-trip --confirm <plan_hash> --summary
bin/farescout serve runs/my-trip                      # edit criteria in the report and re-search
bin/farescout render runs/my-trip                     # rebuild report.html
bin/farescout verdict runs/my-trip --text "…"         # one-line verdict at the top of the report
```

See `examples/waw-gdl-via-mex.json` for a trip file. `serve` binds 127.0.0.1 only, refuses
other hosts and origins, caps runs per day and stops after 30 idle minutes.

## Claude Code skill

`skill/fare-scout/SKILL.md` is a `/fare-scout` skill that turns a plain-words request into a trip
file, runs the engine, and writes the verdict. Install by symlinking the folder into your
skills directory.

## Tests

```sh
python3 -m unittest discover -s tests -t .
```

Fixtures under `tests/fixtures/` are real API responses with request metadata stripped.
Airport and land data in `farescout/data/` come from OurAirports and Natural Earth (public
domain), built by `tools/build_geodata.py`.
