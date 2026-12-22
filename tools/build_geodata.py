"""Build fare-scout's compact geodata from public-domain sources.

airports.csv: OurAirports (public domain), scheduled-service airports with an IATA code.
land_110m.txt: Natural Earth 1:110m land (public domain) as one SVG path for a whole-world map.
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

# Whole-world equirectangular land outline. Must match farescout.geo.project.
SCALE, NORTH, SOUTH = 4, 84, -60
geo = json.load(open(land_src))
def project(lon, lat):
    return round((lon + 180) * SCALE), round((NORTH - lat) * SCALE)
subpaths = []
for feat in geo["features"]:
    g = feat["geometry"]
    for poly in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
        ring = poly[0]
        if max(lat for _, lat in ring) < SOUTH:
            continue  # Antarctica sits below the map
        points = []
        for lon, lat in ring:
            point = project(lon, max(lat, SOUTH))
            if not points or point != points[-1]:
                points.append(point)
        if len(points) < 4:
            continue
        (x0, y0), steps = points[0], []
        for (xa, ya), (xb, yb) in zip(points, points[1:]):
            steps.append(f"{xb - xa} {yb - ya}")
        subpaths.append(f"M{x0} {y0}l" + " ".join(steps) + "z")
header = (f"# Natural Earth 1:110m land (public domain), SVG path in world coordinates: "
          f"x = (lon + 180) * {SCALE}, y = ({NORTH} - lat) * {SCALE}. Rings below {-SOUTH}S dropped.")
(out_dir / "land_110m.txt").write_text(header + "\n" + "".join(subpaths) + "\n")
print(len(unique), "airports,", len(subpaths), "land rings")
