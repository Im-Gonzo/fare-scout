import contextlib
import hashlib
import datetime as dt
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from farescout.__main__ import main
from farescout.planner import max_live
from farescout.trip import TripSpec
from tests.helpers import base_trip, load_fixture

REPO = Path(__file__).resolve().parent.parent
NOW = dt.datetime(2026, 12, 21, 12, 0, tzinfo=dt.timezone.utc)
SECRET = "sk_test_DO_NOT_LEAK_1234567890"


def expected_hash(trip):
    spec = TripSpec.from_dict(trip)
    spec_hash = hashlib.sha256(json.dumps(spec.to_dict(), sort_keys=True).encode()).hexdigest()
    return hashlib.sha256(f"{spec_hash}:{max_live(spec)}".encode()).hexdigest()[:12]


class CliTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.home = self.tmp / "home"
        patcher = mock.patch.dict(os.environ, {"FARESCOUT_HOME": str(self.home)}, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("SERPAPI_API_KEY", "FARESCOUT_MONTHLY_QUOTA", "FARESCOUT_MONTHLY_RESERVE"):
            os.environ.pop(name, None)

    def write_trip(self, trip):
        path = self.tmp / "trip.json"
        path.write_text(json.dumps(trip))
        return path

    def seed_ledger(self, live_entries, ts):
        self.home.mkdir(parents=True, exist_ok=True)
        lines = [{"ts": ts, "key": f"k{n}", "engine": "google_flights", "cached": False, "status": "ok"}
                 for n in range(live_entries)]
        (self.home / "ledger.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))

    def call(self, *argv, transport=None, account_transport=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(argv), transport=transport, account_transport=account_transport, now=NOW)
        return code, out.getvalue(), err.getvalue()


class PlanCommandTest(CliTestCase):
    def test_plan_prints_budget_lines_without_network(self):
        trip = self.write_trip(base_trip(budget={"max_searches": 7, "detail_lookups": 3}))

        code, out, err = self.call("plan", str(trip))

        self.assertEqual(code, 0, err)
        for line in ("max_live: 10", "month_used: 0/250", "month_reserve: 20", "month_left: 230"):
            self.assertIn(line, out)
        first = json.loads(out.split("first_search: ", 1)[1].splitlines()[0])
        self.assertEqual((first["departure_id"], first["arrival_id"], first["outbound_date"]),
                         ("WAW", "GDL", "2027-02-10"))

    def test_plan_reads_the_shared_ledger(self):
        self.seed_ledger(3, NOW.timestamp() - 60)
        trip = self.write_trip(base_trip())

        code, out, _ = self.call("plan", str(trip))

        self.assertEqual(code, 0)
        self.assertIn("month_used: 3/250", out)
        self.assertIn("month_left: 227", out)

    def test_plan_over_the_monthly_budget_exits_3(self):
        os.environ["FARESCOUT_MONTHLY_QUOTA"] = "25"
        trip = self.write_trip(base_trip(budget={"max_searches": 7, "detail_lookups": 3}))

        code, _, err = self.call("plan", str(trip))

        self.assertEqual(code, 3)
        self.assertIn("budget", err.lower())

    def test_invalid_spec_exits_2_naming_the_field(self):
        trip = self.write_trip(base_trip(cabin="luxury"))

        code, _, err = self.call("plan", str(trip))

        self.assertEqual(code, 2)
        self.assertIn("cabin", err)


class RunCommandTest(CliTestCase):
    TRIP = base_trip(currency="EUR", budget={"max_searches": 2, "detail_lookups": 1})

    @staticmethod
    def route(params):
        if "booking_token" in params:
            return load_fixture("booking_waw_gdl.json")
        return load_fixture("e2e/oneway_waw_gdl_nobags.json")

    def account(self, usage):
        calls = []

        def transport(params):
            calls.append(params)
            return {"this_month_usage": usage, "searches_per_month": 250, "plan_searches_left": 250 - usage}
        return transport, calls

    def run_ok(self, *extra):
        os.environ["SERPAPI_API_KEY"] = SECRET
        calls = []

        def transport(params):
            calls.append(params)
            return self.route(params)
        account, _ = self.account(0)
        out_dir = self.tmp / "report"
        result = self.call("run", str(self.write_trip(self.TRIP)), "--out", str(out_dir),
                           "--confirm", expected_hash(self.TRIP), *extra,
                           transport=transport, account_transport=account)
        return result, out_dir, calls

    def test_run_writes_results_archive_and_history(self):
        (code, out, err), out_dir, _ = self.run_ok()

        self.assertEqual(code, 0, err)
        results = json.loads((out_dir / "results.json").read_text())
        archived = json.loads((out_dir / "runs" / f"{results['run_id']}.json").read_text())
        self.assertEqual(archived, results)
        history = [json.loads(line) for line in (out_dir / "history.jsonl").read_text().splitlines()]
        self.assertEqual(history, [{"run_id": results["run_id"], "spec_hash": results["spec_hash"],
                                    "generated_at": results["generated_at"], "best_total": 605,
                                    "best_state": "confirmed", "live": 2}])

    def test_run_prints_a_short_summary(self):
        (code, out, _), _, _ = self.run_ok()

        self.assertEqual(code, 0)
        self.assertIn("live: 2", out)
        self.assertIn("best: 605 EUR confirmed", out)
        self.assertRegex(out, r"run_id: 20261221T120000Z-[0-9a-f]{8}")

    def test_run_uses_the_shared_ledger_and_cache(self):
        _, _, calls = self.run_ok()

        self.assertTrue((self.home / "ledger.jsonl").exists())
        self.assertTrue((self.home / "cache").is_dir())
        self.assertEqual(len(calls), 2)

    def test_second_run_history_appends(self):
        self.run_ok()

        _, out_dir, calls = self.run_ok()

        self.assertEqual(len((out_dir / "history.jsonl").read_text().splitlines()), 2)
        repeated_search = [c for c in calls if "booking_token" not in c]
        self.assertEqual(repeated_search, [])

    def test_run_writes_the_report(self):
        (code, _, _), out_dir, _ = self.run_ok()

        self.assertEqual(code, 0)
        self.assertIn('data-fs="card"', (out_dir / "report.html").read_text(encoding="utf-8"))

    def test_render_rebuilds_the_report_without_network(self):
        _, out_dir, _ = self.run_ok()
        (out_dir / "report.html").unlink()

        code, _, err = self.call("render", str(out_dir))

        self.assertEqual(code, 0, err)
        self.assertIn('data-fs="runs"', (out_dir / "report.html").read_text(encoding="utf-8"))

    def test_render_without_results_exits_2(self):
        code, _, _ = self.call("render", str(self.tmp / "nothing"))

        self.assertEqual(code, 2)

    def test_missing_key_exits_2_before_any_network(self):
        account, account_calls = self.account(0)
        calls = []

        code, _, err = self.call("run", str(self.write_trip(self.TRIP)), "--out", str(self.tmp / "r"),
                                 "--confirm", expected_hash(self.TRIP),
                                 transport=lambda p: calls.append(p), account_transport=account)

        self.assertEqual(code, 2)
        self.assertIn("SERPAPI_API_KEY", err)
        self.assertEqual((calls, account_calls), ([], []))

    def test_account_usage_over_budget_exits_3_without_searching(self):
        os.environ["SERPAPI_API_KEY"] = SECRET
        account, _ = self.account(229)
        calls = []

        code, _, err = self.call("run", str(self.write_trip(self.TRIP)), "--out", str(self.tmp / "r"),
                                 "--confirm", expected_hash(self.TRIP),
                                 transport=lambda p: calls.append(p), account_transport=account)

        self.assertEqual(code, 3)
        self.assertIn("budget", err.lower())
        self.assertEqual(calls, [])

    def test_failed_account_check_warns_and_continues(self):
        os.environ["SERPAPI_API_KEY"] = SECRET

        def broken(params):
            return {"error": "Account endpoint unavailable"}

        code, _, err = self.call("run", str(self.write_trip(self.TRIP)), "--out", str(self.tmp / "r"),
                                 "--confirm", expected_hash(self.TRIP),
                                 transport=self.route, account_transport=broken)

        self.assertEqual(code, 0)
        self.assertIn("account", err.lower())
        self.assertNotIn(SECRET, err)


class PlanJsonTest(CliTestCase):
    def test_plan_json_carries_the_hash_and_budget(self):
        trip = base_trip(budget={"max_searches": 7, "detail_lookups": 3})

        code, out, _ = self.call("plan", str(self.write_trip(trip)), "--json")

        data = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(data["plan_hash"], expected_hash(trip))
        self.assertEqual((data["max_live"], data["month_used"], data["month_quota"], data["month_reserve"],
                          data["month_left"], data["over_budget"]), (10, 0, 250, 20, 230, False))
        self.assertEqual(data["first_search"]["arrival_id"], "GDL")
        self.assertEqual(len(data["spec_hash"]), 64)

    def test_plan_json_over_budget_exits_3_and_still_prints(self):
        os.environ["FARESCOUT_MONTHLY_QUOTA"] = "25"
        trip = base_trip(budget={"max_searches": 7, "detail_lookups": 3})

        code, out, _ = self.call("plan", str(self.write_trip(trip)), "--json")

        self.assertEqual(code, 3)
        self.assertTrue(json.loads(out)["over_budget"])

    def test_hash_changes_with_the_trip(self):
        self.assertNotEqual(expected_hash(base_trip()), expected_hash(base_trip(cabin="business")))


class ConfirmTest(CliTestCase):
    TRIP = base_trip(budget={"max_searches": 2, "detail_lookups": 1})

    def attempt(self, *confirm):
        os.environ["SERPAPI_API_KEY"] = SECRET
        calls = []
        result = self.call("run", str(self.write_trip(self.TRIP)), "--out", str(self.tmp / "r"), *confirm,
                           transport=lambda p: calls.append(p), account_transport=lambda p: calls.append(p))
        return result, calls

    def test_run_without_confirmation_exits_3_naming_the_hash(self):
        (code, _, err), calls = self.attempt()

        self.assertEqual(code, 3)
        self.assertIn(f"plan_hash {expected_hash(self.TRIP)}", err)
        self.assertEqual(calls, [])

    def test_run_with_a_stale_hash_exits_3(self):
        (code, _, err), calls = self.attempt("--confirm", "000000000000")

        self.assertEqual(code, 3)
        self.assertIn(f"plan_hash {expected_hash(self.TRIP)}", err)
        self.assertEqual(calls, [])


class SummaryTest(RunCommandTest):
    def test_summary_is_short_and_complete(self):
        (code, out, err), out_dir, _ = self.run_ok("--summary")

        lines = out.strip().splitlines()
        self.assertEqual(code, 0, err)
        self.assertLessEqual(len(lines), 30)
        self.assertRegex(lines[0], r"^run_id: 20261221T120000Z-[0-9a-f]{8}$")
        self.assertIn("searches: 2/3 this run, 2/250 this month (reserve 20)", lines)
        self.assertIn("best: 605 EUR confirmed · Gotogate · KLM + Aeromexico · Wed 10 Feb 16:55 → 07:46+1 · 2 stops", lines)
        self.assertEqual(lines[-1], f"report: {out_dir / 'report.html'}")

    def test_summary_lists_options(self):
        (_, out, _), _, _ = self.run_ok("--summary")

        lines = out.strip().splitlines()
        options = lines[lines.index("options:") + 1:lines.index("options:") + 6]
        self.assertEqual(options[0], "1. 605 EUR confirmed · one_ticket · KLM + Aeromexico · Wed 10 Feb · 21h 51m · 2 stops")
        self.assertTrue(options[1].startswith("2. 580 EUR could_win · one_ticket · Air France + Aeromexico"))

    def test_summary_mentions_the_previous_run(self):
        self.run_ok("--summary")

        (_, out, _), _, _ = self.run_ok("--summary")

        self.assertIn("previous: 605 EUR on 21 Dec 12:00", out.splitlines())

    def test_first_run_has_no_previous_line(self):
        (_, out, _), _, _ = self.run_ok("--summary")

        self.assertFalse(any(line.startswith("previous:") for line in out.splitlines()))


class SummaryFormatTest(RunCommandTest):
    @staticmethod
    def one_stop_route(params):
        if "booking_token" in params:
            return {"booking_options": [{"together": {"book_with": "American", "airline": True, "price": 433,
                                                      "baggage_prices": ["1 free carry-on", "1st checked bag: 75"]}}]}
        return {"other_flights": [{
            "price": 436, "total_duration": 870, "booking_token": "t",
            "layovers": [{"id": "LHR", "duration": 200}],
            "flights": [
                {"departure_airport": {"id": "WAW", "time": "2027-02-10 07:20"},
                 "arrival_airport": {"id": "LHR", "time": "2027-02-10 09:25"},
                 "duration": 185, "airline": "British Airways", "flight_number": "BA 851"},
                {"departure_airport": {"id": "LHR", "time": "2027-02-10 12:45"},
                 "arrival_airport": {"id": "YYZ", "time": "2027-02-10 15:50"},
                 "duration": 485, "airline": "British Airways", "flight_number": "BA 93"},
            ]}]}

    def test_whole_amounts_have_no_decimals_and_one_stop_is_singular(self):
        os.environ["SERPAPI_API_KEY"] = SECRET
        trip = base_trip(destination=["YYZ"], currency="EUR", bags={"carry_on": 1, "checked": 1},
                         budget={"max_searches": 1, "detail_lookups": 1})
        account, _ = self.account(0)

        code, out, err = self.call("run", str(self.write_trip(trip)), "--out", str(self.tmp / "r"),
                                   "--confirm", expected_hash(trip), "--summary",
                                   transport=self.one_stop_route, account_transport=account)

        self.assertEqual(code, 0, err)
        self.assertIn("best: 508 EUR confirmed · American · British Airways · Wed 10 Feb 07:20 → 15:50 · 1 stop",
                      out.splitlines())
        self.assertIn("1. 508 EUR confirmed · one_ticket · British Airways · Wed 10 Feb · 14h 30m · 1 stop",
                      out.splitlines())


class VerdictCommandTest(RunCommandTest):
    def test_verdict_is_stored_and_rendered(self):
        _, out_dir, _ = self.run_ok()

        code, _, err = self.call("verdict", str(out_dir), "--text", "Book the Gotogate KLM ticket <today>.")

        self.assertEqual(code, 0, err)
        results = json.loads((out_dir / "results.json").read_text())
        archived = json.loads((out_dir / "runs" / f"{results['run_id']}.json").read_text())
        self.assertEqual((results["verdict"], archived["verdict"]),
                         ("Book the Gotogate KLM ticket <today>.", "Book the Gotogate KLM ticket <today>."))
        self.assertIn("Book the Gotogate KLM ticket &lt;today&gt;.", (out_dir / "report.html").read_text())

    def test_empty_verdict_removes_it(self):
        _, out_dir, _ = self.run_ok()
        self.call("verdict", str(out_dir), "--text", "First.")

        code, _, _ = self.call("verdict", str(out_dir), "--text", "")

        self.assertEqual(code, 0)
        self.assertNotIn("verdict", json.loads((out_dir / "results.json").read_text()))

    def test_long_or_multiline_verdict_exits_2(self):
        _, out_dir, _ = self.run_ok()

        long_code, _, _ = self.call("verdict", str(out_dir), "--text", "x" * 301)
        multi_code, _, _ = self.call("verdict", str(out_dir), "--text", "one\ntwo")

        self.assertEqual((long_code, multi_code), (2, 2))

    def test_verdict_without_results_exits_2(self):
        code, _, _ = self.call("verdict", str(self.tmp / "none"), "--text", "x")

        self.assertEqual(code, 2)


class ServeCommandTest(CliTestCase):
    def test_serve_without_results_exits_2_before_binding(self):
        with mock.patch("farescout.server.build_server") as build:
            code, _, err = self.call("serve", str(self.tmp / "nothing"))

        self.assertEqual(code, 2)
        self.assertTrue(err)
        build.assert_not_called()


class KeyFileTest(RunCommandTest):
    def test_key_file_in_the_home_is_used_when_env_is_unset(self):
        self.home.mkdir(parents=True, exist_ok=True)
        (self.home / "serpapi_key").write_text(SECRET + "\n")
        seen = []

        def transport(params):
            seen.append(params["api_key"])
            return self.route(params)
        account, _ = self.account(0)

        code, out, err = self.call("run", str(self.write_trip(self.TRIP)), "--out", str(self.tmp / "r"),
                                   "--confirm", expected_hash(self.TRIP), transport=transport, account_transport=account)

        self.assertEqual(code, 0, err)
        self.assertEqual(set(seen), {SECRET})
        self.assertNotIn(SECRET, out + err)

    def test_missing_key_names_both_sources(self):
        account, _ = self.account(0)

        code, _, err = self.call("run", str(self.write_trip(self.TRIP)), "--out", str(self.tmp / "r"),
                                 "--confirm", expected_hash(self.TRIP), transport=self.route, account_transport=account)

        self.assertEqual(code, 2)
        self.assertIn("SERPAPI_API_KEY", err)
        self.assertIn("serpapi_key", err)


class SubprocessTest(unittest.TestCase):
    def test_module_entry_point_runs_plan(self):
        tmp = Path(tempfile.mkdtemp())
        trip = tmp / "trip.json"
        trip.write_text(json.dumps(base_trip()))
        env = {**os.environ, "PYTHONPATH": str(REPO), "FARESCOUT_HOME": str(tmp / "home")}
        env.pop("SERPAPI_API_KEY", None)

        proc = subprocess.run([sys.executable, "-m", "farescout", "plan", str(trip)], cwd=tmp, env=env,
                              capture_output=True, text=True, timeout=60)

        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("max_live: 13", proc.stdout)


if __name__ == "__main__":
    unittest.main()
