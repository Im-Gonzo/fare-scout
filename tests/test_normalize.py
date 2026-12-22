import unittest

from farescout.normalize import (
    search_url,
    parse_booking_options,
    parse_itineraries,
    parse_price_insights,
)
from tests.helpers import load_fixture


def segment(number, dep_time, dep="WAW", arr="AMS"):
    return {
        "departure_airport": {"id": dep, "name": dep, "time": dep_time},
        "arrival_airport": {"id": arr, "name": arr, "time": dep_time},
        "duration": 60, "airline": "KLM", "flight_number": number,
    }


def itinerary(price, *segments):
    item = {"flights": list(segments), "layovers": [], "total_duration": 60, "type": "One way"}
    if price is not None:
        item["price"] = price
    return item


class ParseItinerariesTest(unittest.TestCase):
    def test_one_way_fixture_best_flights_come_first(self):
        result = parse_itineraries(load_fixture("oneway_waw_gdl.json"))

        self.assertEqual(len(result), 6)
        self.assertEqual([i.is_best for i in result[:3]], [True, True, False])
        first = result[0]
        self.assertEqual(first.price, 580)
        self.assertEqual(first.total_duration_min, 1311)
        self.assertEqual([s.flight_number for s in first.segments], ["KL 1316", "AM 26", "AM 200"])
        self.assertEqual(first.stops, 2)
        self.assertEqual(first.segments[0].departure_airport, "WAW")
        self.assertEqual(first.departure_time, "2027-02-10 16:55")
        self.assertEqual([l.airport for l in first.layovers], ["AMS", "MEX"])
        self.assertFalse(first.layovers[0].overnight)
        self.assertIsNotNone(first.booking_token)
        self.assertIsNone(first.departure_token)

    def test_round_trip_fixture_carries_departure_tokens(self):
        result = parse_itineraries(load_fixture("roundtrip_gdl_mad.json"))

        self.assertEqual(len(result), 15)
        self.assertTrue(all(i.departure_token for i in result))
        self.assertTrue(all(i.booking_token is None for i in result))
        self.assertEqual(result[0].trip_type, "Round trip")

    def test_missing_result_keys_yield_empty_list(self):
        empty = {"error": "Google Flights hasn't returned any results for this query."}

        self.assertEqual(parse_itineraries(empty), [])

    def test_items_without_price_are_excluded(self):
        resp = {"other_flights": [itinerary(None, segment("KL 1", "2027-02-10 08:00")),
                                  itinerary(300, segment("KL 2", "2027-02-10 09:00"))]}

        self.assertEqual([i.price for i in parse_itineraries(resp)], [300])

    def test_items_with_missing_segment_times_are_excluded(self):
        broken = segment("KL 3", "2027-02-10 10:00")
        broken["arrival_airport"].pop("time")
        resp = {"other_flights": [itinerary(200, broken), itinerary(300, segment("KL 4", "2027-02-10 11:00"))]}

        self.assertEqual([i.price for i in parse_itineraries(resp)], [300])

    def test_duplicates_keep_lowest_price(self):
        same = segment("KL 1", "2027-02-10 08:00")
        resp = {"best_flights": [itinerary(500, same)],
                "other_flights": [itinerary(450, same), itinerary(450, same)]}

        result = parse_itineraries(resp)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].price, 450)


class ParseBookingOptionsTest(unittest.TestCase):
    def test_real_fixture_sorted_by_price_with_baggage(self):
        options = parse_booking_options(load_fixture("booking_waw_gdl.json"))

        self.assertEqual([o.seller for o in options], ["Gotogate", "KLM"])
        self.assertEqual([o.price for o in options], [605, 1411])
        self.assertFalse(options[0].is_airline)
        self.assertTrue(options[1].is_airline)
        self.assertFalse(options[0].separate_tickets)
        self.assertEqual(options[1].baggage.checked_free, 1)
        self.assertIn("KL 1316", options[1].flight_numbers)

    def test_separate_tickets_sum_prices_and_join_sellers(self):
        resp = {"booking_options": [{
            "separate_tickets": True,
            "departing": {"book_with": "Viva", "price": 120, "airline": True,
                          "baggage_prices": ["1st checked bag: 30"], "marketed_as": ["VB 1"]},
            "returning": {"book_with": "Iberia", "price": 400, "airline": True,
                          "baggage_prices": [], "marketed_as": ["IB 2"]},
        }]}

        option = parse_booking_options(resp)[0]

        self.assertTrue(option.separate_tickets)
        self.assertEqual(option.price, 520)
        self.assertEqual(option.seller, "Viva + Iberia")
        self.assertEqual(option.flight_numbers, ("VB 1", "IB 2"))
        self.assertEqual(option.baggage.checked_fees[1].low, 30)

    def test_missing_price_sorts_last(self):
        resp = {"booking_options": [
            {"together": {"book_with": "A", "baggage_prices": []}},
            {"together": {"book_with": "B", "price": 10, "baggage_prices": []}},
        ]}

        self.assertEqual([o.seller for o in parse_booking_options(resp)], ["B", "A"])


class BookingRequestTest(unittest.TestCase):
    def test_booking_request_is_kept_from_the_option(self):
        options = parse_booking_options(load_fixture("booking_waw_gdl.json"))

        request = options[0].booking_request
        self.assertEqual(request["url"], "https://www.google.com/travel/clk/f")
        self.assertIsInstance(request["post_data"], str)

    def test_malformed_booking_request_becomes_none(self):
        resp = {"booking_options": [{"together": {"book_with": "A", "price": 1, "baggage_prices": [],
                                                  "booking_request": {"url": 5}}}]}

        self.assertIsNone(parse_booking_options(resp)[0].booking_request)


class SearchUrlTest(unittest.TestCase):
    def test_reads_the_google_flights_url(self):
        url = search_url(load_fixture("e2e/oneway_waw_gdl_nobags.json"))

        self.assertTrue(url.startswith("https://www.google.com/travel/flights"))

    def test_missing_metadata_is_none(self):
        self.assertIsNone(search_url({"best_flights": []}))
        self.assertIsNone(search_url({"search_metadata": {"google_flights_url": None}}))


class ParsePriceInsightsTest(unittest.TestCase):
    def test_reads_typical_range(self):
        insights = parse_price_insights(load_fixture("booking_waw_gdl.json"))

        self.assertEqual(insights.lowest_price, 605)
        self.assertEqual(insights.price_level, "low")
        self.assertEqual((insights.typical_low, insights.typical_high), (770, 1250))

    def test_absent_insights_is_none(self):
        self.assertIsNone(parse_price_insights(load_fixture("oneway_waw_gdl.json")))


if __name__ == "__main__":
    unittest.main()
