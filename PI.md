## Headless sampling
On Linux run `python3 pi_sampler.py --seconds 60 --period 1 --interface wlan0 > samples.jsonl`. Pull the file via SSH after the test. Optional --group points to one cgroup v2 directory. One final summary record follows the samples. Interface bytes and observer CPU time are cumulative. Difference only within uninterrupted runs. CPU busy excludes idle and iowait. Missing counters are null. Check thermal zone 0 identity on each board. Initial and final firmware flags cannot date throttling events. Peak RSS is for the observer only.

## Capture and reproduction

For a computer with a trusted SSH config alias and key-based login, run `python pi_capture.py run.jsonl --host pi-a --seconds 60 --period 1`. The client streams pi_sampler.py through SSH to Python 3 on the device and preserves both the raw JSONL and a CSV export. Omit --host for local Linux sampling. Existing outputs are never overwritten. An interrupted or invalid stream remains available for diagnosis without a successful CSV export.

To reproduce the paired workload, copy pi_sampler.py and pi_benchmark.py into a fresh directory on each Pi. From that directory run `python3 pi_benchmark.py > mon.log`. Keep other workload, power, network and cooling conditions fixed. Archive mon.log and all sample-*.jsonl files under separate a/ and b/ directories, then run `python pi_report.py collected/ summary.csv` from this repository. Validation rejects incomplete conditions, missing samples relative to the run record, counter errors and active firmware warnings. Review missed sampling deadlines separately. Use the same architecture and Python version before comparing costs.

## Two Raspberry Pi 4 boards · 28 December 2026

**Use one second as the starting interval for this workload.** It sampled about ten times less data than the 100 ms setting while retaining more temporal detail than five seconds. This is a practical default for trend monitoring. Subsecond faults require a faster trace or event instrumentation.

The [40-run summary](observer.csv) and [1,240 timestamped samples](observer-samples.csv) cover two 4 GB ARM64 boards running Debian 13 and Python 3.13.5. Each completed five shuffled blocks (seed 2812) with sampling disabled and at three intervals. The same 10-second single-worker digest workload ran in each trial. The sampler ran for 11 seconds to span the workload. The previous pilot overlapped package staging and was excluded in full. No files were transferred to or from the boards during this repeat.

| Interval | Median process CPU seconds | Median output bytes | Median paired work rate change | Observed range |
|---|---:|---:|---:|---:|
| 100 ms | 0.232 | 37,977.5 | +0.049% | −0.119% to +0.658% |
| 1 s | 0.117 | 3,908 | +0.312% | −0.059% to +0.633% |
| 5 s | 0.107 | 1,150.5 | +0.274% | −0.083% to +0.344% |

Each row summarizes ten board-block pairs. Rate is 64 KiB operations per second. The paired change compares a run to the disabled condition in its own block. All ranges include positive and negative changes. This pilot does not establish a speedup or a zero overhead bound. Process CPU includes startup and excludes child processes. Median peak sampler RSS was 16,832 KiB in each enabled condition. The maximum sampled temperature was 63.783 °C. Both boards reported 0xe0000 at the endpoints, with historical flags set and no active low-bit warning. Endpoint readings cannot rule out every transient event.

No whole sampling periods were missed. This metric cannot detect all sub-period jitter. An 11-second observation at five-second spacing includes samples near 0, 5 and 10 seconds. The output-size figures describe the raw JSONL streams, including their end marker. The published sample table omits host identifiers, network totals and wall-clock timestamps. The workload used one worker with other cores available. Re-test on saturated hosts before choosing a production interval.

### Memory counters on the tested boards

Both Pi kernels exposed cgroup v2 CPU accounting but no memory controller. With --group the sampler keeps group_memory_bytes null when memory.current is unavailable. The separate direct_process_rss_kib estimate sums VmRSS for at most 128 direct group members and returns null for incomplete snapshots. Shared pages can be counted more than once, nested groups are excluded, and membership can change while sampling. Do not substitute this estimate for enforced container memory. Three additional live samples per board verified fallback availability, CPU accounting, host memory, temperature and interface counters. The workload benchmark used host counters only and preceded the optional fallback.

