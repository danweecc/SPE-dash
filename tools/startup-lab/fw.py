import csv, struct, sys, hashlib, zipfile, re
from pathlib import Path
from capstone import *


def images(lab):
    sys.path.insert(0, str(Path(lab).resolve()))
    from emulator import builds, firmware

    for i, meta in enumerate(builds[:25]):
        x = firmware(meta)
        assert hashlib.sha256(x).hexdigest() == meta["sha256"]
        pages = {}
        k = 5
        while x[k] != 255:
            j = x[k]
            payload = x[k + 1 : k + 4097]
            assert sum(payload) == int.from_bytes(x[k + 4097 : k + 4101], "little")
            pages[j] = payload
            k += 4101
        assert k + 5 == len(x)
        yield i, meta["file"], pages


def group(p, peer):
    return b"".join(p[j] for j in sorted(p) if (j >= 64) == peer)


def dis(buf):
    md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32)
    md.skipdata = True
    return {a: m + " " + o for a, l, m, o in md.disasm_lite(buf, 0)}


def out(z, k, j, pat="."):
    for p in range(k, j, 4):
        if re.search(pat, z[p]):
            print("%x" % p, z[p])


def sites(z, pat):
    return [p for p, s in z.items() if re.search(pat, s)]


def addr(s):
    return int(s.split(" ")[-1], 0)


lab = "../menu-lab"
