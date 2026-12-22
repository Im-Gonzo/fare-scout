<h1 align="center">fare-scout</h1>

<p align="center">
Find the cheapest flight from A to B. The price includes your bags.
</p>

<p align="center">
<img src="docs/images/report-light.png" alt="A fare-scout report: the verdict, a world map with the routes, and the top options" width="820">
</p>

## What it does

- It searches Google Flights through the SerpApi API.
- It adds the cost of your carry-on bags and checked bags to each fare.
- It tries a connection city that you give (for example, Warsaw to Guadalajara through Mexico City).
- It writes one HTML report: a verdict, a world map, the top options and the booking links.
- It counts each search. The free SerpApi plan gives 250 searches each month.

## What you need

- Python 3.11 or a later version. No other packages are necessary.
- A SerpApi key. Get a free key at [serpapi.com](https://serpapi.com).

## Set up

1. Get the code.

   ```sh
   git clone https://github.com/Im-Gonzo/fare-scout.git
   cd fare-scout
   ```

2. Put your SerpApi key in a private file.

   ```sh
   mkdir -p ~/.farescout
   printf '%s' 'YOUR_KEY' > ~/.farescout/serpapi_key
   chmod 600 ~/.farescout/serpapi_key
   ```

   You can also set the `SERPAPI_API_KEY` environment variable.

## Find a flight

1. Write a trip file. Use `examples/waw-gdl-via-mex.json` as a model.

   ```json
   {
     "origin": ["WAW"],
     "destination": ["GDL"],
     "via": ["MEX"],
     "depart": {"earliest": "2027-02-09", "latest": "2027-02-11"},
     "bags": {"carry_on": 1, "checked": 1},
     "currency": "EUR",
     "budget": {"max_searches": 6, "detail_lookups": 3}
   }
   ```

2. Check the cost. This step does not use a search.

   ```sh
   bin/farescout plan trips/my-trip.json --json
   ```

   The output shows `max_live` (the most searches the trip can use) and `plan_hash`.

3. Run the search. Give the `plan_hash` from step 2.

   ```sh
   bin/farescout run trips/my-trip.json --out runs/my-trip --confirm PLAN_HASH --summary
   ```

4. Open `runs/my-trip/report.html` in your browser.

## Search again from the report

Start the local server:

```sh
bin/farescout serve runs/my-trip
```

Open the address that it shows (`http://127.0.0.1:8737/`).

1. Change the fields in the **Search** panel.
2. Click **Check cost**. The report shows how many searches the new trip can use.
3. Click **Search**. When the search is complete, the report shows the new results.

<p align="center">
<img src="docs/images/search-check-cost.png" alt="The Search panel after Check cost: up to 9 searches, 209 left this month" width="820">
</p>

The server accepts requests from your own computer only. It stops after 30 minutes with no activity.

## Read the report

<p align="center">
<img src="docs/images/report-dark.png" alt="The same report in the dark theme" width="820">
</p>

- **The verdict** at the top tells you which option to book.
- **The map** shows the routes of the top three options.
- **Click an option** (or its button under the map) to select it. The selected option and its route show in orange.
- **Each option** shows the flights, the connection times and the total price with bags.
- **A price with "+"** (for example, `€436+`) is not final. The bag fees for this option are not confirmed.
- **Book with …** opens the booking page on Google Flights.
- Use the theme button (top right) to change between light and dark.

## Use it from Claude Code

The `skill/fare-scout` folder is a Claude Code skill. Link it into your skills folder:

```sh
ln -s "$PWD/skill/fare-scout" ~/.claude/skills/fare-scout
```

Then type a trip in plain words:

```
/fare-scout Warsaw to Canada around 10 February, one checked bag
```

The skill writes the trip file, checks the cost, runs the search and writes the verdict.

## Other commands

| Command | What it does |
| --- | --- |
| `bin/farescout render runs/my-trip` | Make the report again from the saved results. |
| `bin/farescout verdict runs/my-trip --text "…"` | Put a one-line verdict at the top of the report. |

## Settings

| Variable | Default | What it controls |
| --- | --- | --- |
| `SERPAPI_API_KEY` | none | Your SerpApi key. |
| `FARESCOUT_HOME` | `~/.farescout` | The folder for the key, the cache and the search count. |
| `FARESCOUT_MONTHLY_QUOTA` | `250` | Your searches each month. |
| `FARESCOUT_MONTHLY_RESERVE` | `20` | Searches that fare-scout never uses. |
| `FARESCOUT_DAILY_RUNS` | `10` | Runs from the report each day. |

## Run the tests

```sh
python3 -m unittest discover -s tests -t .
```

`SPEC.md` is the full specification.

## Data sources

- Airports: [OurAirports](https://ourairports.com/data/) (public domain).
- Land outline: [Natural Earth](https://www.naturalearthdata.com/) 1:110m (public domain).
- `tools/build_geodata.py` makes the files in `farescout/data/`.
