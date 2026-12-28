"""Bounded JSONL sampling for Linux, including Raspberry Pi OS."""

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import time
from pathlib import Path


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return None


def number(path):
    try:
        return int(read(path))
    except (ValueError, TypeError):
        return None


def direct_rss(root, group):
    """Bounded estimate for direct members only, excluding nested groups."""
    total = 0
    try:
        with (group / "cgroup.procs").open() as pids:
            for index, line in enumerate(pids):
                pid = line.strip()
                if index >= 128 or not pid.isdecimal():
                    return None
                status = (root / "proc" / pid / "status").read_text()
                rss = next(
                    row for row in status.splitlines() if row.startswith("VmRSS:")
                )
                total += int(rss.split()[1])
    except (OSError, StopIteration, ValueError, IndexError):
        return None
    return total


def snapshot(root=Path("/"), interface="wlan0", group=None):
    proc = root / "proc"
    sys = root / "sys"
    stat_lines = (proc / "stat").read_text().splitlines()
    cpu = list(map(int, stat_lines[0].split()[1:9]))
    mem = {
        line.split(":")[0]: int(line.split()[1])
        for line in (proc / "meminfo").read_text().splitlines()
        if "kB" in line
    }
    net = sys / "class/net" / interface / "statistics"
    boot = read(proc / "sys/kernel/random/boot_id")
    values = {
        "boot": hashlib.sha256(boot.encode()).hexdigest()[:16] if boot else None,
        "ticks": sum(cpu),
        "idle": sum(cpu[3:5]),
        "available_kib": mem.get("MemAvailable"),
        "total_kib": mem.get("MemTotal"),
        "swap_free_kib": mem.get("SwapFree"),
        "temp_mC": number(sys / "class/thermal/thermal_zone0/temp"),
        "freq_khz": number(sys / "devices/system/cpu/cpu0/cpufreq/scaling_cur_freq"),
        "rx_bytes": number(net / "rx_bytes"),
        "tx_bytes": number(net / "tx_bytes"),
        "observer_cpu_s": time.process_time(),
    }
    if group:
        stats = read(group / "cpu.stat")
        values["group_cpu_us"] = (
            int(dict(x.split() for x in stats.splitlines()).get("usage_usec", 0))
            if stats and "usage_usec " in stats
            else None
        )
        values["group_memory_bytes"] = number(group / "memory.current")
        values["direct_process_rss_kib"] = (
            direct_rss(root, group) if values["group_memory_bytes"] is None else None
        )
    return values


def delta(a, b):
    if a.get("boot") != b.get("boot"):
        return None
    total = b["ticks"] - a["ticks"]
    idle = b["idle"] - a["idle"]
    return (
        round(100 * (total - idle) / total, 3)
        if total > 0 and 0 <= idle <= total
        else None
    )


def throttle():
    if shutil.which("vcgencmd"):
        try:
            return subprocess.check_output(
                ["vcgencmd", "get_throttled"],
                text=True,
                timeout=1,
                stderr=subprocess.DEVNULL,
            ).strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return None


def main():
    import resource

    p = argparse.ArgumentParser()
    p.add_argument("--period", type=float, default=1)
    p.add_argument("--seconds", type=int, default=60)
    p.add_argument("--interface", default="wlan0")
    p.add_argument("--group", type=Path)
    args = p.parse_args()
    if (
        not 0.1 <= args.period <= 60
        or not 1 <= args.seconds <= 86400
        or args.seconds / args.period > 100000
    ):
        p.error("invalid interval or sample budget")
    if Path(args.interface).name != args.interface or args.interface in ("", ".."):
        p.error("invalid interface")
    old = None
    flags = throttle()
    scheduled = math.ceil(args.seconds / args.period)
    slot = 0
    start = time.monotonic()
    while slot < scheduled:
        due = start + slot * args.period
        time.sleep(max(0, due - time.monotonic()))
        now = time.monotonic()
        if now >= start + args.seconds:
            break
        row = snapshot(interface=args.interface, group=args.group)
        missed = min(scheduled - slot - 1, int((now - due) / args.period))
        row.update(
            utc_ns=time.time_ns(),
            elapsed_s=now - start,
            missed=missed,
            cpu_pct=delta(old, row) if old else None,
            observer_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        )
        if not old:
            row["initial_throttle"] = flags
        print(json.dumps(row), flush=True)
        old = row
        slot += 1 + missed
    print(
        json.dumps(
            {
                "final_throttle": throttle(),
                "observer_cpu_s": time.process_time(),
                "scheduled": scheduled,
                "missed_tail": scheduled - slot,
            }
        )
    )


if __name__ == "__main__":
    main()
