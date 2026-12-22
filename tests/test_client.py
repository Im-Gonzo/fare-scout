import datetime as dt
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from farescout.client import (
    AccountInfo,
    BudgetExceeded,
    fetch_account,
    farescout_home,
    monthly_quota,
    monthly_reserve,
    MissingApiKey,
    SerpApiClient,
    SerpApiError,
    month_usage,
)

SECRET = "sk_test_DO_NOT_LEAK_1234567890"
PARAMS = {"engine": "google_flights", "departure_id": "WAW", "type": "2"}


class FakeTransport:
    def __init__(self, response=None):
        self.calls = []
        self.response = response if response is not None else {"best_flights": []}

    def __call__(self, params):
        self.calls.append(dict(params))
        return self.response


class ClientTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.now = 1_800_000_000.0
        self.transport = FakeTransport()

    def make_client(self, max_live=5, transport=None, api_key=SECRET, ttl=3600):
        return SerpApiClient(
            cache_dir=self.tmp / "cache", ledger_path=self.tmp / "ledger.jsonl",
            max_live=max_live, transport=transport or self.transport, api_key=api_key,
            cache_ttl_s=ttl, clock=lambda: self.now,
        )

    def ledger(self):
        path = self.tmp / "ledger.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()]


class CachingTest(ClientTestCase):
    def test_second_identical_search_is_served_from_cache(self):
        client = self.make_client()

        client.search(PARAMS)
        result = client.search(dict(reversed(list(PARAMS.items()))))

        self.assertEqual(len(self.transport.calls), 1)
        self.assertEqual(result, {"best_flights": []})
        self.assertEqual((client.live_count, client.cached_count), (1, 1))

    def test_cache_survives_a_new_client_instance(self):
        self.make_client().search(PARAMS)
        second = self.make_client()

        second.search(PARAMS)

        self.assertEqual(len(self.transport.calls), 1)
        self.assertEqual(second.cached_count, 1)

    def test_stale_cache_triggers_a_live_call(self):
        client = self.make_client(ttl=60)
        client.search(PARAMS)
        self.now += 61

        client.search(PARAMS)

        self.assertEqual(len(self.transport.calls), 2)

    def test_transport_receives_api_key(self):
        self.make_client().search(PARAMS)

        self.assertEqual(self.transport.calls[0]["api_key"], SECRET)

    def test_api_key_never_written_to_disk(self):
        client = self.make_client()
        client.search(PARAMS)
        client.search(PARAMS)

        for path in self.tmp.rglob("*"):
            if path.is_file():
                self.assertNotIn(SECRET, path.read_text(), str(path))


class BudgetAndKeyTest(ClientTestCase):
    def test_budget_exceeded_raises_before_transport(self):
        client = self.make_client(max_live=1)
        client.search(PARAMS)

        with self.assertRaises(BudgetExceeded):
            client.search({**PARAMS, "departure_id": "KRK"})
        self.assertEqual(len(self.transport.calls), 1)

    def test_cache_hits_do_not_consume_budget(self):
        client = self.make_client(max_live=1)
        client.search(PARAMS)

        client.search(PARAMS)

        self.assertEqual(client.live_count, 1)

    def test_missing_key_raises_only_for_live_call(self):
        self.make_client().search(PARAMS)
        with mock.patch.dict(os.environ, {}, clear=True):
            keyless = self.make_client(api_key=None)
            keyless.search(PARAMS)  # cache hit, fine
            with self.assertRaises(MissingApiKey):
                keyless.search({**PARAMS, "departure_id": "KRK"})

    def test_key_falls_back_to_environment(self):
        with mock.patch.dict(os.environ, {"SERPAPI_API_KEY": "env-key"}, clear=True):
            self.make_client(api_key=None).search(PARAMS)

        self.assertEqual(self.transport.calls[0]["api_key"], "env-key")


class ErrorHandlingTest(ClientTestCase):
    def test_no_results_error_is_cached_as_empty(self):
        empty = {"error": "Google Flights hasn't returned any results for this query."}
        client = self.make_client(transport=FakeTransport(empty))

        self.assertEqual(client.search(PARAMS), empty)
        client.search(PARAMS)

        self.assertEqual(client.live_count, 1)
        self.assertEqual([e["status"] for e in self.ledger()], ["empty", "cached"])

    def test_other_errors_raise_and_are_not_cached(self):
        transport = FakeTransport({"error": "Invalid API key."})
        client = self.make_client(transport=transport)

        with self.assertRaises(SerpApiError) as ctx:
            client.search(PARAMS)
        with self.assertRaises(SerpApiError):
            client.search(PARAMS)

        self.assertIn("Invalid API key", str(ctx.exception))
        self.assertEqual(len(transport.calls), 2)
        self.assertEqual(client.live_count, 2)


class DefaultTransportTest(ClientTestCase):
    def http_error(self, code, body):
        import io
        from urllib.error import HTTPError
        return HTTPError("https://serpapi.com/search.json", code, "err", {}, io.BytesIO(body))

    def test_http_error_with_json_body_becomes_serpapi_error(self):
        client = SerpApiClient(cache_dir=self.tmp / "c", ledger_path=self.tmp / "l.jsonl",
                               max_live=2, api_key=SECRET, clock=lambda: self.now)
        error = self.http_error(400, b'{"error": "Invalid departure_id."}')

        with mock.patch("farescout.client.urlopen", side_effect=error):
            with self.assertRaises(SerpApiError) as ctx:
                client.search(PARAMS)

        self.assertIn("Invalid departure_id", str(ctx.exception))
        self.assertNotIn(SECRET, str(ctx.exception))

    def test_http_error_without_json_names_the_status(self):
        client = SerpApiClient(cache_dir=self.tmp / "c", ledger_path=self.tmp / "l.jsonl",
                               max_live=2, api_key=SECRET, clock=lambda: self.now)

        with mock.patch("farescout.client.urlopen", side_effect=self.http_error(503, b"<html>down</html>")):
            with self.assertRaises(SerpApiError) as ctx:
                client.search(PARAMS)

        self.assertIn("503", str(ctx.exception))


