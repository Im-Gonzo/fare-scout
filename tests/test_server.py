import copy
import datetime as dt
import http.client
import json
import os
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from farescout.__main__ import plan_hash
from farescout.server import App, MAX_BODY, apply_edits, build_server
from farescout.trip import TripSpec, TripSpecError
from tests.helpers import FIXTURES, load_fixture
from tests.html_tree import parse

RESULTS_FIXTURE = FIXTURES.parent / "results_v2_waw_gdl.json"
TRIP = json.loads(RESULTS_FIXTURE.read_text(encoding="utf-8"))["trip"]
NOW = dt.datetime(2026, 12, 21, 12, 0, tzinfo=dt.timezone.utc)
PORT = 8737
TOKEN = "tok_test_123"
SECRET = "sk_test_DO_NOT_LEAK_1234567890"
HOST = f"127.0.0.1:{PORT}"


def oneway_fields(**changes):
    fields = {"from": "WAW", "to": "GDL", "via": "", "depart": "2027-02-10", "depart_to": "",
              "return": "", "return_to": "", "adults": "1", "carry_on": "1", "checked": "0",
              "cabin": "economy"}
    fields.update(changes)
    return fields


class ApplyEditsTest(unittest.TestCase):
    def test_missing_fields_keep_the_trip(self):
        spec = apply_edits(TRIP, {})

        self.assertEqual(spec.to_dict(), TripSpec.from_dict(TRIP).to_dict())
        self.assertEqual((spec.origin, spec.destination, spec.via), (("WAW",), ("GDL",), ("MEX",)))

    def test_places_split_trim_and_uppercase_iata_only(self):
        spec = apply_edits(TRIP, {"to": " yyz, /m/0d060g ,", "via": ""})

        self.assertEqual(spec.destination, ("YYZ", "/m/0d060g"))
        self.assertEqual(spec.via, ())

    def test_empty_depart_to_means_one_day(self):
        spec = apply_edits(TRIP, {"depart": "2027-03-01", "depart_to": ""})

        self.assertEqual((spec.depart.earliest.isoformat(), spec.depart.latest.isoformat()),
                         ("2027-03-01", "2027-03-01"))

    def test_return_makes_a_round_trip_and_empty_return_is_one_way(self):
        spec = apply_edits(TRIP, {"via": "", "return": "2027-02-20", "return_to": "2027-02-22"})
        back = apply_edits(TRIP, {"return": ""})

        self.assertEqual((spec.return_window.earliest.isoformat(), spec.return_window.latest.isoformat()),
                         ("2027-02-20", "2027-02-22"))
        self.assertIsNone(back.return_window)

    def test_counts_and_cabin(self):
        spec = apply_edits(TRIP, {"adults": "2", "carry_on": "0", "checked": "2", "cabin": "business"})

        self.assertEqual((spec.passengers.adults, spec.bags.carry_on, spec.bags.checked, spec.cabin),
                         (2, 0, 2, "business"))

    def test_untouched_settings_survive(self):
        spec = apply_edits(TRIP, {"to": "YYZ"})

        self.assertEqual((spec.currency, spec.max_searches, spec.detail_lookups), ("EUR", 6, 3))

    def test_bad_input_names_the_field(self):
        cases = [({"adults": "two"}, "adults"), ({"colour": "red"}, "colour"),
                 ({"checked": 1}, "checked"), ({"cabin": "cargo"}, "cabin")]
        for fields, name in cases:
            with self.subTest(name=name):
                with self.assertRaises(TripSpecError) as caught:
                    apply_edits(TRIP, fields)
                self.assertIn(name, str(caught.exception))


class AppTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.out = self.tmp / "trip"
        (self.out / "runs").mkdir(parents=True)
        shutil.copy(RESULTS_FIXTURE, self.out / "results.json")
        patcher = mock.patch.dict(os.environ, {"FARESCOUT_HOME": str(self.tmp / "home")}, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("SERPAPI_API_KEY", "FARESCOUT_MONTHLY_QUOTA", "FARESCOUT_MONTHLY_RESERVE",
                     "FARESCOUT_DAILY_RUNS"):
            os.environ.pop(name, None)
        self.calls = []
        self.clock = [100.0]
        self.app = App(self.out, port=PORT, token=TOKEN, transport=self.transport,
                       account_transport=self.account, now=NOW, monotonic=lambda: self.clock[0],
                       idle_seconds=60)

    def transport(self, params):
        self.calls.append(params)
        if "booking_token" in params:
            return load_fixture("booking_waw_gdl.json")
        return load_fixture("e2e/oneway_waw_gdl_nobags.json")

    @staticmethod
    def account(params):
        return {"this_month_usage": 0, "searches_per_month": 250, "plan_searches_left": 250}

    def get(self, path="/", host=HOST):
        return self.app.handle("GET", path, {"Host": host}, b"")

    def post(self, path, payload, **header_changes):
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        headers = {"Host": HOST, "Origin": f"http://{HOST}", "Content-Type": "application/json",
                   "Content-Length": str(len(body)), "Sec-Fetch-Site": "same-origin"}
        for name, value in header_changes.items():
            name = name.replace("_", "-")
            if value is None:
                headers.pop(name, None)
            else:
                headers[name] = value
        return self.app.handle("POST", path, headers, body)

    def plan(self, fields):
        return self.post("/plan", {"token": TOKEN, "fields": fields})

    def start_run(self, fields, confirm=None):
        if confirm is None:
            confirm = plan_hash(apply_edits(TRIP, fields))
        return self.post("/run", {"token": TOKEN, "fields": fields, "plan_hash": confirm})

    @staticmethod
    def body(response):
        return json.loads(response[2])


class GuardTest(AppTestCase):
    def test_foreign_host_is_refused(self):
        for host in ("evil.example:8737", "127.0.0.1:9999", "localhost", "127.0.0.1"):
            with self.subTest(host=host):
                self.assertEqual(self.get(host=host)[0], 403)

    def test_localhost_name_is_accepted(self):
        self.assertEqual(self.get(host=f"localhost:{PORT}")[0], 200)

    def test_cross_origin_post_is_refused(self):
        cases = [{"Origin": "http://evil.example"}, {"Origin": None},
                 {"Origin": f"http://localhost:{PORT}"}, {"Sec_Fetch_Site": "cross-site"}]
        for change in cases:
            with self.subTest(change=change):
                self.assertEqual(self.post("/plan", {"token": TOKEN, "fields": {}}, **change)[0], 403)

    def test_missing_sec_fetch_site_is_allowed(self):
        response = self.post("/plan", {"token": TOKEN, "fields": {}}, Sec_Fetch_Site=None)

        self.assertEqual(response[0], 200)

    def test_non_json_content_type_is_refused(self):
        response = self.post("/plan", {"token": TOKEN, "fields": {}}, Content_Type="text/plain")

        self.assertEqual(response[0], 415)

    def test_oversized_body_is_refused(self):
        response = self.post("/plan", {"token": TOKEN, "fields": {}}, Content_Length=str(MAX_BODY + 1))

        self.assertEqual(response[0], 413)

    def test_wrong_or_missing_token_is_refused(self):
        for payload in ({"token": "nope", "fields": {}}, {"fields": {}}):
            with self.subTest(payload=payload):
                self.assertEqual(self.post("/plan", payload)[0], 403)

    def test_malformed_json_is_400(self):
        for payload in (b"{not json", b"[1, 2]"):
            with self.subTest(payload=payload):
                self.assertEqual(self.post("/plan", payload)[0], 400)

    def test_routes_and_methods(self):
        self.assertEqual(self.get("/results.json")[0], 404)
        self.assertEqual(self.app.handle("DELETE", "/", {"Host": HOST}, b"")[0], 405)
        self.assertEqual(self.app.handle("GET", "/plan", {"Host": HOST}, b"")[0], 405)
        self.assertEqual(self.post("/nowhere", {"token": TOKEN})[0], 404)

    def test_every_response_is_uncached_and_has_no_cors(self):
        responses = [self.get(), self.get(host="evil.example"), self.plan({}),
                     self.post("/plan", {"token": TOKEN, "fields": {}}, Origin="http://evil.example")]
        for status, headers, _ in responses:
            with self.subTest(status=status):
                names = {k.lower(): v for k, v in headers.items()}
                self.assertEqual(names.get("cache-control"), "no-store")
                self.assertEqual(names.get("x-content-type-options"), "nosniff")
                self.assertEqual(names.get("referrer-policy"), "no-referrer")
                self.assertFalse([k for k in names if k.startswith("access-control-")])

    def test_header_lookup_is_case_insensitive(self):
        response = self.app.handle("GET", "/", {"host": HOST}, b"")

        self.assertEqual(response[0], 200)


class PageTest(AppTestCase):
    def test_page_is_the_live_report(self):
        status, headers, body = self.get()

        doc = parse(body.decode())
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/html"))
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(doc.find("meta", name="fs-token").attrs["content"], TOKEN)
        self.assertTrue(doc.find_all("button", data_fs="plan"))

    def test_page_reads_the_latest_results(self):
        data = json.loads((self.out / "results.json").read_text())
        data["verdict"] = "Fresh verdict."
        (self.out / "results.json").write_text(json.dumps(data))

        doc = parse(self.get()[2].decode())

        self.assertEqual(doc.find(data_fs="verdict").text(), "Fresh verdict.")


class PlanEndpointTest(AppTestCase):
    def test_plan_returns_the_cli_plan_object_without_network(self):
        status, headers, body = self.plan(oneway_fields())

        data = json.loads(body)
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("application/json"))
        self.assertEqual(data["plan_hash"], plan_hash(apply_edits(TRIP, oneway_fields())))
        self.assertEqual(set(data), {"plan_hash", "spec_hash", "max_live", "month_used", "month_quota",
                                     "month_reserve", "month_left", "over_budget", "first_search"})
        self.assertEqual(self.calls, [])

    def test_bad_fields_are_400_naming_the_field(self):
        status, _, body = self.plan(oneway_fields(adults="lots"))

        self.assertEqual(status, 400)
        self.assertIn("adults", json.loads(body)["error"])


