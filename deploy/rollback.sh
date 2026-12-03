#!/usr/bin/env bash
# Point the live site back to the previous build (or to a named one).
#
# Usage:  deploy/rollback.sh                 the build before the live one
#         deploy/rollback.sh <release-dir>   a specific folder from releases/
set -euo pipefail

SITE_ROOT="${SITE_ROOT:-/srv/elixir-gr}"
RELEASES_DIR="$SITE_ROOT/releases"
CURRENT_LINK="$SITE_ROOT/current"

if [[ -n "${1:-}" ]]; then
  target="$(cd "$1" && pwd)"
else
  live="$(readlink -f "$CURRENT_LINK")"
  # Release folders are named by date, so name order = age order.
  target="$(ls -1d "$RELEASES_DIR"/*/ | sed 's:/$::' | sort -r | awk -v live="$live" 'found {print; exit} $0 == live {found=1}')"
fi
[[ -d "$target" ]] || { echo "No release to roll back to." >&2; exit 1; }

ln -sfn "$target" "$CURRENT_LINK.new"
mv -Tf "$CURRENT_LINK.new" "$CURRENT_LINK"
echo "Live site now: $target"
echo "Releases (newest first):"; ls -1t "$RELEASES_DIR"
