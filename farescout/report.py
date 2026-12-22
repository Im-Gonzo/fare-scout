"""Render a self-contained, static fare report."""
CSS = '/* Fare Scout v1 — tokens + components, copied from the Fare Scout design system */\n:root{--paper:#f6f3ec;--surface:#fffdf8;--sunken:#ece7dc;--ink:#1d1b17;--ink-muted:#5f5a50;--rule:#d6cfc0;--signal:#b4410c;--signal-tint:#f8e3d4;--route:#1f4e79;--route-tint:#e1eaf3;--caution:#7a5200;--caution-tint:#f6e7c4;--space-1:4px;--space-2:8px;--space-3:12px;--space-4:16px;--space-6:24px;--space-8:32px;--radius-sm:4px;--radius-md:8px;--radius-lg:12px;--radius-pill:999px;--font-sans:"IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif;--font-mono:"IBM Plex Mono", ui-monospace, "SF Mono", Menlo, monospace;}\n[data-theme="light"]{--paper:#f6f3ec;--surface:#fffdf8;--sunken:#ece7dc;--ink:#1d1b17;--ink-muted:#5f5a50;--rule:#d6cfc0;--signal:#b4410c;--signal-tint:#f8e3d4;--route:#1f4e79;--route-tint:#e1eaf3;--caution:#7a5200;--caution-tint:#f6e7c4;}\n[data-theme="dark"]{--paper:#15140f;--surface:#1e1c17;--sunken:#27241e;--ink:#f1ece2;--ink-muted:#aba395;--rule:#3b372f;--signal:#ff9259;--signal-tint:#3b2417;--route:#93bde8;--route-tint:#1a2938;--caution:#e9b44c;--caution-tint:#382c12;}\n\n/* Fare Scout components. Plain CSS on tokens.css; class prefix fs-. Borders, not shadows. */\nbody { margin: 0; background: var(--paper); color: var(--ink); font-family: var(--font-sans); }\n.fs-mono { font-family: var(--font-mono); font-variant-numeric: tabular-nums; }\n.fs-muted { color: var(--ink-muted); }\n.fs-eyebrow { font: 600 11px/16px var(--font-sans); letter-spacing: 0.08em; text-transform: uppercase; color: var(--ink-muted); }\n\n/* Badge */\n.fs-badge { display: inline-flex; align-items: center; gap: var(--space-1); padding: 2px var(--space-2);\n  border-radius: var(--radius-pill); border: 1px solid transparent; font: 500 12px/16px var(--font-sans); white-space: nowrap; }\n.fs-badge--cheapest { background: var(--signal); color: var(--surface); }\n.fs-badge--verified { background: var(--ink); color: var(--paper); }\n.fs-badge--estimated { border: 1px dashed var(--ink-muted); color: var(--ink-muted); }\n.fs-badge--risk { background: var(--caution-tint); border-color: var(--caution); color: var(--ink); }\n.fs-badge--risk::before { content: "!"; display: inline-grid; place-items: center; width: 14px; height: 14px;\n  border-radius: var(--radius-pill); background: var(--caution); color: var(--caution-tint); font-weight: 700; font-size: 10px; }\n.fs-badge--info { background: var(--route-tint); color: var(--ink); }\n\n/* PriceTag */\n.fs-price { display: grid; gap: var(--space-2); justify-items: end; text-align: right; }\n.fs-price__total { font: 600 28px/32px var(--font-mono); letter-spacing: -0.01em; font-variant-numeric: tabular-nums; }\n.fs-price--hero .fs-price__total { font-size: 44px; line-height: 48px; letter-spacing: -0.02em; color: var(--signal); }\n.fs-price--estimated .fs-price__total { text-decoration: underline dashed var(--ink-muted) 2px; text-underline-offset: 6px; }\n.fs-price__breakdown { display: grid; grid-template-columns: auto auto; gap: 2px var(--space-4); margin: 0;\n  padding: var(--space-2) var(--space-3); background: var(--sunken); border-radius: var(--radius-md); font: 400 13px/18px var(--font-sans); }\n.fs-price__breakdown dt { color: var(--ink-muted); text-align: left; }\n.fs-price__breakdown dd { margin: 0; font-family: var(--font-mono); font-variant-numeric: tabular-nums; }\n.fs-price__breakdown .is-total { border-top: 1px solid var(--rule); padding-top: 2px; font-weight: 600; color: var(--ink); }\n.fs-price__unknown { margin: 0; padding: 0; list-style: none; font: 400 12px/16px var(--font-sans); color: var(--caution); }\n\n/* LegRow — departure-board line */\n.fs-leg { display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: var(--space-3); }\n.fs-leg__end { display: grid; gap: 0; }\n.fs-leg__time { font: 600 20px/24px var(--font-mono); font-variant-numeric: tabular-nums; }\n.fs-leg__time sup { font-size: 11px; color: var(--signal); margin-left: 2px; }\n.fs-leg__iata { font: 500 14px/20px var(--font-mono); color: var(--ink-muted); }\n.fs-leg__end--arr { text-align: right; }\n.fs-leg__path { display: grid; gap: var(--space-1); }\n.fs-leg__line { position: relative; height: 2px; background: var(--route); margin: 0 var(--space-1); }\n.fs-leg__stop { position: absolute; top: -4px; width: 10px; height: 10px; border-radius: var(--radius-pill);\n  background: var(--surface); border: 2px solid var(--route); box-sizing: border-box; transform: translateX(-50%); }\n.fs-leg__meta { display: flex; flex-wrap: wrap; justify-content: center; gap: var(--space-1) var(--space-2);\n  font: 400 13px/18px var(--font-sans); color: var(--ink-muted); }\n.fs-chip { font: 500 12px/16px var(--font-mono); padding: 1px 6px; border-radius: var(--radius-sm); background: var(--sunken); color: var(--ink); }\n.fs-chip--overnight { background: var(--route-tint); }\n.fs-leg__flights { grid-column: 1 / -1; font: 400 12px/16px var(--font-mono); color: var(--ink-muted); }\n\n/* ProposalCard */\n.fs-card { background: var(--surface); border: 1px solid var(--rule); border-radius: var(--radius-lg); padding: var(--space-6);\n  display: grid; gap: var(--space-4); }\n.fs-card--winner { background: var(--signal-tint); border-color: var(--signal); }\n.fs-card__head { display: grid; grid-template-columns: auto 1fr auto; gap: var(--space-4); align-items: start; }\n.fs-card__rank { font: 600 28px/32px var(--font-mono); color: var(--ink-muted); }\n.fs-card--winner .fs-card__rank { color: var(--signal); }\n.fs-card__title { margin: 0; font: 600 17px/24px var(--font-sans); }\n.fs-card__badges { display: flex; flex-wrap: wrap; gap: var(--space-1); margin-top: var(--space-2); }\n.fs-card__legs { display: grid; gap: var(--space-4); padding-top: var(--space-4); border-top: 1px solid var(--rule); }\n.fs-card__leglabel { font: 600 11px/16px var(--font-sans); letter-spacing: 0.08em; text-transform: uppercase; color: var(--ink-muted); margin-bottom: var(--space-2); }\n.fs-card__foot { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: var(--space-3);\n  padding-top: var(--space-4); border-top: 1px solid var(--rule); font: 400 13px/18px var(--font-sans); }\n.fs-btn { display: inline-flex; align-items: center; gap: var(--space-2); padding: var(--space-2) var(--space-4); border-radius: var(--radius-md);\n  font: 600 14px/20px var(--font-sans); text-decoration: none; border: 1px solid var(--ink-muted); color: var(--ink); background: var(--surface); }\n.fs-btn--primary { background: var(--signal); border-color: var(--signal); color: var(--surface); }\n.fs-btn:focus-visible, a:focus-visible { outline: 2px solid var(--route); outline-offset: 2px; }\n\n/* SearchBudget */\n.fs-budget { display: grid; gap: var(--space-2); font: 400 13px/18px var(--font-sans); }\n.fs-budget__row { display: grid; grid-template-columns: 96px 1fr auto; gap: var(--space-3); align-items: center; }\n.fs-budget__bar { height: 8px; background: var(--sunken); border-radius: var(--radius-pill); overflow: hidden; border: 1px solid var(--rule); }\n.fs-budget__fill { height: 100%; background: var(--route); }\n.fs-budget__fill--warn { background: var(--caution); }\n.fs-budget__num { font: 500 13px/18px var(--font-mono); font-variant-numeric: tabular-nums; }\n\n\n/* report-only additions (form, table, states) — candidates for the design system */\n.fs-wrap { max-width: 1120px; margin: 0 auto; padding: var(--space-8) var(--space-6); display: grid; gap: var(--space-8); }\n.fs-panel { background: var(--surface); border: 1px solid var(--rule); border-radius: var(--radius-lg); padding: var(--space-6); display: grid; gap: var(--space-4); }\n.fs-field { display: grid; gap: var(--space-1); min-width: 0; }\n.fs-field label { font: 600 11px/16px var(--font-sans); letter-spacing: 0.08em; text-transform: uppercase; color: var(--ink-muted); }\n.fs-input { font: 500 15px/22px var(--font-sans); color: var(--ink); background: var(--paper); border: 1px solid var(--ink-muted); border-radius: var(--radius-md); padding: 10px 12px; min-height: 44px; box-sizing: border-box; width: 100%; }\n.fs-input:focus-visible { outline: 2px solid var(--route); outline-offset: 2px; }\n.fs-help { font: 400 12px/16px var(--font-sans); color: var(--ink-muted); }\n.fs-btn { min-height: 44px; cursor: pointer; }\n.fs-confirm { background: var(--sunken); border-radius: var(--radius-md); padding: var(--space-4); display: flex; flex-wrap: wrap; gap: var(--space-3); align-items: center; justify-content: space-between; }\n.fs-badge--could-win { background: var(--route-tint); border: 1px dashed var(--route); color: var(--ink); }\n.fs-table-box { overflow-x: auto; border: 1px solid var(--rule); border-radius: var(--radius-lg); background: var(--surface); }\n.fs-table { width: 100%; border-collapse: collapse; font: 400 14px/20px var(--font-sans); }\n.fs-table th { text-align: left; font: 600 11px/16px var(--font-sans); letter-spacing: 0.08em; text-transform: uppercase; color: var(--ink-muted); background: var(--sunken); padding: 10px 12px; white-space: nowrap; }\n.fs-table td { padding: 10px 12px; border-top: 1px solid var(--rule); white-space: nowrap; }\n.fs-table .num { text-align: right; font-family: var(--font-mono); font-variant-numeric: tabular-nums; }\n.fs-table .code { font-family: var(--font-mono); }\n.fs-range { position: relative; height: 8px; border-radius: var(--radius-pill); background: var(--sunken); border: 1px solid var(--rule); }\n.fs-range__typical { position: absolute; top: -1px; bottom: -1px; background: var(--route-tint); border: 1px solid var(--route); border-radius: var(--radius-pill); }\n.fs-range__mark { position: absolute; top: -6px; width: 4px; height: 18px; border-radius: 2px; background: var(--signal); transform: translateX(-50%); }\n.fs-stale { display: flex; flex-wrap: wrap; gap: var(--space-2); align-items: center; font: 400 13px/18px var(--font-sans); color: var(--ink-muted); }\n\n/* v1.1: theme wrapper, map, timeline, accordion, segment details */\n.fs-theme { background: var(--paper); color: var(--ink); min-height: 100%; }\n.fs-iconbtn { display: inline-flex; align-items: center; gap: var(--space-2); min-height: 44px; padding: 0 var(--space-4); border-radius: var(--radius-pill); border: 1px solid var(--ink-muted); background: var(--surface); color: var(--ink); font: 600 13px/18px var(--font-sans); cursor: pointer; }\n.fs-map { background: var(--surface); border: 1px solid var(--rule); border-radius: var(--radius-lg); padding: var(--space-4); display: grid; gap: var(--space-3); }\n.fs-map svg { width: 100%; height: auto; display: block; }\n.fs-map__land { fill: none; stroke: var(--ink-muted); stroke-opacity: 0.3; stroke-width: 7; stroke-linecap: round; }\n.fs-route { fill: none; stroke: var(--ink-muted); stroke-width: 2.5; stroke-dasharray: 2 8; stroke-linecap: round; opacity: 0.7; }\n.fs-route.is-on { stroke: var(--signal); stroke-width: 5; stroke-dasharray: none; opacity: 1; }\n.fs-apt { fill: var(--surface); stroke: var(--ink-muted); stroke-width: 3; }\n.fs-apt--end { fill: var(--ink); stroke: var(--ink); }\n.fs-apt--on { stroke: var(--signal); }\n.fs-apt__label { font: 600 22px var(--font-mono); fill: var(--ink); }\n.fs-apt__label--dim { fill: var(--ink-muted); font-weight: 500; }\n.fs-chips { display: flex; flex-wrap: wrap; gap: var(--space-2); }\n.fs-chipbtn { min-height: 44px; padding: 0 var(--space-4); border-radius: var(--radius-pill); border: 1px solid var(--rule); background: var(--paper); color: var(--ink); font: 500 14px/20px var(--font-mono); cursor: pointer; }\n.fs-chipbtn.is-on { border-color: var(--signal); background: var(--signal-tint); }\n.fs-card__toggle { all: unset; box-sizing: border-box; display: grid; gap: var(--space-4); cursor: pointer; width: 100%; }\n.fs-card__toggle:focus-visible { outline: 2px solid var(--route); outline-offset: 6px; border-radius: var(--radius-md); }\n.fs-chev { font: 500 13px/18px var(--font-sans); color: var(--ink-muted); }\n.fs-tl { display: grid; gap: 6px; }\n.fs-tl__ends { display: flex; justify-content: space-between; align-items: baseline; gap: var(--space-3); }\n.fs-tl__bar { display: flex; height: 10px; gap: 3px; margin-bottom: 22px; }\n.fs-tl__fl { background: var(--route); border-radius: var(--radius-pill); min-width: 6px; }\n.fs-tl__lay { position: relative; min-width: 6px; background: linear-gradient(var(--ink-muted), var(--ink-muted)) center / 100% 2px no-repeat; }\n.fs-tl__lay--long { background: linear-gradient(var(--caution), var(--caution)) center / 100% 3px no-repeat; }\n.fs-tl__lay em { position: absolute; top: 14px; left: 50%; transform: translateX(-50%); font: 500 12px/16px var(--font-mono); font-style: normal; color: var(--ink-muted); white-space: nowrap; }\n.fs-tl__lay--long em { color: var(--caution); font-weight: 600; }\n.fs-details { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: var(--space-6); padding-top: var(--space-4); border-top: 1px solid var(--rule); }\n.fs-seglist { display: grid; gap: 0; }\n.fs-seg { display: grid; grid-template-columns: 136px 1fr; gap: var(--space-3); padding: var(--space-2) 0; }\n.fs-seg__time { font: 600 14px/20px var(--font-mono); }\n.fs-seg__main { font: 500 14px/20px var(--font-sans); }\n.fs-seg__sub { font: 400 13px/18px var(--font-sans); color: var(--ink-muted); }\n.fs-layrow { margin-left: 136px; padding: 6px var(--space-3); border-left: 2px dashed var(--ink-muted); font: 400 13px/18px var(--font-sans); color: var(--ink-muted); }\n.fs-layrow--long { border-left-color: var(--caution); color: var(--ink); }\n.fs-sellers { display: grid; gap: var(--space-2); font: 400 14px/20px var(--font-sans); }\n.fs-sellers div { display: flex; justify-content: space-between; gap: var(--space-3); padding-bottom: var(--space-2); border-bottom: 1px solid var(--rule); }\n'
from datetime import date, datetime, timezone
from html import escape
from urllib.parse import parse_qsl, urlsplit

