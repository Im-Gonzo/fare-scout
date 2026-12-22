import unittest

from farescout.bags import parse_baggage
from farescout.cost import CostEstimate, add, bag_cost, fixed
from farescout.trip import BagNeed


class BagCostTest(unittest.TestCase):
    def test_no_bags_needed_costs_nothing_even_without_policy(self):
        self.assertEqual(bag_cost(None, BagNeed(0, 0), 2, 2), CostEstimate(0, 0, ()))

    def test_missing_policy_with_bags_needed_is_flagged(self):
        estimate = bag_cost(None, BagNeed(1, 1), 1, 1)

        self.assertEqual(estimate, CostEstimate(0, 0, ("bag policy not fetched",)))

    def test_free_allowances_cost_nothing(self):
        policy = parse_baggage(["1 free carry-on", "1st checked bag free"])

        self.assertEqual(bag_cost(policy, BagNeed(1, 1), 1, 1), CostEstimate(0, 0, ()))

    def test_fee_range_scales_by_travelers_and_directions(self):
        policy = parse_baggage(["1 free carry-on", "1st checked bag: 30-40"])

        estimate = bag_cost(policy, BagNeed(1, 1), travelers=2, directions=2)

        self.assertEqual(estimate, CostEstimate(120, 160, ()))

    def test_second_checked_bag_uses_its_own_ordinal_fee(self):
        policy = parse_baggage(["1st checked bag free", "2nd checked bag: 50"])

        self.assertEqual(bag_cost(policy, BagNeed(0, 2), 1, 1), CostEstimate(50, 50, ()))

    def test_unknown_fee_adds_zero_and_is_reported_once(self):
        policy = parse_baggage(["No checked bags"])

        estimate = bag_cost(policy, BagNeed(0, 1), travelers=3, directions=2)

        self.assertEqual(estimate, CostEstimate(0, 0, ("checked bag 1 fee unknown",)))

    def test_unknown_carry_on_is_reported(self):
        policy = parse_baggage(["1st checked bag free"])

        estimate = bag_cost(policy, BagNeed(1, 0), 1, 1)

        self.assertEqual(estimate.unknown, ("carry-on bag 1 fee unknown",))


class CostArithmeticTest(unittest.TestCase):
    def test_add_sums_bounds_and_merges_unknowns_in_order(self):
        a = CostEstimate(10, 20, ("x",))
        b = CostEstimate(1, 2, ("y", "x"))

        self.assertEqual(add(a, b), CostEstimate(11, 22, ("x", "y")))

    def test_fixed_is_a_point_estimate(self):
        self.assertEqual(fixed(580), CostEstimate(580, 580, ()))


if __name__ == "__main__":
    unittest.main()
