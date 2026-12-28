import json
from pi_watch import watch


def events(folder):
    return [
        json.loads(x) for x in next(folder.glob("*.events")).read_text().splitlines()
    ]


def test_reconnect(tmp_path, monkeypatch):
    monkeypatch.setattr("pi_watch.time.sleep", lambda n: None)
    samples = iter([None, ("a", 10), ("a", 30), ("b", 50), ("b", 25)])

    def runner(path, *args):
        data = next(samples)
        if not data:
            path.write_text("partial")
            raise TimeoutError
        boot, stamp = data
        row = dict(
            boot=boot,
            utc_ns=stamp,
            elapsed_s=0.1,
            cpu_pct=None,
            missed=0,
            ticks=50,
            idle=12,
        )
        path.write_text(json.dumps(row) + "\n" + json.dumps(dict(final_throttle=None)))

    assert not watch(tmp_path, None, 1, 1, "wlan0", 4, 1, runner)
    log = events(tmp_path)
    assert log[2]["event"] == "gap"
    ok = [e for e in log if e["event"] == "complete"]
    assert [r["continuity"] for r in ok] == [
        "first",
        "same_boot",
        "reboot",
        "clock_reversal",
    ]
    assert ok[1]["sample_separation_ns"] == 20
    assert len(list(tmp_path.glob("*.csv"))) == 4


def test_no_silent_success(tmp_path):
    def fail(*args):
        raise TimeoutError

    assert watch(tmp_path, None, 1, 1, "wlan0", 1, 0, fail) == 1
    assert events(tmp_path)[-1]["failed_segments"] == 1


def test_disk_reserve(tmp_path, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr("pi_watch.shutil.disk_usage", lambda _: SimpleNamespace(free=1))
    assert watch(tmp_path, None, 1, 1, "wlan0", 3, 0) == 3
    assert events(tmp_path)[-2]["event"] == "low_space"
    assert not list(tmp_path.glob("*.jsonl"))
