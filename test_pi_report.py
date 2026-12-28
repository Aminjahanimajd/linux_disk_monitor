import pytest

from pi_report import read


def test_reject_incomplete(tmp_path):
    (tmp_path / "mon.log").write_text("{}\n")
    with pytest.raises(ValueError):
        list(read(tmp_path, "a"))
