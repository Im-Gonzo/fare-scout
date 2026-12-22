from dataclasses import dataclass
from .bags import BagPolicy, parse_baggage


@dataclass(frozen=True)
class Segment:
    flight_number: str
    airline: str
    departure_airport: str
    arrival_airport: str
    departure_time: str
    arrival_time: str
    duration_min: int


@dataclass(frozen=True)
class Layover:
    airport: str
    duration_min: int
    overnight: bool


@dataclass(frozen=True)
class Itinerary:
    price: float
    total_duration_min: int
    segments: tuple[Segment, ...]
    layovers: tuple[Layover, ...]
    trip_type: str
    departure_token: str | None
    booking_token: str | None
    is_best: bool

    @property
    def stops(self):
        return len(self.segments) - 1

    @property
    def signature(self):
        return tuple((s.flight_number, s.departure_time) for s in self.segments)

    @property
    def departure_time(self):
        return self.segments[0].departure_time

    @property
    def arrival_time(self):
        return self.segments[-1].arrival_time


def parse_itineraries(resp):
    results = {}
    for key, best in (('best_flights', True), ('other_flights', False)):
        for item in resp.get(key) or []:
            price = item.get('price')
            if isinstance(price, bool) or not isinstance(price, (int, float)):
                continue
            segments = tuple(Segment(f.get('flight_number'), f.get('airline'), (f.get('departure_airport') or {}).get('id'), (f.get('arrival_airport') or {}).get('id'), (f.get('departure_airport') or {}).get('time'), (f.get('arrival_airport') or {}).get('time'), f.get('duration', 0)) for f in (item.get('flights') or []))
            if not segments or any(not all((s.departure_airport, s.arrival_airport, s.departure_time, s.arrival_time)) for s in segments):
                continue
            layovers = tuple(Layover(l.get('id'), l.get('duration', 0), bool(l.get('overnight', False))) for l in (item.get('layovers') or []))
            it = Itinerary(price, item.get('total_duration', 0), segments, layovers, item.get('type'), item.get('departure_token'), item.get('booking_token'), best)
            if it.signature not in results or it.price < results[it.signature].price:
                results[it.signature] = it
    return list(results.values())


@dataclass(frozen=True)
class BookingOption:
    seller: str
    is_airline: bool
    price: float | None
    option_title: str | None
    baggage: BagPolicy
    separate_tickets: bool
    flight_numbers: tuple[str, ...]
    booking_request: dict | None = None


def _booking_request(entry):
    request = entry.get('booking_request')
    if isinstance(request, dict):
        url = request.get('url')
        post_data = request.get('post_data')
        if isinstance(url, str) and isinstance(post_data, str):
            return {'url': url, 'post_data': post_data}
    return None


def _booking_price(entry):
    price = entry.get('price')
    return price if type(price) in (int, float) else None


def parse_booking_options(resp):
    result = []
    for entry in resp.get('booking_options') or []:
        separate = bool(entry.get('separate_tickets', False))
        a = entry.get('departing' if separate else 'together') or {}
        b = (entry.get('returning') or {}) if separate else {}
        price = _booking_price(a)
        if separate:
            returning_price = _booking_price(b)
            price = price + returning_price if price is not None and returning_price is not None else None
        seller = a.get('book_with', '')
        if separate and b.get('book_with') and b['book_with'] != seller:
            seller += ' + ' + b['book_with']
        result.append(BookingOption(
            seller, bool(a.get('airline')) and (not separate or bool(b.get('airline'))),
            price, a.get('option_title'), parse_baggage(a.get('baggage_prices') or []),
            separate, tuple(a.get('marketed_as') or []) + tuple(b.get('marketed_as') or []),
            _booking_request(a),
        ))
    return sorted(result, key=lambda o: (o.price is None, o.price if o.price is not None else 0))


@dataclass(frozen=True)
class PriceInsights:
    lowest_price: float | None
    price_level: str | None
    typical_low: float | None
    typical_high: float | None


def parse_price_insights(resp):
    p = resp.get('price_insights')
    if not p:
        return None
    typical = p.get('typical_price_range') or [None, None]
    return PriceInsights(p.get('lowest_price'), p.get('price_level'), typical[0], typical[1])


def search_url(resp):
    metadata = resp.get('search_metadata')
    url = metadata.get('google_flights_url') if isinstance(metadata, dict) else None
    return url if isinstance(url, str) else None
