import datetime as dt
import unittest

from farescout.trip import TripSpec, TripSpecError
from tests.helpers import base_trip


class TripSpecDefaultsTest(unittest.TestCase):
    def test_minimal_spec_gets_documented_defaults(self):
        spec = TripSpec.from_dict(base_trip())

        self.assertEqual(spec.origin, ("WAW",))
        self.assertEqual(spec.destination, ("GDL",))
        self.assertEqual(spec.stopovers, ())
        self.assertEqual(spec.via, ())
        self.assertIsNone(spec.return_window)
        self.assertEqual(spec.passengers.adults, 1)
        self.assertEqual((spec.bags.carry_on, spec.bags.checked), (0, 0))
        self.assertEqual(spec.cabin, "economy")
        self.assertIsNone(spec.max_stops)
        self.assertEqual((spec.currency, spec.hl, spec.gl), ("USD", "en", "us"))
        self.assertEqual((spec.max_searches, spec.detail_lookups), (10, 3))
        self.assertEqual(spec.min_self_transfer_minutes, 180)

    def test_dates_parse_to_date_objects(self):
        spec = TripSpec.from_dict(base_trip())

        self.assertEqual(spec.depart.earliest, dt.date(2027, 2, 10))

    def test_bag_travelers_excludes_lap_infants(self):
        spec = TripSpec.from_dict(base_trip(passengers={
            "adults": 2, "children": 1, "infants_in_seat": 1, "infants_on_lap": 1}))

        self.assertEqual(spec.passengers.bag_travelers, 4)

    def test_to_dict_round_trips(self):
        raw = base_trip(
            stopovers=[{"place": ["MEX"], "min_nights": 1, "max_nights": 2}],
            **{"return": {"earliest": "2027-02-24", "latest": "2027-02-25"}},
            bags={"carry_on": 1, "checked": 1}, currency="EUR",
        )
        spec = TripSpec.from_dict(raw)

        self.assertEqual(TripSpec.from_dict(spec.to_dict()), spec)

    def test_via_hubs_parse_and_round_trip(self):
        spec = TripSpec.from_dict(base_trip(via=["MEX", "CUN"]))

        self.assertEqual(spec.via, ("MEX", "CUN"))
        self.assertEqual(spec.to_dict()["via"], ["MEX", "CUN"])
        self.assertEqual(TripSpec.from_dict(spec.to_dict()), spec)


class TripSpecValidationTest(unittest.TestCase):
    def assert_rejected(self, raw, field):
        with self.assertRaises(TripSpecError) as ctx:
            TripSpec.from_dict(raw)
        self.assertIn(field, str(ctx.exception))

    def test_rejects_missing_origin(self):
        raw = base_trip()
        del raw["origin"]
        self.assert_rejected(raw, "origin")

    def test_rejects_lowercase_airport_code(self):
        self.assert_rejected(base_trip(origin=["waw"]), "origin")

    def test_accepts_kgmid_place(self):
        spec = TripSpec.from_dict(base_trip(destination=["/m/04jpl", "LHR"]))
        self.assertEqual(spec.destination, ("/m/04jpl", "LHR"))

    def test_rejects_empty_place_list(self):
        self.assert_rejected(base_trip(destination=[]), "destination")

    def test_rejects_inverted_depart_window(self):
        self.assert_rejected(
            base_trip(depart={"earliest": "2027-02-12", "latest": "2027-02-10"}), "depart")

    def test_rejects_non_iso_date(self):
        self.assert_rejected(
            base_trip(depart={"earliest": "10/02/2027", "latest": "2027-02-10"}), "depart.earliest")

    def test_rejects_return_before_departure(self):
        self.assert_rejected(
            base_trip(**{"return": {"earliest": "2027-02-01", "latest": "2027-02-05"}}), "return")

    def test_rejects_zero_adults(self):
        self.assert_rejected(base_trip(passengers={"adults": 0}), "adults")

    def test_rejects_more_lap_infants_than_adults(self):
        self.assert_rejected(
            base_trip(passengers={"adults": 1, "infants_on_lap": 2}), "infants_on_lap")

    def test_rejects_inverted_stopover_nights(self):
        self.assert_rejected(
            base_trip(stopovers=[{"place": ["MEX"], "min_nights": 3, "max_nights": 1}]),
            "stopovers")

    def test_rejects_same_day_stopover_pointing_to_via(self):
        self.assert_rejected(
            base_trip(stopovers=[{"place": ["MEX"], "min_nights": 0, "max_nights": 0}]),
            "stopovers[0].min_nights")

    def test_rejects_invalid_via_code(self):
        self.assert_rejected(base_trip(via=["mex"]), "via")

    def test_rejects_too_many_via_hubs(self):
        self.assert_rejected(base_trip(via=["MEX", "CUN", "ORD", "DFW", "IAH", "LAX", "MIA"]), "via")

    def test_rejects_via_combined_with_stopovers(self):
        self.assert_rejected(
            base_trip(via=["ORD"], stopovers=[{"place": ["MEX"], "min_nights": 1, "max_nights": 1}]),
            "via")

    def test_rejects_via_on_round_trip(self):
        self.assert_rejected(
            base_trip(via=["ORD"], **{"return": {"earliest": "2027-02-24", "latest": "2027-02-24"}}),
            "via")

    def test_rejects_unknown_cabin(self):
        self.assert_rejected(base_trip(cabin="luxury"), "cabin")

    def test_rejects_unsupported_max_stops(self):
        self.assert_rejected(base_trip(max_stops=5), "max_stops")

    def test_rejects_zero_search_budget(self):
        self.assert_rejected(base_trip(budget={"max_searches": 0}), "max_searches")


if __name__ == "__main__":
    unittest.main()
