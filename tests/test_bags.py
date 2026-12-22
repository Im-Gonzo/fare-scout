import unittest

from farescout.bags import FeeRange, parse_baggage
from tests.helpers import load_fixture


class ParseBaggageTest(unittest.TestCase):
    def test_parses_real_booking_fixture_strings(self):
        strings = load_fixture("booking_waw_gdl.json")["baggage_prices"]["together"]

        policy = parse_baggage(strings)

        self.assertEqual(policy.carry_on_free, 1)
        self.assertEqual(policy.checked_free, 1)
        self.assertEqual(policy.unparsed, ())
        self.assertEqual(policy.raw, tuple(strings))

    def test_checked_fee_range(self):
        policy = parse_baggage(["1st checked bag: 99-187"])

        self.assertEqual(policy.checked_fees[1], FeeRange(99.0, 187.0))
        self.assertIsNone(policy.checked_free)

    def test_single_fee_with_currency_symbol_and_ordinal(self):
        policy = parse_baggage(["2nd checked bag: €45"])

        self.assertEqual(policy.checked_fees[2], FeeRange(45.0, 45.0))

    def test_fee_range_with_symbols_spaces_and_thousands(self):
        policy = parse_baggage(["1st checked bag: US$1,050 – US$1,250"])

        self.assertEqual(policy.checked_fees[1], FeeRange(1050.0, 1250.0))

    def test_no_checked_bags_means_none_free_not_forbidden(self):
        policy = parse_baggage(["No checked bags"])

        self.assertEqual(policy.checked_free, 0)
        self.assertEqual(dict(policy.checked_fees), {})

    def test_n_free_checked_bags(self):
        self.assertEqual(parse_baggage(["2 free checked bags"]).checked_free, 2)

    def test_no_carry_on_means_zero_free(self):
        self.assertEqual(parse_baggage(["No carry-on"]).carry_on_free, 0)

    def test_carry_on_fee(self):
        policy = parse_baggage(["Carry-on bag: 25-35"])

        self.assertEqual(policy.carry_on_fee, FeeRange(25.0, 35.0))

    def test_parsing_is_case_insensitive(self):
        self.assertEqual(parse_baggage(["1 FREE CARRY-ON"]).carry_on_free, 1)

    def test_unknown_strings_are_kept_not_dropped(self):
        policy = parse_baggage(["1 free carry-on", "Bags may cost extra on some legs"])

        self.assertEqual(policy.unparsed, ("Bags may cost extra on some legs",))
        self.assertEqual(policy.carry_on_free, 1)

    def test_empty_input_is_all_unknown(self):
        policy = parse_baggage([])

        self.assertIsNone(policy.carry_on_free)
        self.assertIsNone(policy.checked_free)
        self.assertEqual(policy.raw, ())


if __name__ == "__main__":
    unittest.main()
