"""Local airport and world map data for report maps."""
import csv
from dataclasses import dataclass
from functools import cache
from pathlib import Path

_DATA = Path(__file__).parent / 'data'

WORLD_SCALE = 4
WORLD_NORTH = 84
WORLD_SOUTH = -60
WORLD_WIDTH = 1440
WORLD_HEIGHT = 576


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


def project(lat, lon):
    return (float((lon + 180) * WORLD_SCALE),
            float((WORLD_NORTH - lat) * WORLD_SCALE))


@cache
def land_path():
    with (_DATA / 'land_110m.txt').open(encoding='utf-8') as source:
        next(source)
        return source.readline().rstrip('\r\n')
