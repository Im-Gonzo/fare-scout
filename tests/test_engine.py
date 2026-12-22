import datetime as dt
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from farescout.client import SerpApiClient
from farescout.engine import run_trip
from farescout.trip import TripSpec
from tests.helpers import base_trip, load_fixture

NOW = dt.datetime(2026, 12, 21, 12, 0, tzinfo=dt.timezone.utc)
EMPTY = {"error": "Google Flights hasn't returned any results for this query."}
ONEWAY = load_fixture("oneway_waw_gdl.json")
AF_TOKEN = ONEWAY["best_flights"][1]["booking_token"]


def itin(price, number, dep, arr, dep_time, arr_time, booking_token=None):
    item = {
        "price": price, "total_duration": 120, "type": "One way", "layovers": [],
        "flights": [{
            "departure_airport": {"id": dep, "name": dep, "time": dep_time},
            "arrival_airport": {"id": arr, "name": arr, "time": arr_time},
            "duration": 120, "airline": "X", "flight_number": number,
        }],
    }
    if booking_token:
        item["booking_token"] = booking_token
    return item


def booking(price, baggage, seller="Seller"):
    return {"booking_options": [{"together": {
        "book_with": seller, "airline": False, "price": price, "baggage_prices": baggage,
        "booking_request": {"url": "https://www.google.com/travel/clk/f", "post_data": "u=abc"},
    }}]}


class RoutingTransport:
    def __init__(self, route):
        self.route = route
        self.calls = []

    def __call__(self, params):
        self.calls.append(dict(params))
        return self.route(params)

    def searches(self):
        return [c for c in self.calls if "booking_token" not in c and "departure_token" not in c]

    def lookups(self, kind):
        return [c for c in self.calls if kind in c]


def oneway_route(params):
    if params.get("booking_token") == AF_TOKEN:
        return load_fixture("e2e/booking_waw_gdl_airfrance.json")
    if "booking_token" in params:
        return load_fixture("booking_waw_gdl.json")
    return ONEWAY


