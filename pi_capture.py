"""Pull bounded samples through SSH, retaining raw JSONL and a tabular export."""

import argparse
import csv
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def validate(samples):
    last = boot = None
    for row in samples:
        t = row["elapsed_s"]
        if not math.isfinite(t) or t < 0 or (last is not None and t <= last):
            raise ValueError("Non-monotonic sample clock")
        if last is not None and row.get("boot") != boot:
            raise ValueError("Mixed boot records")
        boot = row.get("boot")
        last = t
        if row["cpu_pct"] is not None and not 0 <= row["cpu_pct"] <= 100:
            raise ValueError("Invalid CPU percentage")
        if any(
            type(row[k]) is not int or row[k] < 0 for k in ("missed", "ticks", "idle")
        ):
            raise ValueError("Invalid counter type or sign")
        if row["ticks"] < row["idle"]:
            raise ValueError("Invalid counters")
    if last is None:
        raise ValueError("Empty capture")


def checked_rows(stream):
    accounted = 0
    last = None
    for line in stream:
        row = json.loads(line)
        if "final_throttle" in row:
            if "elapsed_s" in row or ("scheduled" in row) != ("missed_tail" in row):
                raise ValueError("Malformed end marker")
            if "scheduled" in row:
                tail = row.get("missed_tail")
                if (
                    type(row["scheduled"]) is not int
                    or type(tail) is not int
                    or tail < 0
                    or accounted + tail != row["scheduled"]
                ):
                    raise ValueError("Incomplete interval accounting")
            if last is None or next(stream, None) is not None:
                raise ValueError("Invalid end marker")
            return
        if last and set(last) - {"initial_throttle"} != set(row):
            raise ValueError("Changed sample fields")
        validate([last, row] if last else [row])
        accounted += 1 + row["missed"]
        last = row
        yield row
    raise ValueError("Missing end marker")


def export(path):
    dest = path.with_suffix(".csv")
    if dest.exists():
        raise FileExistsError(dest)
    tmp = None
    try:
        with (
            path.open(encoding="utf8") as stream,
            tempfile.NamedTemporaryFile(
                mode="w", dir=path.parent, newline="", delete=False, encoding="utf8"
            ) as out,
        ):
            tmp = Path(out.name)
            writer = None
            for row in checked_rows(stream):
                if writer is None:
                    writer = csv.DictWriter(out, fieldnames=list(row))
                    writer.writeheader()
                writer.writerow(row)
        os.link(tmp, dest)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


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
