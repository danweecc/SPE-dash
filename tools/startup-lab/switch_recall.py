"""Compare target slot, working RAM and most recent CPU1 network commands."""

import csv
from collections import Counter
from itertools import groupby


def report(run):
    current = {}

    def slot():
        return (current["M21A"] & 127, current["M20A"])

    data = {}
    for row in run:
        for token in row["events"].split():
            _, op = token.split(":")
            name, value = op.split("=")
            current[name] = int(value)
        data[row["stage"]] = (row, slot())
    back, pair = data["return"]
    assert data["lock"][1] == (60, 160) and pair in ((60, 160), (61, 161)), data
    assert back["slot"] == "60"
    ram = bytes.fromhex(back["work"])
    return {
        "file": back["file"],
        "dwell": back["dwell"],
        "outbound_slot": data["excursion"][0]["slot"],
        "return_slot": back["slot"],
        "work": back["work"],
        "last_L": pair[0],
        "last_C_low": pair[1],
        "ram_matches_bus": int((ram[0], ram[1]) == pair),
        "stale_after_2000": int(pair != (60, 160)),
        "after_release_L": data["unkey"][1][0],
        "next_ptt_L": data["ptt"][1][0],
        "next_ptt_C_low": data["ptt"][1][1],
        "reacquired_L": data["reacquire"][1][0],
        "reacquired_C_low": data["reacquire"][1][1],
    }


if __name__ == "__main__":
    with open("switch-isolated.csv", encoding="utf8") as f:
        rows = [
            report(group)
            for _, group in groupby(
                csv.DictReader(f), lambda r: (r["file"], r["dwell"])
            )
        ]
    print(
        len(rows), Counter((r["ram_matches_bus"], r["stale_after_2000"]) for r in rows)
    )
    if len(rows) == 30:
        assert len({r["file"] for r in rows if r["dwell"] == "160"}) == 25
        with open("switch-recall.csv", "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