from .geo import airport, land_cells


def e(value):
    return escape(str(value), quote=True)


def money(value, currency):
    number = float(value or 0)
    formatted = f'{number:,.0f}' if number.is_integer() else f'{number:,.2f}'
    return {'EUR': '€', 'USD': '$', 'GBP': '£'}.get(currency, f'{currency} ') + formatted


def price(proposal, currency):
    return money(proposal.get('total', {}).get('low', 0), currency) + ('' if proposal.get('price_state') == 'confirmed' else '+')


def duration(minutes):
    hours, mins = divmod(int(minutes or 0), 60)
    return f'{hours}h {mins}m' if hours and mins else f'{hours}h' if hours else f'{mins}m'


def when(value, stamp=False):
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if dt.tzinfo:
            dt = dt.astimezone(timezone.utc)
        return f'{dt.day} {dt:%b}{", " if stamp else " "}{dt:%H:%M}'
    except (ValueError, TypeError, AttributeError):
        return ''


def time(value):
    return str(value or '')[11:16]


def display_date(value, weekday=False):
    try:
        day = date.fromisoformat(str(value)[:10])
        return f'{day:%a} {day.day} {day:%b}' if weekday else f'{day.day} {day:%b}'
    except ValueError:
        return ''


def arrival_offset(departure, arrival):
    try:
        days = (date.fromisoformat(str(arrival)[:10]) -
                date.fromisoformat(str(departure)[:10])).days
        return f'+{days}' if days > 0 else ''
    except ValueError:
        return ''