### Capture integrity

The sampler tracks integer schedule slots, reports total scheduled slots and missed tail slots in the final record, and disconnects CPU deltas across boot identities. A change in the boot token invalidates a continuous capture. Historical streams without slot totals remain readable. The 11-second benchmark report checks expected slot counts independently of the CSV.

The CSV converter validates a stream incrementally, stages output beside the destination, and publishes it using an exclusive hard link only after a complete end marker. A truncated capture leaves the raw file for diagnosis. On filesystems without hard-link support use a local filesystem that supports hard links for conversion. No incomplete CSV is published.

### On-device interruption check

Both Pi 4 boards ran a 4-second capture at 100 ms per slot. Each normal capture had 40 samples and zero misses. A second capture on each board paused only the sampler process for about one second using SIGSTOP and SIGCONT. Each stream contained 31 samples and nine missed slots, accounting for all 40 scheduled slots without filling gaps with invented measurements.

To repeat, use a fresh directory and run the following from the repository root on Linux. Scheduler timing can change the split. Check the slot total, including any missed tail reported by the final JSON record.

```sh
out=$(mktemp -d)
python3 pi_capture.py "$out/normal.jsonl" --seconds 4 --period .1
python3 pi_sampler.py --seconds 4 --period .1 > "$out/paused.jsonl" &
pid=$!
sleep 1
kill -STOP "$pid"
sleep 1
kill -CONT "$pid"
wait "$pid"
python3 -c 'from pathlib import Path; from pi_capture import export; import sys; export(Path(sys.argv[1]))' "$out/paused.jsonl"
tail -n 1 "$out/paused.jsonl"
```

## Reconnecting collection

Run `python pi_watch.py evidence --host pi-a --segments 10 --seconds 60 --period 1 --retries 2` with a pinned SSH alias. Omit --host for local Linux sampling. Each attempt gets its own raw file. Only a complete segment receives a CSV. When SSH or conversion fails the collector records a gap and starts a fresh segment with bounded exponential delay. The requested count is a segment budget, not an exact wall-clock duration.

The session's .events journal is flushed and synced at each transition. An attempt without a completion or gap is interrupted. A missing end event means the session did not finish normally. Review gaps even when retries succeed. The program exits nonzero for exhausted segments or insufficient disk reserve. It never removes existing evidence. The space check allows 16 MiB plus about 4 KiB per planned sample and cannot reserve space against other writers.

Use sample_separation_ns as the wall-clock distance between the last and next samples on a known shared boot. It includes process startup and can reflect clock adjustments. A reboot, unknown boot or backward wall clock invalidates that comparison. Do not bridge CPU deltas across segment boundaries or interpolate missing readings.

### Live reconnect check

In the [recorded trial](reconnect.csv) on a Pi 4, a test adapter ran the same sampler over SSH with three requested two-second segments at 100 ms per slot. The adapter closed the second attempt's SSH channel after receiving the first chunk. The collector retained that incomplete stream, logged a gap and started a new attempt on a fresh channel. All three completed segments contained 20 samples each. The observed distance between samples across the retry was 1.423 seconds, compared with 0.221 seconds at the next normal boundary. These are individual observations on a shared boot. This test interrupted a channel while keeping the SSH transport alive. The default CLI starts a separate SSH process per attempt.

### Two-board repeat

Both Pi 4 boards ran the same channel-interruption procedure concurrently. Each [sanitized event stream](two-board-reconnect.csv) shows three completed segments of 20 samples, one interrupted attempt and zero exhausted segments. The missing interval remains visible in each journal. Zero missed slots within the completed segments does not imply continuous coverage across the interrupted attempt. Raw streams and boot identifiers stayed local.
