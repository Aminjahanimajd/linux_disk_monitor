"""Matched observer overhead pilot. Run next to pi_sampler.py on Linux."""

import hashlib
import json
import random
import subprocess
import sys
import time
from pathlib import Path


def firmware():
    return (
        subprocess.check_output(["vcgencmd", "get_throttled"], text=True)
        .strip()
        .split("=")[1]
    )


def temp():
    return int(Path("/sys/class/thermal/thermal_zone0/temp").read_text())


def main():
    rng = random.Random(2812)
    block = bytes(65536)
    for rep in range(5):
        for period in rng.sample([0, 0.1, 1, 5], 4):
            before = firmware()
            if int(before, 16) & 15 or temp() > 70000:
                raise RuntimeError("unsafe initial state")
            initial = temp()
            path = Path(f"sample-{rep}-{period}.jsonl")
            with path.open("x") as out:
                if period:
                    proc = subprocess.Popen(
                        [
                            sys.executable,
                            "pi_sampler.py",
                            "--period",
                            str(period),
                            "--seconds",
                            "11",
                        ],
                        stdout=out,
                    )
                time.sleep(0.3)
                start = time.monotonic()
                count = 0
                while time.monotonic() - start < 10:
                    hashlib.sha256(block).digest()
                    count += 1
                elapsed = time.monotonic() - start
                if period and proc.wait(timeout=6):
                    raise RuntimeError("sampler failed")
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            print(
                json.dumps(
                    dict(
                        rep=rep,
                        period=period,
                        rate=count / elapsed,
                        seconds=elapsed,
                        initial=initial,
                        final=temp(),
                        before=before,
                        after=firmware(),
                        observer_s=rows[-1]["observer_cpu_s"] if rows else 0,
                        peak_kib=max(
                            (r["observer_peak_kib"] for r in rows[:-1]), default=0
                        ),
                        missed=sum(r["missed"] for r in rows[:-1])
                        + (rows[-1].get("missed_tail", 0) if rows else 0),
                        samples=max(0, len(rows) - 1),
                        size=path.stat().st_size,
                    )
                ),
                flush=True,
            )


if __name__ == "__main__":
    main()
