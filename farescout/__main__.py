import argparse
import hashlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

from .client import (
    BudgetExceeded,
    FareScoutError,
    MissingApiKey,
    SerpApiClient,
    SerpApiError,
    farescout_home,
    fetch_account,
    month_usage,
    monthly_quota,
    monthly_reserve,
)
from .engine import run_trip
from .planner import legs, max_live, oneway_params, primary_date, through_params
from .trip import TripSpec
from .report import airlines, arrival_offset, display_date, duration, render, segments, time, when


def _parser():
    parser = argparse.ArgumentParser(prog='farescout')
    sub = parser.add_subparsers(dest='command', required=True)
    plan = sub.add_parser('plan')
    plan.add_argument('trip')
    plan.add_argument('--json', action='store_true')
    run = sub.add_parser('run')
    run.add_argument('trip')
    run.add_argument('--out', required=True)
    run.add_argument('--confirm')
    run.add_argument('--summary', action='store_true')
    report = sub.add_parser('render')
    report.add_argument('directory')
    verdict = sub.add_parser('verdict')
    verdict.add_argument('directory')
    verdict.add_argument('--text', required=True)
    serve = sub.add_parser('serve')
    serve.add_argument('directory')
    serve.add_argument('--port', type=int, default=8737)
    serve.add_argument('--idle-minutes', type=float, default=30)
    return parser


def _first_search(spec):
    day = primary_date(spec.depart)
    if spec.stopovers:
        frm, to = legs(spec)[0]
        return oneway_params(spec, frm, to, day)
    back = max(primary_date(spec.return_window), day) if spec.return_window else None
    return through_params(spec, day, back)


def _check_budget(required, month_left):
    if required > month_left:
        raise BudgetExceeded(f'Monthly search budget exceeded: need {required}, have {month_left}')


def _spec_hash(spec):
    return hashlib.sha256(json.dumps(spec.to_dict(), sort_keys=True).encode()).hexdigest()


def plan_hash(spec):
    return hashlib.sha256(f'{_spec_hash(spec)}:{max_live(spec)}'.encode()).hexdigest()[:12]


def plan_object(spec, now):
    used = month_usage(farescout_home() / 'ledger.jsonl', now)
    quota, reserve = monthly_quota(), monthly_reserve()
    required = max_live(spec)
    left = quota - reserve - used
    return {'plan_hash': plan_hash(spec), 'spec_hash': _spec_hash(spec),
            'max_live': required, 'month_used': used, 'month_quota': quota,
            'month_reserve': reserve, 'month_left': left,
            'over_budget': required > left, 'first_search': _first_search(spec)}


def _plan(spec, now, as_json=False):
    plan = plan_object(spec, now)
    if as_json:
        print(json.dumps(plan))
    else:
        print(f"max_live: {plan['max_live']}")
        print(f"month_used: {plan['month_used']}/{plan['month_quota']}")
        print(f"month_reserve: {plan['month_reserve']}")
        print(f"month_left: {plan['month_left']}")
        print(f"first_search: {json.dumps(plan['first_search'], sort_keys=True)}")
    _check_budget(plan['max_live'], plan['month_left'])


def _account_usage(api_key, transport, ledger_used):
    try:
        account = fetch_account(api_key, transport=transport)
    except SerpApiError as exc:
        print(f'Warning: account check failed: {exc}', file=sys.stderr)
        return ledger_used
    return max(ledger_used, account.this_month_usage)


def _write_results(out, result, summary=False, *, quiet=False):
    run_id = result['run_id']
    runs = out / 'runs'
    runs.mkdir(parents=True, exist_ok=True)
    content = json.dumps(result, indent=2)
    (runs / f'{run_id}.json').write_text(content, encoding='utf-8')
    (out / 'results.json').write_text(content, encoding='utf-8')

    proposals = result['proposals']
    best = proposals[0] if proposals else None
    entry = {
        'run_id': run_id,
        'spec_hash': result['spec_hash'],
        'generated_at': result['generated_at'],
        'best_total': best['total']['low'] if best else None,
        'best_state': best['price_state'] if best else None,
        'live': result['searches']['live'],
    }
    with (out / 'history.jsonl').open('a', encoding='utf-8') as history:
        history.write(json.dumps(entry) + '\n')

    _render_report(out)

    if quiet:
        return entry
    if summary:
        _print_summary(out, result, _read_history(out)[:-1])
        return

    print(f'run_id: {run_id}')
    print(f"live: {entry['live']}")
    print(f'proposals: {len(proposals)}')
    if best:
        print(f"best: {entry['best_total']} {result['currency']} {entry['best_state']}")
    else:
        print('best: none')


def _read_results(out):
    with (out / 'results.json').open(encoding='utf-8') as source:
        result = json.load(source)
    if not isinstance(result, dict) or result.get('schema_version') != 2 or not isinstance(result.get('trip'), dict) or not isinstance(result.get('proposals'), list):
        raise ValueError('Invalid results')
    return result


def _read_history(out):
    history_path = out / 'history.jsonl'
    if history_path.exists():
        with history_path.open(encoding='utf-8') as source:
            return [json.loads(line) for line in source if line.strip()]
    return []


def _render_report(out):
    (out / 'report.html').write_text(render(_read_results(out), _read_history(out)), encoding='utf-8')


