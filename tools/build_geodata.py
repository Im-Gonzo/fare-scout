"""Build fare-scout's compact geodata from public-domain sources.

airports.csv: OurAirports (public domain), scheduled-service airports with an IATA code.
land_2deg.txt: Natural Earth 1:110m land (public domain), rasterised to a 2-degree grid.
"""
import csv, json, re, sys
from pathlib import Path

airports_src, land_src, out_dir = sys.argv[1], sys.argv[2], Path(sys.argv[3])
CITY_FIX = {"AMS": "Amsterdam", "CDG": "Paris", "ORY": "Paris", "DFW": "Dallas", "YYZ": "Toronto",
            "YUL": "Montreal", "LHR": "London", "LGW": "London", "STN": "London", "FCO": "Rome",
            "MXP": "Milan", "IAD": "Washington", "EWR": "Newark", "NRT": "Tokyo", "HND": "Tokyo",
            "ICN": "Seoul", "PEK": "Beijing", "KIX": "Osaka", "GRU": "São Paulo", "EZE": "Buenos Aires"}
rows = []
with open(airports_src, newline="", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        code = r["iata_code"].strip()
        if not re.fullmatch(r"[A-Z]{3}", code) or r["scheduled_service"] != "yes":
            continue
        if r["type"] not in ("large_airport", "medium_airport", "small_airport"):
            continue
        city = CITY_FIX.get(code) or re.split(r"\s*[(/,]", r["municipality"].strip())[0] or code
        rows.append((code, city, r["iso_country"], round(float(r["latitude_deg"]), 3), round(float(r["longitude_deg"]), 3)))
rows.sort()
seen, unique = set(), []
for row in rows:
    if row[0] not in seen:
        seen.add(row[0]); unique.append(row)
out_dir.mkdir(parents=True, exist_ok=True)
with open(out_dir / "airports.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["iata", "city", "country", "lat", "lon"]); w.writerows(unique)

geo = json.load(open(land_src))
rings = []
for feat in geo["features"]:
    g = feat["geometry"]
    for poly in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
        rings.append(poly[0])
def inside(x, y, ring):
    c, j = False, len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]; xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c
lines = ["# 2-degree land grid. Row r covers lat 80-2r..78-2r (north first); column c covers lon -180+2c..-178+2c. 1 = land."]
for r in range(70):
    lat = 80 - 2 * r - 1
    lines.append("".join("1" if any(inside(-180 + 2 * c + 1, lat, ring) for ring in rings) else "0" for c in range(180)))
(out_dir / "land_2deg.txt").write_text("\n".join(lines) + "\n")
print(len(unique), "airports")
