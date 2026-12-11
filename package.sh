#!/usr/bin/env bash
# Builds the release archives with self-checks.
#
# Added after a near miss: the archive was assembled by hand with a loop over a list of
# files, and for the entry "Core.jar" the check [ -f "Core.jar" ] turned out TRUE,
# because the repository root holds an unrelated file with the same name. That file went
# into the archive instead of the built jar. Only the sha check of the already built
# archive caught it, not the build. Now the paths are explicit and the checks are part of the script.
#
# Since 2.20.0 the release has no Core.jar at all: it is a game file, not a mod file. One release
# for all systems, tilta-<v>.zip, ships the delta (mod/Core-delta.zip + sha256 manifest),
# which the installers merge into the player's vanilla Core.jar. Release contents are
# in stage-release.sh: test-install.sh runs the same layout. There are no more jar sha
# stamps: the player's jar is built on the player's machine, its sha says nothing; every
# delta entry is checked, and the mod version is in the manifest.
#
# Run: bash package.sh 2.20.0 (with the previous release alongside, for the loss check)
set -euo pipefail
cd "$(dirname "$0")"

V="${1:?укажи версию, например: bash package.sh 2.20.0}"
REL="tilta-$V.zip"
SRC="tilta-$V-src.zip"

# Portability (2.14.3): the script runs both here and on a Mac, which has no GNU coreutils.
# sha256sum is not everywhere on a Mac (shasum -a 256 always is), stat -c is
# GNU only (BSD stat uses -f), and BSD sed writes a literal r for \r in a replacement. So
# size goes through wc -c, CRLF through awk, the hash through a wrapper.
sha256() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | cut -d' ' -f1
    else
        shasum -a 256 "$1" | cut -d' ' -f1
    fi
}
fsize() { wc -c < "$1" | tr -d ' '; }

for f in dist/Core.jar dist/Core-delta.zip dist/Core-delta.sha256 dist/TiltaConfig.jar dist/tilta-settings.json; do
    [ -f "$f" ] || { echo "нет $f — сначала bash build.sh"; exit 1; }
done

# A release ships only with FULL verification: in strict mode any skipped
# check (no PIL, no pwsh) is a failure, not a silent "ok".
TILTA_VERIFY_STRICT=1 python3 verify.py >/dev/null || {
    echo "verify.py в строгом режиме не прошёл — запусти TILTA_VERIFY_STRICT=1 python3 verify.py"; exit 1; }

# One version for everything: the README title, the delta manifest (and through verify.py also
# tilta/version.txt in the jar and the configurator's tilta-settings.json).
grep -q "^# Tilta $V " README.md || { echo "README.md не про версию $V"; exit 1; }
grep -qx "version $V" dist/Core-delta.sha256 || { echo "дельта собрана не для версии $V — пересобери build.sh"; exit 1; }