def arrival_html(departure, arrival):
    offset = arrival_offset(departure, arrival)
    return e(time(arrival)) + (f'<sup>{e(offset)}</sup>' if offset else '')


def travellers(passengers):
    counts = [
        (passengers.get('adults', 0), 'adult', 'adults'),
        (passengers.get('children', 0), 'child', 'children'),
        (passengers.get('infants_in_seat', 0) + passengers.get('infants_on_lap', 0),
         'infant', 'infants'),
    ]
    return ', '.join(f'{count} {singular if count == 1 else plural}'
                     for count, singular, plural in counts if count)


def city(code):
    apt = airport(code)
    return apt.city if apt else code


def segments(proposal):
    return [s for leg in proposal.get('legs', []) for s in leg.get('segments', [])]


def airlines(proposal, separator=' + '):
    return separator.join(dict.fromkeys(s.get('airline', '') for s in segments(proposal) if s.get('airline')))


def allowed(url):
    try:
        parts = urlsplit(url)
        return parts.scheme == 'https' and parts.hostname in ('google.com', 'www.google.com') and parts.username is None and parts.password is None
    except (ValueError, TypeError):
        return False


def search_form(trip, live=False):
    passengers = trip.get('passengers', {})
    bags = trip.get('bags', {})
    depart, back = trip.get('depart', {}), trip.get('return') or {}
    fields = [('from', 'From', ', '.join(trip.get('origin', []))),
              ('to', 'To', ', '.join(trip.get('destination', []))),
              ('via', 'Connect via', ', '.join(trip.get('via', []))),
              ('depart', 'Depart', depart.get('earliest', '')),
              ('depart_to', 'Depart by', depart.get('latest', '')),
              ('return', 'Return', back.get('earliest', '')),
              ('return_to', 'Return by', back.get('latest', '')),
              ('adults', 'Adults', passengers.get('adults', 1)),
              ('carry_on', 'Carry-on', bags.get('carry_on', 0)),
              ('checked', 'Checked bags', bags.get('checked', 0))]
    disabled = '' if live else ' disabled'
    rows = ''.join(f'<div class="fs-field"><label for="f-{name}">{label}</label><input class="fs-input" id="f-{name}" name="{name}" value="{e(value)}"{disabled}></div>' for name, label, value in fields)
    options = ''.join(f'<option value="{c}"{" selected" if trip.get("cabin") == c else ""}>{e(c.replace("_", " ").title())}</option>' for c in ('economy', 'premium_economy', 'business', 'first'))
    rows += f'<div class="fs-field"><label for="f-cabin">Cabin</label><select class="fs-input" id="f-cabin" name="cabin"{disabled}>{options}</select></div>'
    controls = '<button type="submit" data-fs="plan" class="fs-btn fs-btn--primary">Check cost</button><div data-fs="confirm" class="fs-confirm" hidden><span data-fs="cost"></span><button type="button" data-fs="go" class="fs-btn fs-btn--primary">Search</button></div><p data-fs="status" aria-live="polite"></p>' if live else ''
    return f'<form data-fs="search" class="fs-panel"><h2>Search</h2><p data-fs="travellers">{e(travellers(passengers))}</p><div class="search-grid">{rows}</div>{controls}</form>'


