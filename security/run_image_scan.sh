#!/usr/bin/env bash
# Image scan: trivy on the built prod image (system packages and Python packages inside it).
# Read-only access to the Docker socket, so trivy can read the local image. Exit 0 always; read reports.
#   IMAGE  image to scan (default kidsafe-prod:local)
set -uo pipefail
source "$(dirname "$0")/common.sh"
IMAGE="${IMAGE:-kidsafe-prod:local}"
OUT="$REPORTS/image"; mkdir -p "$OUT"
rm -f "$OUT/trivy-image.json"          # a failed scan must not leave the old report behind
docker run --rm --memory 1g -v /var/run/docker.sock:/var/run/docker.sock:ro -v trivy-cache:/root/.cache \
  "$TRIVY_IMG" image --quiet --scanners vuln --format json -o /dev/stdout "$IMAGE" \
  > "$OUT/trivy-image.json" 2> "$OUT/trivy-image.err"
docker run --rm --memory 1g -v /var/run/docker.sock:/var/run/docker.sock:ro -v trivy-cache:/root/.cache \
  "$TRIVY_IMG" image --quiet --scanners vuln --ignore-unfixed "$IMAGE" > "$OUT/trivy-image-fixable.txt" 2>&1
# Best effort, and before summarize.py so the summary carries the fresh EoL dates.
"$SEC_DIR/run_eol_check.sh" >/dev/null 2>&1 || true
python3 "$SEC_DIR/summarize.py" image >/dev/null
echo "Image reports in $OUT"
