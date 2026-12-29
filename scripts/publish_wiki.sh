#!/bin/sh
# Makes a clone of the wiki identical to docs/wiki/ and pushes it. Does nothing if it already is.
# Usage: scripts/publish_wiki.sh <folder of the clone>
set -eu
cd "$(dirname "$0")/.."

rsync --archive --delete --exclude .git docs/wiki/ "$1/"
cd "$1"
git add --all
if git diff --cached --quiet; then
  echo "The wiki is already up to date."
  exit 0
fi
git commit --message "Update the wiki from docs/wiki"
git push
