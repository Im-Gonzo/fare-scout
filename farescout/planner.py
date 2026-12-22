from datetime import timedelta
import json


def primary_date(window):
    return window.earliest + timedelta(days=(window.latest - window.earliest).days // 2)


def date_order(window):
    preferred = dict.fromkeys((primary_date(window), window.earliest, window.latest))
    remaining = (
        window.earliest + timedelta(days=offset)
        for offset in range(1, (window.latest - window.earliest).days)
    )
    return [*preferred, *(day for day in remaining if day not in preferred)]


def base_params(spec):
    cabins = ('economy', 'premium_economy', 'business', 'first')
    params = {
        'engine': 'google_flights',
        'currency': spec.currency,
        'hl': spec.hl,
        'gl': spec.gl,
        'travel_class': str(cabins.index(spec.cabin) + 1),
        'adults': str(spec.passengers.adults),
        'children': str(spec.passengers.children),
        'infants_in_seat': str(spec.passengers.infants_in_seat),
        'infants_on_lap': str(spec.passengers.infants_on_lap),
        'sort_by': '2',
    }
    if spec.max_stops is not None:
        params['stops'] = str(spec.max_stops + 1)
    return params


def oneway_params(spec, frm, to, day):
    return {
        **base_params(spec),
        'type': '2',
        'departure_id': ','.join(frm),
        'arrival_id': ','.join(to),
        'outbound_date': day.isoformat(),
    }


def through_params(spec, day, return_day=None):
    params = oneway_params(spec, spec.origin, spec.destination, day)
    if return_day is not None:
        params.update(type='1', return_date=return_day.isoformat())
    return params


def legs(spec):
    places = [spec.origin, *(stop.place for stop in spec.stopovers), spec.destination]
    if spec.return_window:
        places.append(spec.origin)
    return list(zip(places, places[1:]))


def multicity_params(spec, days):
    chain = [
        {'departure_id': ','.join(frm), 'arrival_id': ','.join(to), 'date': day.isoformat()}
        for (frm, to), day in zip(legs(spec), days, strict=True)
    ]
    return {**base_params(spec), 'type': '3', 'multi_city_json': json.dumps(chain)}


def max_live(spec):
    return spec.max_searches + spec.detail_lookups