def route_codes(proposal):
    codes = []
    for seg in segments(proposal):
        for code in (seg.get('departure_airport', ''), seg.get('arrival_airport', '')):
            if airport(code) and (not codes or codes[-1] != code):
                codes.append(code)
    return codes


def label_positions(coordinates):
    """Place estimated monospace text boxes clear of all markers and labels."""
    occupied = [(x - 10, y - 10, x + 10, y + 10)
                for x, y in coordinates.values()]
    positions = {}
    for code, (x, y) in coordinates.items():
        width, height = max(48, len(code) * 14), 25
        for distance in range(13, 1601, 18):
            candidates = [(x + distance, y - height / 2),
                          (x - distance - width, y - height / 2),
                          (x - width / 2, y - distance - height),
                          (x - width / 2, y + distance)]
            for left, top in candidates:
                box = (left, top, left + width, top + height)
                if (0 <= left and box[2] <= 1600 and 0 <= top and box[3] <= 600
                        and all(box[2] <= other[0] or box[0] >= other[2]
                                or box[3] <= other[1] or box[1] >= other[3]
                                for other in occupied)):
                    positions[code] = (left, top + 20)
                    occupied.append(box)
                    break
            if code in positions:
                break
        if code not in positions:
            # Dense airport clusters can require positions away from all four rays.
            for top in range(0, 576, 26):
                for left in range(0, int(1600 - width), 16):
                    box = (left, top, left + width, top + height)
                    if all(box[2] <= other[0] or box[0] >= other[2]
                           or box[3] <= other[1] or box[1] >= other[3]
                           for other in occupied):
                        positions[code] = (left, top + 20)
                        occupied.append(box)
                        break
                if code in positions:
                    break
    return positions


