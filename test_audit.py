import json

import pytest

from pi_capture import export
from pi_sampler import delta


def test_reset():
    assert (
        delta(dict(ticks=10, idle=5, boot="a"), dict(ticks=30, idle=15, boot="b"))
        is None
    )


def test_invalid_stream(tmp_path):
    path = tmp_path / "trial.jsonl"
    row = dict(elapsed_s=0.1, cpu_pct=None, missed=0, ticks=50, idle=12)
    path.write_text(
        "\n".join(
            map(
                json.dumps,
                [row, dict(row, elapsed_s=1, unexpected=2), dict(final_throttle=None)],
            )
        )
    )
    with pytest.raises(ValueError):
        export(path)
    assert not path.with_suffix(".csv").exists()


def test_missing_periods(tmp_path):
    path = tmp_path / "trial.jsonl"
    row = dict(elapsed_s=0.1, cpu_pct=None, missed=0, ticks=50, idle=12)
    path.write_text(
        "\n".join(
            map(
                json.dumps,
                [row, dict(final_throttle=None, scheduled=10, missed_tail=0)],
            )
        )
    )
    with pytest.raises(ValueError):
        export(path)
