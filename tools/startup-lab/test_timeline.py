"""Firmware-free clock tests plus optional paired board record/replay check."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from timeline import Pacer, Recording, fresh, replay


class TimelineTests(unittest.TestCase):
    def test_deadlines(self):
        now = [100.0]
        clock = Pacer(1250, lambda: now[0])
        self.assertAlmostEqual(clock.lead(1250), 0)
        now[0] += 0.040
        with patch("timeline.time.sleep") as sleep:
            clock.wait(1300)
            self.assertAlmostEqual(sleep.call_args.args[0], 0.010)
            now[0] += 0.019
            clock.wait(1301)
            sleep.assert_called_once()
        self.assertAlmostEqual(clock.lead(1310), 0.001)

    @unittest.skipUnless(
        len(sys.argv) == 2 and Path(sys.argv[1]).suffix.lower() == ".pk2",
        "pass a supported PK2",
    )
    def test_roundtrip(self):
        path = Path(sys.argv[1])
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "record.json"
            r = fresh(path, {})
            rec = Recording(r, path, {})
            r.advance(2100)
            rec.input("key", [3], 125)
            r.io.set(2, True)
            r.send(bytes.fromhex("555555019090"))
            rec.input("link", False)
            rec.input("fault", "RD9 low", True)
            r.advance(2150)
            rec.input("link", True)
            rec.input("fault", "RD9 low", False)
            rec.input("ptt", 1)
            r.advance(2300)
            rec.input("ptt", 0)
            rec.save(dest)
            with self.assertRaises(FileExistsError):
                rec.save(dest)
            replay(path, dest)
            data = json.loads(dest.read_text())
            data["events"][0][0] = 0.25
            dest.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                replay(path, dest)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
