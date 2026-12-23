#!/bin/sh
set -eu
version=${1:-}
if ! printf '%s\n' "$version" | grep -Eq '^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$' || [ "$(printf %s "$version" | wc -l)" -ne 0 ]; then
  echo "Expected a version like v0.1.0" >&2
  exit 2
fi
mkdir -p dist
name=record-room-$version
git archive --format=zip --prefix="$name/" -o "dist/$name.zip" HEAD
cd dist
unzip -tq "$name.zip"
shasum -a 256 "$name.zip" > "$name.zip.sha256"
shasum -a 256 -c "$name.zip.sha256"
