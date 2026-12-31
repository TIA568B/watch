#!/usr/bin/env bash
# Read-only check of GitHub security alerts (code scanning, Dependabot, secret scanning)
# for the Watch repos. Prints one line per NEW open alert since the last run, and nothing
# when there is nothing new, so a scheduler only notifies on change. Never changes an alert.
set -uo pipefail
STATE="$(cd "$(dirname "$0")" && pwd)/state/github_alerts_seen.txt"
mkdir -p "$(dirname "$STATE")"; touch "$STATE"
NOW="$(mktemp)"; trap 'rm -f "$NOW"' EXIT
for repo in TIA568B/watch TIA568B/hawatch; do
  gh api "repos/$repo/code-scanning/alerts?state=open&per_page=100" \
    -q '.[] | "code|\(.number)|\(.rule.security_severity_level // .rule.severity)|\(.rule.description)|\(.most_recent_instance.location.path):\(.most_recent_instance.location.start_line)"' 2>/dev/null \
    | sed "s#^#$repo|#" >> "$NOW" || true
  gh api "repos/$repo/dependabot/alerts?state=open&per_page=100" \
    -q '.[] | "dep|\(.number)|\(.security_advisory.severity)|\(.security_advisory.summary)|\(.dependency.package.name)"' 2>/dev/null \
    | sed "s#^#$repo|#" >> "$NOW" || true
  gh api "repos/$repo/secret-scanning/alerts?state=open&per_page=100" \
    -q '.[] | "secret|\(.number)|high|\(.secret_type_display_name)|-"' 2>/dev/null \
    | sed "s#^#$repo|#" >> "$NOW" || true
done
# key = repo|kind|number
# keep only real alert rows (an API error body is printed on stdout too)
grep -E '^TIA568B/[^|]+\|(code|dep|secret)\|' "$NOW" > "$NOW.ok" || true; mv "$NOW.ok" "$NOW"
new="$(awk -F'|' -v st="$STATE" 'FILENAME==st{seen[$1"|"$2"|"$3]=1; next} !(($1"|"$2"|"$3) in seen)' "$STATE" "$NOW")"
cp "$NOW" "$STATE"
[ -z "$new" ] && exit 0
echo "New GitHub security alerts:"
echo "$new" | awk -F'|' '{printf "- %s %s #%s [%s] %s (%s)\n", $1, $2, $3, $4, $5, $6}'
