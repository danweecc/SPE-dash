import unittest

from virtual_config import SIZE, SLOT, commit, load_config


class JournalTests(unittest.TestCase):
    def test_power_cut(self):
        image = bytearray([255]) * SIZE
        self.assertIsNone(load_config(image))
        for code in (0x301FF, 0x300FF, 0x380FF):
            previous = load_config(image)
            for n in range(SLOT.size + 1):
                torn = image.copy()
                commit(torn, code, code, n)
                self.assertEqual(load_config(torn), previous)
            commit(image, code, code)
            self.assertEqual(load_config(bytes(image))[1:], (code, code))
        for i in range(SLOT.size):
            damaged = image.copy()
            damaged[i] ^= 1
            self.assertEqual(load_config(damaged), (1, 0x300FF, 0x300FF))
        with self.assertRaises(ValueError):
            commit(image, 0, 0)
        with self.assertRaises(ValueError):
            load_config(bytes(262144))
