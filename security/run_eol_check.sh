#!/usr/bin/env bash
# End-of-life check: Python and Debian versions inside the prod image against endoflife.date.
# Writes reports/eol/eol.json. If the image or the network is unavailable, the old file is kept.
# Exit 0 always; read reports.
#   IMAGE  image to read (default kidsafe-prod:local)
set -uo pipefail
source "$(dirname "$0")/common.sh"
IMAGE="${IMAGE:-kidsafe-prod:local}"
OUT="$REPORTS/eol"; mkdir -p "$OUT"
PYV="$(docker run --rm --memory 256m --entrypoint python "$IMAGE" -c 'import platform; print(platform.python_version())' 2>/dev/null)" \
  || { echo "EoL check skipped: image unavailable"; exit 0; }
DEBV="$(docker run --rm --memory 256m --entrypoint sh "$IMAGE" -c '. /etc/os-release; echo "$VERSION_ID"' 2>/dev/null)" \
  || { echo "EoL check skipped: image unavailable"; exit 0; }
PYJ="$(curl -fsS --max-time 15 https://endoflife.date/api/python.json)" \
  && DEBJ="$(curl -fsS --max-time 15 https://endoflife.date/api/debian.json)" \
  || { echo "EoL check skipped: network unavailable"; exit 0; }
PYV="$PYV" DEBV="$DEBV" PYJ="$PYJ" DEBJ="$DEBJ" OUT="$OUT" python3 - <<'PY' || echo "EoL check skipped: unreadable data"
import json, os, datetime as dt
today = dt.date.today()
def item(name, ver, data, cycle):
    row = next((r for r in json.loads(data) if str(r.get("cycle")) == cycle), None)
    eol = row.get("eol") if row else None
    eol = eol if isinstance(eol, str) else None      # false = no EoL date announced
    days = (dt.date.fromisoformat(eol) - today).days if eol else None
    return {"name": name, "version": ver, "eol": eol, "days_left": days, "source": "endoflife.date"}
py, deb = os.environ["PYV"].strip(), os.environ["DEBV"].strip()
items = [item("python", py, os.environ["PYJ"], ".".join(py.split(".")[:2])),
         item("debian", deb, os.environ["DEBJ"], deb)]
tmp = os.environ["OUT"] + "/eol.json.tmp"
open(tmp, "w").write(json.dumps(items, indent=2))
os.replace(tmp, os.environ["OUT"] + "/eol.json")
PY
echo "EoL report in $OUT"
