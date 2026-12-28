"""Pull bounded samples through SSH, retaining raw JSONL and a tabular export."""

import argparse
import csv
import json
import math
import re
import subprocess
import sys
from pathlib import Path


def validate(samples):
    last = None
    for row in samples:
        t = row["elapsed_s"]
        if not math.isfinite(t) or t < 0 or (last is not None and t <= last):
            raise ValueError("Non-monotonic sample clock")
        last = t
        if row["cpu_pct"] is not None and not 0 <= row["cpu_pct"] <= 100:
            raise ValueError("Invalid CPU percentage")
        if row["missed"] < 0 or row["ticks"] < row["idle"]:
            raise ValueError("Invalid counters")
    if last is None:
        raise ValueError("Empty capture")


def export(path):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    if not rows or "final_throttle" not in rows[-1]:
        raise ValueError("Missing end marker")
    rows.pop()
    validate(rows)
    with path.with_suffix(".csv").open("x", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    p.add_argument("--host", help="Pinned SSH host alias. Omit for local sampling.")
    p.add_argument("--seconds", type=int, default=60)
    p.add_argument("--period", type=float, default=1)
    p.add_argument("--interface", default="wlan0")
    args = p.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.interface):
        p.error("invalid interface")
    if args.output.suffix != ".jsonl":
        p.error("choose a .jsonl path")
    if not (
        1 <= args.seconds <= 86400
        and 0.1 <= args.period <= 60
        and args.seconds / args.period <= 100000
    ):
        p.error("invalid time budget")
    command = [sys.executable, "-"]
    if args.host:
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.@-]*", args.host):
            p.error("invalid host alias")
        command = [
            "ssh",
            "-oBatchMode=yes",
            "-oStrictHostKeyChecking=yes",
            "-oConnectTimeout=10",
            args.host,
            "python3",
            "-",
        ]
    command += [
        "--seconds",
        str(args.seconds),
        "--period",
        str(args.period),
        "--interface",
        args.interface,
    ]
    with args.output.open("xb") as f:
        subprocess.run(
            command,
            input=Path(__file__).with_name("pi_sampler.py").read_bytes(),
            stdout=f,
            timeout=args.seconds + 30,
            check=True,
        )
    export(args.output)


if __name__ == "__main__":
    main()