class EngineTestCase(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {}, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("FARESCOUT_MONTHLY_QUOTA", "FARESCOUT_MONTHLY_RESERVE"):
            os.environ.pop(name, None)

    def run_with(self, trip, route, max_live=40):
        tmp = Path(tempfile.mkdtemp())
        transport = RoutingTransport(route)
        client = SerpApiClient(cache_dir=tmp / "cache", ledger_path=tmp / "ledger.jsonl",
                               max_live=max_live, transport=transport, api_key="k",
                               clock=NOW.timestamp)
        result = run_trip(TripSpec.from_dict(trip), client, NOW)
        return result, transport


def by_flights(result):
    return {tuple(s["flight_number"] for leg in p["legs"] for s in leg["segments"]): p
            for p in result["proposals"]}


class OneWayDetailTest(EngineTestCase):
    TRIP = base_trip(bags={"carry_on": 1, "checked": 1}, currency="EUR",
                     budget={"max_searches": 5, "detail_lookups": 1})

    def test_one_ticket_search_yields_its_five_cheapest_itineraries(self):
        result, _ = self.run_with(self.TRIP, oneway_route)

        self.assertEqual(sorted(p["fare"] for p in result["proposals"]), [580, 605, 732, 742, 1082])

    def test_confirmed_winner_uses_the_booking_price_and_seller(self):
        result, _ = self.run_with(self.TRIP, oneway_route)

        top = result["proposals"][0]
        self.assertEqual((top["rank"], top["strategy"], top["price_state"]), (1, "one_ticket", "confirmed"))
        self.assertEqual(top["fare"], 605)
        self.assertEqual(top["total"], {"low": 605, "high": 605, "unknown": []})
        self.assertEqual(top["tickets"][0]["booking"]["seller"], "Gotogate")
        self.assertEqual(top["tickets"][0]["fare"], 605)

    def test_unchecked_cheaper_fare_could_still_win_and_ranks_second(self):
        result, _ = self.run_with(self.TRIP, oneway_route)

        second = result["proposals"][1]
        self.assertEqual((second["fare"], second["price_state"]), (580, "could_win"))
        self.assertIsNone(second["tickets"][0]["booking"])
        self.assertEqual(second["total"]["unknown"], ["bag policy not fetched"])

    def test_fares_beyond_the_tolerance_cannot_win(self):
        result, _ = self.run_with(self.TRIP, oneway_route)

        states = [(p["fare"], p["price_state"]) for p in result["proposals"][2:]]
        self.assertEqual(states, [(732, "cannot_win"), (742, "cannot_win"), (1082, "cannot_win")])

    def test_bag_checks_stop_once_no_candidate_can_beat_the_winner(self):
        trip = {**self.TRIP, "budget": {"max_searches": 5, "detail_lookups": 5}}

        _, transport = self.run_with(trip, oneway_route)

        self.assertEqual(len(transport.lookups("booking_token")), 2)

    def test_a_second_confirmed_option_is_ranked_by_its_total(self):
        trip = {**self.TRIP, "budget": {"max_searches": 5, "detail_lookups": 2}}

        result, _ = self.run_with(trip, oneway_route)

        air_france = by_flights(result)[("AF 1047", "AM 4", "AM 200")]
        self.assertEqual((air_france["fare"], air_france["price_state"], air_france["rank"]),
                         (1417, "confirmed", 5))

    def test_booking_lookup_reuses_the_search_params(self):
        _, transport = self.run_with(self.TRIP, oneway_route)

        lookup = transport.lookups("booking_token")[0]
        self.assertEqual((lookup["departure_id"], lookup["arrival_id"], lookup["outbound_date"], lookup["type"]),
                         ("WAW", "GDL", "2027-02-10", "2"))

    def test_without_detail_lookups_everything_could_win(self):
        trip = {**self.TRIP, "budget": {"max_searches": 5, "detail_lookups": 0}}

        result, transport = self.run_with(trip, oneway_route)

        self.assertEqual(transport.lookups("booking_token"), [])
        self.assertEqual({p["price_state"] for p in result["proposals"]}, {"could_win"})
        self.assertEqual(result["proposals"][0]["fare"], 580)


class UnknownFeesTest(EngineTestCase):
    def test_a_failed_bag_check_never_outranks_a_confirmed_price(self):
        trip = base_trip(bags={"carry_on": 0, "checked": 1}, budget={"max_searches": 1, "detail_lookups": 3})

        def route(params):
            if params.get("booking_token") == "cheap":
                return {"error": "Booking lookup failed."}
            if params.get("booking_token") == "dear":
                return booking(600, ["1st checked bag free"])
            return {"other_flights": [
                itin(500, "A 1", "WAW", "GDL", "2027-02-10 08:00", "2027-02-10 20:00", "cheap"),
                itin(590, "B 1", "WAW", "GDL", "2027-02-10 09:00", "2027-02-10 21:00", "dear"),
            ]}

        result, _ = self.run_with(trip, route)

        self.assertEqual([(p["fare"], p["price_state"]) for p in result["proposals"]],
                         [(600, "confirmed"), (500, "could_win")])
        self.assertTrue(any("Booking lookup failed" in note for note in result["notes"]))

    def test_option_with_a_known_bag_fee_beats_a_cheaper_fare_with_unknown_fee(self):
        trip = base_trip(bags={"carry_on": 0, "checked": 1}, budget={"max_searches": 1, "detail_lookups": 1})

        def route(params):
            if "booking_token" in params:
                return {"booking_options": [
                    {"together": {"book_with": "Cheap", "price": 400, "baggage_prices": ["Checked bag policy unclear"]}},
                    {"together": {"book_with": "Clear", "price": 450, "baggage_prices": ["1st checked bag: 30"]}},
                ]}
            return {"other_flights": [itin(400, "A 1", "WAW", "GDL", "2027-02-10 08:00", "2027-02-10 20:00", "t")]}

        result, _ = self.run_with(trip, route)

        top = result["proposals"][0]
        self.assertEqual(top["tickets"][0]["booking"]["seller"], "Clear")
        self.assertEqual((top["fare"], top["total"]["low"], top["price_state"]), (450, 480, "confirmed"))


class RoundTripTest(EngineTestCase):
    TRIP = base_trip(origin=["GDL"], destination=["MAD"], currency="EUR",
                     bags={"carry_on": 1, "checked": 1},
                     **{"return": {"earliest": "2027-02-24", "latest": "2027-02-24"}},
                     budget={"max_searches": 1, "detail_lookups": 2})
    OUTBOUND = load_fixture("roundtrip_gdl_mad.json")
    RETURNS = load_fixture("e2e/roundtrip_return_legs.json")

    @classmethod
    def route(cls, params):
        if "booking_token" in params:
            return load_fixture("e2e/roundtrip_booking.json")
        if "departure_token" in params:
            return cls.RETURNS
        return cls.OUTBOUND

    def test_return_leg_is_followed_then_priced(self):
        result, transport = self.run_with(self.TRIP, self.route)

        follow = transport.lookups("departure_token")
        book = transport.lookups("booking_token")
        self.assertEqual(len(follow), 1)
        self.assertEqual((follow[0]["type"], follow[0]["return_date"]), ("1", "2027-02-24"))
        outbound = self.OUTBOUND["best_flights"] + self.OUTBOUND["other_flights"]
        self.assertEqual(follow[0]["departure_token"], min(outbound, key=lambda i: i["price"])["departure_token"])
        cheapest_return = min(self.RETURNS["other_flights"], key=lambda i: i["price"])
        self.assertEqual(book[0]["booking_token"], cheapest_return["booking_token"])

    def test_fare_class_is_chosen_on_fare_plus_bags(self):
        result, _ = self.run_with(self.TRIP, self.route)

        top = result["proposals"][0]
        self.assertEqual(top["tickets"][0]["booking"]["option_title"], "Economy")
        self.assertEqual((top["fare"], top["total"]["low"], top["price_state"]), (980, 980, "confirmed"))

    def test_followed_ticket_has_both_legs_and_no_unselected_flag(self):
        result, _ = self.run_with(self.TRIP, self.route)

        top = result["proposals"][0]
        self.assertEqual([(leg["from"], leg["to"]) for leg in top["legs"]], [("GDL", "MAD"), ("MAD", "GDL")])
        self.assertEqual(top["tickets"][0]["legs"], [0, 1])
        self.assertNotIn("later legs not selected", top["flags"])

    def test_round_trip_is_not_checked_when_two_lookups_do_not_fit(self):
        trip = {**self.TRIP, "budget": {"max_searches": 1, "detail_lookups": 1}}

        result, transport = self.run_with(trip, self.route)

        self.assertEqual(len(transport.calls), 1)
        self.assertIn("later legs not selected", result["proposals"][0]["flags"])


class SearchOrderTest(EngineTestCase):
    @staticmethod
    def dated_route(params):
        day = params["outbound_date"]
        return {"other_flights": [itin(500, "A 1", "WAW", "GDL", day + " 08:00", day + " 20:00")]}

    def test_through_fare_on_the_middle_date_then_window_edges(self):
        trip = base_trip(depart={"earliest": "2027-02-08", "latest": "2027-02-12"},
                         budget={"max_searches": 3, "detail_lookups": 0})

        result, transport = self.run_with(trip, self.dated_route)

        self.assertEqual([c["outbound_date"] for c in transport.calls], ["2027-02-10", "2027-02-08", "2027-02-12"])
        self.assertTrue(any("budget" in note.lower() for note in result["notes"]))

    def test_whole_window_fits_without_a_budget_note(self):
        trip = base_trip(depart={"earliest": "2027-02-09", "latest": "2027-02-11"},
                         budget={"max_searches": 5, "detail_lookups": 0})

        result, transport = self.run_with(trip, self.dated_route)

        self.assertEqual(len(transport.calls), 3)
        self.assertFalse(any("budget" in note.lower() for note in result["notes"]))

    def test_client_budget_exhaustion_is_noted_not_fatal(self):
        trip = base_trip(depart={"earliest": "2027-02-09", "latest": "2027-02-11"},
                         budget={"max_searches": 5, "detail_lookups": 0})

        result, transport = self.run_with(trip, self.dated_route, max_live=1)

        self.assertEqual(len(transport.calls), 1)
        self.assertEqual(len(result["proposals"]), 1)
        self.assertTrue(any("budget" in note.lower() for note in result["notes"]))

    def test_one_failed_search_is_noted_and_the_run_continues(self):
        trip = base_trip(depart={"earliest": "2027-02-09", "latest": "2027-02-11"},
                         budget={"max_searches": 5, "detail_lookups": 0})

        def route(params):
            if params["outbound_date"] == "2027-02-10":
                return {"error": "Invalid departure_id."}
            return self.dated_route(params)

        result, _ = self.run_with(trip, route)

        self.assertEqual(len(result["proposals"]), 2)
        self.assertTrue(any("Invalid departure_id" in note for note in result["notes"]))

    def test_proposals_are_capped_at_twenty(self):
        trip = base_trip(depart={"earliest": "2027-02-01", "latest": "2027-02-05"},
                         budget={"max_searches": 5, "detail_lookups": 0})

        def route(params):
            day = params["outbound_date"]
            return {"other_flights": [itin(100 * int(day[-2:]) + n, f"A {n}", "WAW", "GDL",
                                           f"{day} 0{n}:00", f"{day} 2{n}:00") for n in range(6)]}

        result, _ = self.run_with(trip, route)

        self.assertEqual(len(result["proposals"]), 20)
        self.assertNotIn(500, [p["fare"] for p in result["proposals"]])


class ViaHubTest(EngineTestCase):
    TRIP = base_trip(via=["MEX", "CUN"], budget={"max_searches": 10, "detail_lookups": 0})

    @staticmethod
    def route(params):
        if params["arrival_id"] == "GDL" and params["departure_id"] == "WAW":
            return {"other_flights": [itin(800, "T 1", "WAW", "GDL", "2027-02-10 08:00", "2027-02-11 09:00")]}
        if params["arrival_id"] == "MEX,CUN":
            return {"other_flights": [
                itin(280, "X 3", "WAW", "MEX", "2027-02-10 01:00", "2027-02-10 10:00"),
                itin(300, "X 1", "WAW", "MEX", "2027-02-10 14:00", "2027-02-11 03:00"),
                itin(310, "X 2", "WAW", "CUN", "2027-02-10 11:00", "2027-02-10 22:00"),
            ]}
        if params["outbound_date"] == "2027-02-10":
            return {"other_flights": [
                itin(30, "Y 3", "MEX", "GDL", "2027-02-10 12:00", "2027-02-10 13:30"),
                itin(60, "Y 4", "MEX", "GDL", "2027-02-10 18:00", "2027-02-10 19:30"),
            ]}
        return {"other_flights": [
            itin(40, "Y 2", "CUN", "GDL", "2027-02-11 08:00", "2027-02-11 10:00"),
            itin(50, "Y 1", "MEX", "GDL", "2027-02-11 07:00", "2027-02-11 08:30"),
        ]}

    def test_through_fare_is_searched_first(self):
        _, transport = self.run_with(self.TRIP, self.route)

        first = transport.calls[0]
        self.assertEqual((first["departure_id"], first["arrival_id"]), ("WAW", "GDL"))

    def test_second_legs_are_searched_on_the_real_arrival_dates(self):
        _, transport = self.run_with(self.TRIP, self.route)

        second = [c for c in transport.calls if c["departure_id"] == "MEX,CUN"]
        self.assertEqual([c["outbound_date"] for c in second], ["2027-02-10", "2027-02-11"])
        self.assertTrue(all(c["arrival_id"] == "GDL" for c in second))

    def test_cheapest_valid_hub_pairs_are_proposed(self):
        result, _ = self.run_with(self.TRIP, self.route)

        via = [p for p in result["proposals"] if p["strategy"] == "via_split"]
        pairs = [(p["fare"], tuple(leg["segments"][0]["flight_number"] for leg in p["legs"])) for p in via]
        self.assertEqual(pairs, [(330, ("X 3", "Y 1")), (340, ("X 3", "Y 4")), (350, ("X 1", "Y 1"))])
        self.assertTrue(all("self_transfer" in p["flags"] for p in via))
        self.assertTrue(all(len(p["tickets"]) == 2 for p in via))

    def test_through_fare_stays_in_the_results(self):
        result, _ = self.run_with(self.TRIP, self.route)

        through = [p for p in result["proposals"] if p["strategy"] == "one_ticket"]
        self.assertEqual([p["fare"] for p in through], [800])

    def test_hub_pairs_consider_only_the_cheapest_options_per_leg(self):
        cheap_but_late = [itin(100 + n, f"L {n}", "WAW", "MEX", "2027-02-10 06:00", "2027-02-10 23:00")
                          for n in range(25)]
        only_valid = itin(999, "L 99", "WAW", "MEX", "2027-02-10 01:00", "2027-02-10 08:00")

        def route(params):
            if params["arrival_id"] == "MEX,CUN":
                return {"other_flights": cheap_but_late + [only_valid]}
            if params["departure_id"] == "WAW":
                return EMPTY
            return {"other_flights": [itin(50, "Y 9", "MEX", "GDL", "2027-02-10 19:00", "2027-02-10 20:30")]}

        result, _ = self.run_with(self.TRIP, route)

        self.assertEqual(result["proposals"], [])


class StopoverChainTest(EngineTestCase):
    TRIP = base_trip(stopovers=[{"place": ["MEX"], "min_nights": 2, "max_nights": 4}],
                     budget={"max_searches": 5, "detail_lookups": 0})

    @staticmethod
    def route(params):
        if params["type"] == "3":
            return {"other_flights": [itin(900, "M 1", "WAW", "MEX", "2027-02-10 16:00", "2027-02-11 03:00")]}
        if params["arrival_id"] == "MEX":
            return {"other_flights": [
                itin(640, "S 1", "WAW", "MEX", "2027-02-10 16:00", "2027-02-11 03:00"),
                itin(700, "S 2", "WAW", "MEX", "2027-02-10 06:00", "2027-02-10 18:00"),
            ]}
        if params["arrival_id"] == "GDL":
            return {"other_flights": [itin(48, "S 3", "MEX", "GDL", params["outbound_date"] + " 09:00",
                                           params["outbound_date"] + " 10:30")]}
        return {"other_flights": [itin(400, "S 4", "GDL", "WAW", params["outbound_date"] + " 09:00",
                                       params["outbound_date"] + " 23:00")]}

    def test_nights_count_from_the_arrival_date(self):
        _, transport = self.run_with(self.TRIP, self.route)

        leg2 = [c for c in transport.calls if c.get("departure_id") == "MEX"]
        self.assertEqual(leg2[0]["outbound_date"], "2027-02-13")

    def test_multi_city_ticket_uses_the_chain_dates(self):
        _, transport = self.run_with(self.TRIP, self.route)

        multi = [c for c in transport.calls if c["type"] == "3"]
        self.assertEqual([leg["date"] for leg in json.loads(multi[0]["multi_city_json"])],
                         ["2027-02-10", "2027-02-13"])

    def test_split_and_one_ticket_are_both_proposed(self):
        result, _ = self.run_with(self.TRIP, self.route)

        strategies = {p["strategy"]: p for p in result["proposals"]}
        self.assertEqual(strategies["split_tickets"]["fare"], 688)
        self.assertIn("self_transfer", strategies["split_tickets"]["flags"])
        self.assertIn("later legs not selected", strategies["one_ticket"]["flags"])

    def test_return_leg_uses_the_return_window(self):
        trip = {**self.TRIP, "return": {"earliest": "2027-02-24", "latest": "2027-02-24"}}

        _, transport = self.run_with(trip, self.route)

        back = [c for c in transport.calls if c.get("arrival_id") == "WAW"]
        self.assertEqual(back[0]["outbound_date"], "2027-02-24")

    def test_broken_chain_falls_back_to_departure_based_dates(self):
        def route(params):
            if params.get("arrival_id") == "MEX":
                return EMPTY
            return self.route(params)

        result, transport = self.run_with(self.TRIP, route)

        multi = [c for c in transport.calls if c["type"] == "3"]
        self.assertEqual([leg["date"] for leg in json.loads(multi[0]["multi_city_json"])],
                         ["2027-02-10", "2027-02-12"])
        self.assertNotIn("split_tickets", {p["strategy"] for p in result["proposals"]})


class SchemaTest(EngineTestCase):
    TRIP = base_trip(currency="EUR", budget={"max_searches": 5, "detail_lookups": 1})

    @staticmethod
    def route(params):
        if "booking_token" in params:
            return load_fixture("booking_waw_gdl.json")
        return load_fixture("e2e/oneway_waw_gdl_nobags.json")

    def test_run_identity_fields(self):
        result, _ = self.run_with(self.TRIP, self.route)

        spec_hash = hashlib.sha256(json.dumps(TripSpec.from_dict(self.TRIP).to_dict(), sort_keys=True).encode()).hexdigest()
        self.assertEqual(result["schema_version"], 2)
        self.assertEqual(result["spec_hash"], spec_hash)
        self.assertEqual(result["run_id"], "20261221T120000Z-" + spec_hash[:8])
        self.assertEqual(result["generated_at"], NOW.isoformat())

    def test_search_accounting(self):
        result, _ = self.run_with(self.TRIP, self.route)

        self.assertEqual(result["searches"], {"live": 2, "cached": 0, "max_live": 6, "month_used": 2,
                                              "month_quota": 250, "month_reserve": 20})

    def test_legs_carry_airports_date_and_google_flights_link(self):
        result, _ = self.run_with(self.TRIP, self.route)

        leg = json.loads(json.dumps(result))["proposals"][0]["legs"][0]
        self.assertEqual((leg["from"], leg["to"], leg["date"], leg["stops"]), ("WAW", "GDL", "2027-02-10", 2))
        self.assertTrue(leg["google_flights_url"].startswith("https://www.google.com/travel/flights"))

    def test_booking_carries_its_request_and_raw_baggage(self):
        result, _ = self.run_with(self.TRIP, self.route)

        ticket = result["proposals"][0]["tickets"][0]
        self.assertEqual(ticket["legs"], [0])
        self.assertEqual(ticket["booking"]["baggage_raw"], ["1 free carry-on", "1st checked bag free"])
        self.assertTrue(ticket["booking"]["booking_request"]["url"].startswith("https://"))

    def test_proposal_keys(self):
        result, _ = self.run_with(self.TRIP, self.route)

        self.assertEqual(set(result["proposals"][0]),
                         {"rank", "strategy", "price_state", "fare", "bags", "total", "flags", "legs", "tickets"})


if __name__ == "__main__":
    unittest.main()