def map_html(proposals, currency, trip):
    routes = [(p.get('rank', i + 1), route_codes(p)) for i, p in enumerate(proposals[:3])]
    codes = list(dict.fromkeys(code for _, route in routes for code in route))
    points = [airport(code) for code in codes]
    if points:
        minlon, maxlon = min(p.lon for p in points)-12, max(p.lon for p in points)+12
        minlat, maxlat = min(p.lat for p in points)-10, max(p.lat for p in points)+10
    else:
        minlon, maxlon, minlat, maxlat = -180, 180, -60, 80
    # Equal angular scale in both axes; add padding to fit the wireframe aspect ratio.
    scale = min(1560 / max(maxlon-minlon, 1), 560 / max(maxlat-minlat, 1))
    midlon, midlat = (minlon+maxlon)/2, (minlat+maxlat)/2
    def xy(lon, lat):
        return (800 + (lon-midlon)*scale, 300 - (lat-midlat)*scale)
    dots = []
    for r, c in sorted(land_cells()):
        lon, lat = -179+2*c, 79-2*r
        x, y = xy(lon, lat)
        if 5 <= x <= 1595 and 5 <= y <= 595:
            dots.append(f'M{x:.1f} {y:.1f}h0')
    paths = []
    for rank, route in routes:
        coords = [xy(airport(code).lon, airport(code).lat) for code in route]
        d = ''
        if coords:
            d = f'M{coords[0][0]:.1f} {coords[0][1]:.1f}'
            for (x1,y1),(x2,y2) in zip(coords, coords[1:]):
                d += f' Q{(x1+x2)/2:.1f} {min(y1,y2)-abs(x2-x1)*0.18:.1f} {x2:.1f} {y2:.1f}'
        paths.append(f'<path class="fs-route{" is-on" if rank == 1 else ""}" data-route="{e(rank)}" d="{d}"/>')
    coordinates = {code: xy(airport(code).lon, airport(code).lat) for code in codes}
    labels = label_positions(coordinates)
    endpoints = set(trip.get('origin', [])) | set(trip.get('destination', []))
    markers = []
    for code in codes:
        x, y = coordinates[code]
        label_x, label_y = labels[code]
        endpoint = ' fs-apt--end' if code in endpoints else ''
        markers.append(f'<g data-fs="airport" data-iata="{e(code)}"><circle class="fs-apt{endpoint}" cx="{x:.1f}" cy="{y:.1f}" r="7"/><text class="fs-apt__label" x="{label_x:.1f}" y="{label_y:.1f}">{e(code)}</text></g>')
    chips = ''.join(f'<button type="button" data-fs="chip" data-route="{e(p.get("rank", i+1))}" class="fs-chipbtn{" is-on" if i == 0 else ""}">{i+1:02} · {e(price(p,currency))}</button>' for i,p in enumerate(proposals[:3]))
    return f'<section class="fs-map"><h2>Routes</h2><svg data-fs="map" viewBox="0 0 1600 600" role="img" aria-label="Map of the flight routes; the selected route is highlighted"><path class="fs-map__land" d="{"".join(dots)}"/>{"".join(paths)}{"".join(markers)}</svg><div class="fs-chips">{chips}</div></section>'


