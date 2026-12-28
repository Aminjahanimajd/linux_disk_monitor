import json

import pytest

from pi_capture import export, validate


def test_capture(tmp_path):
    p = tmp_path / "lab.jsonl"
    row = dict(elapsed_s=0.1, cpu_pct=None, missed=0, ticks=50, idle=12)
    p.write_text(json.dumps(row) + "\n")
    with pytest.raises(ValueError):
        export(p)
    with pytest.raises(ValueError):
        validate([row, row])
    p.write_text(p.read_text() + json.dumps(dict(final_throttle=None)))
    export(p)
    assert "elapsed_s" in p.with_suffix(".csv").read_text()
    with pytest.raises(FileExistsError):
        export(p)
