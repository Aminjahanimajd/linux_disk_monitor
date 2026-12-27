## Headless sampling
On Linux run `python3 pi_sampler.py --seconds 60 --period 1 --interface wlan0 > samples.jsonl`. Pull the file via SSH after the test. Optional --group points to one cgroup v2 directory. One final summary record follows the samples. Interface bytes and observer CPU time are cumulative. Difference only within uninterrupted runs. CPU busy excludes idle and iowait. Missing counters are null. Check thermal zone 0 identity on each board. Initial and final firmware flags cannot date throttling events. Peak RSS is for the observer only.

