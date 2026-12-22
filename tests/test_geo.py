import unittest

from farescout.geo import (WORLD_HEIGHT, WORLD_WIDTH, Airport, airport, land_path,
                           project)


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


class WorldTest(unittest.TestCase):
    def test_projection_frames_the_world(self):
        self.assertEqual(project(84, -180), (0.0, 0.0))
        self.assertEqual(project(-60, 180), (WORLD_WIDTH, WORLD_HEIGHT))
        x, y = project(52.166, 20.967)
        self.assertAlmostEqual(x, 803.868, places=2)
        self.assertAlmostEqual(y, 127.336, places=2)

    def test_land_path_covers_the_continents(self):
        d = land_path()

        self.assertTrue(d.startswith("M"))
        self.assertNotIn("\n", d)
        self.assertGreaterEqual(d.count("M"), 100)
        self.assertGreater(len(d), 10000)
