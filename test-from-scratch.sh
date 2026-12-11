#!/usr/bin/env bash
# Build from scratch: fresh CFR over the vanilla Core.jar -> patch.py -> javac (2.14.3, tightened in 2.20.2).
#
# Why. The source of truth is src/, and patch.py is idempotent on it: all markers are already
# in place, everything is skipped. Exactly because of that the patcher could drift from src for years
# and nobody would notice. This test takes ALL vanilla files from src, replaces them with fresh
# CFR output, runs patch.py and requires:
#   - the result matches src BYTE FOR BYTE, file by file. Since 2.20.2 the mod sources are
#     public without the game's decompiled code, and the player builds src exactly this way (prepare.sh);
#     any mismatch means the public build yields a different mod than ours;
#   - everything compiles, and a second patcher run changes nothing;
#   - vanilla-classes.txt (the list for prepare.sh) equals the set of vanilla files in src.
#
# Before 2.20.2 seven files of the first version were decompiled by Fernflower and taken from src
# as is; in 2.20.2 their patch.py entries were rewritten for CFR - docs/DEVLOG.ru.md,
# «Исходники публичные: всё через CFR (2.20.2)». CFR is called with the game's nested jars on the
# classpath (vanilla/libs, as in build.sh): without them it adds extra casts and the
# «Could not load the following classes» header, and the text diverges.
#
# CFR: /root/tools/cfr.jar or the path in TILTA_CFR. No CFR - the test is skipped
# with an explicit "skip", not "ok".
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$PWD"
CFR="${TILTA_CFR:-/root/tools/cfr.jar}"
if [ ! -f "$CFR" ]; then
    echo "  skip сборка с нуля: нет CFR ($CFR), укажи TILTA_CFR"
    exit 0
fi

W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
cp -r src patch.py "$W/"
mkdir -p "$W/classes" "$W/cfr"

if [ ! -d vanilla/libs ]; then
    mkdir -p vanilla/libs
    (cd vanilla/libs && unzip -o -q ../Core.jar '*.jar')
fi
EXTRA="$ROOT/vanilla/Core.jar$(for j in "$ROOT"/vanilla/libs/*.jar; do printf ':%s' "$j"; done)"

# Vanilla files in src = those with a class of the same name in Core.jar.
unzip -Z1 vanilla/Core.jar | grep '\.class$' | grep -v '\$' | sed 's/\.class$/.java/' | sort > "$W/vanilla.txt"
(cd src && find . -name '*.java' | sed 's|^\./||' | sort) > "$W/src.txt"
comm -12 "$W/vanilla.txt" "$W/src.txt" > "$W/derived.txt"
N=$(wc -l < "$W/derived.txt" | tr -d ' ')
[ "$N" -gt 30 ] || { echo "  FAIL сборка с нуля: ванильных файлов всего $N — список сломан"; exit 1; }
if ! sort vanilla-classes.txt | cmp -s - "$W/derived.txt"; then
    echo "  FAIL vanilla-classes.txt не совпадает с ванильными файлами в src (prepare.sh соберёт не то):"
    sort vanilla-classes.txt | diff - "$W/derived.txt" | head -10
    exit 1
fi

while read -r f; do
    (cd "$W/classes" && unzip -q -o "$ROOT/vanilla/Core.jar" "${f%.java}.class")
done < "$W/derived.txt"
java -jar "$CFR" --extraclasspath "$EXTRA" --outputdir "$W/cfr" \
     $(sed "s|^|$W/classes/|;s/\.java$/.class/" "$W/derived.txt") >/dev/null 2>&1
while read -r f; do
    [ -f "$W/cfr/$f" ] || { echo "  FAIL CFR не выдал $f"; exit 1; }
    cp "$W/cfr/$f" "$W/src/$f"
done < "$W/derived.txt"

(cd "$W" && python3 patch.py > patch.log 2>&1) || {
    echo "  FAIL patch.py на свежем декомпиляте:"; tail -6 "$W/patch.log"; exit 1; }

# Fresh CFR + patch.py must yield exactly src: that is what the player will build.
bad=0
while read -r f; do
    if ! cmp -s "$W/src/$f" "src/$f"; then
        bad=$((bad + 1))
        [ "$bad" -le 5 ] && { echo "  FAIL свежий CFR + patch.py != src: $f"; diff "$W/src/$f" "src/$f" | head -6; }
    fi
done < "$W/derived.txt"
[ "$bad" -eq 0 ] || { echo "  FAIL сборка с нуля: $bad файлов из $N расходятся с src"; exit 1; }

mkdir -p "$W/build"
if ! javac --release 8 -nowarn -proc:none -encoding UTF-8 -cp "$EXTRA" -d "$W/build" \
        $(cd "$W" && find src -name '*.java' | sed "s|^|$W/|") > "$W/javac.log" 2>&1; then
    echo "  FAIL javac на свежем декомпиляте:"; grep error "$W/javac.log" | head -10; exit 1
fi

# A run over the already patched src must be empty: otherwise the patcher edits src
# on every build, and the "source of truth" drifts.
cp -r src "$W/src2"
(cd "$W" && rm -rf src && mv src2 src && python3 patch.py > patch2.log 2>&1)
if grep -q "^  + " "$W/patch2.log"; then
    echo "  FAIL patch.py меняет уже пропатченный src:"; grep "^  + " "$W/patch2.log" | head; exit 1
fi
echo "  ok   сборка с нуля: $N файлов свежего CFR + patch.py = src байт в байт, компилируются; на src патчер пуст"
