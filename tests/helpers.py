import json
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures" / "raw"


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def base_trip(**overrides) -> dict:
    trip = {
        "origin": ["WAW"],
        "destination": ["GDL"],
        "depart": {"earliest": "2027-02-10", "latest": "2027-02-10"},
    }
    trip.update(overrides)
    return trip