def timeline(leg):
    segs, lays = leg.get('segments', []), leg.get('layovers', [])
    if not segs:
        return ''
    bars = []
    for i, seg in enumerate(segs):
        bars.append(f'<span data-fs="tl-flight" class="fs-tl__fl" style="flex-grow: {int(seg.get("duration_min") or 0)}"></span>')
        if i < len(lays):
            lay = lays[i]; long = lay.get('duration_min', 0) >= 360 or lay.get('overnight')
            bars.append(f'<span data-fs="tl-layover" class="fs-tl__lay{" fs-tl__lay--long is-long" if long else ""}" style="flex-grow: {int(lay.get("duration_min") or 0)}"><em>{e(lay.get("airport", ""))} {duration(lay.get("duration_min"))}</em></span>')
    first, last = segs[0], segs[-1]
    return f'<div data-fs="timeline" class="fs-tl"><div class="fs-tl__ends"><span class="fs-leg__time">{e(time(first.get("departure_time")))} <span class="fs-leg__iata">{e(first.get("departure_airport", ""))}</span></span><span class="fs-chev">{duration(leg.get("duration_min"))} · {e(leg.get("stops", 0))} stops</span><span class="fs-leg__time"><span class="fs-leg__iata">{e(last.get("arrival_airport", ""))}</span> <span>{arrival_html(first.get("departure_time"), last.get("arrival_time"))}</span></span></div><div class="fs-tl__bar">{"".join(bars)}</div></div>'


def details_content(proposal, currency):
    rows = []
    for leg in proposal.get('legs', []):
        lays = leg.get('layovers', [])
        leg_segments = leg.get('segments', [])
        first_departure = leg_segments[0].get('departure_time') if leg_segments else None
        for i, seg in enumerate(leg.get('segments', [])):
            rows.append(f'<div data-fs="segment" class="fs-seg"><span class="fs-seg__time">{e(time(seg.get("departure_time")))} → {arrival_html(first_departure, seg.get("arrival_time"))}</span><span class="fs-seg__main">{e(seg.get("departure_airport", ""))} → {e(seg.get("arrival_airport", ""))} · {e(seg.get("flight_number", ""))} · {e(seg.get("airline", ""))}<br><span class="fs-seg__sub">{duration(seg.get("duration_min"))}</span></span></div>')
            if i < len(lays):
                lay = lays[i]; code = lay.get('airport', '')
                rows.append(f'<div data-fs="layover" class="fs-layrow">{duration(lay.get("duration_min"))} in {e(city(code))} ({e(code)})</div>')
    actions = []
    seen = set()
    for leg in proposal.get('legs', []):
        url = leg.get('google_flights_url')
        if allowed(url) and url not in seen:
            seen.add(url); actions.append(f'<a data-fs="gflights" class="fs-btn" href="{e(url)}" target="_blank" rel="noopener">Google Flights</a>')
    sellers = []
    for ticket in proposal.get('tickets', []):
        booking = ticket.get('booking') or {}; seller = booking.get('seller', '')
        if booking:
            sellers.append(f'<div>{e(seller)} <strong>{e(money(booking.get("price"), currency))}</strong></div>')
            terms = booking.get('baggage_raw') or []
            if terms:
                sellers.append(f'<p class="fs-help">{e(" · ".join(terms))}</p>')
        req = booking.get('booking_request') or {}; url = req.get('url')
        if allowed(url) and isinstance(req.get('post_data'), str):
            hidden = ''.join(f'<input type="hidden" name="{e(k)}" value="{e(v)}">' for k,v in parse_qsl(req['post_data']))
            actions.append(f'<form data-fs="book" method="post" action="{e(url)}" target="_blank">{hidden}<button class="fs-btn fs-btn--primary" type="submit">Book with {e(seller)}</button></form>')
    return f'<div class="fs-details"><div class="fs-seglist">{"".join(rows)}</div><div><div class="fs-sellers">{"".join(sellers)}</div><div class="actions">{"".join(actions)}</div></div></div>'


def card(proposal, currency, index):
    rank = proposal.get('rank', index+1); state = proposal.get('price_state', '')
    codes = [lay.get('airport', '') for leg in proposal.get('legs', []) for lay in leg.get('layovers', [])]
    via = ' and '.join(city(code) for code in dict.fromkeys(codes))
    title = 'One ticket' if proposal.get('strategy') == 'one_ticket' else 'Split tickets'
    if via: title += ' · via ' + via
    badges = []
    if state == 'could_win': badges.append('Could beat #1')
    if 'self_transfer' in proposal.get('flags', []): badges.append('Self-transfer')
    badge_html = ''.join(f'<span data-fs="badge" class="fs-badge fs-badge--could-win">{e(b)}</span>' for b in badges)
    tls = ''.join(timeline(leg) for leg in proposal.get('legs', []))
    first_segment = segments(proposal)
    day = display_date(first_segment[0].get('departure_time'), weekday=True) if first_segment else ''
    return f'<article data-fs="card" data-rank="{e(rank)}" data-state="{e(state)}" class="fs-card{" fs-card--winner" if rank == 1 else ""}"><details {"open" if rank == 1 else ""}><summary class="fs-card__toggle"><div class="fs-card__head"><span class="fs-card__rank">{e(str(rank).zfill(2))}</span><div><h3 class="fs-card__title">{e(title)}</h3><div class="fs-chev">{e(day)}</div>{badge_html}<div class="fs-chev toggle-label"></div></div><span data-fs="price" class="fs-price__total {"hero" if rank == 1 else ""} {"estimated" if state != "confirmed" else ""}">{e(price(proposal,currency))}</span></div>{tls}</summary>{details_content(proposal,currency)}</details></article>'


