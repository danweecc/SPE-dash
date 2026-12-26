"""Direct GPIO sites in both application images. Run with Menu Lab directory."""

from fw import *


def source(z, k, r):
    for j in range(k - 4, k - 640, -4):
        s = z.get(j, "")
        if s.split()[1:2] == [r + ","] and not s.startswith(("sw", "sb", "sh", "b")):
            return s
    return "?"


def analyze(z, k):
    s = source(z, k, z[k].split()[1][:-1])
    if s.startswith(("addiu", "ori")) and "$zero," in s:
        return "init " + hex(addr(s) & 65535)
    if s.startswith("ori "):
        return "set" if addr(s) & 16384 else "keep"
    if s.startswith("and "):
        a = source(z, k - 4, s.split()[-1])
        if a.startswith("addiu"):
            return "keep" if addr(a) & 16384 else "clear"
    return "? " + s


if __name__ == "__main__":
    with (
        open("rg14.csv", "w", newline="") as f,
        open("portg.csv", "w", newline="") as h,
    ):
        w = csv.writer(f)
        v = csv.writer(h)
        w.writerow(
            [
                "index",
                "file",
                "cpu",
                "TRISGCLR",
                "LATG initial",
                "RG14 set PCs",
                "RG14 clear PCs",
                "BIAS CHECK string",
                "unresolved",
            ]
        )
        v.writerow(["index", "cpu", "site", "instruction", "bit14"])
        for i, n, p in images(sys.argv[1]):
            for c in [0, 1]:
                b = group(p, c)
                z = dis(b)
                tris = initial = ""
                hi = []
                lo = []
                unknown = []
                for k in sites(z, r"^[sl]\w+ .* 0x61[89ab].\("):
                    result = analyze(z, k) if z[k].startswith("sw ") else "read"
                    v.writerow([i, c + 1, hex(k), z[k], result])
                    if result.startswith("init"):
                        if "0x6184(" in z[k]:
                            tris = result[5:]
                        else:
                            initial = result[5:]
                    if result == "set":
                        hi.append(hex(k))
                    if result == "clear":
                        lo.append(hex(k))
                    if "?" in result:
                        unknown.append(hex(k))
                        print(i, k, result)
                w.writerow(
                    [
                        i,
                        n,
                        c + 1,
                        tris,
                        initial,
                        " ".join(hi),
                        " ".join(lo),
                        hex(b.find(b"BIAS CHECK")) if b"BIAS CHECK" in b else "",
                        " ".join(unknown),
                    ]
                )
