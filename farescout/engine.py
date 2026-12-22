from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
import hashlib
from itertools import product
import json

from .client import BudgetExceeded, SerpApiError, month_usage, monthly_quota, monthly_reserve
from .cost import add, bag_cost, fixed
from .normalize import (
    BookingOption,
    Itinerary,
    parse_booking_options,
    parse_itineraries,
    parse_price_insights,
    search_url,
)
from .planner import date_order, legs, max_live, multicity_params, oneway_params, primary_date, through_params

MAX_PROPOSALS_PER_SEARCH = 5
MAX_PROPOSALS = 20
MAX_SPLIT_OPTIONS_PER_LEG = 25
MAX_VIA_COMBOS = 3
VIA_ARRIVAL_SAMPLE = 3
MAX_VIA_DATES = 2
BOOKING_TOLERANCE = 0.03


@dataclass(frozen=True)
class _Flight:
    itinerary: Itinerary
    params: dict
    url: str | None

    @property
    def price(self):
        return self.itinerary.price

    @property
    def arrival_day(self):
        return date.fromisoformat(self.itinerary.arrival_time[:10])

    @property
    def arrival_airport(self):
        return self.itinerary.segments[-1].arrival_airport

    @property
    def departure_airport(self):
        return self.itinerary.segments[0].departure_airport


@dataclass(frozen=True)
class _Ticket:
    flights: tuple[_Flight, ...]
    directions: int = 1
    booking: BookingOption | None = None

    @property
    def fare(self):
        return self.booking.price if self.booking else self.flights[0].price


@dataclass(frozen=True)
class _Proposal:
    strategy: str
    tickets: tuple[_Ticket, ...]

    @property
    def fare(self):
        return sum(ticket.fare for ticket in self.tickets)


def _price(item):
    return item.price


def _flights(response, params):
    url = search_url(response)
    return [_Flight(item, params, url) for item in sorted(parse_itineraries(response), key=_price)]


class _LookupStage:
    def __init__(self, client, limit, budget_note, notes, insights):
        self.client = client
        self.limit = limit
        self.start = client.live_count
        self.budget_note = budget_note
        self.notes = notes
        self.insights = insights
        self.blocked = False

    @property
    def remaining(self):
        return self.limit - (self.client.live_count - self.start)

    def search(self, params):
        if self.blocked:
            return None
        try:
            if self.remaining <= 0:
                raise BudgetExceeded(self.budget_note)
            response = self.client.search(params)
        except BudgetExceeded:
            self.notes.append(self.budget_note)
            self.blocked = True
            return None
        except SerpApiError as exc:
            self.notes.append(str(exc))
            return None

        insight = parse_price_insights(response)
        if insight is not None:
            self.insights.append(asdict(insight))
        return response

    def flights(self, params):
        response = self.search(params)
        return _flights(response, params) if response is not None else []


def _one_ticket(stage, params, directions):
    flights = stage.flights(params)[:MAX_PROPOSALS_PER_SEARCH]
    return [_Proposal('one_ticket', (_Ticket((flight,), directions),)) for flight in flights]


def _split_proposal(strategy, flights):
    return _Proposal(strategy, tuple(_Ticket((flight,)) for flight in flights))


def _connects(first, second, transfer, *, same_airport=False):
    arrival = datetime.fromisoformat(first.itinerary.arrival_time)
    departure = datetime.fromisoformat(second.itinerary.departure_time)
    if departure < arrival + transfer:
        return False
    return (
        first.arrival_airport == second.departure_airport
        or (not same_airport and arrival.date() != departure.date())
    )


def _via_proposals(spec, stage, day):
    first = stage.flights(oneway_params(spec, spec.origin, spec.via, day))
    sample = [flight for flight in first if flight.arrival_airport in spec.via][:VIA_ARRIVAL_SAMPLE]
    arrival_days = sorted({flight.arrival_day for flight in sample})[:MAX_VIA_DATES]
    second = []
    for arrival in arrival_days:
        second.extend(stage.flights(oneway_params(spec, spec.via, spec.destination, arrival)))
    second.sort(key=_price)

    transfer = timedelta(minutes=spec.min_self_transfer_minutes)
    candidates = (
        _split_proposal('via_split', (a, b))
        for a, b in product(first[:MAX_SPLIT_OPTIONS_PER_LEG], second[:MAX_SPLIT_OPTIONS_PER_LEG])
        if _connects(a, b, transfer, same_airport=True)
    )
    return sorted(candidates, key=lambda proposal: proposal.fare)[:MAX_VIA_COMBOS]