def table(proposals, currency):
    rows = []
    for p in proposals:
        legs = p.get('legs', []); segs = segments(p); bags = p.get('bags', {})
        bagtext = '?' if bags.get('unknown') else 'incl.' if bags.get('low') == bags.get('high') == 0 else money(bags.get('low'), currency)
        last_leg = next((leg for leg in reversed(legs) if leg.get('segments')), {})
        last_departure = last_leg.get('segments', [{}])[0].get('departure_time')
        departure = segs[0].get('departure_time') if segs else ''
        arrival = segs[-1].get('arrival_time') if segs else ''
        vals = [str(p.get('rank', '')).zfill(2), airlines(p, ' · '), f'{display_date(departure)} {time(departure)}'.strip(), time(arrival) + arrival_offset(last_departure, arrival), duration(sum(l.get('duration_min', 0) or 0 for l in legs)), sum(l.get('stops', 0) or 0 for l in legs), money(p.get('fare'),currency), bagtext, price(p,currency)]
        rows.append('<tr>' + ''.join(f'<td>{e(v)}</td>' for v in vals) + '</tr>')
    return '<section><h2>All options</h2><div class="fs-table-box"><table data-fs="all" class="fs-table"><thead><tr>' + ''.join(f'<th>{x}</th>' for x in ('#','Airlines','Departs','Arrives','Duration','Stops','Fare','Bags','All-in')) + '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div></section>'


def panels(results, history, currency):
    insights = results.get('price_insights', []); s = results.get('searches', {})
    insight = ''
    if insights:
        item = insights[0]
        insight = f'<section data-fs="insights" class="fs-panel"><h2>Price context</h2><p>Google rates this route <strong>{e(item.get("price_level", ""))}</strong> today. Typical: {e(money(item.get("typical_low"),currency))}–{e(money(item.get("typical_high"),currency))}.</p><div class="fs-range"><span class="fs-range__typical" style="left:27%;width:43%"></span><span class="fs-range__mark" style="left:9%"></span></div></section>'
    def budget(label, used, maximum):
        width = max(0, min(100, 100 * used / maximum)) if maximum else 0
        return f'<div class="fs-budget__row"><span class="fs-muted">{label}</span><div class="fs-budget__bar"><div class="fs-budget__fill" style="width:{width:.1f}%"></div></div><span class="fs-budget__num">{e(used)} / {e(maximum)}</span></div>'
    searches = f'<section data-fs="searches" class="fs-panel"><h2>Searches</h2><div class="fs-budget">{budget("This run",s.get("live",0),s.get("max_live",0))}{budget("Month",s.get("month_used",0),s.get("month_quota",0))}</div></section>'
    entries = sorted((h for h in history if h.get('spec_hash') == results.get('spec_hash')), key=lambda h: h.get('generated_at', ''), reverse=True)[:10]
    items = ''.join(f'<li>{e(when(h.get("generated_at")))} · {e(money(h["best_total"],currency) if h.get("best_total") is not None else "—")} · {e(h.get("live",0))} searches</li>' for h in entries)
    return f'<div class="panels">{insight}{searches}<section data-fs="runs" class="fs-panel"><h2>Runs of this trip</h2><ul>{items}</ul></section></div>'


def render(results, history=(), live=None):
    trip = results.get('trip', {}); currency = results.get('currency', 'EUR'); proposals = results.get('proposals', [])
    origins, destinations = trip.get('origin', []), trip.get('destination', [])
    title = f'{city(origins[0]) if origins else ""} → {city(destinations[0]) if destinations else ""}'
    verdict = results.get('verdict')
    if not isinstance(verdict, str) or not verdict:
        if proposals and proposals[0].get('price_state') == 'confirmed':
            p = proposals[0]; booking = next((t.get('booking') for t in p.get('tickets', []) if t.get('booking')), {})
            verdict = f'Book {airlines(p)} through {booking.get("seller", "")}: {price(p,currency)} with bags included.'
        else: verdict = 'No price confirmed yet.'
    csp = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; form-action https://www.google.com"
    token_meta = f'<meta name="fs-token" content="{e(live["token"])}">' if live is not None else ''
    if live is not None: csp += "; connect-src 'self'"
    cards = ''.join(card(p,currency,i) for i,p in enumerate(proposals[:3]))
    return f'''<!doctype html><html lang="en" data-theme="light"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="{e(csp)}">{token_meta}<title>{e(title)} · Fare Scout</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&amp;family=IBM+Plex+Sans:wght@400;500;600&amp;display=swap"><style>{CSS}{EXTRA_CSS}</style></head><body><main class="fs-wrap"><header><h1 data-fs="title">{e(title)}</h1><div class="header-right"><span data-fs="stamp" class="fs-stale">Prices from {e(when(results.get('generated_at'), True))}</span><button type="button" data-fs="theme" class="fs-iconbtn" aria-label="Switch colour theme">☾ <span>Dark</span></button></div></header>{search_form(trip, live is not None)}{map_html(proposals,currency,trip)}<p data-fs="verdict" class="verdict">{e(verdict)}</p><section class="cards"><h2>Top options</h2>{cards}</section>{table(proposals,currency)}{panels(results,history,currency)}<footer>Live Google Flights prices via SerpApi. Agency fares may have different change and refund rules.</footer></main><script>{SCRIPT}</script></body></html>'''


