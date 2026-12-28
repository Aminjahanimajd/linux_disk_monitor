"""Continuous, segmented Pi collection with bounded retries and explicit gaps."""

import argparse
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import time
import uuid

from pi_capture import export


def capture(path, host, seconds, period, interface):
    args = [
        sys.executable,
        str(Path(__file__).with_name("pi_capture.py")),
        str(path),
        "--seconds",
        str(seconds),
        "--period",
        str(period),
        "--interface",
        interface,
    ]
    if host:
        args += ["--host", host]
    subprocess.run(args, check=True)


def inspect(path):
    first = last = None
    count = missed = 0
    with path.open() as f:
        for line in f:
            row = json.loads(line)
            if "final_throttle" in row:
                missed += row.get("missed_tail", 0)
                break
            if first is None:
                first = row
            last = row
            count += 1
            missed += row["missed"]
    return dict(
        samples=count,
        missed=missed,
        boot=first.get("boot"),
        first_ns=first["utc_ns"],
        last_ns=last["utc_ns"],
    )


def watch(folder, host, seconds, period, interface, segments, retries, runner=capture):
    if not (
        1 <= seconds <= 86400
        and 0.1 <= period <= 60
        and seconds / period <= 100000
        and 1 <= segments <= 10000
        and 0 <= retries <= 10
    ):
        raise ValueError("Invalid collection budget")
    folder.mkdir(parents=True, exist_ok=True)
    session = uuid.uuid4().hex
    previous = None
    failures = 0
    with (folder / (session + ".events")).open("x", encoding="utf8") as log:

        def record(**fields):
            print(
                json.dumps(dict(time_ns=time.time_ns(), **fields)), file=log, flush=True
            )
            os.fsync(log.fileno())

        record(
            event="start",
            segments=segments,
            seconds=seconds,
            period=period,
            interface=interface,
        )
        for n in range(segments):
            for attempt in range(retries + 1):
                path = folder / f"{session}-{n}-{attempt}.jsonl"
                # Preserve prior captures. Stop before a new segment can fill the disk.
                reserve = (16 << 20) + 4096 * (1 + int(seconds / period))
                if shutil.disk_usage(folder).free < reserve:
                    record(event="low_space", required_bytes=reserve)
                    failures += segments - n
                    record(event="end", failed_segments=failures)
                    return failures
                record(event="attempt", path=path.name)
                try:
                    runner(path, host, seconds, period, interface)
                    if not path.with_suffix(".csv").is_file():
                        export(path)
                    info = inspect(path)
                except (
                    OSError,
                    ValueError,
                    KeyError,
                    subprocess.SubprocessError,
                ) as exc:
                    record(event="gap", path=path.name, reason=type(exc).__name__)
                    if attempt == retries:
                        failures += 1
                        break
                    time.sleep(min(2**attempt, 30))
                    continue
                gap = None
                state = "first"
                if previous:
                    state = "unknown_boot"
                    if info["boot"] and previous["boot"]:
                        if previous["boot"] != info["boot"]:
                            state = "reboot"
                        elif info["first_ns"] <= previous["last_ns"]:
                            state = "clock_reversal"
                        else:
                            state = "same_boot"
                            gap = info["first_ns"] - previous["last_ns"]
                record(
                    event="complete",
                    path=path.name,
                    continuity=state,
                    sample_separation_ns=gap,
                    **info,
                )
                previous = info
                break
        record(event="end", failed_segments=failures)
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--host")
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--period", type=float, default=1)
    parser.add_argument("--segments", type=int, default=10)
    parser.add_argument("--retries", type=int, default=2)
    parser.add_argument("--interface", default="wlan0")
    raise SystemExit(int(bool(watch(**vars(parser.parse_args())))))


if __name__ == "__main__":
    main()
