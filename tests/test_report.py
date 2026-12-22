import copy
import json
import unittest
from urllib.parse import parse_qsl

from farescout.geo import airport, land_path, project
from farescout.report import render
from tests.helpers import FIXTURES
from tests.html_tree import parse

RESULTS = json.loads((FIXTURES.parent / "results_v2_waw_gdl.json").read_text(encoding="utf-8"))


def page(results=None, history=()):
    return parse(render(results or RESULTS, history))


def results_with(**changes):
    data = copy.deepcopy(RESULTS)
    data.update(changes)
    return data


class HeaderTest(unittest.TestCase):
    def test_title_uses_city_names(self):
        self.assertEqual(page().fs("title")[0].text(), "Warsaw → Guadalajara")

    def test_stamp_shows_when_prices_were_fetched(self):
        self.assertEqual(page().fs("stamp")[0].text(), "Prices from 21 Dec, 20:55")

    def test_theme_toggle_exists_and_follows_the_system_preference(self):
        document = render(RESULTS)

        self.assertEqual(len(parse(document).find_all("button", data_fs="theme")), 1)
        self.assertIn("prefers-color-scheme", document)


class SearchFormTest(unittest.TestCase):
    def test_trip_is_shown_as_disabled_fields(self):
        form = page().find("form", data_fs="search")

        fields = {n.attrs["name"]: n for n in form.iter() if n.tag in ("input", "select") and "name" in n.attrs}
        self.assertEqual((fields["from"].attrs["value"], fields["to"].attrs["value"], fields["via"].attrs["value"],
                          fields["depart"].attrs["value"]), ("WAW", "GDL", "MEX", "2027-02-09"))
        self.assertTrue(all("disabled" in f.attrs for f in fields.values()))

    def test_form_carries_every_editable_field(self):
        form = page().find("form", data_fs="search")

        fields = {n.attrs["name"]: n for n in form.iter() if n.tag in ("input", "select") and "name" in n.attrs}
        selected = [o.attrs.get("value") for o in fields["cabin"].iter() if o.tag == "option" and "selected" in o.attrs]
        self.assertEqual(set(fields), {"from", "to", "via", "depart", "depart_to", "return", "return_to",
                                       "adults", "carry_on", "checked", "cabin"})
        self.assertEqual((fields["depart_to"].attrs["value"], fields["return"].attrs.get("value", ""),
                          fields["adults"].attrs["value"], fields["carry_on"].attrs["value"],
                          fields["checked"].attrs["value"]), ("2027-02-11", "", "1", "1", "1"))
        self.assertEqual(fields["cabin"].tag, "select")
        self.assertEqual(selected, ["economy"])

    def test_static_report_has_no_live_hooks(self):
        doc = page()

        csp = doc.find("meta", http_equiv="Content-Security-Policy").attrs["content"]
        self.assertEqual(doc.find_all("meta", name="fs-token"), [])
        self.assertNotIn("connect-src", csp)
        self.assertEqual(doc.find_all(data_fs="confirm"), [])

    def test_static_report_has_no_submit_control(self):
        form = page().find("form", data_fs="search")

        submits = [n for n in form.iter() if n.tag == "button" or n.attrs.get("type") == "submit"]
        self.assertEqual(submits, [])


class LiveModeTest(unittest.TestCase):
    def live(self):
        return parse(render(RESULTS, (), live={"token": "tok<&>"}))

    def test_token_meta_is_escaped_and_connect_is_same_origin(self):
        doc = self.live()

        csp = doc.find("meta", http_equiv="Content-Security-Policy").attrs["content"]
        self.assertEqual(doc.find("meta", name="fs-token").attrs["content"], "tok<&>")
        self.assertIn("connect-src 'self'", csp)
        self.assertIn("form-action https://www.google.com", csp)

    def test_fields_are_editable_with_plan_confirm_and_status(self):
        form = self.live().find("form", data_fs="search")

        fields = [n for n in form.iter() if n.tag in ("input", "select") and "name" in n.attrs]
        plan = form.find("button", data_fs="plan")
        confirm = form.find(data_fs="confirm")
        self.assertTrue(fields)
        self.assertFalse([f for f in fields if "disabled" in f.attrs])
        self.assertEqual((plan.attrs.get("type", "submit"), plan.text()), ("submit", "Check cost"))
        self.assertIn("hidden", confirm.attrs)
        self.assertEqual(confirm.find("button", data_fs="go").text(), "Search")
        self.assertEqual(form.find(data_fs="status").attrs.get("aria-live"), "polite")


