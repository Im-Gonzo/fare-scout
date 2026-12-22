from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.parse import quote, quote_plus, urlencode
from urllib.request import urlopen

DEFAULT_MONTHLY_QUOTA = 250
DEFAULT_MONTHLY_RESERVE = 20
DEFAULT_CACHE_TTL_S = 21600
DEFAULT_TIMEOUT_S = 60


class FareScoutError(Exception):
    pass


class BudgetExceeded(FareScoutError):
    pass


class MissingApiKey(FareScoutError):
    pass


class SerpApiError(FareScoutError):
    pass


@dataclass(frozen=True)
class AccountInfo:
    this_month_usage: int
    searches_per_month: int | None
    plan_searches_left: int | None


def monthly_quota():
    return int(os.environ.get('FARESCOUT_MONTHLY_QUOTA', DEFAULT_MONTHLY_QUOTA))


def monthly_reserve():
    return int(os.environ.get('FARESCOUT_MONTHLY_RESERVE', DEFAULT_MONTHLY_RESERVE))


def farescout_home():
    home = os.environ.get('FARESCOUT_HOME')
    return Path(home).expanduser() if home else Path.home() / '.farescout'


def cache_key(params):
    clean = {k: v for k, v in params.items() if k != 'api_key'}
    return hashlib.sha256(json.dumps(clean, sort_keys=True).encode()).hexdigest()


def _get_json(endpoint, params):
    try:
        url = 'https://serpapi.com/' + endpoint + '?' + urlencode(params)
        with urlopen(url, timeout=DEFAULT_TIMEOUT_S) as response:
            return json.load(response)
    except HTTPError as exc:
        try:
            with exc:
                error = json.load(exc)
        except (ValueError, UnicodeDecodeError):
            error = None
        if isinstance(error, dict) and error.get('error'):
            return error
        raise SerpApiError(f'HTTP status {exc.code}') from None


def _transport(params):
    return _get_json('search.json', params)


def _account_transport(params):
    return _get_json('account.json', params)


def _redact(message, api_key, *, short_key_as_token=False):
    if api_key:
        forms = {api_key, quote_plus(api_key), quote(api_key, safe='')}
        pattern = '|'.join(re.escape(form) for form in sorted(forms, key=len, reverse=True))
        if short_key_as_token and len(api_key) == 1:
            # A one-character injected key can also occur in ordinary words.
            pattern = rf'(?<!\w)(?:{pattern})(?!\w)'
        message = re.sub(pattern, '[redacted]', message)
    return message


def _request(transport, params, api_key, *, short_key_as_token=False):
    try:
        response = transport({**params, 'api_key': api_key})
    except Exception as exc:
        raise SerpApiError(_redact(str(exc), api_key, short_key_as_token=short_key_as_token)) from None
    if not isinstance(response, dict):
        raise SerpApiError('SerpApi response must be an object')
    return response


def fetch_account(api_key, transport=None):
    response = _request(_account_transport if transport is None else transport, {}, api_key)
    if 'error' in response:
        raise SerpApiError(_redact(str(response['error']), api_key))

    def read_int(field):
        value = response.get(field)
        return value if type(value) is int else None

    usage = read_int('this_month_usage')
    if usage is None:
        raise SerpApiError('Account response requires integer this_month_usage')
    return AccountInfo(usage, read_int('searches_per_month'), read_int('plan_searches_left'))


class SerpApiClient:
    def __init__(self, *, cache_dir, ledger_path, max_live, transport=None, api_key=None,
                 cache_ttl_s=DEFAULT_CACHE_TTL_S, clock=time.time, monthly_limit=None):
        self.cache_dir = Path(cache_dir)
        self.ledger_path = Path(ledger_path)
        self.max_live = max_live
        self.monthly_limit = monthly_limit
        self.transport = _transport if transport is None else transport
        self.api_key = api_key
        self.cache_ttl_s = cache_ttl_s
        self.clock = clock
        self.live_count = 0
        self.cached_count = 0

    def search(self, params):
        clean = {k: v for k, v in params.items() if k != 'api_key'}
        key = cache_key(clean)
        now = self.clock()
        cached = False
        status = 'error'
        try:
            path = self.cache_dir / (key + '.json')
            if path.exists():
                try:
                    with path.open(encoding='utf-8') as f:
                        data = json.load(f)
                    saved_at = data['saved_at']
                    response = data['response']
                    fresh = isinstance(response, dict) and now - saved_at <= self.cache_ttl_s
                except (OSError, ValueError, UnicodeDecodeError, TypeError, KeyError):
                    fresh = False
                if fresh:
                    self.cached_count += 1
                    cached, status = True, 'cached'
                    return response
            if self.live_count >= self.max_live:
                raise BudgetExceeded('live search budget exceeded')
            if self.monthly_limit is not None:
                utc_now = datetime.fromtimestamp(now, timezone.utc)
                if month_usage(self.ledger_path, utc_now) >= self.monthly_limit:
                    raise BudgetExceeded('monthly search budget exceeded')
            api_key = self.api_key or os.environ.get('SERPAPI_API_KEY')
            if not api_key:
                raise MissingApiKey('SERPAPI_API_KEY is missing')
            self.live_count += 1
            response = _request(self.transport, clean, api_key, short_key_as_token=True)
            if response.get('error'):
                message = str(response['error'])
                if "hasn't returned any results" not in message.lower():
                    raise SerpApiError(_redact(message, api_key, short_key_as_token=True))
                status = 'empty'
            else:
                status = 'ok'
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            temp_path = None
            try:
                with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.cache_dir, delete=False) as f:
                    temp_path = f.name
                    json.dump({'saved_at': now, 'params': clean, 'response': response}, f)
                os.replace(temp_path, path)
            finally:
                if temp_path and os.path.exists(temp_path):
                    os.unlink(temp_path)
            return response
        finally:
            self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
            with self.ledger_path.open('a', encoding='utf-8') as f:
                f.write(json.dumps({'ts': now, 'key': key, 'engine': clean.get('engine'), 'cached': cached, 'status': status}) + '\n')


def month_usage(ledger_path, now):
    path = Path(ledger_path)
    if not path.exists():
        return 0
    utc = now.astimezone(timezone.utc) if now.tzinfo else now.replace(tzinfo=timezone.utc)
    count = 0
    with path.open(encoding='utf-8') as f:
        for line in f:
            entry = json.loads(line)
            ts = datetime.fromtimestamp(entry['ts'], timezone.utc)
            if (ts.year, ts.month) == (utc.year, utc.month) and entry['cached'] is False and entry['status'] in ('ok', 'empty'):
                count += 1
    return count
