"""security/summarize.py: first-seen dates of fixable CVEs and the fixable_open block."""

import datetime as dt
import importlib.util
import json
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "security" / "summarize.py"
T0 = dt.datetime(2026, 12, 1, 12, 0, tzinfo=dt.timezone.utc)


def _load(tmp_path, monkeypatch):
    monkeypatch.setenv("REPORTS", str(tmp_path))
    spec = importlib.util.spec_from_file_location("summarize_t", SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _reports(tmp_path, trivy=(), image=(), pip=()):
    for d in ("sca", "image"):
        (tmp_path / d).mkdir(exist_ok=True)
    vuln = lambda i, p, fix: {"VulnerabilityID": i, "PkgName": p, "FixedVersion": fix}
    (tmp_path / "sca/trivy-fs.json").write_text(json.dumps(
        {"Results": [{"Vulnerabilities": [vuln(i, p, "1.1") for i, p in trivy] + [vuln("CVE-NOFIX", "x", "")]}]}))
    (tmp_path / "image/trivy-image.json").write_text(json.dumps(
        {"Results": [{"Vulnerabilities": [vuln(i, p, "2") for i, p in image]}]}))
    (tmp_path / "sca/pip-audit.json").write_text(json.dumps({"dependencies": [
        {"name": p, "vulns": [{"id": i, "fix_versions": ["9"]}, {"id": "PYSEC-NOFIX", "fix_versions": []}]}
        for i, p in pip]}))


def test_keys_cover_all_sources_and_skip_unfixed(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    _reports(tmp_path, trivy=[("CVE-1", "a")], image=[("CVE-2", "b")], pip=[("CVE-3", "c")])
    assert m.fixable_keys() == {"CVE-1|a", "CVE-2|b", "CVE-3|c"}


def test_new_key_gets_now_and_existing_keeps_date(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    st = tmp_path / ".first_seen.json"
    m.fixable_open({"CVE-1|a"}, st, T0)
    later = T0 + dt.timedelta(days=3)
    out = m.fixable_open({"CVE-1|a", "CVE-2|b"}, st, later)
    seen = json.loads(st.read_text())
    assert seen["CVE-1|a"] == T0.isoformat(timespec="seconds")
    assert seen["CVE-2|b"] == later.isoformat(timespec="seconds")
    assert out == {"count": 2, "oldest_first_seen": seen["CVE-1|a"], "oldest_days": 3}


def test_fixed_key_is_dropped_and_empty_is_zero(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    st = tmp_path / ".first_seen.json"
    m.fixable_open({"CVE-1|a", "CVE-2|b"}, st, T0)
    m.fixable_open({"CVE-2|b"}, st, T0)
    assert list(json.loads(st.read_text())) == ["CVE-2|b"]
    assert m.fixable_open(set(), st, T0) == {"count": 0, "oldest_first_seen": None, "oldest_days": 0}


def test_oldest_days_uses_module_clock(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    _reports(tmp_path, trivy=[("CVE-1", "a")])
    st = tmp_path / ".first_seen.json"
    monkeypatch.setattr(m, "now_dt", lambda: T0)
    m.fixable_open(m.fixable_keys(), st, m.now_dt())
    monkeypatch.setattr(m, "now_dt", lambda: T0 + dt.timedelta(days=9, hours=5))
    assert m.fixable_open(m.fixable_keys(), st, m.now_dt())["oldest_days"] == 9


def test_missing_report_keeps_state(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    st = tmp_path / ".first_seen.json"
    m.fixable_open({"CVE-1|a"}, st, T0)
    assert m.fixable_keys() == {"CVE-1|a"}      # no reports at all