class VerdictTest(unittest.TestCase):
    def test_default_verdict_names_airlines_seller_and_price(self):
        self.assertEqual(page().fs("verdict")[0].text(),
                         "Book KLM + Aeromexico through SmartFares: €563 with bags included.")

    def test_verdict_text_from_results_wins(self):
        verdict = page(results_with(verdict="Take the KLM ticket.")).fs("verdict")[0]

        self.assertEqual(verdict.text(), "Take the KLM ticket.")

    def test_without_a_confirmed_price(self):
        data = copy.deepcopy(RESULTS)
        for proposal in data["proposals"]:
            proposal["price_state"] = "could_win"

        self.assertEqual(page(data).fs("verdict")[0].text(), "No price confirmed yet.")


class CardsTest(unittest.TestCase):
    def cards(self, results=None):
        return page(results).find_all("article", data_fs="card")

    def test_top_three_cards_with_rank_and_state(self):
        cards = self.cards()

        self.assertEqual([(c.attrs["data-rank"], c.attrs["data-state"]) for c in cards],
                         [("1", "confirmed"), ("2", "confirmed"), ("3", "could_win")])

    def test_prices_mark_unconfirmed_totals_with_a_plus(self):
        self.assertEqual([c.fs("price")[0].text() for c in self.cards()], ["€563", "€563", "€580+"])

    def test_only_could_win_gets_a_badge_here(self):
        self.assertEqual([[b.text() for b in c.fs("badge")] for c in self.cards()], [[], [], ["Could beat #1"]])

    def test_self_transfer_badge(self):
        data = copy.deepcopy(RESULTS)
        data["proposals"][1]["flags"] = ["self_transfer"]

        self.assertEqual([b.text() for b in self.cards(data)[1].fs("badge")], ["Self-transfer"])

    def test_rank_one_starts_selected_and_no_card_is_permanently_orange(self):
        classes = [c.attrs.get("class", "").split() for c in self.cards()]

        self.assertEqual(["is-selected" in c for c in classes], [True, False, False])
        self.assertFalse([c for c in classes if "fs-card--winner" in c])

    def test_selected_card_style_and_script_move_the_focus(self):
        html = render(RESULTS)

        self.assertIn(".fs-card.is-selected", html)
        self.assertIn("is-selected", html[html.rindex("<script>"):])

    def test_only_the_first_card_starts_open(self):
        opened = ["open" in c.find("details").attrs for c in self.cards()]

        self.assertEqual(opened, [True, False, False])

    def test_timeline_is_proportional_to_minutes(self):
        timeline = self.cards()[0].fs("timeline")[0]

        flights = timeline.fs("tl-flight")
        layovers = timeline.fs("tl-layover")
        self.assertEqual(len(flights), 3)
        self.assertIn("flex-grow: 125", flights[0].attrs["style"])
        self.assertEqual([l.text() for l in layovers], ["AMS 3h", "MEX 2h 51m"])
        self.assertIn("flex-grow: 180", layovers[0].attrs["style"])

    def test_long_layover_is_flagged_on_the_timeline(self):
        data = copy.deepcopy(RESULTS)
        data["proposals"][0]["legs"][0]["layovers"][0]["duration_min"] = 865

        layover = self.cards(data)[0].fs("tl-layover")[0]

        self.assertIn("is-long", layover.attrs.get("class", "").split())
        self.assertEqual(layover.text(), "AMS 14h 25m")

    def test_segment_and_layover_rows(self):
        card = self.cards()[0]

        first = card.fs("segment")[0].text()
        for part in ("16:55", "19:00", "WAW → AMS", "KL 1316", "KLM"):
            self.assertIn(part, first)
        self.assertEqual(len(card.fs("segment")), 3)
        self.assertEqual(card.fs("layover")[0].text(), "3h in Amsterdam (AMS)")

    def test_booking_form_posts_the_google_request(self):
        form = self.cards()[0].find("form", data_fs="book")
        request = RESULTS["proposals"][0]["tickets"][0]["booking"]["booking_request"]

        self.assertEqual((form.attrs["method"].lower(), form.attrs["action"], form.attrs["target"]),
                         ("post", request["url"], "_blank"))
        hidden = [(n.attrs["name"], n.attrs["value"]) for n in form.find_all("input") if n.attrs.get("type") == "hidden"]
        self.assertEqual(hidden, parse_qsl(request["post_data"]))
        self.assertIn("Book with SmartFares", form.text())

    def test_google_flights_link(self):
        link = self.cards()[0].find("a", data_fs="gflights")

        self.assertEqual(link.attrs["href"], RESULTS["proposals"][0]["legs"][0]["google_flights_url"])

    def test_unchecked_card_has_no_booking_form(self):
        self.assertIsNone(self.cards()[2].find("form", data_fs="book"))

    def test_other_currencies_and_decimals(self):
        data = copy.deepcopy(RESULTS)
        data["proposals"][0]["total"]["low"] = 1234.5
        data["currency"] = "USD"
        usd = self.cards(data)[0].fs("price")[0].text()
        data["currency"] = "MXN"
        data["proposals"][0]["total"]["low"] = 12000
        mxn = self.cards(data)[0].fs("price")[0].text()

        self.assertEqual((usd, mxn), ("$1,234.50", "MXN 12,000"))