def _proposal_details(proposal):
    legs = proposal.get('legs', [])
    flights = segments(proposal)
    departure = flights[0].get('departure_time', '') if flights else ''
    arrival = flights[-1].get('arrival_time', '') if flights else ''
    stops = sum(leg.get('stops', 0) or 0 for leg in legs)
    minutes = sum(leg.get('duration_min', 0) or 0 for leg in legs)
    return departure, arrival, stops, duration(minutes)


def _summary_amount(amount):
    if amount is None:
        return str(amount)
    return f'{amount:.0f}' if amount == int(amount) else f'{amount:.2f}'


def _summary_stops(stops):
    return f"{stops} {'stop' if stops == 1 else 'stops'}"


def _print_summary(out, result, history):
    currency = result['currency']
    proposals = result['proposals']
    searches = result['searches']
    print(f"run_id: {result['run_id']}")
    print(f"searches: {searches['live']}/{searches['max_live']} this run, {searches['month_used']}/{searches['month_quota']} this month (reserve {searches['month_reserve']})")
    if proposals:
        best = proposals[0]
        departure, arrival, stops, _ = _proposal_details(best)
        sellers = [ticket['booking'].get('seller') for ticket in best.get('tickets', []) if ticket.get('booking') and ticket['booking'].get('seller')]
        seller = ' + '.join(dict.fromkeys(sellers)) or 'not checked'
        print(f"best: {_summary_amount(best['total']['low'])} {currency} {best['price_state']} · {seller} · {airlines(best)} · {display_date(departure, True)} {time(departure)} → {time(arrival)}{arrival_offset(departure, arrival)} · {_summary_stops(stops)}")
    else:
        print('best: none')
    previous = next((entry for entry in reversed(history) if entry.get('spec_hash') == result['spec_hash']), None)
    if previous:
        print(f"previous: {_summary_amount(previous.get('best_total'))} {currency} on {when(previous.get('generated_at'))}")
    print('options:')
    for proposal in proposals[:8]:
        departure, _, stops, elapsed = _proposal_details(proposal)
        print(f"{proposal['rank']}. {_summary_amount(proposal['total']['low'])} {currency} {proposal['price_state']} · {proposal['strategy']} · {airlines(proposal)} · {display_date(departure, True)} · {elapsed} · {_summary_stops(stops)}")
    for note in result.get('notes', [])[:5]:
        print(f"note: {' '.join(str(note).splitlines())}")
    print(f'report: {out / "report.html"}')


def _set_verdict(out, text):
    if len(text) > 300 or len(text.splitlines()) > 1 or '\n' in text or '\r' in text:
        raise ValueError('Verdict must be one line of at most 300 characters')
    result = _read_results(out)
    if text:
        result['verdict'] = text
    else:
        result.pop('verdict', None)
    content = json.dumps(result, indent=2)
    (out / 'runs' / f"{result['run_id']}.json").write_text(content, encoding='utf-8')
    (out / 'results.json').write_text(content, encoding='utf-8')
    _render_report(out)


def _api_key(home):
    key = os.environ.get('SERPAPI_API_KEY')
    if key:
        return key
    try:
        key = (home / 'serpapi_key').read_text(encoding='utf-8').strip()
    except OSError:
        key = ''
    if not key:
        raise MissingApiKey('SERPAPI_API_KEY and serpapi_key are missing')
    return key


def run_pipeline(spec, out, *, transport=None, account_transport=None, now=None, summary=False, quiet=False):
    now = now or datetime.now(timezone.utc)
    home = farescout_home()
    ledger = home / 'ledger.jsonl'
    used = month_usage(ledger, now)
    quota, reserve = monthly_quota(), monthly_reserve()
    required = max_live(spec)
    _check_budget(required, quota - reserve - used)
    api_key = _api_key(home)
    account_used = _account_usage(api_key, account_transport, used)
    _check_budget(required, quota - reserve - account_used)
    client = SerpApiClient(cache_dir=home / 'cache', ledger_path=ledger, max_live=required,
                           api_key=api_key, transport=transport, clock=now.timestamp,
                           monthly_limit=quota - reserve - (account_used - used))
    result = run_trip(spec, client, now)
    entry = _write_results(Path(out), result, summary, quiet=quiet)
    return result, entry


def main(argv=None, *, transport=None, account_transport=None, now=None) -> int:
    try:
        args = _parser().parse_args(argv)
    except SystemExit as exc:
        return exc.code

    try:
        if args.command == 'render':
            _render_report(Path(args.directory))
            return 0
        if args.command == 'verdict':
            _set_verdict(Path(args.directory), args.text)
            return 0
        if args.command == 'serve':
            from .server import build_server, serve_until_idle
            _read_results(Path(args.directory))
            httpd, app = build_server(Path(args.directory), port=args.port, idle_minutes=args.idle_minutes, transport=transport, account_transport=account_transport, now=now)
            print(f'url: http://127.0.0.1:{httpd.server_address[1]}/', flush=True)
            serve_until_idle(httpd, app)
            return 0
        with open(args.trip, encoding='utf-8') as f:
            spec = TripSpec.from_dict(json.load(f))
        if args.command == 'run' and args.confirm != plan_hash(spec):
            raise BudgetExceeded(f'Confirmation required: plan_hash {plan_hash(spec)}')
        if now is None:
            now = datetime.now(timezone.utc)
        if args.command == 'plan':
            _plan(spec, now, args.json)
            return 0
        run_pipeline(spec, args.out, transport=transport, account_transport=account_transport,
                     now=now, summary=args.summary)
    except BudgetExceeded as exc:
        print(str(exc), file=sys.stderr)
        return 3
    except (FareScoutError, OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
