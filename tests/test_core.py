import unittest
from luminance.cli import find
from luminance.hue import HueError, hex_to_xy, state

class CoreTests(unittest.TestCase):
    def test_limits(self):
        body = state(brightness=500, kelvin=1000)
        self.assertEqual(body["dimming"]["brightness"], 100)
        self.assertEqual(body["color_temperature"]["mirek"], 500)

    def test_colour(self):
        self.assertAlmostEqual(hex_to_xy("#ff0000")["x"], 0.64, places=2)
        with self.assertRaises(HueError):
            hex_to_xy("red")

    def test_find(self):
        items = [{"name": "Desk", "label": "light"}, {"name": "Desk strip", "label": "light"}]
        self.assertEqual(find(items, "desk")["name"], "Desk")
        with self.assertRaises(HueError):
            find(items, "des")