def _through_proposals(spec, stage, depart, return_day):
    def search(day):
        back = max(return_day, day) if return_day is not None else None
        return _one_ticket(stage, through_params(spec, day, back), 2 if back is not None else 1)

    yield from search(depart)
    if spec.via:
        yield from _via_proposals(spec, stage, depart)
    if not stage.blocked:
        for day in date_order(spec.depart)[1:]:
            yield from search(day)
            if stage.blocked:
                break


def _cheapest_split(options, transfer):
    # Only the cheapest path ending at each flight matters for the next connection.
    paths = [(flight.price, (flight,)) for flight in options[0]]
    for flights in options[1:]:
        next_paths = []
        for flight in flights:
            previous = min(
                (path for path in paths if _connects(path[1][-1], flight, transfer)),
                key=lambda path: path[0],
                default=None,
            )
            if previous is not None:
                fare, chosen = previous
                next_paths.append((fare + flight.price, (*chosen, flight)))
        if not next_paths:
            return ()
        paths = next_paths
    return min(paths, key=lambda path: path[0])[1]


def _stopover_proposals(spec, stage, depart, return_day):
    days = [depart]
    options = []
    for index, (frm, to) in enumerate(legs(spec)):
        if index:
            previous_day = options[-1][0].arrival_day if options[-1] else days[-1]
            if index <= len(spec.stopovers):
                days.append(previous_day + timedelta(days=spec.stopovers[index - 1].min_nights))
            else:
                days.append(max(return_day, previous_day))
        flights = stage.flights(oneway_params(spec, frm, to, days[-1])) if all(options) else []
        options.append(flights)

    if all(options):
        chosen = _cheapest_split(options, timedelta(minutes=spec.min_self_transfer_minutes))
        if chosen:
            yield _split_proposal('split_tickets', chosen)
    yield from _one_ticket(stage, multicity_params(spec, days), len(days))


def _estimate_bags(spec, policy, directions):
    return bag_cost(policy, spec.bags, spec.passengers.bag_travelers, directions)


def _booking_option(spec, response, directions):
    def score(option):
        bags = _estimate_bags(spec, option.baggage, directions)
        return bool(bags.unknown), option.price + bags.low

    options = (option for option in parse_booking_options(response) if option.price is not None)
    return min(options, key=score, default=None)


def _confirm_ticket(spec, stage, ticket):
    flights = list(ticket.flights)
    params = flights[0].params
    while len(flights) < ticket.directions:
        item = flights[-1].itinerary
        if item.booking_token or not item.departure_token:
            stage.notes.append('Missing departure token for the next ticket leg')
            return None
        response = stage.search({**params, 'departure_token': item.departure_token})
        if response is None:
            return None
        choices = _flights(response, params)
        if not choices:
            stage.notes.append('No itineraries for the next ticket leg')
            return None
        flights.append(choices[0])

    token = flights[-1].itinerary.booking_token
    if not token:
        stage.notes.append('Missing booking token for the ticket')
        return None
    response = stage.search({**params, 'booking_token': token})
    if response is None:
        return None
    option = _booking_option(spec, response, ticket.directions)
    if option is None:
        stage.notes.append('No priced booking options for the ticket')
        return None
    return _Ticket(tuple(flights), ticket.directions, option)


def _confirm_proposal(spec, stage, proposal):
    tickets = []
    for ticket in proposal.tickets:
        confirmed = _confirm_ticket(spec, stage, ticket)
        if confirmed is None:
            return proposal
        tickets.append(confirmed)
    return _Proposal(proposal.strategy, tuple(tickets))


def _proposal_bags(spec, proposal):
    bags = fixed(0)
    for ticket in proposal.tickets:
        policy = ticket.booking.baggage if ticket.booking else None
        bags = add(bags, _estimate_bags(spec, policy, ticket.directions))
    return bags


def _check_details(spec, stage, proposals):
    lowest_confirmed = None
    for index, proposal in enumerate(proposals):
        if stage.blocked or (
            lowest_confirmed is not None
            and proposal.fare * (1 - BOOKING_TOLERANCE) >= lowest_confirmed
        ):
            break
        if sum(ticket.directions for ticket in proposal.tickets) > stage.remaining:
            continue
        checked = _confirm_proposal(spec, stage, proposal)
        proposals[index] = checked
        if all(ticket.booking for ticket in checked.tickets):
            bags = _proposal_bags(spec, checked)
            if not bags.unknown:
                total = checked.fare + bags.low
                lowest_confirmed = total if lowest_confirmed is None else min(lowest_confirmed, total)
    return lowest_confirmed


