"""Loopback-only interactive report server."""
import copy
from datetime import datetime, timezone
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import threading
import time

from .client import BudgetExceeded, FareScoutError, MissingApiKey, SerpApiError
from .trip import TripSpec, TripSpecError
from .report import render
from .__main__ import _read_history, _read_results, plan_hash, plan_object, run_pipeline

DEFAULT_PORT = 8737
DEFAULT_IDLE_MINUTES = 30
DEFAULT_DAILY_RUNS = 10
MAX_BODY = 16384


def apply_edits(trip, fields):
    if not isinstance(fields, dict):
        raise TripSpecError('fields must be an object')
    allowed = {'from', 'to', 'via', 'depart', 'depart_to', 'return', 'return_to',
               'adults', 'carry_on', 'checked', 'cabin'}
    for name, value in fields.items():
        if name not in allowed or not isinstance(value, str):
            raise TripSpecError(f'Invalid field {name}')
    result = copy.deepcopy(trip)
    for name, dest in (('from', 'origin'), ('to', 'destination'), ('via', 'via')):
        if name in fields:
            values = [part.strip() for part in fields[name].split(',') if part.strip()]
            result[dest] = [v.upper() if len(v) == 3 and v.isascii() and v.isalpha() else v for v in values]
    if 'depart' in fields:
        result['depart']['earliest'] = fields['depart']
    if 'depart_to' in fields:
        result['depart']['latest'] = fields['depart_to'] or result['depart']['earliest']
    if 'return' in fields:
        back = fields['return']
        result['return'] = {'earliest': back, 'latest': fields.get('return_to') or back} if back else None
    elif 'return_to' in fields and result.get('return'):
        result['return']['latest'] = fields['return_to'] or result['return']['earliest']
    for name, group in (('adults', 'passengers'), ('carry_on', 'bags'), ('checked', 'bags')):
        if name in fields:
            value = fields[name]
            if not value.isascii() or not value.isdecimal():
                raise TripSpecError(f'Invalid field {name}')
            result.setdefault(group, {})[name] = int(value)
    if 'cabin' in fields:
        result['cabin'] = fields['cabin']
    return TripSpec.from_dict(result)


