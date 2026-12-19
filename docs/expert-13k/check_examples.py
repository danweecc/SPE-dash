"""Run offline decoder tests against the checked-in captures and emulator fixtures."""
from pathlib import Path
import unittest

from spe_decode import decode

EXAMPLES = Path(__file__).resolve().parent / "examples"


class ProtocolExamples(unittest.TestCase):
    def test_display_frames(self):
        files = sorted(EXAMPLES.glob("lcd-*.bin"))
        self.assertEqual(len(files), 10)
        for path in files:
            with self.subTest(path=path.name):
                frame = path.read_bytes()
                screen = decode(frame, 0x80)
                self.assertEqual(len(screen["rows"]), 8)
                self.assertTrue(all(len(row) == 40 for row in screen["rows"]))
                tag = path.stem[4:]
                if tag in ("so", "rs", "cb"):
                    self.assertEqual(frame[371:374], (tag.upper() + "=").encode())
                    self.assertEqual(len(frame), 378 if tag == "so" else 376)
                else:
                    self.assertEqual(len(frame), 371)
                damaged = bytearray(frame)
                damaged[9] ^= 1
                with self.assertRaisesRegex(ValueError, "checksum"):
                    decode(bytes(damaged), 0x80)

    def test_status(self):
        frame = (EXAMPLES / "status.bin").read_bytes()
        result = decode(frame, 0x90)
        self.assertEqual(result["fields"]["warning"], "2")
        self.assertEqual(result["upper_temp_raw"], " 25")
        self.assertEqual(decode(frame[:73], 0x90), result)
        with self.assertRaises(ValueError):
            decode(frame[:71], 0x90)

    def test_short_replies(self):
        inputs = (EXAMPLES / "inputs.bin").read_bytes()
        serial = (EXAMPLES / "serial.bin").read_bytes()
        self.assertEqual(decode(inputs, 0x81)["value"], 5)
        self.assertEqual(decode(serial, 0x94)["number"], 1234)
        carry = bytes.fromhex("AA AA AA 02 13 FF 12 01 0D 0A")
        self.assertEqual(decode(carry, 0x94)["number"], 5119)
        for frame, cmd in [(serial, 0x81), (inputs, 0x94), (serial[:4], 0x94)]:
            with self.assertRaises(ValueError):
                decode(frame, cmd)

    def test_table(self):
        frame = (EXAMPLES / "power-table.txt").read_bytes()
        self.assertTrue(frame.endswith(b"\nS"))
        self.assertNotIn(b"\r", frame)
        rows = decode(frame, 0x99)["rows"]
        self.assertEqual(len(rows), 12)
        self.assertEqual(rows[2]["BAND"], "60m")
        self.assertIsNone(rows[2]["PWOUT-L"])
        with self.assertRaises(ValueError):
            decode(frame[:-1], 0x99)


if __name__ == "__main__":
    unittest.main()
