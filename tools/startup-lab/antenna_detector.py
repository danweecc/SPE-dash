"""CPU1 antenna detector transfer functions. Synthetic stimulus, no ADC overrides."""

from functools import lru_cache
from flash import catalog


@lru_cache(None)
def family(sha):
    if not sha:
        return "standard"
    i = next((x["id"] for x in catalog() if x["images"][0]["sha"] == sha), None)
    if i in (6, 25):
        return "taurus"
    if i in (9, 11):
        return "unity"
    if i in (24, 26):
        return "fixed150"
    if i in (4, 5, 10, 27):
        return "dual135"
    return "standard"


def gains(model, series, op):
    # percentages for forward and reflected envelopes, then AN0 substitution
    if model == "taurus":
        if series == 1:
            return (163 if op else 165), 70, bool(op)
        return 100, 33, False
    if model == "fixed150":
        return 150, 100, False
    if model == "dual135":
        return (150 if op else 135), 100, False
    if model == "unity":
        return 100, 100, False
    return 100, (111 if op else 108), False


def ratio(model, series, op, an2, an3, an0):
    k, h, alternate = gains(model, series, op)
    f = (an0 if alternate else an2) * k // 100
    r = an3 * h // 100
    if f < 21:
        return 0
    value = 100 * (f + r) // (f - r) if f > r else 9999
    return min(value, 549) if alternate else value & 65535


def stimulus(model, series, op, f, gamma, an0):
    k, h, alternate = gains(model, series, op)
    # Maximize available headroom without changing the separate PD1/PR1 pair.
    if not alternate and k > h:
        f = min(f, 1023 * h // k)
    target = round(((an0 if alternate else f) * k // 100) * gamma)
    # Pick the nearest representable reverse envelope after truncation.
    hi = min(1023, (100 * target + h - 1) // h)
    if hi and abs((hi - 1) * h // 100 - target) < abs(hi * h // 100 - target):
        hi -= 1
    return f, hi
