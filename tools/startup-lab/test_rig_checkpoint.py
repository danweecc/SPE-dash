"""Optional execution tests using a locally supplied June 2026 V3 PK2."""

from pathlib import Path
import sys
import unittest

from checkpoint import Checkpoint
from rf_regression import observe
from scope import Capture
from timeline import Recording, apply, fresh


@unittest.skipUnless(len(sys.argv) == 2 and Path(sys.argv[1]).suffix == ".pk2",
                     "pass 08_06_26_A_V3.pk2")
class CheckpointTests(unittest.TestCase):
    def test_active_restore(self):
        path = Path(sys.argv[1])
        r = fresh(path, {"tuner": True})
        r.advance(2100)
        apply(r, "load", [[7000, .22, .14], [7200, .39, .04]], 7140, 10)
        r.scope = Capture()
        r.press(9, hold=125)
        r.advance(2600)
        r.setptt(1)
        r.advance(3350)
        self.assertGreater(r.plant.forward, 0)
        saved = Checkpoint(r)

        def execute():
            r.send(bytes.fromhex("555555019090"))
            r.advance(3550)
            r.link = False
            r.m.ee[-1] ^= 1
            r.advance(3600)
            return observe(r), list(r.scope.rows)

        reference = execute()
        for _ in range(2):
            saved.restore()
            self.assertIs(r.board.r, r)
            self.assertIs(r.io.r, r)
            self.assertEqual(execute(), reference)
        r.reset_cpu(1)
        with self.assertRaises(ValueError):
            saved.restore()
        Recording(r, path, {})
        with self.assertRaises(ValueError):
            Checkpoint(r)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
