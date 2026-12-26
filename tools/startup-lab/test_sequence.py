"""Regression checks on recorded traces without vendor packages."""

import unittest
from copy import deepcopy

from sequence_report import REFERENCE, compare, load_rows, summarize


class SequenceTests(unittest.TestCase):
    def test_rf(self):
        rows = load_rows(REFERENCE)
        self.assertEqual(len(rows), 28)
        self.assertEqual(len(list(summarize(rows))), 252)
        for trial in rows:
            phases = trial["phases"]
            self.assertTrue(all(p["spi"] > 0 for p in phases))
            self.assertEqual(
                [p["phase"] for p in phases],
                [
                    "key",
                    "lock",
                    "adjacent",
                    "reverse",
                    "up",
                    "down",
                    "release",
                    "ant2",
                    "ant1",
                ],
            )
            for i in range(1, 6):
                self.assertIn(
                    "20m" if i == 4 else "40m", phases[i]["lcd"].replace(" ", "")
                )
        self.assertEqual(sum("QUIT" in r["phases"][7]["lcd"] for r in rows), 9)

    def test_antenna(self):
        rows = load_rows(REFERENCE.with_name("antenna-28.jsonl"))
        self.assertEqual(len(list(summarize(rows))), 56)
        for r in rows:
            for i, p in enumerate(r["phases"]):
                self.assertEqual(p["lcd"].replace(" ", "").split("~")[2], str(2 - i))
                self.assertTrue(any("ANT" in d for t, d in p["edges"]))

    def test_regression(self):
        ref = load_rows(REFERENCE)[7:8]
        trial = deepcopy(ref)
        self.assertFalse(list(compare(ref, trial)))
        p = trial[0]["phases"][4]
        p["edges"][0][0] += 0.5
        self.assertTrue(list(compare(ref, trial)))
        self.assertFalse(list(compare(ref, trial, 0.5)))
        p["edges"][0][1]["RF1"] = 99
        self.assertTrue(list(compare(ref, trial, 0.5)))
        p["edges"].pop()
        self.assertTrue(any("edge count" in s for s in compare(ref, trial)))
