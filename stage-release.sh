#!/usr/bin/env bash
# Stages the player release, everything tilta-<v>.zip contains, into an empty folder.
#
# package.sh zips what this script stages, and test-install.sh runs the installers out
# of it, so the layout the installers are tested on is the layout players get.
#
# The release carries no Core.jar: that is the game's own file. mod/Core-delta.zip holds
# only the entries that differ from vanilla, and the installers inject them into the
# player's vanilla Core.jar (see make_delta.py).
#
# Usage: bash stage-release.sh <empty or missing folder>
set -euo pipefail
cd "$(dirname "$0")"

DEST="${1:?usage: bash stage-release.sh <folder>}"

# "source destination" pairs. The list is built from the repository, never from a previous
# archive (docs/DEVLOG.ru.md, 2.10.1: a list copied from the last release could not gain a file).
release_files() {
    for f in INSTALL.md README.md install.ps1 install.bat install.command \
             uninstall.ps1 uninstall.bat uninstall.command patch_localization.py tilta.properties; do
        echo "$f $f"
    done
    for f in Core-delta.zip Core-delta.sha256 TiltaConfig.jar tilta-settings.json; do
        echo "dist/$f mod/$f"
    done
    for f in TiltaConfig.bat TiltaConfig.command TiltaConfig.sh; do
        echo "configurator/launchers/$f mod/$f"
    done
    find assets -type f ! -name .DS_Store | sort | while read -r f; do echo "$f $f"; done
}

if [ -e "$DEST" ] && [ -n "$(ls -A "$DEST")" ]; then
    echo "stage-release.sh: $DEST is not empty"
    exit 1
fi
mkdir -p "$DEST"

count=0
while read -r src dst; do
    [ -f "$src" ] || { echo "stage-release.sh: missing release file $src (run build.sh first?)"; exit 1; }
    mkdir -p "$DEST/$(dirname "$dst")"
    cp "$src" "$DEST/$dst"
    count=$((count + 1))
done < <(release_files)

# Files copied out of read-only places would otherwise land in the zip as r--r--r-- and
# could not be overwritten when a player unpacks a new release over the old folder.
chmod -R u+w "$DEST"
chmod +x "$DEST/install.command" "$DEST/uninstall.command" "$DEST/mod/TiltaConfig.command" "$DEST/mod/TiltaConfig.sh"
echo "  staged $count release files in $DEST"
