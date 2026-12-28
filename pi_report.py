"""Check paired Pi monitor trials and emit a portable CSV summary."""

import argparse
import csv
import json
import math
from pathlib import Path
from statistics import median

from pi_capture import validate


def read(folder, board):
    rows = [json.loads(line) for line in (folder / "mon.log").read_text().splitlines()]
    expected = {(block, p) for block in range(5) for p in (0, 0.1, 1, 5)}
    if len(rows) != 20 or {(r["rep"], r["period"]) for r in rows} != expected:
        raise ValueError("incomplete monitor matrix")
    baseline = {r["rep"]: r["rate"] for r in rows if not r["period"]}
    for r in rows:
        if any(int(r[k], 16) & 15 for k in ("before", "after")):
            raise ValueError("hardware warning")
        if (
            not all(math.isfinite(r[k]) for k in ("rate", "seconds"))
            or r["seconds"] < 10
            or r["rate"] <= 0
        ):
            raise ValueError("invalid workload")
        path = folder / f"sample-{r['rep']}-{r['period']}.jsonl"
        if path.stat().st_size != r["size"]:
            raise ValueError("size mismatch")
        if r["period"]:
            data = [json.loads(line) for line in path.read_text().splitlines()]
            last = data.pop()
            expected_slots = math.ceil(11 / r["period"])
            if (
                "final_throttle" not in last
                or last.get("scheduled", expected_slots) != expected_slots
                or len(data) + r["missed"] != expected_slots
            ):
                raise ValueError("Invalid end marker or sample budget")
            if (
                last["observer_cpu_s"] != r["observer_s"]
                or len(data) != r["samples"]
                or sum(x["missed"] for x in data) + last.get("missed_tail", 0)
                != r["missed"]
            ):
                raise ValueError("sample mismatch")
            validate(data)
            if any(
                x["temp_mC"] is None
                or x["freq_khz"] is None
                or x["rx_bytes"] is None
                or x["available_kib"] is None
                for x in data
            ):
                raise ValueError("missing Pi metric")
        yield dict(
            board=board,
            **r,
            change_pct=round(100 * (r["rate"] / baseline[r["rep"]] - 1), 5),
        )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path, help="directory containing a/ and b/ snapshots")
    p.add_argument("output", type=Path)
    args = p.parse_args()
    rows = [r for board in ("a", "b") for r in read(args.folder / board, board)]
    with args.output.open("x", newline="") as stream:
        w = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    for period in [0.1, 1, 5]:
        group = [r for r in rows if r["period"] == period]
        print(
            period,
            {
                k: round(median(r[k] for r in group), 5)
                for k in ("change_pct", "observer_s", "peak_kib", "size")
            },
            "missed",
            sum(r["missed"] for r in group),
        )


if __name__ == "__main__":
    main()
