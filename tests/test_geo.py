import unittest

from farescout.geo import Airport, airport, land_cells


class AirportTest(unittest.TestCase):
    def test_known_airport_has_city_and_coordinates(self):
        waw = airport("WAW")

        self.assertIsInstance(waw, Airport)
        self.assertEqual((waw.iata, waw.city, waw.country), ("WAW", "Warsaw", "PL"))
        self.assertAlmostEqual(waw.lat, 52.17, places=1)
        self.assertAlmostEqual(waw.lon, 20.97, places=1)

    def test_city_names_for_hub_airports(self):
        self.assertEqual([airport(c).city for c in ("AMS", "CDG", "MEX", "GDL")],
                         ["Amsterdam", "Paris", "Mexico City", "Guadalajara"])

    def test_unknown_code_is_none(self):
        self.assertIsNone(airport("QQQ"))
        self.assertIsNone(airport("waw"))


class LandTest(unittest.TestCase):
    def test_grid_marks_land_and_sea(self):
        cells = land_cells()

        self.assertIn((14, 100), cells)
        self.assertNotIn((25, 70), cells)
        self.assertTrue(all(0 <= r < 70 and 0 <= c < 180 for r, c in cells))