def _estimate_dict(value):
    return {'low': value.low, 'high': value.high, 'unknown': list(value.unknown)}


def _leg_dict(flight):
    item = flight.itinerary
    return {
        'date': item.departure_time[:10],
        'from': flight.departure_airport,
        'to': flight.arrival_airport,
        'duration_min': item.total_duration_min,
        'stops': item.stops,
        'segments': [asdict(segment) for segment in item.segments],
        'layovers': [asdict(layover) for layover in item.layovers],
        'google_flights_url': flight.url,
    }


def _booking_dict(option):
    if option is None:
        return None
    return {
        'seller': option.seller,
        'is_airline': option.is_airline,
        'price': option.price,
        'option_title': option.option_title,
        'baggage_raw': list(option.baggage.raw),
        'booking_request': option.booking_request,
    }


def _price_state(booked, total, lowest_confirmed):
    if booked and not total.unknown:
        return 'confirmed'
    bound = total.low if booked else total.low * (1 - BOOKING_TOLERANCE)
    return 'cannot_win' if lowest_confirmed is not None and bound >= lowest_confirmed else 'could_win'


def _proposal_dict(spec, proposal, lowest_confirmed):
    bags = _proposal_bags(spec, proposal)
    fare = proposal.fare
    total = add(fixed(fare), bags)
    output_legs = []
    tickets = []
    for ticket in proposal.tickets:
        start = len(output_legs)
        output_legs.extend(_leg_dict(flight) for flight in ticket.flights)
        tickets.append({
            'legs': list(range(start, len(output_legs))),
            'fare': ticket.fare,
            'booking': _booking_dict(ticket.booking),
        })
    flags = []
    if proposal.strategy != 'one_ticket':
        flags.append('self_transfer')
    if any(len(ticket.flights) < ticket.directions for ticket in proposal.tickets):
        flags.append('later legs not selected')
    booked = all(ticket.booking for ticket in proposal.tickets)
    return {
        'strategy': proposal.strategy,
        'price_state': _price_state(booked, total, lowest_confirmed),
        'fare': fare,
        'bags': _estimate_dict(bags),
        'total': _estimate_dict(total),
        'flags': flags,
        'legs': output_legs,
        'tickets': tickets,
    }


def _rank_proposals(proposals):
    proposals.sort(key=lambda proposal: (
        proposal['total']['low'],
        len(proposal['total']['unknown']),
        sum(leg['duration_min'] for leg in proposal['legs']),
    ))
    for index, proposal in enumerate(proposals):
        if proposal['price_state'] == 'confirmed':
            proposals.insert(0, proposals.pop(index))
            break
    for rank, proposal in enumerate(proposals, 1):
        proposal['rank'] = rank
    return proposals


def run_trip(spec, client, now):
    notes = []
    insights = []
    start_live = client.live_count
    start_cached = client.cached_count
    stage = _LookupStage(client, spec.max_searches, 'Search budget exhausted', notes, insights)
    depart = primary_date(spec.depart)
    return_day = primary_date(spec.return_window) if spec.return_window else None
    search = _stopover_proposals if spec.stopovers else _through_proposals
    proposals = sorted(search(spec, stage, depart, return_day), key=lambda proposal: proposal.fare)
    proposals = proposals[:MAX_PROPOSALS]

    details = _LookupStage(client, spec.detail_lookups, 'Detail search budget exhausted', notes, insights)
    lowest_confirmed = _check_details(spec, details, proposals)
    output = [_proposal_dict(spec, proposal, lowest_confirmed) for proposal in proposals]
    trip = spec.to_dict()
    spec_hash = hashlib.sha256(json.dumps(trip, sort_keys=True).encode()).hexdigest()
    utc = now.astimezone(timezone.utc) if now.tzinfo else now.replace(tzinfo=timezone.utc)
    return {
        'schema_version': 2,
        'spec_hash': spec_hash,
        'run_id': f'{utc:%Y%m%dT%H%M%SZ}-{spec_hash[:8]}',
        'generated_at': now.isoformat(),
        'currency': spec.currency,
        'trip': trip,
        'searches': {
            'live': client.live_count - start_live,
            'cached': client.cached_count - start_cached,
            'max_live': max_live(spec),
            'month_used': month_usage(client.ledger_path, now),
            'month_quota': monthly_quota(),
            'month_reserve': monthly_reserve(),
        },
        'price_insights': insights,
        'notes': notes,
        'proposals': _rank_proposals(output),
    }
