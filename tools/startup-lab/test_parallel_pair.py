"""No firmware required. Build fast_blocks.py first."""

from threading import Barrier, get_ident
from types import SimpleNamespace
import unittest

from fast_blocks import LIB
from parallel_pair import parallel


def chip(step):
    return SimpleNamespace(backend="native", partner=None, step=step)


@unittest.skipUnless(LIB.is_file(), "build the native helper first")
class PairTests(unittest.TestCase):
    def test_overlap_and_join(self):
        gate = Barrier(2, timeout=3)
        calls = [[], []]

        def work(i, delta):
            calls[i].append((get_ident(), delta))
            gate.wait()

        r = SimpleNamespace(
            _parallel=None, m=chip(lambda d: work(0, d)), p=chip(lambda d: work(1, d))
        )
        for _ in range(2):
            with parallel(r):
                for n in range(100):
                    r._parallel(9000 if n % 2 else 18000)
                    self.assertEqual(len(calls[0]), len(calls[1]))
                self.assertNotEqual(calls[0][-1][0], calls[1][-1][0])
                self.assertEqual(len(set(t for t, d in calls[1][-100:])), 1)
            self.assertIsNone(r._parallel)
        self.assertEqual([d for t, d in calls[0]], [18000, 9000] * 100)
        self.assertEqual([d for t, d in calls[1]], [18000, 9000] * 100)

    def test_failure_and_restart(self):
        def fail(d):
            raise LookupError("chip fault")

        done = []
        for i in (0, 1):
            chips = [chip(done.append), chip(done.append)]
            chips[i] = chip(fail)
            r = SimpleNamespace(_parallel=None, m=chips[0], p=chips[1])
            with self.assertRaisesRegex(LookupError, "chip fault"):
                with parallel(r):
                    r._parallel(18000)
            self.assertIsNone(r._parallel)
        self.assertEqual(done, [18000, 18000])

    def test_guard_and_replacement(self):
        calls = []
        r = SimpleNamespace(
            _parallel=None, m=chip(lambda d: None), p=chip(calls.append)
        )
        with parallel(r):
            with self.assertRaises(RuntimeError):
                with parallel(r):
                    pass
            with self.assertRaises(RuntimeError):
                r._parallel(0)
            stale = r._parallel
            r._parallel(1)
            r.p = chip(lambda d: calls.append(-d))
            r._parallel(2)
            r.p.partner = r.m
            with self.assertRaises(ValueError):
                r._parallel(3)
        with self.assertRaises(RuntimeError):
            stale(1)
        self.assertEqual(calls, [1, -2])
        r.m.backend = "python"
        with self.assertRaises(ValueError):
            with parallel(r):
                pass


if __name__ == "__main__":
    unittest.main()