class RunEndpointTest(AppTestCase):
    def setUp(self):
        super().setUp()
        os.environ["SERPAPI_API_KEY"] = SECRET

    def test_run_requires_the_matching_plan_hash(self):
        status, _, body = self.start_run(oneway_fields(), confirm="000000000000")

        expected = plan_hash(apply_edits(TRIP, oneway_fields()))
        self.assertEqual(status, 409)
        self.assertIn(f"plan_hash {expected}", json.loads(body)["error"])
        self.assertEqual(self.calls, [])

    def test_run_writes_results_history_and_report(self):
        status, _, body = self.start_run(oneway_fields())

        data = json.loads(body)
        results = json.loads((self.out / "results.json").read_text())
        history = (self.out / "history.jsonl").read_text().splitlines()
        self.assertEqual(status, 200, body)
        self.assertEqual(set(data), {"run_id", "live", "best_total", "best_state"})
        self.assertEqual(results["run_id"], data["run_id"])
        self.assertEqual(results["trip"]["via"], [])
        self.assertTrue((self.out / "runs" / f"{data['run_id']}.json").exists())
        self.assertEqual(json.loads(history[-1])["run_id"], data["run_id"])
        self.assertTrue((self.out / "report.html").exists())
        self.assertTrue(self.calls)

    def test_written_report_stays_static(self):
        self.start_run(oneway_fields())

        doc = parse((self.out / "report.html").read_text())

        self.assertEqual(doc.find_all("meta", name="fs-token"), [])
        self.assertEqual(doc.find_all("button", data_fs="plan"), [])

    def test_daily_cap_stops_runs_without_network(self):
        os.environ["FARESCOUT_DAILY_RUNS"] = "2"
        entry = {"run_id": "x", "spec_hash": "y", "generated_at": NOW.isoformat(), "best_total": 1,
                 "best_state": "confirmed", "live": 1}
        yesterday = dict(entry, generated_at=(NOW - dt.timedelta(days=1)).isoformat())
        (self.out / "history.jsonl").write_text("".join(json.dumps(e) + "\n" for e in (yesterday, entry, entry)))

        status, _, _ = self.start_run(oneway_fields())

        self.assertEqual(status, 429)
        self.assertEqual(self.calls, [])

    def test_yesterdays_runs_do_not_count(self):
        os.environ["FARESCOUT_DAILY_RUNS"] = "1"
        old = {"run_id": "x", "spec_hash": "y", "generated_at": (NOW - dt.timedelta(days=1)).isoformat(),
               "best_total": 1, "best_state": "confirmed", "live": 1}
        (self.out / "history.jsonl").write_text(json.dumps(old) + "\n")

        self.assertEqual(self.start_run(oneway_fields())[0], 200)

    def test_over_budget_is_429_without_network(self):
        os.environ["FARESCOUT_MONTHLY_QUOTA"] = "1"
        os.environ["FARESCOUT_MONTHLY_RESERVE"] = "0"

        status, _, body = self.start_run(oneway_fields())

        self.assertEqual(status, 429)
        self.assertIn("budget", json.loads(body)["error"].lower())
        self.assertEqual(self.calls, [])

    def test_missing_key_is_500_and_names_both_sources(self):
        del os.environ["SERPAPI_API_KEY"]

        status, _, body = self.start_run(oneway_fields())

        self.assertEqual(status, 500)
        self.assertIn("SERPAPI_API_KEY", json.loads(body)["error"])
        self.assertIn("serpapi_key", json.loads(body)["error"])

    def test_search_failure_never_leaks_the_key(self):
        def broken(params):
            raise OSError(f"connection reset for api_key={SECRET}")
        app = App(self.out, port=PORT, token=TOKEN, transport=broken, account_transport=self.account, now=NOW)

        status, _, body = app.handle("POST", "/run", {
            "Host": HOST, "Origin": f"http://{HOST}", "Content-Type": "application/json"},
            json.dumps({"token": TOKEN, "fields": oneway_fields(),
                        "plan_hash": plan_hash(apply_edits(TRIP, oneway_fields()))}).encode())

        written = "".join(p.read_text() for p in self.out.rglob("*") if p.is_file())
        self.assertIn(status, (200, 502))
        self.assertNotIn(SECRET, body.decode())
        self.assertNotIn(SECRET, written)

    def test_only_one_run_at_a_time(self):
        entered, release = threading.Event(), threading.Event()
        responses = []

        def slow(params):
            entered.set()
            release.wait(5)
            return self.transport(params)
        app = App(self.out, port=PORT, token=TOKEN, transport=slow, account_transport=self.account, now=NOW)
        payload = json.dumps({"token": TOKEN, "fields": oneway_fields(),
                              "plan_hash": plan_hash(apply_edits(TRIP, oneway_fields()))}).encode()
        headers = {"Host": HOST, "Origin": f"http://{HOST}", "Content-Type": "application/json"}
        first = threading.Thread(target=lambda: responses.append(app.handle("POST", "/run", headers, payload)))
        first.start()
        self.assertTrue(entered.wait(5))

        second = app.handle("POST", "/run", headers, payload)
        release.set()
        first.join(5)

        self.assertEqual(second[0], 409)
        self.assertIn("busy", json.loads(second[2])["error"])
        self.assertEqual(responses[0][0], 200)


