#!/usr/bin/env bash
# Build the site from the git checkout and publish it.
#
# Every build goes into its own folder under releases/; the web server serves
# the "current" symlink, which is switched only after a successful build, so a
# failed build never breaks the live site. The last $KEEP builds are kept for
# rollback (see rollback.sh).
#
# Usage:  deploy/build.sh            pull the latest content, build, publish
#         deploy/build.sh --no-pull  build what is checked out now
set -euo pipefail

SITE_ROOT="${SITE_ROOT:-/srv/elixir-gr}"
REPO_DIR="${REPO_DIR:-$SITE_ROOT/repo}"
RELEASES_DIR="$SITE_ROOT/releases"
CURRENT_LINK="$SITE_ROOT/current"
BASE_URL="${BASE_URL:-https://elixir-greece.org/}"
KEEP="${KEEP:-5}"

cd "$REPO_DIR"
if [[ "${1:-}" != "--no-pull" ]]; then
  git pull --ff-only
fi

release="$RELEASES_DIR/$(date +%Y%m%d-%H%M%S)-$(git rev-parse --short HEAD)"
mkdir -p "$RELEASES_DIR"
hugo --gc --minify --baseURL "$BASE_URL" --destination "$release"

# Switch the live site in one step.
ln -sfn "$release" "$CURRENT_LINK.new"
mv -Tf "$CURRENT_LINK.new" "$CURRENT_LINK"
echo "Published: $release"

# Remove old builds, keeping the newest $KEEP.
ls -1dt "$RELEASES_DIR"/*/ | tail -n +"$((KEEP + 1))" | xargs -r rm -rf