class LedgerTest(ClientTestCase):
    def test_every_search_call_appends_a_ledger_line(self):
        client = self.make_client()
        client.search(PARAMS)
        client.search(PARAMS)

        entries = self.ledger()

        self.assertEqual([e["cached"] for e in entries], [False, True])
        self.assertEqual([e["status"] for e in entries], ["ok", "cached"])
        self.assertEqual(entries[0]["engine"], "google_flights")
        self.assertEqual(entries[0]["key"], entries[1]["key"])

    def test_month_usage_counts_live_successes_in_month_only(self):
        path = self.tmp / "ledger.jsonl"
        lines = [
            {"ts": dt.datetime(2026, 12, 3, tzinfo=dt.timezone.utc).timestamp(), "cached": False, "status": "ok"},
            {"ts": dt.datetime(2026, 12, 4, tzinfo=dt.timezone.utc).timestamp(), "cached": False, "status": "empty"},
            {"ts": dt.datetime(2026, 12, 5, tzinfo=dt.timezone.utc).timestamp(), "cached": True, "status": "cached"},
            {"ts": dt.datetime(2026, 12, 6, tzinfo=dt.timezone.utc).timestamp(), "cached": False, "status": "error"},
            {"ts": dt.datetime(2026, 11, 30, tzinfo=dt.timezone.utc).timestamp(), "cached": False, "status": "ok"},
        ]
        path.write_text("\n".join(json.dumps(l | {"key": "k", "engine": "e"}) for l in lines) + "\n")

        used = month_usage(path, dt.datetime(2026, 12, 21, tzinfo=dt.timezone.utc))

        self.assertEqual(used, 2)

    def test_month_usage_without_ledger_is_zero(self):
        self.assertEqual(month_usage(self.tmp / "missing.jsonl", dt.datetime(2026, 12, 21)), 0)


class MonthlyLimitTest(ClientTestCase):
    def seed_ledger(self, live_entries):
        path = self.tmp / "ledger.jsonl"
        lines = [{"ts": self.now - 60, "key": f"k{n}", "engine": "google_flights", "cached": False, "status": "ok"}
                 for n in range(live_entries)]
        path.write_text("".join(json.dumps(line) + "\n" for line in lines))

    def make_limited(self, limit):
        return SerpApiClient(cache_dir=self.tmp / "cache", ledger_path=self.tmp / "ledger.jsonl",
                             max_live=5, transport=self.transport, api_key=SECRET,
                             clock=lambda: self.now, monthly_limit=limit)

    def test_monthly_limit_blocks_live_calls_before_the_transport(self):
        self.seed_ledger(3)
        client = self.make_limited(3)

        with self.assertRaises(BudgetExceeded):
            client.search(PARAMS)

        self.assertEqual(self.transport.calls, [])

    def test_below_the_monthly_limit_searches_go_through(self):
        self.seed_ledger(2)
        client = self.make_limited(3)

        client.search(PARAMS)

        self.assertEqual(len(self.transport.calls), 1)

    def test_monthly_limit_counts_the_calls_this_client_makes(self):
        client = self.make_limited(1)
        client.search(PARAMS)

        with self.assertRaises(BudgetExceeded):
            client.search({**PARAMS, "departure_id": "KRK"})

    def test_cache_hits_ignore_the_monthly_limit(self):
        client = self.make_limited(1)
        client.search(PARAMS)

        client.search(PARAMS)

        self.assertEqual(client.cached_count, 1)


class QuotaSettingsTest(unittest.TestCase):
    def test_defaults(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual((monthly_quota(), monthly_reserve()), (250, 20))
            self.assertEqual(farescout_home(), Path.home() / ".farescout")

    def test_environment_overrides(self):
        env = {"FARESCOUT_MONTHLY_QUOTA": "100", "FARESCOUT_MONTHLY_RESERVE": "5", "FARESCOUT_HOME": "/tmp/fs-home"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual((monthly_quota(), monthly_reserve()), (100, 5))
            self.assertEqual(farescout_home(), Path("/tmp/fs-home"))


class FetchAccountTest(unittest.TestCase):
    def test_parses_usage_and_sends_only_the_key(self):
        transport = FakeTransport({"this_month_usage": 13, "searches_per_month": 250, "plan_searches_left": 237})

        info = fetch_account(SECRET, transport=transport)

        self.assertEqual(info, AccountInfo(13, 250, 237))
        self.assertEqual(transport.calls, [{"api_key": SECRET}])

    def test_error_response_raises_without_the_key(self):
        transport = FakeTransport({"error": f"Invalid API key {SECRET}"})

        with self.assertRaises(SerpApiError) as ctx:
            fetch_account(SECRET, transport=transport)

        self.assertNotIn(SECRET, str(ctx.exception))

    def test_missing_usage_raises(self):
        with self.assertRaises(SerpApiError):
            fetch_account(SECRET, transport=FakeTransport({"plan_name": "Free Plan"}))

    def test_transport_failure_raises_without_the_key(self):
        def boom(params):
            raise OSError(f"connection reset for {params['api_key']}")

        with self.assertRaises(SerpApiError) as ctx:
            fetch_account(SECRET, transport=boom)

        self.assertNotIn(SECRET, str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
