#!/bin/sh
# Wait up to three minutes until the API at an address runs a given version, then read the sample.
# An old version can still answer while the new one starts, so a working /health is not enough.
set -eu
address=$1
commit=$2

for _ in $(seq 36); do
  if curl --silent --max-time 30 "$address/health" | grep -q "\"commit\":\"$commit\""; then
    curl --silent --show-error --fail --max-time 30 --output /dev/null \
      "$address/api/v1/analyses/sample/metrics/summary"
    echo "The API runs $commit."
    exit 0
  fi
  sleep 5
done
echo "The API at $address doesn't run $commit." >&2
exit 1
