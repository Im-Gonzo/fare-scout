"""Local airport and land-grid data for report maps."""
import csv
from dataclasses import dataclass
from functools import cache
from pathlib import Path

_DATA = Path(__file__).parent / 'data'


@dataclass(frozen=True)
class Airport:
    iata: str
    city: str
    country: str
    lat: float
    lon: float


@cache
def _airports():
    with (_DATA / 'airports.csv').open(encoding='utf-8', newline='') as source:
        return {row['iata']: Airport(row['iata'], row['city'], row['country'],
                                     float(row['lat']), float(row['lon']))
                for row in csv.DictReader(source)}


def airport(iata):
    return _airports().get(iata)


@cache
def land_cells():
    lines = (_DATA / 'land_2deg.txt').read_text(encoding='utf-8').splitlines()
    return frozenset((r, c) for r, line in enumerate(lines[1:])
                     for c, value in enumerate(line) if value == '1')
