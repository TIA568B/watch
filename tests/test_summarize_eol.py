"""security/summarize.py: the eol block, read from reports/eol/eol.json. No network."""

import datetime as dt
import importlib.util
import json
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "security" / "summarize.py"
NOW = dt.datetime(2026, 12, 1, 12, 0, tzinfo=dt.timezone.utc)


def _load(tmp_path, monkeypatch):
    monkeypatch.setenv("REPORTS", str(tmp_path))
    spec = importlib.util.spec_from_file_location("summarize_eol_t", SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "now_dt", lambda: NOW)    # this module only
    return mod


def _write(tmp_path, rows):
    (tmp_path / "eol").mkdir()
    (tmp_path / "eol/eol.json").write_text(json.dumps(rows))


def test_missing_file_is_null_not_zero(tmp_path, monkeypatch):
    assert _load(tmp_path, monkeypatch).eol() is None


def test_counts_use_the_patched_clock(tmp_path, monkeypatch):
    row = lambda n, eol: {"name": n, "version": "1", "eol": eol, "days_left": 9999, "source": "endoflife.date"}
    _write(tmp_path, [row("a", "2026-11-30"), row("b", "2027-12-01"), row("c", "2027-12-02"), row("d", None)])
    e = _load(tmp_path, monkeypatch).eol()
    assert (e["past"], e["within_365"]) == (1, 1)
    assert [i["days_left"] for i in e["items"]] == [-1, 365, 366, None]
