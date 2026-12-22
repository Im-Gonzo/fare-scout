from dataclasses import dataclass, asdict
from datetime import date
import re

MAX_VIA = 6


class TripSpecError(ValueError):
    pass


@dataclass(frozen=True)
class DateWindow:
    earliest: date
    latest: date


@dataclass(frozen=True)
class Stopover:
    place: tuple[str, ...]
    min_nights: int
    max_nights: int


@dataclass(frozen=True)
class Passengers:
    adults: int = 1
    children: int = 0
    infants_in_seat: int = 0
    infants_on_lap: int = 0

    @property
    def bag_travelers(self):
        return self.adults + self.children + self.infants_in_seat


@dataclass(frozen=True)
class BagNeed:
    carry_on: int = 0
    checked: int = 0


def _mapping(value, field):
    if not isinstance(value, dict):
        raise TripSpecError(f"{field}: expected an object")
    return value


def _count(value, field, minimum=0):
    if type(value) is not int or value < minimum:
        raise TripSpecError(f"{field}: expected an integer >= {minimum}")
    return value


def _places(value, field):
    if not isinstance(value, list) or not value or any(not isinstance(x, str) or not re.fullmatch(r'(?:[A-Z]{3}|/[mg]/\w+)', x) for x in value):
        raise TripSpecError(f"{field}: invalid place list")
    return tuple(value)


def _window(value, field):
    value = _mapping(value, field)
    dates = []
    for key in ('earliest', 'latest'):
        s = value.get(key)
        try:
            if not isinstance(s, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', s):
                raise ValueError('expected ISO date')
            dates.append(date.fromisoformat(s))
        except ValueError as exc:
            raise TripSpecError(f"{field}.{key}: invalid date") from exc
    if dates[0] > dates[1]:
        raise TripSpecError(f"{field}: earliest exceeds latest")
    return DateWindow(*dates)


@dataclass(frozen=True)
class TripSpec:
    origin: tuple[str, ...]
    destination: tuple[str, ...]
    stopovers: tuple[Stopover, ...]
    depart: DateWindow
    return_window: DateWindow | None
    passengers: Passengers
    bags: BagNeed
    cabin: str
    max_stops: int | None
    currency: str
    hl: str
    gl: str
    max_searches: int
    detail_lookups: int
    min_self_transfer_minutes: int
    via: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, d):
        d = _mapping(d, 'trip')
        origin = _places(d.get('origin'), 'origin')
        destination = _places(d.get('destination'), 'destination')
        depart = _window(d.get('depart'), 'depart')
        ret = _window(d['return'], 'return') if d.get('return') is not None else None
        stops = d.get('stopovers', [])
        if not isinstance(stops, list):
            raise TripSpecError('stopovers: expected a list')
        raw_via = d.get('via', [])
        via = () if raw_via == [] else _places(raw_via, 'via')
        if len(via) > MAX_VIA:
            raise TripSpecError(f'via: expected at most {MAX_VIA} places')
        if via and (stops or ret):
            raise TripSpecError('via: cannot be combined with stopovers or return')
        if ret and ret.earliest < depart.earliest:
            raise TripSpecError('return.earliest: precedes departure')
        stopovers = []
        for i, item in enumerate(stops):
            field = f'stopovers[{i}]'
            item = _mapping(item, field)
            place = _places(item.get('place'), field + '.place')
            low = _count(item.get('min_nights'), field + '.min_nights', 1)
            high = _count(item.get('max_nights'), field + '.max_nights')
            if low > high:
                raise TripSpecError(f'{field}: min_nights exceeds max_nights')
            stopovers.append(Stopover(place, low, high))
        p = _mapping(d.get('passengers', {}), 'passengers')
        passengers = Passengers(*(_count(p.get(k, default), 'passengers.' + k, 1 if k == 'adults' else 0) for k, default in [('adults', 1), ('children', 0), ('infants_in_seat', 0), ('infants_on_lap', 0)]))
        if passengers.infants_on_lap > passengers.adults:
            raise TripSpecError('passengers.infants_on_lap: exceeds adults')
        b = _mapping(d.get('bags', {}), 'bags')
        bags = BagNeed(*(_count(b.get(k, 0), 'bags.' + k) for k in ('carry_on', 'checked')))
        cabin = d.get('cabin', 'economy')
        if cabin not in ('economy', 'premium_economy', 'business', 'first'):
            raise TripSpecError('cabin: invalid value')
        max_stops = d.get('max_stops')
        if max_stops is not None and (type(max_stops) is not int or max_stops not in (0, 1, 2)):
            raise TripSpecError('max_stops: invalid value')
        budget = _mapping(d.get('budget', {}), 'budget')
        max_searches = _count(budget.get('max_searches', 10), 'budget.max_searches', 1)
        detail = _count(budget.get('detail_lookups', 3), 'budget.detail_lookups')
        transfer = _count(d.get('min_self_transfer_minutes', 180), 'min_self_transfer_minutes')
        fields = [d.get('currency', 'USD'), d.get('hl', 'en'), d.get('gl', 'us')]
        for name, value in zip(('currency', 'hl', 'gl'), fields):
            if not isinstance(value, str) or not value:
                raise TripSpecError(f'{name}: expected a nonempty string')
        return cls(origin, destination, tuple(stopovers), depart, ret, passengers, bags,
                   cabin, max_stops, *fields, max_searches, detail, transfer, via)

    def to_dict(self):
        def window(w):
            return {'earliest': w.earliest.isoformat(), 'latest': w.latest.isoformat()}
        return {'origin': list(self.origin), 'destination': list(self.destination), 'via': list(self.via),
                'stopovers': [{'place': list(s.place), 'min_nights': s.min_nights, 'max_nights': s.max_nights} for s in self.stopovers],
                'depart': window(self.depart), 'return': window(self.return_window) if self.return_window else None,
                'passengers': asdict(self.passengers), 'bags': asdict(self.bags), 'cabin': self.cabin,
                'max_stops': self.max_stops, 'currency': self.currency, 'hl': self.hl, 'gl': self.gl,
                'budget': {'max_searches': self.max_searches, 'detail_lookups': self.detail_lookups},
                'min_self_transfer_minutes': self.min_self_transfer_minutes}
