"""NanoVNA-F and Studio S11 loader. Complex interpolation in reflection space."""

import math, cmath, csv, bisect
from pathlib import Path


class Sweep:
    def __init__(self, path):
        path = Path(path)
        self.name = path.name
        lines = [
            s.split("!")[0].strip()
            for s in path.read_text(encoding="utf-8-sig").splitlines()
        ]
        lines = [s for s in lines if s and not s.startswith("!")]
        data = []
        if path.suffix.lower() == ".s1p":
            hdr = lines.pop(0).upper().split()
            if (
                len(hdr) != 6
                or hdr[0] != "#"
                or hdr[2] != "S"
                or hdr[4] != "R"
                or float(hdr[5]) != 50
            ):
                raise ValueError("Expected 50 ohm Touchstone S11")
            scale = {"HZ": 0.001, "KHZ": 1, "MHZ": 1000, "GHZ": 1e6}[hdr[1]]
            for s in lines:
                f, x, y = map(float, s.split())
                if hdr[3] == "RI":
                    g = complex(x, y)
                elif hdr[3] in ("MA", "DB"):
                    g = cmath.rect(
                        x if hdr[3] == "MA" else 10 ** (x / 20), math.radians(y)
                    )
                else:
                    raise ValueError("Expected RI, MA or DB")
                data.append((f * scale, g))
        else:
            for r in csv.DictReader(lines):
                if "s11_real" in r:
                    data.append(
                        (
                            float(r["frequency_hz"]) / 1000,
                            complex(float(r["s11_real"]), float(r["s11_imag"])),
                        )
                    )
                elif "r_ohm" in r:
                    z = complex(float(r["r_ohm"]), float(r["x_ohm"]))
                    data.append((float(r["frequency_hz"]) / 1000, (z - 50) / (z + 50)))
                else:
                    raise ValueError(
                        "Expected Studio S11 CSV or frequency_hz,r_ohm,x_ohm"
                    )
        if not data:
            raise ValueError("No sweep data")
        data.sort(key=lambda p: p[0])
        self.freq = [f for f, g in data]
        self.values = [g for f, g in data]
        if len(set(self.freq)) != len(data) or any(
            not math.isfinite(f) or f <= 0 for f in self.freq
        ):
            raise ValueError("Duplicate or invalid frequencies")
        self.invalid = sum(not abs(g) < 1 for g in self.values)

    def impedance(self, khz):
        if not self.freq[0] <= khz <= self.freq[-1]:
            raise ValueError(f"Outside {self.freq[0]}–{self.freq[-1]} kHz")
        j = bisect.bisect_left(self.freq, khz)
        i = j if self.freq[j] == khz else j - 1
        a, b = self.values[i], self.values[j]
        if not (abs(a) < 1 and abs(b) < 1):
            raise ValueError("Non-passive S11 sample or neighbor")
        g = (
            a
            if i == j
            else a + (b - a) * ((khz - self.freq[i]) / (self.freq[j] - self.freq[i]))
        )
        return 50 * (1 + g) / (1 - g)


if __name__ == "__main__":
    import sys
    from tuner import package, trial, swr

    buf = package(sys.argv[1])[0]
    s = Sweep(sys.argv[2])
    band = int(sys.argv[3])
    assert 0 <= band <= 10
    print(s.name, len(s.freq), s.invalid)
    with open("sweep-results.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            "kHz R X SWR_bare side0_shunt start_L start_C start_SWR windows state L C side selected_SWR".split()
        )
        for freq in map(float, sys.argv[4:]):
            try:
                z = s.impedance(freq)
            except ValueError as e:
                print(freq, e)
                continue
            for flip in [True, False]:
                rows, end = trial(buf, z, flip, freq, band)
                row = [
                    freq,
                    round(z.real, 3),
                    round(z.imag, 3),
                    round(swr(z), 3),
                    "load" if flip else "source",
                    10,
                    100,
                    rows[0][4],
                    len(rows),
                    rows[-1][-1],
                    *end,
                ]
                w.writerow(row)
                print(row)