# The previous release is only a guard against LOSING files. Before 2.20.0 it was called
# tilta-<v>-windows.zip, since 2.20.0 tilta-<v>.zip; take the highest version.
# No case inside $(...): bash 3.2 on a Mac cannot parse the pattern's ")" there.
PREV=$(for z in tilta-*.zip; do
           [ -f "$z" ] || continue
           pv=${z#tilta-}; pv=${pv%.zip}; pv=${pv%-windows}
           if [ "$pv" = "$V" ] || [ "${pv%-src}" != "$pv" ]; then continue; fi
           echo "$pv $z"
       done | sort -V -k1,1 | tail -1 | cut -d' ' -f2)
[ -n "$PREV" ] || { echo "не нашёл предыдущий релиз (tilta-*-windows.zip или tilta-*.zip) для сверки состава"; exit 1; }
echo "на потери сверяю с $PREV"

STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
bash stage-release.sh "$STAGE/rel"
rm -f "$REL"
(cd "$STAGE/rel" && zip -q -r "$OLDPWD/$REL" .)

mkdir -p "$STAGE/src"
# "These are sources" marker. Added after the player unpacked src instead of
# the release, saw a source tree there and decided the install had broken and
# "a heap of random files appeared". Both installers recognize this file and refuse
# to work with a clear message instead of a cryptic "Core.jar not found".
# BOM and CRLF: a human reads the file in Notepad on Windows. Without the BOM it shows garbage.
printf '\xef\xbb\xbf' > "$STAGE/src/SOURCE-ARCHIVE-DO-NOT-INSTALL.txt"
awk '{printf "%s\r\n", $0}' >> "$STAGE/src/SOURCE-ARCHIVE-DO-NOT-INSTALL.txt" <<'MARKER'
Это архив С ИСХОДНИКАМИ, ставить из него нечего.

Для установки нужен tilta-<версия>.zip — там установщики, дельта Core.jar,
конфигуратор и спрайты. Здесь только код, тесты, патчер и арт-исходники.
MARKER
cp -r src test artsrc assets config configurator docs "$STAGE/src/"
cp ./*.py ./*.sh install.* uninstall.* tilta.properties vanilla-classes.txt README.md INSTALL.md "$STAGE/src/"
mkdir -p "$STAGE/src/vanilla"
cp vanilla/Core.jar "$STAGE/src/vanilla/"
find "$STAGE/src" -name .DS_Store -delete
chmod -R u+w "$STAGE/src"
rm -f "$SRC"
(cd "$STAGE/src" && zip -q -r "$OLDPWD/$SRC" .)

# --- Checks of the already BUILT archives, not of the sources.
LISTING=$(unzip -Z1 "$REL")
if printf '%s\n' "$LISTING" | grep -q -E '(^|/)Core\.jar$'; then
    echo "в $REL есть Core.jar — это файл игры, релиз его не везёт"; exit 1
fi
# The listing is checked from a variable, not with `unzip | grep -q` in a loop: grep -q
# closes the pipe on the first match, unzip gets SIGPIPE, and with pipefail the
# check would falsely report "file missing from the archive" for a file that is there.
for f in INSTALL.md README.md install.ps1 install.bat install.command uninstall.ps1 uninstall.bat \
         uninstall.command patch_localization.py tilta.properties mod/Core-delta.zip mod/Core-delta.sha256 \
         mod/TiltaConfig.jar mod/tilta-settings.json mod/TiltaConfig.bat mod/TiltaConfig.command mod/TiltaConfig.sh; do
    case $'\n'"$LISTING"$'\n' in
        *$'\n'"$f"$'\n'*) ;;
        *) echo "в архиве нет $f"; exit 1 ;;
    esac
done
CHK="$STAGE/chk"
mkdir -p "$CHK"
unzip -q "$REL" -d "$CHK"
for f in Core-delta.zip Core-delta.sha256 TiltaConfig.jar tilta-settings.json; do
    [ "$(sha256 "$CHK/mod/$f")" = "$(sha256 "dist/$f")" ] || { echo "в архиве ДРУГОЙ mod/$f, не dist/$f"; exit 1; }
done
for f in install.command uninstall.command mod/TiltaConfig.command mod/TiltaConfig.sh; do
    [ -x "$CHK/$f" ] || { echo "в архиве $f без права на запуск"; exit 1; }
done

# Losses are forbidden, additions are welcome and printed. The only
# allowed loss is Core.jar: since 2.20.0 the delta in mod/ replaces it.
ALLOWED_LOSS="Core.jar"
LOST=$(comm -23 <(unzip -Z1 "$PREV" | grep -v '/$' | sort) <(unzip -Z1 "$REL" | grep -v '/$' | sort) \
       | grep -v -x -F "$ALLOWED_LOSS" || true)
[ -z "$LOST" ] || { echo "из архива ПРОПАЛИ файлы, которые были в $PREV:"; echo "$LOST"; exit 1; }
GAINED=$(comm -13 <(unzip -Z1 "$PREV" | grep -v '/$' | sort) <(unzip -Z1 "$REL" | grep -v '/$' | sort))
if [ -n "$GAINED" ]; then
    echo "новые файлы в архиве:"
    echo "$GAINED" | sed 's/^/    /'
fi

# The src archive must match the tree file by file: Cowork unpacks it into
# tilta-source and compares. Everything the build puts alongside (build, dist, testbuild,
# vanilla/libs, the archives themselves) is not part of the tree.
mkdir -p "$STAGE/srcchk"
unzip -q "$SRC" -d "$STAGE/srcchk"
if ! diff -r -q -x build -x dist -x testbuild -x libs -x .DS_Store -x 'tilta-*.zip' . "$STAGE/srcchk" >"$STAGE/srcdiff"; then
    echo "src-архив расходится с деревом:"; cat "$STAGE/srcdiff"; exit 1
fi

echo "ok  $REL  ($(fsize "$REL") байт, Core.jar нет, дельта $(fsize dist/Core-delta.zip) байт)"
echo "ok  $SRC  ($(fsize "$SRC") байт, совпадает с деревом пофайлово)"
echo "ok  mod/ в архиве совпадает с dist/: дельта, манифест $V, конфигуратор"
echo "ok  ни один файл из $PREV не потерян (кроме Core.jar, его заменила дельта)"
echo
echo "Куда что: $REL -> шара и rtr_tilta_mods на маке."
echo "          $SRC -> ТОЛЬКО мак: rtr_tilta_mods/ и распакованным в rtr_tilta_mods/tilta-source/."
echo "          Src на шару не класть. Дерево контейнера временное — без копии на маке релиз теряется."
