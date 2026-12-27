from pi_sampler import delta, snapshot


def test_ticks():
    a = dict(ticks=50, idle=20)
    assert delta(a, dict(ticks=150, idle=95)) == 25
    assert delta(a, a) is None
    assert delta(a, dict(ticks=100, idle=19)) is None


def test_snapshot(tmp_path):
    proc = tmp_path / "proc"
    proc.mkdir()
    (proc / "stat").write_text("cpu 10 2 3 40 5 0 0 0 9 1")
    (proc / "meminfo").write_text("MemAvailable: 100 kB")
    row = snapshot(tmp_path)
    assert row["ticks"] == 60 and row["idle"] == 45
    assert (
        row["available_kib"] == 100
        and row["temp_mC"] is None
        and row["rx_bytes"] is None
    )
    (proc / "cpu.stat").write_text("usage_usec 125")
    assert snapshot(tmp_path, group=proc)["group_cpu_us"] == 125
