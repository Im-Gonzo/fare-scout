import datetime as dt
import json
import unittest

from farescout import planner
from farescout.trip import DateWindow, TripSpec
from tests.helpers import base_trip

D = dt.date


def spec(**overrides):
    return TripSpec.from_dict(base_trip(**overrides))


class DateChoiceTest(unittest.TestCase):
    def test_primary_date_is_the_middle_of_the_window(self):
        self.assertEqual(planner.primary_date(DateWindow(D(2027, 2, 9), D(2027, 2, 11))), D(2027, 2, 10))

    def test_primary_date_takes_the_lower_middle_for_even_windows(self):
        self.assertEqual(planner.primary_date(DateWindow(D(2027, 2, 9), D(2027, 2, 12))), D(2027, 2, 10))

    def test_date_order_is_primary_then_edges_then_the_rest(self):
        window = DateWindow(D(2027, 2, 8), D(2027, 2, 12))

        order = planner.date_order(window)

        self.assertEqual(order, [D(2027, 2, 10), D(2027, 2, 8), D(2027, 2, 12), D(2027, 2, 9), D(2027, 2, 11)])

    def test_date_order_of_a_single_day_has_no_duplicates(self):
        self.assertEqual(planner.date_order(DateWindow(D(2027, 2, 10), D(2027, 2, 10))), [D(2027, 2, 10)])


class ParamsTest(unittest.TestCase):
    def test_base_params_are_strings_sorted_by_price_without_bags(self):
        params = planner.base_params(spec(bags={"carry_on": 1, "checked": 1}, currency="EUR",
                                          cabin="business", passengers={"adults": 2}))

        self.assertEqual(params["engine"], "google_flights")
        self.assertEqual(params["sort_by"], "2")
        self.assertEqual(params["travel_class"], "3")
        self.assertEqual(params["adults"], "2")
        self.assertEqual(params["currency"], "EUR")
        self.assertNotIn("bags", params)
        self.assertTrue(all(isinstance(v, str) for v in params.values()))

    def test_stops_mapping_and_omission(self):
        self.assertEqual(planner.base_params(spec(max_stops=0))["stops"], "1")
        self.assertEqual(planner.base_params(spec(max_stops=2))["stops"], "3")
        self.assertNotIn("stops", planner.base_params(spec()))

    def test_oneway_params_comma_join_places(self):
        params = planner.oneway_params(spec(), ("WAW",), ("MEX", "CUN"), D(2027, 2, 10))

        self.assertEqual((params["type"], params["departure_id"], params["arrival_id"], params["outbound_date"]),
                         ("2", "WAW", "MEX,CUN", "2027-02-10"))

    def test_through_params_one_way(self):
        params = planner.through_params(spec(origin=["WAW", "KRK"]), D(2027, 2, 10))

        self.assertEqual((params["type"], params["departure_id"], params["arrival_id"]), ("2", "WAW,KRK", "GDL"))
        self.assertNotIn("return_date", params)

    def test_through_params_round_trip_carries_both_dates(self):
        params = planner.through_params(spec(), D(2027, 2, 10), D(2027, 2, 24))

        self.assertEqual((params["type"], params["outbound_date"], params["return_date"]),
                         ("1", "2027-02-10", "2027-02-24"))

    def test_legs_follow_stopovers_and_close_the_loop_on_return(self):
        s = spec(stopovers=[{"place": ["MEX"], "min_nights": 2, "max_nights": 3}],
                 **{"return": {"earliest": "2027-02-24", "latest": "2027-02-24"}})

        self.assertEqual(planner.legs(s), [(("WAW",), ("MEX",)), (("MEX",), ("GDL",)), (("GDL",), ("WAW",))])

    def test_multicity_params_chain_the_legs_with_given_days(self):
        s = spec(stopovers=[{"place": ["MEX"], "min_nights": 2, "max_nights": 3}])

        params = planner.multicity_params(s, [D(2027, 2, 10), D(2027, 2, 13)])

        self.assertEqual(params["type"], "3")
        self.assertEqual(json.loads(params["multi_city_json"]), [
            {"departure_id": "WAW", "arrival_id": "MEX", "date": "2027-02-10"},
            {"departure_id": "MEX", "arrival_id": "GDL", "date": "2027-02-13"},
        ])

    def test_max_live_is_searches_plus_detail_lookups(self):
        self.assertEqual(planner.max_live(spec(budget={"max_searches": 7, "detail_lookups": 3})), 10)


if __name__ == "__main__":
    unittest.main()