class IdleTest(AppTestCase):
    def test_idle_after_quiet_period_and_requests_reset_it(self):
        self.clock[0] = 150.0
        self.get()
        self.clock[0] = 209.0
        busy = self.app.is_idle()
        self.clock[0] = 210.0

        self.assertFalse(busy)
        self.assertTrue(self.app.is_idle())

    def test_fresh_app_counts_start_as_seen(self):
        self.assertFalse(self.app.is_idle())


class SocketTest(AppTestCase):
    def test_server_binds_loopback_and_serves_the_page_and_plan(self):
        httpd, app = build_server(self.out, port=0, token=TOKEN, now=NOW)
        self.addCleanup(httpd.server_close)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.shutdown)
        host, port = httpd.server_address
        origin = f"127.0.0.1:{port}"

        conn = http.client.HTTPConnection(host, port, timeout=5)
        conn.request("GET", "/", headers={"Host": origin})
        page = conn.getresponse()
        page_body = page.read().decode()
        payload = json.dumps({"token": TOKEN, "fields": {}})
        conn.request("POST", "/plan", body=payload, headers={
            "Host": origin, "Origin": f"http://{origin}", "Content-Type": "application/json"})
        plan = conn.getresponse()
        plan_body = json.loads(plan.read())
        conn.close()

        self.assertEqual(host, "127.0.0.1")
        self.assertEqual(page.status, 200)
        self.assertIn(TOKEN, page_body)
        self.assertEqual(plan.status, 200)
        self.assertIn("plan_hash", plan_body)

    def test_post_without_content_length_is_411(self):
        httpd, _ = build_server(self.out, port=0, token=TOKEN, now=NOW)
        self.addCleanup(httpd.server_close)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.shutdown)
        host, port = httpd.server_address

        conn = http.client.HTTPConnection(host, port, timeout=5)
        conn.putrequest("POST", "/plan", skip_host=True)
        conn.putheader("Host", f"127.0.0.1:{port}")
        conn.putheader("Origin", f"http://127.0.0.1:{port}")
        conn.putheader("Content-Type", "application/json")
        conn.endheaders()
        response = conn.getresponse()
        response.read()
        conn.close()

        self.assertEqual(response.status, 411)


if __name__ == "__main__":
    unittest.main()
