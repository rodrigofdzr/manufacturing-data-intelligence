#!/bin/sh
# Wait about three minutes at most until the API at an address runs a given version, then read the
# sample. An old version can still answer while the new one starts, so a working /health is not enough.
set -eu
address=$1
commit=$2

# Counted in time and not in attempts, because an attempt takes anything from no time to 30 seconds.
deadline=$(($(date +%s) + 180))
seconds_left=180
while [ "$seconds_left" -gt 0 ]; do
  longest_request=$((seconds_left < 30 ? seconds_left : 30))
  if curl --silent --max-time "$longest_request" "$address/health" | grep -q "\"commit\":\"$commit\""; then
    curl --silent --show-error --fail --max-time 30 --output /dev/null \
      "$address/api/v1/analyses/sample/metrics/summary"
    echo "The API runs $commit."
    exit 0
  fi
  sleep 5
  seconds_left=$((deadline - $(date +%s)))
done
echo "The API at $address doesn't run $commit." >&2
exit 1