class DatesAndDaysTest(unittest.TestCase):
    def cards(self):
        return page().find_all("article", data_fs="card")

    def test_cards_show_their_departure_day(self):
        cards = self.cards()

        self.assertIn("Wed 10 Feb", cards[0].find("summary").text())
        self.assertIn("Tue 9 Feb", cards[1].find("summary").text())

    def test_next_day_arrival_is_marked_on_the_timeline(self):
        self.assertIn("07:46+1", self.cards()[0].fs("timeline")[0].text().replace(" ", ""))

    def test_next_day_arrival_is_marked_in_segment_rows(self):
        rows = [r.text().replace(" ", "") for r in self.cards()[0].fs("segment")]

        self.assertIn("22:00→03:10+1", rows[1])
        self.assertIn("06:01→07:46+1", rows[2])
        self.assertNotIn("+", rows[0])

    def test_table_shows_departure_day_and_arrival_offset(self):
        row = page().find("table", data_fs="all").find("tbody").find_all("tr")[0].text()

        self.assertIn("10 Feb 16:55", row)
        self.assertIn("07:46+1", row)

    def test_travellers_are_pluralised(self):
        def travellers(passengers):
            data = copy.deepcopy(RESULTS)
            data["trip"]["passengers"].update(passengers)
            form = page(data).find("form", data_fs="search")
            return form.find(data_fs="travellers").text()

        self.assertEqual(travellers({}), "1 adult")
        self.assertEqual(travellers({"adults": 2, "children": 1}), "2 adults, 1 child")

    def test_booking_lists_its_bag_terms(self):
        self.assertIn("1 free carry-on · 1st checked bag free", self.cards()[0].text())


class TableTest(unittest.TestCase):
    def rows(self):
        table = page().find("table", data_fs="all")
        return table.find("tbody").find_all("tr")

    def test_one_row_per_proposal(self):
        self.assertEqual(len(self.rows()), len(RESULTS["proposals"]))

    def test_bags_column_shows_included_or_unknown(self):
        rows = self.rows()

        self.assertIn("incl.", rows[0].text())
        self.assertIn("?", rows[2].text())
        self.assertIn("€580+", rows[2].text())


class MapTest(unittest.TestCase):
    def test_map_shows_the_whole_world_as_flat_land(self):
        svg = page().find("svg", data_fs="map")

        land = svg.find_all("path", data_fs="land")
        self.assertEqual(svg.attrs["viewbox"] if "viewbox" in svg.attrs else svg.attrs["viewBox"], "0 0 1440 576")
        self.assertEqual(len(land), 1)
        self.assertEqual(land[0].attrs["d"], land_path())
        self.assertFalse([p for p in svg.find_all("path") if "h0" in p.attrs.get("d", "")])

    def test_airports_sit_at_their_projected_points(self):
        svg = page().find("svg", data_fs="map")

        waw = [n for n in svg.fs("airport") if n.attrs["data-iata"] == "WAW"][0].find("circle")
        x, y = project(airport("WAW").lat, airport("WAW").lon)
        self.assertAlmostEqual(float(waw.attrs["cx"]), x, delta=0.1)
        self.assertAlmostEqual(float(waw.attrs["cy"]), y, delta=0.1)

    def test_routes_for_the_top_three_with_the_winner_selected(self):
        svg = page().find("svg", data_fs="map")

        routes = {p.attrs["data-route"]: p for p in svg.find_all("path") if "data-route" in p.attrs}
        self.assertEqual(sorted(routes), ["1", "2", "3"])
        self.assertIn("is-on", routes["1"].attrs.get("class", "").split())
        self.assertNotIn("is-on", routes["2"].attrs.get("class", "").split())

    def test_every_airport_of_the_top_three_is_marked(self):
        svg = page().find("svg", data_fs="map")

        marked = {n.attrs["data-iata"] for n in svg.fs("airport")}
        self.assertTrue({"WAW", "AMS", "MEX", "GDL"} <= marked)

    def test_chips_select_routes(self):
        chips = page().fs("chip")

        self.assertEqual([c.attrs["data-route"] for c in chips], ["1", "2", "3"])

    def test_unknown_airports_are_skipped_not_fatal(self):
        data = copy.deepcopy(RESULTS)
        data["proposals"][0]["legs"][0]["segments"][0]["arrival_airport"] = "QQQ"
        data["proposals"][0]["legs"][0]["segments"][1]["departure_airport"] = "QQQ"

        svg = page(data).find("svg", data_fs="map")

        self.assertNotIn("QQQ", {n.attrs["data-iata"] for n in svg.fs("airport")})


