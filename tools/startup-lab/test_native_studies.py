import unittest

from atu_stop import Plateau
from comparators import DRIVE, SWR, Comparators
from fleet import check, plan


class NativeStudies(unittest.TestCase):
    def test_filtered_pins_and_immediate_cut(self):
        c = Comparators(drive_delay_ms=2, swr_delay_ms=4, bias_hold_ms=1, pin_hold_ms=2)
        self.assertFalse(c.step(1, True, True, 85, 2.5))
        self.assertFalse(c.step(1, True, True, 86, 3))
        self.assertTrue(c.inhibit)
        self.assertEqual(c.step(1, True, True, 86, 3), {DRIVE})
        self.assertEqual(c.step(2, True, True, 86, 3), {DRIVE, SWR})
        self.assertEqual(c.step(1, False, False, 0, 1), {DRIVE, SWR})
        self.assertFalse(c.inhibit)
        self.assertFalse(c.step(1, False, False, 0, 1))

    def test_passthrough(self):
        c = Comparators()
        self.assertFalse(c.step(1, True, False, 90, 4))
        c.sense_passthrough = True
        self.assertEqual(c.step(1, True, False, 90, 4), {DRIVE, SWR})
        c.reset()
        self.assertFalse(c.inhibit or c.pins)

    def test_plateau_guards(self):
        d = Plateau()
        path = [(0, 1), (1, 1)]
        self.assertFalse(d.end(path, 1.9, 45))
        self.assertFalse(d.end(path, 1.8, 45))
        self.assertFalse(d.end(path, 1.8, 20))
        self.assertFalse(d.end(path, 1.8, 45))
        self.assertFalse(d.end(path[::-1], 1.8, 45))
        self.assertTrue(d.end(path[::-1], 1.805, 45))
        self.assertFalse(d.end(path[::-1], float("nan"), 45))

    def test_assignment_and_verification(self):
        specs = plan({"a": 2, "b": 1}, ["f"], 6)
        self.assertEqual([s[1] for s in specs], list("abaaba"))
        r = {"id": 0, "build": "f", "host": "a", "state": "verified"}
        check(r, specs[0], {"f": "verified"})
        with self.assertRaises(ValueError):
            check(r, specs[1], {"f": "verified"})
        with self.assertRaises(ValueError):
            check(r, specs[0], {"f": "different"})
