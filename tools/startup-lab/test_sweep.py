from sweep import Sweep
from pathlib import Path
from tempfile import TemporaryDirectory

with TemporaryDirectory() as d:
    p = Path(d) / "synthetic.s1p"
    for kind, row in [("RI", "0.5 0"), ("MA", "0.5 0"), ("DB", "-6.020599913 0")]:
        p.write_text(f"! fixture\n# MHz S {kind} R 50\n7 {row}\n")
        assert abs(Sweep(p).impedance(7000) - 150) < 1e-6
    p.write_text("# HZ S RI R 50\n7000000 0 0\n7100000 0.5 0\n7200000 1.01 0")
    s = Sweep(p)
    assert abs(s.impedance(7050) - 250 / 3) < 1e-6
    for k in (6900, 7150, 7200, 7300):
        try:
            s.impedance(k)
        except ValueError:
            continue
        raise AssertionError(k)
    p = p.with_suffix(".csv")
    p.write_text("frequency_hz,s11_real,s11_imag,s21_real,s21_imag\n7100000,0.5,0,,")
    assert Sweep(p).impedance(7100) == 150
    p.write_text("frequency_hz,r_ohm,x_ohm\n7100000,75,-20")
    assert abs(Sweep(p).impedance(7100) - (75 - 20j)) < 1e-6
print("Sweep formats, interpolation, invalid samples and range passed")
