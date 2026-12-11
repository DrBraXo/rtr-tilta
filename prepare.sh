#!/usr/bin/env bash
# Rebuilds the game classes Tilta changes from YOUR copy of the game, then applies the mod.
#
# The public repository holds only the mod's own code. The game classes the mod edits
# (vanilla-classes.txt) are decompiled here from your vanilla Core.jar with CFR 0.152 and
# patched by patch.py, which records every edit of the mod. After that ./build.sh builds the
# mod as usual. Decompiled code stays on your machine: .gitignore keeps it out of git.
#
# Usage: bash prepare.sh <vanilla Core.jar of Rise to Ruins Update 2d> <cfr-0.152.jar>
#   With Tilta installed, the game's Core.jar is the modded one: use Core.jar.vanilla from
#   the game folder instead. CFR 0.152: https://github.com/leibnitz27/cfr/releases/tag/0.152
#   The patch anchors are written against exactly that CFR version.
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$PWD"
CORE="${1:?usage: bash prepare.sh <vanilla Core.jar> <cfr-0.152.jar>}"
CFR="${2:?usage: bash prepare.sh <vanilla Core.jar> <cfr-0.152.jar>}"
VANILLA_SHA=0bb76be34562134a7bfdb3beb3d8ccb24cf6feb5d322802e4b9027e430b7ba16

sha256() {
    if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1
}
[ "$(sha256 "$CORE")" = "$VANILLA_SHA" ] || {
    echo "ERROR: $CORE is not the vanilla Core.jar of Update 2d."
    echo "With Tilta installed, pass Core.jar.vanilla from the game folder."
    exit 1
}
# CFR prints its version to stderr.
CFR_VERSION=$(java -jar "$CFR" --version 2>&1 || true)
case "$CFR_VERSION" in
    *"CFR 0.152"*) ;;
    *)
        echo "ERROR: $CFR is not CFR 0.152; the patch anchors match that version's output only."
        exit 1
        ;;
esac

mkdir -p vanilla
[ "$(cd "$(dirname "$CORE")" && pwd)/$(basename "$CORE")" = "$ROOT/vanilla/Core.jar" ] || cp "$CORE" vanilla/Core.jar
rm -rf vanilla/libs
mkdir -p vanilla/libs
(cd vanilla/libs && unzip -o -q ../Core.jar '*.jar')
EXTRA="$ROOT/vanilla/Core.jar$(for j in "$ROOT"/vanilla/libs/*.jar; do printf ':%s' "$j"; done)"

W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
mkdir -p "$W/classes" "$W/cfr"
while read -r f; do
    (cd "$W/classes" && unzip -q -o "$ROOT/vanilla/Core.jar" "${f%.java}.class")
done < vanilla-classes.txt
java -jar "$CFR" --extraclasspath "$EXTRA" --outputdir "$W/cfr" \
    $(sed "s|^|$W/classes/|;s/\.java$/.class/" vanilla-classes.txt) > "$W/cfr.log" 2>&1

n=0
while read -r f; do
    [ -f "$W/cfr/$f" ] || { echo "ERROR: CFR did not produce $f"; tail -5 "$W/cfr.log"; exit 1; }
    mkdir -p "src/$(dirname "$f")"
    cp "$W/cfr/$f" "src/$f"
    n=$((n + 1))
done < vanilla-classes.txt

python3 patch.py

# Donor sprites: some of the mod's art is drawn over vanilla sprites (make_sprites.py),
# and verify.py checks the road camp against the vanilla ballista. They come from the game
# folder next to the given Core.jar; without it the art tools and that check are skipped.
GAME_SPRITES="$(dirname "$CORE")/res/maps/base"
if [ -d "$GAME_SPRITES" ]; then
    mkdir -p artsrc/vanilla
    for s in ballistaTower.png essenceAltar.png housing.png housingUpgrade2Standard.png wayMakerShack.png; do
        [ -f "$GAME_SPRITES/$s" ] && cp "$GAME_SPRITES/$s" artsrc/vanilla/
    done
else
    echo "note: no game folder next to $CORE, donor sprites not copied (art tools need them, the build does not)"
fi
echo "ok: $n game classes decompiled with CFR 0.152 and patched; now run ./build.sh"
