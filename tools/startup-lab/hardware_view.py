"""Build an offline report from the cold-start CSVs without vendor files."""

from pathlib import Path
import csv, json


def read(name):
    with (
        Path(__file__).with_name("hardware-" + name + ".csv").open(encoding="utf8") as f
    ):
        return list(csv.DictReader(f))


def build():
    rows = []
    for r in read("cycles"):
        status = "".join(
            r[k][0] for k in ("initial", "upgrade", "downgrade", "reupgrade")
        )
        rows.append(
            [
                r["model"],
                r["series"],
                r["older"],
                r["newer"],
                status,
                r["upgrade_net"],
                r["upgrade_identity"],
                r["downgrade_writes"],
                r["reupgrade_writes"],
                r["newer_net_difference"],
            ]
        )
    direct = [
        [
            r[k]
            for k in (
                "model",
                "series",
                "file",
                "format",
                "status",
                "ram_series",
                "info",
                "identity_changed",
            )
        ]
        for r in read("matrix")
    ]
    template = (
        Path(__file__).with_name("hardware-view.template").read_text(encoding="utf8")
    )
    return template.replace(
        "/*DATA*/",
        json.dumps([rows, direct], separators=(",", ":")).replace("<", "\\u003c"),
    )


if __name__ == "__main__":
    Path(__file__).with_name("hardware-view.html").write_bytes(build().encode())