class App:
    def __init__(self, out, *, port, token, transport=None, account_transport=None, now=None,
                 monotonic=time.monotonic, idle_seconds=DEFAULT_IDLE_MINUTES * 60):
        self.out, self.port, self.token = Path(out), port, token
        self.transport, self.account_transport, self.now = transport, account_transport, now
        self.monotonic, self.idle_seconds = monotonic, idle_seconds
        self.last_seen = monotonic()
        self.lock = threading.Lock()

    def is_idle(self):
        return self.monotonic() - self.last_seen >= self.idle_seconds

    @staticmethod
    def response(status, data, content_type='application/json', extra=None):
        headers = {'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
                   'Referrer-Policy': 'no-referrer', 'Content-Type': content_type}
        if extra:
            headers.update(extra)
        body = json.dumps(data).encode() if content_type == 'application/json' else data.encode('utf-8')
        return status, headers, body

    def handle(self, method, path, headers, body):
        self.last_seen = self.monotonic()
        headers = {k.lower(): v for k, v in headers.items()}
        error = lambda status, message: self.response(status, {'error': message})
        host = headers.get('host', '')
        if host not in (f'127.0.0.1:{self.port}', f'localhost:{self.port}'):
            return error(403, 'Invalid Host')
        if path not in ('/', '/plan', '/run'):
            return error(404, 'Not found')
        if method != ('GET' if path == '/' else 'POST'):
            return error(405, 'Method not allowed')
        try:
            if path == '/':
                return self.response(200, render(_read_results(self.out), _read_history(self.out), live={'token': self.token}),
                                     'text/html; charset=utf-8', {'Content-Security-Policy': "frame-ancestors 'none'"})
            if headers.get('origin') != 'http://' + host:
                return error(403, 'Invalid Origin')
            if headers.get('sec-fetch-site', 'same-origin') != 'same-origin':
                return error(403, 'Invalid Sec-Fetch-Site')
            if not headers.get('content-type', '').lower().startswith('application/json'):
                return error(415, 'Expected application/json')
            length = headers.get('content-length')
            if length is not None:
                try:
                    if int(length) > MAX_BODY:
                        return error(413, 'Body too large')
                except ValueError:
                    return error(400, 'Invalid Content-Length')
            if len(body) > MAX_BODY:
                return error(413, 'Body too large')
            try:
                data = json.loads(body)
            except (ValueError, UnicodeDecodeError):
                return error(400, 'Invalid JSON')
            if not isinstance(data, dict):
                return error(400, 'Expected JSON object')
            token = data.get('token')
            if not isinstance(token, str) or not hmac.compare_digest(token.encode('utf-8'), self.token.encode('utf-8')):
                return error(403, 'Invalid token')
            spec = apply_edits(_read_results(self.out)['trip'], data.get('fields'))
            now = self.now or datetime.now(timezone.utc)
            if path == '/plan':
                return self.response(200, plan_object(spec, now))
            expected = plan_hash(spec)
            if data.get('plan_hash') != expected:
                return error(409, f'Confirmation required: plan_hash {expected}')
            if not self.lock.acquire(blocking=False):
                return error(409, 'busy')
            try:
                today = now.astimezone(timezone.utc).date()
                count = 0
                for entry in _read_history(self.out):
                    try:
                        stamp = datetime.fromisoformat(entry.get('generated_at', '').replace('Z', '+00:00'))
                        if stamp.astimezone(timezone.utc).date() == today:
                            count += 1
                    except (ValueError, TypeError):
                        continue
                if count >= int(os.environ.get('FARESCOUT_DAILY_RUNS', DEFAULT_DAILY_RUNS)):
                    return error(429, 'Daily run limit reached')
                result, entry = run_pipeline(spec, self.out, transport=self.transport,
                                             account_transport=self.account_transport, now=now, quiet=True)
                return self.response(200, {key: entry[key] for key in ('run_id', 'live', 'best_total', 'best_state')})
            finally:
                self.lock.release()
        except BudgetExceeded as exc:
            return error(429, str(exc))
        except MissingApiKey as exc:
            return error(500, str(exc))
        except SerpApiError as exc:
            return error(502, str(exc))
        except (FareScoutError, ValueError, OSError) as exc:
            return error(400, str(exc))


def build_server(out, *, port=DEFAULT_PORT, idle_minutes=DEFAULT_IDLE_MINUTES, token=None,
                 transport=None, account_transport=None, now=None):
    if not 0 <= port <= 65535:
        raise ValueError('Invalid port')

    class Handler(BaseHTTPRequestHandler):
        def __getattr__(self, name):
            if name.startswith('do_'):
                return self.handle_request
            raise AttributeError(name)

        def log_message(self, format, *args):
            pass

        def handle_request(self):
            length = 0
            if self.command == 'POST':
                try:
                    raw = self.headers.get('Content-Length')
                    if raw is None or not raw.isascii() or not raw.isdecimal():
                        raise ValueError()
                    length = int(raw)
                except ValueError:
                    app = self.server.app
                    app.last_seen = app.monotonic()
                    host = self.headers.get('Host', '')
                    if host not in (f'127.0.0.1:{app.port}', f'localhost:{app.port}'):
                        self.send_response_data(*app.response(403, {'error': 'Invalid Host'}))
                    else:
                        self.send_response_data(*app.response(411, {'error': 'Content-Length required'}))
                    return
            body = self.rfile.read(length) if length <= MAX_BODY else b''
            self.send_response_data(*self.server.app.handle(self.command, self.path, self.headers, body))

        def send_response_data(self, status, headers, body):
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = handle_request

    httpd = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    app = App(out, port=httpd.server_address[1], token=token or secrets.token_urlsafe(24),
              transport=transport, account_transport=account_transport, now=now,
              idle_seconds=idle_minutes * 60)
    httpd.app = app
    return httpd, app


def serve_until_idle(httpd, app):
    httpd.timeout = 1
    try:
        while not app.is_idle():
            httpd.handle_request()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