EXTRA_CSS = '''
[hidden]{display:none!important}*{box-sizing:border-box}h2{margin:0;font:600 17px/24px var(--font-sans)}p{margin:0}header,.header-right{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}h1{margin:0;font:600 32px/38px var(--font-sans)}.search-grid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:16px}.fs-input:disabled{opacity:1;-webkit-text-fill-color:var(--ink)}.verdict{font:600 21px/30px var(--font-sans);max-width:800px}.cards{display:grid;gap:16px}.cards h2{margin-bottom:0}.fs-card details{min-width:0}.fs-card summary{list-style:none}.fs-card summary::-webkit-details-marker{display:none}.fs-card__toggle{display:grid}.toggle-label:after{content:'Show details ▾'}details[open] .toggle-label:after{content:'Hide details ▴'}.fs-price__total.hero{font-size:44px;line-height:48px;color:var(--signal)}.estimated{text-decoration:underline dashed var(--ink-muted) 2px;text-underline-offset:6px}.fs-tl__fl,.fs-tl__lay{flex-basis:0}.fs-seg__time sup{font-size:10px;color:var(--signal)}.fs-details{margin-top:16px}.actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}.fs-btn--primary{color:var(--surface)}[data-theme=dark] .fs-btn--primary{color:var(--paper)}.fs-table-box{margin-top:12px}.fs-table td:nth-child(n+3){font-family:var(--font-mono)}.fs-table td:nth-child(n+6),.fs-table th:nth-child(n+6){text-align:right}.panels{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:24px}.panels ul{list-style:none;padding:0;margin:0;font:400 13px/22px var(--font-mono)}.panels p{font-size:14px}footer{font:400 13px/18px var(--font-sans);color:var(--ink-muted);border-top:1px solid var(--rule);padding-top:16px}button:focus-visible,summary:focus-visible,a:focus-visible{outline:2px solid var(--route);outline-offset:3px}@media(max-width:700px){.fs-wrap{padding:24px 16px;gap:24px}.search-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.fs-card{padding:16px}.fs-card__head{gap:8px}.fs-price__total.hero{font-size:32px}.fs-price__total{font-size:22px}.fs-details{grid-template-columns:1fr}.fs-seg{grid-template-columns:110px 1fr}.fs-layrow{margin-left:110px}.fs-tl__lay em{font-size:9px}.fs-leg__time{font-size:15px}.fs-leg__iata{font-size:12px}}
'''
SCRIPT = '''
const root=document.documentElement, theme=document.querySelector('[data-fs="theme"]');
function setTheme(value){root.dataset.theme=value;theme.querySelector('span').textContent=value==='dark'?'Light':'Dark'}
setTheme(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');
theme.addEventListener('click',()=>setTheme(root.dataset.theme==='dark'?'light':'dark'));
function selectRoute(rank){document.querySelectorAll('path[data-route],button[data-fs="chip"]').forEach(el=>el.classList.toggle('is-on',el.dataset.route===rank))}
document.querySelectorAll('button[data-fs="chip"]').forEach(el=>el.addEventListener('click',()=>selectRoute(el.dataset.route)));
document.querySelectorAll('[data-fs="card"] details').forEach(el=>el.addEventListener('toggle',()=>{if(el.open)selectRoute(el.closest('article').dataset.rank)}));
const form=document.querySelector('[data-fs="search"]'), tokenMeta=document.querySelector('meta[name="fs-token"]');
if(form && tokenMeta){
 const confirm=form.querySelector('[data-fs="confirm"]'), go=form.querySelector('[data-fs="go"]'), status=form.querySelector('[data-fs="status"]'), cost=form.querySelector('[data-fs="cost"]');
 let planHash=null, version=0;
 const fields=()=>Object.fromEntries(Array.from(form.querySelectorAll('[name]'),el=>[el.name,el.value]));
 const post=async(path,data)=>{const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:tokenMeta.content,...data})});const result=await response.json();if(!response.ok)throw new Error(result.error || 'Request failed');return result};
 form.addEventListener('input',()=>{version++;confirm.hidden=true});
 form.addEventListener('change',()=>{version++;confirm.hidden=true});
 form.addEventListener('submit',async event=>{event.preventDefault();const current=version;confirm.hidden=true;status.textContent='';try{const plan=await post('/plan',{fields:fields()});if(current!==version)return;planHash=plan.plan_hash;cost.textContent=`Up to ${plan.max_live} searches · ${plan.month_left} left this month${plan.over_budget?' · Over budget':''}`;go.disabled=plan.over_budget;confirm.hidden=false}catch(error){status.textContent=error.message}});
 go.addEventListener('click',async()=>{const values=fields();const controls=Array.from(form.querySelectorAll('input,select,button'));controls.forEach(el=>el.disabled=true);status.textContent='Searching…';try{await post('/run',{fields:values,plan_hash:planHash});location.reload()}catch(error){status.textContent=error.message;controls.forEach(el=>el.disabled=false)}});
}

'''
