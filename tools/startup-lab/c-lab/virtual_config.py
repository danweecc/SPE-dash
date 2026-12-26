"""Private virtual CAT storage. No addresses in the amplifier EEPROM."""

import struct
from zlib import crc32

SLOT = struct.Struct("<4sQIII")
SIZE = 2 * SLOT.size
KNOWN = {0x0301FF, 0x0300FF, 0x0380FF}


def load_config(image):
    if len(image) != SIZE:
        raise ValueError("wrong synthetic EEPROM length")
    valid = []
    for i in range(2):
        b = image[i * SLOT.size : (i + 1) * SLOT.size]
        tag, n, x, y, c = SLOT.unpack(b)
        if tag == b"CAT1" and n % 2 == i and {x, y} <= KNOWN and c == crc32(b[:-4]):
            valid.append((n, x, y))
    return max(valid, default=None)


def commit(image, x, y, cut=None):
    if {x, y} - KNOWN:
        raise ValueError("unsupported fixture")
    old = load_config(image)
    n = old[0] + 1 if old else 0
    data = SLOT.pack(b"CAT1", n, x, y, 0)[:-4]
    data += struct.pack("<I", crc32(data))
    # Invalidate the target first and publish its magic byte last.
    writes = [(0, 0), *enumerate(data[1:], 1), (0, data[0])]
    for offset, value in writes[:cut]:
        image[n % 2 * SLOT.size + offset] = value
