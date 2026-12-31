#!/usr/bin/env python3
"""Rebuild reports/summary.json from scan outputs. Usage: summarize.py [sca|sast|dast|image]
(the named scan gets last_run=now). Counts only: no finding text, no secret values."""
import json, os, sys, datetime as dt
from pathlib import Path

SEC = Path(__file__).resolve().parent
R = Path(os.environ.get("REPORTS") or SEC / "reports")
R.mkdir(exist_ok=True)
zero = lambda: {"critical": 0, "high": 0, "medium": 0, "low": 0}
NORM = {"CRITICAL": "critical", "HIGH": "high", "MEDIUM": "medium", "MODERATE": "medium",
        "LOW": "low", "ERROR": "high", "WARNING": "medium", "INFO": "low"}

def load(p):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return None

def bump(c, sev, n=1):
    k = NORM.get(str(sev).upper())
    if k:
        c[k] += n

def sca():
    c = zero()
    pa = load(R / "sca/pip-audit.json")
    if pa is None or load(R / "sca/trivy-fs.json") is None:   # a missing report = the scan did not run: never "clean"
        bump(c, "HIGH")
    for d in (pa or {}).get("dependencies", []):
        for v in d.get("vulns", []):
            bump(c, "HIGH")  # pip-audit has no severity; count as high (conservative)
    t = load(R / "sca/trivy-fs.json")
    for r in (t or {}).get("Results", []):
        for v in r.get("Vulnerabilities") or []:
            bump(c, v.get("Severity"))
    return c

def sast():
    c = zero()
    s = load(R / "sast/semgrep.json")
    for r in (s or {}).get("results", []):
        bump(c, r["extra"]["severity"])
    b = load(R / "sast/bandit.json")
    for r in (b or {}).get("results", []):
        bump(c, r["issue_severity"])
    g = load(R / "sast/gitleaks.json")
    if g is None:                      # missing or unreadable report = the scan did not run: never "clean"
        bump(c, "HIGH")
    for _ in g or []:
        bump(c, "HIGH")
    t = load(R / "sca/trivy-fs.json")
    for r in (t or {}).get("Results", []):
        for m in r.get("Misconfigurations") or []:
            bump(c, m.get("Severity"))
    return c

def dast():
    c = zero()
    z = load(R / "dast/zap-report.json")
    for site in (z or {}).get("site", []):
        for a in site.get("alerts", []):
            bump(c, {"3": "HIGH", "2": "MEDIUM", "1": "LOW"}.get(str(a.get("riskcode")), ""))
    return c

def image():
    """CVEs in the built prod image: all of them, and the ones with a fix out (`fixable`).
    A missing report counts one high in each, so a scan that did not run never reads "clean"."""
    c, fix = zero(), zero()
    t = load(R / "image/trivy-image.json")
    if t is None:
        bump(c, "HIGH")
        bump(fix, "HIGH")
    for r in (t or {}).get("Results", []):
        for v in r.get("Vulnerabilities") or []:
            bump(c, v.get("Severity"))
            if v.get("FixedVersion"):
                bump(fix, v.get("Severity"))
    c["fixable"] = fix
    return c

def eol():
    """Parts of the prod image past end of life or ending within a year, from reports/eol/eol.json.
    days_left is recomputed from the date, so it is right even when the file is old. Missing file = None."""
    rows = load(R / "eol/eol.json")
    if rows is None:
        return None
    today = now_dt().date()
    items = []
    for r in rows:
        d = (dt.date.fromisoformat(r["eol"]) - today).days if r.get("eol") else None
        items.append({**r, "days_left": d})
    days = [i["days_left"] for i in items if i["days_left"] is not None]
    return {"past": sum(d < 0 for d in days), "within_365": sum(0 <= d <= 365 for d in days), "items": items}

def next_dast():
    now = now_dt()
    n = now.replace(hour=0, minute=1, second=0, microsecond=0)
    if n <= now:
        n += dt.timedelta(days=1)
    return n.isoformat()

def now_dt():
    return dt.datetime.now().astimezone()

def fixable_keys():
    """'<CVE id>|<package>' for every finding with a fix: trivy FixedVersion, pip-audit fix_versions."""
    keys = set()
    for f in ("sca/pip-audit.json", "sca/trivy-fs.json", "image/trivy-image.json"):
        if load(R / f) is None:        # scan did not run: keep every known key, so a gap never resets dates
            keys |= set(load(R / ".first_seen.json") or {})
            break
    for d in (load(R / "sca/pip-audit.json") or {}).get("dependencies", []):
        for v in d.get("vulns", []):
            if v.get("fix_versions"):
                keys.add(f"{v.get('id')}|{d.get('name')}")
    for f in ("sca/trivy-fs.json", "image/trivy-image.json"):
        for r in (load(R / f) or {}).get("Results", []):
            for v in r.get("Vulnerabilities") or []:
                if v.get("FixedVersion"):
                    keys.add(f"{v.get('VulnerabilityID')}|{v.get('PkgName')}")
    return keys

def fixable_open(keys, state_file, now):
    """Keep first-seen times in state_file (new key = now, fixed key dropped); return the summary block."""
    old = load(state_file) or {}
    seen = {k: old.get(k) or now.isoformat(timespec="seconds") for k in sorted(keys)}
    Path(state_file).write_text(json.dumps(seen, indent=2))
    oldest = min(seen.values(), default=None, key=lambda t: dt.datetime.fromisoformat(t))
    days = (now - dt.datetime.fromisoformat(oldest)).days if oldest else 0
    return {"count": len(seen), "oldest_first_seen": oldest, "oldest_days": days}

def main():
    lr_file = R / ".last_run.json"
    last = load(lr_file) or {"sca": None, "sast": None, "dast": None}
    last.setdefault("image", None)
    now_t = now_dt()
    now = now_t.isoformat(timespec="seconds")
    if len(sys.argv) > 1 and sys.argv[1] in last:
        last[sys.argv[1]] = now
    lr_file.write_text(json.dumps(last))
    vf = SEC / "verdict.txt"
    summary = {
        "updated_at": now,
        "trust_verdict": vf.read_text().strip() if vf.exists() else "unassessed",
        "counts": {"sca": sca(), "sast": sast(), "dast": dast(), "image": image()},
        "last_run": last,
        "next_dast_run": next_dast(),
        "fixable_open": fixable_open(fixable_keys(), R / ".first_seen.json", now_t),
        "eol": eol(),
    }
    prev = load(R / "summary.json") or {}
    if "upstream_sync" in prev:          # owned by upstream_sync.sh; keep it across rescans
        summary["upstream_sync"] = prev["upstream_sync"]
    (R / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
