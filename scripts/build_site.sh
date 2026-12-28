#!/bin/sh
# Puts the page and the saved sample results together in _site, for local use and for publishing.
set -eu

cd "$(dirname "$0")/.."
rm -rf _site
mkdir -p _site/sample
cp -R web/. _site/
cp output/results.json output/snapshot.json _site/sample/