class PanelsTest(unittest.TestCase):
    def test_price_insights(self):
        text = page().fs("insights")[0].text()

        for part in ("low", "€620", "€1,050"):
            self.assertIn(part, text)

    def test_no_insights_panel_without_data(self):
        self.assertEqual(page(results_with(price_insights=[])).fs("insights"), [])

    def test_search_counts(self):
        text = page().fs("searches")[0].text()

        self.assertIn("9 / 9", text)
        self.assertIn("9 / 250", text)

    def test_runs_list_same_trip_newest_first(self):
        same = {"spec_hash": RESULTS["spec_hash"], "best_state": "confirmed"}
        history = [
            {**same, "run_id": "a", "generated_at": "2026-12-20T08:05:00+00:00", "best_total": 590, "live": 7},
            {**same, "run_id": "b", "generated_at": "2026-12-21T20:55:23+00:00", "best_total": 563, "live": 9},
            {"spec_hash": "other", "run_id": "c", "generated_at": "2026-12-21T21:00:00+00:00",
             "best_total": 100, "best_state": "confirmed", "live": 1},
            {**same, "run_id": "d", "generated_at": "2026-12-19T10:00:00+00:00", "best_total": None,
             "best_state": None, "live": 3},
        ]

        items = page(history=history).fs("runs")[0].find_all("li")

        self.assertEqual([i.text() for i in items], ["21 Dec 20:55 · €563 · 9 searches",
                                                      "20 Dec 08:05 · €590 · 7 searches",
                                                      "19 Dec 10:00 · — · 3 searches"])

    def test_runs_list_is_capped_at_ten(self):
        history = [{"spec_hash": RESULTS["spec_hash"], "run_id": str(n), "best_total": 500 + n, "best_state": "confirmed",
                    "generated_at": f"2026-12-{n + 1:02d}T10:00:00+00:00", "live": 1} for n in range(14)]

        self.assertEqual(len(page(history=history).fs("runs")[0].find_all("li")), 10)


class SafetyTest(unittest.TestCase):
    def test_strings_from_the_api_are_escaped(self):
        data = copy.deepcopy(RESULTS)
        data["proposals"][0]["tickets"][0]["booking"]["seller"] = '<img src=x onerror="alert(1)">'
        data["proposals"][0]["legs"][0]["segments"][0]["airline"] = "<script>alert(2)</script>"

        document = render(data)

        tree = parse(document)
        self.assertEqual(tree.find_all("img"), [])
        self.assertNotIn("<script>alert(2)", document)
        self.assertIn('Book with <img src=x onerror="alert(1)">', tree.find("form", data_fs="book").text())

    def test_links_outside_google_are_dropped(self):
        data = copy.deepcopy(RESULTS)
        for leg in data["proposals"][0]["legs"]:
            leg["google_flights_url"] = "javascript:alert(1)"
        data["proposals"][0]["tickets"][0]["booking"]["booking_request"]["url"] = "https://evil.example/f"

        card = page(data).find("article", data_fs="card")

        self.assertIsNone(card.find("a", data_fs="gflights"))
        self.assertIsNone(card.find("form", data_fs="book"))

    def test_http_google_links_are_dropped(self):
        data = copy.deepcopy(RESULTS)
        for leg in data["proposals"][0]["legs"]:
            leg["google_flights_url"] = "http://www.google.com/travel/flights"

        self.assertIsNone(page(data).find("article", data_fs="card").find("a", data_fs="gflights"))

    def test_content_security_policy(self):
        meta = page().find("meta", http_equiv="Content-Security-Policy")

        content = meta.attrs["content"]
        self.assertIn("default-src 'none'", content)
        self.assertIn("form-action https://www.google.com", content)

    def test_no_external_scripts_or_images(self):
        tree = page()

        self.assertEqual([s for s in tree.find_all("script") if "src" in s.attrs], [])
        self.assertEqual(tree.find_all("img"), [])
        hrefs = [n.attrs.get("href", "") for n in tree.find_all("link")]
        self.assertTrue(all(h.startswith("https://fonts.googleapis.com/") for h in hrefs))

    def test_empty_results_render(self):
        document = render(results_with(proposals=[], price_insights=[]))

        self.assertEqual(parse(document).find_all("article", data_fs="card"), [])
        self.assertEqual(parse(document).fs("verdict")[0].text(), "No price confirmed yet.")


if __name__ == "__main__":
    unittest.main()
