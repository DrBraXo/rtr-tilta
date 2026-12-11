#!/bin/sh
# Tilta installer (macOS and Linux, Steam).
# Builds the player's Core.jar from THEIR OWN vanilla Core.jar and the mod delta (mod/Core-delta.zip):
# the game's Core.jar itself is no longer shipped in the release. Vanilla is kept alongside as Core.jar.vanilla.
# Run: double-click, or ./install.command [--force] ["/path/to/Rise to Ruins"]
#   --force - install even onto a Core.jar whose checksum does not match Update 2d.
# Messages are in English: the installer is run by players from Nexus and GitHub.
set -eu

# The vanilla Core.jar Update 2d - the base the delta is built for.
VANILLA_SHA=0bb76be34562134a7bfdb3beb3d8ccb24cf6feb5d322802e4b9027e430b7ba16

HERE=$(cd "$(dirname "$0")" && pwd)
MOD="$HERE/mod"
DELTA="$MOD/Core-delta.zip"
MANIFEST="$MOD/Core-delta.sha256"

FORCE=0
GAME=""
for arg in "$@"; do
    case "$arg" in
        --force) FORCE=1 ;;
        *) GAME="$arg" ;;
    esac
done

die() {
    echo
    echo "ERROR: $1"
    shift
    for line in "$@"; do echo "$line"; done
    exit 1
}

echo "Tilta installer (macOS / Linux)"

# Wrong archive? Say so plainly: "file missing" gives no hint that the src archive was unpacked.
if [ -f "$HERE/SOURCE-ARCHIVE-DO-NOT-INSTALL.txt" ]; then
    die "This is the SOURCE archive - there is nothing to install here." \
        "Unpack tilta-<version>.zip instead. Nothing has been changed."
fi

# The temp folder and a half-built jar are removed on any exit.
WORK=$(mktemp -d "${TMPDIR:-/tmp}/tilta-install.XXXXXX")
TMPJAR=""
trap 'rm -rf "$WORK"; if [ -n "$TMPJAR" ]; then rm -f "$TMPJAR"; fi' EXIT
trap 'exit 130' INT TERM

# --- What to build the jar with: zip+unzip if present, otherwise python3 (zipfile).
# A Mac always has zip, unzip and shasum; on Linux zip is sometimes not installed.
if command -v sha256sum >/dev/null 2>&1; then
    SHA256="sha256sum"
elif command -v shasum >/dev/null 2>&1; then
    SHA256="shasum -a 256"
else
    SHA256=""
fi
if command -v zip >/dev/null 2>&1 && command -v unzip >/dev/null 2>&1 && [ -n "$SHA256" ]; then
    JARTOOL=zip
elif command -v python3 >/dev/null 2>&1; then
    JARTOOL=python3
else
    die "This installer needs either zip, unzip and sha256sum (or shasum), or python3." \
        "Install one of them (for example: sudo apt install zip unzip) and run it again." \
        "Nothing has been changed."
fi

sha256_file() {
    if [ -n "$SHA256" ]; then
        $SHA256 "$1" | cut -d' ' -f1
    else
        python3 -c 'import hashlib, sys; print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())' "$1"
    fi
}

# Hashes of all files in a folder as "sha  path" lines, sorted by path: same as in the manifest.
hash_tree() {
    (cd "$1" && find . -type f -exec $SHA256 {} +) | sed 's|^\([0-9a-f]*\) [ *]\./|\1  |' | LC_ALL=C sort -k 2,2
}

# Fallback without zip: the same work done with zipfile. Written to the temp folder and
# called with a subcommand: check (archive against the manifest), inject (base + delta).
cat > "$WORK/delta.py" <<'PY'
import hashlib
import re
import sys
import zipfile

ENTRY = re.compile(r"^([0-9a-f]{64})  (\S+)$")


def manifest(path):
    with open(path, encoding="ascii") as stream:
        return [m.groups()[::-1] for m in map(ENTRY.match, stream.read().splitlines()) if m]


def check(zip_path, manifest_path, mode, base=None):
    entries = manifest(manifest_path)
    bad = []
    with zipfile.ZipFile(zip_path) as archive:
        names = set(archive.namelist())
        for name, sha in entries:
            if name not in names:
                bad.append("missing " + name)
            elif hashlib.sha256(archive.read(name)).hexdigest() != sha:
                bad.append("checksum " + name)
        if mode == "exact":
            bad += ["unexpected " + n for n in sorted(names - {n for n, _ in entries})]
        if base:
            with zipfile.ZipFile(base) as vanilla:
                want = sorted(set(vanilla.namelist()) | {n for n, _ in entries})
            if sorted(archive.namelist()) != want:
                bad.append("entries are not exactly the base plus the delta")
            broken = archive.testzip()
            if broken:
                bad.append("unreadable " + broken)
    for line in bad[:10]:
        print("    " + line)
    return not bad


def inject(base, delta, out):
    with zipfile.ZipFile(delta) as patch, zipfile.ZipFile(base) as vanilla, zipfile.ZipFile(out, "w") as jar:
        replaced = set(patch.namelist())
        for info in vanilla.infolist():
            if info.filename not in replaced:
                jar.writestr(info, vanilla.read(info))
        for info in patch.infolist():
            jar.writestr(info, patch.read(info))


command = sys.argv[1]
if command == "check":
    sys.exit(0 if check(sys.argv[2], sys.argv[3], sys.argv[4], *sys.argv[5:6]) else 1)
if command == "inject":
    inject(sys.argv[2], sys.argv[3], sys.argv[4])
PY

# --- Delta manifest: mod version, base, and the sha256 of every entry.
for f in "$DELTA" "$MANIFEST"; do
    [ -f "$f" ] || die "mod/$(basename "$f") is missing next to this installer." \
        "Unpack the whole tilta-<version>.zip and run the installer from there. Nothing has been changed."
done
tr -d '\r' < "$MANIFEST" > "$WORK/manifest"
MOD_VERSION=$(sed -n 's/^version \([^ ]*\)$/\1/p' "$WORK/manifest")
BASE_SHA=$(sed -n 's/^base \([0-9a-f]\{64\}\)$/\1/p' "$WORK/manifest")
grep -E '^[0-9a-f]{64}  [^ ]+$' "$WORK/manifest" | LC_ALL=C sort -k 2,2 > "$WORK/entries" || true
BROKEN=$(grep -v -E '^(#.*|version [^ ]+|base [0-9a-f]{64}|[0-9a-f]{64}  [^ ]+)$' "$WORK/manifest" || true)
if [ -z "$MOD_VERSION" ] || [ -z "$BASE_SHA" ] || [ ! -s "$WORK/entries" ] || [ -n "$BROKEN" ]; then
    die "mod/Core-delta.sha256 is damaged." "Download the release again. Nothing has been changed."
fi
grep -v '/$' "$WORK/entries" > "$WORK/files.sha" || true
sed -n 's|^[0-9a-f]\{64\}  \(.*/\)$|\1|p' "$WORK/entries" > "$WORK/dirs"
echo "  Tilta $MOD_VERSION, $(wc -l < "$WORK/entries" | tr -d ' ') Core.jar entries in the delta"

# The delta is built against vanilla Update 2d; the installer knows the same vanilla.
if [ "$BASE_SHA" != "$VANILLA_SHA" ]; then
    die "mod/Core-delta.sha256 is for a different game build than this installer expects." \
        "Download the release again. Nothing has been changed."
fi

# The setting descriptions for the configurator must come from the same mod version as the jar:
# otherwise the configurator shows foreign keys and warns by itself that the versions differ.
SETTINGS_VERSION=$(sed -n 's/.*"modVersion": *"\([^"]*\)".*/\1/p' "$MOD/tilta-settings.json" 2>/dev/null | head -1)
if [ -f "$MOD/tilta-settings.json" ] && [ "$SETTINGS_VERSION" != "$MOD_VERSION" ]; then
    die "mod/tilta-settings.json is from Tilta ${SETTINGS_VERSION:-?}, the delta from Tilta $MOD_VERSION." \
        "Files from two releases are mixed: unpack tilta-$MOD_VERSION.zip into an empty folder. Nothing has been changed."
fi

# Single source of the sprite sheet list: both the preflight check of archive
# completeness and the copying use it. Two lists would inevitably drift apart.
tilta_sprite_names() {
    # no `local`: POSIX does not have it, and the shebang here is /bin/sh. Command
    # substitution runs in a subshell anyway, so variables do not leak out.
    objs=""
    for t in supportBeacon corpseReclaimer soulAnchor; do
        objs="$objs $t ${t}Upgrade1 ${t}Upgrade2 ${t}Upgrade3Fire ${t}Upgrade3Ice"
        if [ "$t" = "corpseReclaimer" ]; then
            objs="$objs ${t}Upgrade3Poison"
        else
            objs="$objs ${t}Upgrade3Lightning"
        fi
    done
    # Soul Lantern: three stages, no branches. Sheets are 112x896 - the building is 7x7 tiles.
    objs="$objs soulLantern soulLanternUpgrade1 soulLanternUpgrade2"
    objs="$objs roadCamp"  # TILTA-PATCH-21: no stages
    objs="$objs foremanPost"  # TILTA-PATCH-29: foreman post
    objs="$objs waterCatapult waterCatapultUpgrade1 waterCatapultUpgrade2 waterCatapultUpgrade3Ice"  # TILTA-PATCH-43: water catapult
    echo "$objs"
}

# The configurator and its launchers go into the game folder next to RtR.bat / RtR.command / RtR.sh.
# One list for both the preflight check and the copying, as with the sprites.
tilta_configurator_files() {
    echo "TiltaConfig.jar tilta-settings.json TiltaConfig.bat TiltaConfig.command TiltaConfig.sh"
}

# --- TILTA-PATCH-22: archive completeness is checked BEFORE anything is touched.
#
# In 2.10.0 six sprite layers of the road camp were missing from the archive. Copying
# was under [ -f "$src" ], i.e. the installer silently did nothing, the jar
# was installed anyway, and it crashed for the player when picking the building in the menu:
# "Resource not found: res/maps/base/roadCamp.png". The check belongs here, before
# the jar is replaced: after that, reporting the error is too late, the game is already broken.
missing=""
for f in $(tilta_configurator_files); do
    [ -f "$MOD/$f" ] || missing="$missing mod/$f"
done
if [ -d "$HERE/assets/res/maps" ]; then
    for layer in base collision data particle shadow; do
        for obj in $(tilta_sprite_names); do
            [ -f "$HERE/assets/res/maps/$layer/$obj.png" ] || \
                missing="$missing res/maps/$layer/$obj.png"
        done
    done
    for obj in supportBeacon corpseReclaimer soulAnchor soulLantern roadCamp foremanPost waterCatapult; do
        [ -f "$HERE/assets/res/GUI/gameState/images/$obj.png" ] || \
            missing="$missing res/GUI/gameState/images/$obj.png"
    done
    # TILTA-PATCH-43: water catapult head sheets, next to the vanilla towers.png
    for obj in waterCatapult waterCatapultIce; do
        [ -f "$HERE/assets/res/towers/$obj.png" ] || \
            missing="$missing res/towers/$obj.png"
    done
fi
if [ -n "$missing" ]; then
    echo
    echo "ERROR: this archive is incomplete, these files are missing:"
    for m in $missing; do echo "    $m"; done
    echo
    echo "The game would crash with \"Resource not found\" when you select the building"
    echo "in the build menu. Nothing has been changed - your game is untouched."
    echo "Download the release again."
    exit 1
fi

# The delta is also checked against the manifest before the game is touched: a broken archive
# must not even reach the jar build. Exactly what was checked goes into it.
DELTA_OK=1
if [ "$JARTOOL" = zip ]; then
    mkdir "$WORK/delta"
    if ! unzip -q "$DELTA" -d "$WORK/delta" \
        || ! hash_tree "$WORK/delta" | cmp -s "$WORK/files.sha" - \
        || ! unzip -Z1 "$DELTA" | grep '/$' | LC_ALL=C sort | cmp -s "$WORK/dirs" -; then
        DELTA_OK=0
    fi
elif ! python3 "$WORK/delta.py" check "$DELTA" "$WORK/manifest" exact; then
    DELTA_OK=0
fi
if [ "$DELTA_OK" != 1 ]; then
    die "mod/Core-delta.zip does not match mod/Core-delta.sha256 - the download is damaged." \
        "Download the release again. Nothing has been changed."
fi

# --- Game folder.
if [ -z "$GAME" ]; then
    for candidate in \
        "$HOME/Library/Application Support/Steam/steamapps/common/Rise to Ruins" \
        "$HOME/.steam/steam/steamapps/common/Rise to Ruins" \
        "$HOME/.local/share/Steam/steamapps/common/Rise to Ruins"; do
        if [ -f "$candidate/Core.jar" ]; then
            GAME="$candidate"
            break
        fi
    done
fi
if [ -z "$GAME" ] || [ ! -f "$GAME/Core.jar" ]; then
    die "Could not find Core.jar of Rise to Ruins${GAME:+ in $GAME}." \
        "Pass the game folder as an argument:" \
        "  ./install.command \"/path/to/Rise to Ruins\""
fi
GAME=$(cd "$GAME" && pwd)
echo "  game folder: $GAME"
if [ ! -w "$GAME" ]; then
    die "Cannot write to the game folder: $GAME" \
        "Check that you own the folder and run the installer again. Nothing has been changed."
fi

BACKUP="$GAME/Core.jar.vanilla"

jar_has_tilta() {
    if command -v unzip >/dev/null 2>&1; then
        unzip -l "$1" 'rtr/tilta/Tilta.class' >/dev/null 2>&1
    else
        python3 -c 'import sys, zipfile; sys.exit("rtr/tilta/Tilta.class" not in zipfile.ZipFile(sys.argv[1]).namelist())' "$1" 2>/dev/null
    fi
}

# --- Base: vanilla Core.jar Update 2d. Core.jar itself if it is vanilla; otherwise the backup,
# if that is vanilla and Core.jar holds Tilta (reinstall over the mod); otherwise stop.
# A foreign Core.jar next to a live backup is a Steam update or another mod: building 2d from the backup
# would silently overwrite it with no copy.
CORE_SHA=$(sha256_file "$GAME/Core.jar")
BACKUP_SHA=""
if [ -f "$BACKUP" ]; then BACKUP_SHA=$(sha256_file "$BACKUP"); fi
CORE_HAS_TILTA=0
if jar_has_tilta "$GAME/Core.jar"; then CORE_HAS_TILTA=1; fi

if [ "$CORE_SHA" = "$VANILLA_SHA" ]; then
    BASE="$GAME/Core.jar"
    echo "  Core.jar is vanilla Update 2d"
elif [ "$BACKUP_SHA" = "$VANILLA_SHA" ] && [ "$CORE_HAS_TILTA" = 1 ]; then
    BASE="$BACKUP"
    echo "  Core.jar is not vanilla, building from the vanilla backup Core.jar.vanilla"
elif [ "$CORE_HAS_TILTA" = 1 ] && [ -z "$BACKUP_SHA" ]; then
    die "The installed Core.jar already contains Tilta but there is no vanilla backup." \
        "Verify the game files in Steam (Properties -> Installed Files -> Verify integrity)" \
        "and run this installer again. Nothing has been changed."
elif [ "$FORCE" != 1 ]; then
    echo "  Core.jar sha256:          $CORE_SHA"
    if [ -n "$BACKUP_SHA" ]; then echo "  Core.jar.vanilla sha256:  $BACKUP_SHA"; fi
    echo "  expected (Update 2d):     $VANILLA_SHA"
    die "This is not the game build Tilta is made for (Rise to Ruins Update 2d)." \
        "Nothing has been changed. Verify the game files in Steam (Properties ->" \
        "Installed Files -> Verify integrity) and run the installer again, or re-run" \
        "with --force to install onto this build anyway, at your own risk:" \
        "  ./install.command --force"
elif [ "$CORE_HAS_TILTA" = 0 ]; then
    BASE="$GAME/Core.jar"
    echo "  --force given, building on this Core.jar of an unknown build"
    if [ "$BACKUP_SHA" = "$VANILLA_SHA" ]; then
        echo "  note: Core.jar.vanilla already holds Update 2d, so this Core.jar is not backed up;"
        echo "  uninstall will restore Update 2d, not this build"
    fi
else
    BASE="$BACKUP"
    echo "  --force given, building on Core.jar.vanilla of an unknown build"
fi

# --- Build into a temp file next to Core.jar, check every delta entry against the
# manifest and the integrity of the whole jar, and only then back up and swap atomically
# (mv within the same folder). On any mismatch the temp file is deleted, the game folder is untouched.
# Integrity, because a tool can also damage entries the delta did not
# touch: .NET in Update mode did exactly that to this very jar (see install.ps1).
verify_jar() {  # $1 - the built jar, $2 - the base
    if [ "$JARTOOL" = zip ]; then
        rm -rf "$WORK/check"
        mkdir "$WORK/check"
        # entry names have no spaces or wildcards - verify.py enforces this
        unzip -q -o "$1" $(cut -c67- "$WORK/files.sha") -d "$WORK/check" >/dev/null 2>&1 || return 1
        hash_tree "$WORK/check" | cmp -s "$WORK/files.sha" - || return 1
        unzip -Z1 "$1" | grep '/$' | LC_ALL=C sort > "$WORK/jar.dirs" || true
        [ -z "$(LC_ALL=C comm -23 "$WORK/dirs" "$WORK/jar.dirs")" ] || return 1
        unzip -tqq "$1" >/dev/null 2>&1 || return 1
        { unzip -Z1 "$2"; cut -c67- "$WORK/entries"; } | LC_ALL=C sort -u > "$WORK/want.names"
        unzip -Z1 "$1" | LC_ALL=C sort | cmp -s "$WORK/want.names" -
    else
        python3 "$WORK/delta.py" check "$1" "$WORK/manifest" subset "$2"
    fi
}

TMPJAR="$GAME/Core.jar.tilta-new"
rm -f "$TMPJAR"
cp "$BASE" "$TMPJAR"
if [ "$JARTOOL" = zip ]; then
    (cd "$WORK/delta" && zip -q -r "$TMPJAR" .) || true
else
    python3 "$WORK/delta.py" inject "$BASE" "$DELTA" "$TMPJAR" || true
fi
if ! verify_jar "$TMPJAR" "$BASE"; then
    rm -f "$TMPJAR"
    die "The assembled Core.jar failed the integrity check (made with $JARTOOL)." \
        "Core.jar has not been changed. Please report this with the output above."
fi
# Back up only what existed before the mod. An existing backup is never overwritten,
# otherwise a reinstall would lose the original forever. It is written after the check:
# a failed build must leave nothing behind in the game folder.
if [ -f "$BACKUP" ]; then
    echo "  backup already exists, not overwriting: Core.jar.vanilla"
    if [ "$BACKUP_SHA" != "$VANILLA_SHA" ]; then
        echo "  note: that backup is not vanilla Update 2d; uninstall will restore it as it is"
    fi
else
    cp "$GAME/Core.jar" "$BACKUP" || die "Cannot write to the game folder: $GAME" "Core.jar has not been changed."
    echo "  original saved as Core.jar.vanilla"
fi
mv -f "$TMPJAR" "$GAME/Core.jar"
TMPJAR=""
echo "  Core.jar = vanilla + Tilta $MOD_VERSION, every delta entry verified"

for f in $(tilta_configurator_files); do
    cp "$MOD/$f" "$GAME/$f"
done
chmod +x "$GAME/TiltaConfig.command" "$GAME/TiltaConfig.sh"
echo "  configurator installed: TiltaConfig.jar, tilta-settings.json, TiltaConfig.command / .sh / .bat"

if [ -f "$GAME/tilta.properties" ] && [ -f "$HERE/tilta.properties" ]; then
    # MERGE, not overwrite. Old Tilta versions wrote only four keys to the config,
    # so a file from those days lacks the settings of newer towers - the player does not
    # even see that such knobs exist. Overwriting would wipe their settings, so:
    # take the template from the archive (full key set and comments), put the player's
    # values into it, and append their own keys that the template lacks.
    [ -f "$GAME/tilta.properties.tilta-backup" ] || cp "$GAME/tilta.properties" "$GAME/tilta.properties.tilta-backup"
    # LC_ALL=C: awk must work with bytes, not multibyte characters
    LC_ALL=C awk -v OLD="$GAME/tilta.properties" '
        BEGIN {
            while ((getline line < OLD) > 0) {
                if (match(line, /^[ \t]*[A-Za-z][A-Za-z0-9._]*[ \t]*=/)) {
                    k = line; sub(/[ \t]*=.*$/, "", k); sub(/^[ \t]*/, "", k)
                    v = line; sub(/^[^=]*=[ \t]*/, "", v); sub(/[ \t]*$/, "", v)
                    have[k] = 1; val[k] = v; order[++n] = k
                }
            }
            close(OLD)
        }
        {
            if (match($0, /^[ \t]*[A-Za-z][A-Za-z0-9._]*[ \t]*=/)) {
                k = $0; sub(/[ \t]*=.*$/, "", k); sub(/^[ \t]*/, "", k)
                seen[k] = 1
                if (k in have) { print k "=" val[k]; kept = kept " " k }
                else { print; added = added " " k }
            } else {
                print
            }
        }
        END {
            first = 1
            for (i = 1; i <= n; i++) {
                k = order[i]
                if (!(k in seen)) {
                    if (first) {
                        print ""
                        print "# Kept from your previous config, not part of this build."
                        first = 0
                    }
                    print k "=" val[k]
                    extra = extra " " k
                }
            }
            if (added != "") printf("  added missing keys:%s\n", added) > "/dev/stderr"
            else printf("  nothing missing, all keys already there\n") > "/dev/stderr"
            if (extra != "") printf("  unknown keys kept as-is:%s\n", extra) > "/dev/stderr"
        }
    ' "$HERE/tilta.properties" > "$GAME/tilta.properties.tilta-new"
    mv "$GAME/tilta.properties.tilta-new" "$GAME/tilta.properties"
    echo "  tilta.properties merged with the template:"
    echo "    $GAME/tilta.properties"
    grep -E '^[[:space:]]*(enabled|tower\.|beacon\.|reclaimer\.)' "$GAME/tilta.properties" | sed 's/^/      /'
    echo "  your values are kept; edit THAT file, not the one next to this installer"
elif [ -f "$HERE/tilta.properties" ]; then
    cp "$HERE/tilta.properties" "$GAME/tilta.properties"
    echo "  tilta.properties copied"
else
    echo "  tilta.properties missing here, the mod will create it on first launch"
fi

# Support Beacon: sprites and localization strings live outside Core.jar.
if [ -d "$HERE/assets/res/maps" ]; then
    objs=$(tilta_sprite_names)
    # shadow was added in 2.5.1: without it there is no vertical volume
    for layer in base collision data particle shadow; do
        for obj in $objs; do
            src="$HERE/assets/res/maps/$layer/$obj.png"
            dst="$GAME/res/maps/$layer"
            if [ -d "$dst" ]; then cp "$src" "$dst/$obj.png"; fi
        done
    done
    icd="$GAME/res/GUI/gameState/images"
    for obj in supportBeacon corpseReclaimer soulAnchor soulLantern roadCamp foremanPost waterCatapult; do
        ic="$HERE/assets/res/GUI/gameState/images/$obj.png"
        if [ -d "$icd" ]; then cp "$ic" "$icd/$obj.png"; fi
    done
    # TILTA-PATCH-43: the catapult head has its own sheets next to towers.png; towers.png itself is not touched
    hd="$GAME/res/towers"
    for obj in waterCatapult waterCatapultIce; do
        if [ -d "$hd" ]; then cp "$HERE/assets/res/towers/$obj.png" "$hd/$obj.png"; fi
    done
    echo "  tower sprites, catapult heads and build-menu icons installed"
else
    echo "  WARNING: assets folder missing, the new buildings will fail to load"
fi

# python3 can be a stub: on a Mac without Command Line Tools /usr/bin/python3
# exists, but calling it opens their install dialog and fails. Under set -e this aborted
# the install right after Core.jar was replaced - with no Done and no explanation. Texts are not fatal.
if [ -f "$HERE/patch_localization.py" ] && command -v python3 >/dev/null 2>&1 \
        && python3 "$HERE/patch_localization.py" "$GAME"; then
    :
else
    echo "  localization not patched (python3 missing or failed): new buildings will show raw keys"
    echo "  instead of names. Install python3 (macOS: xcode-select --install) and run the installer again."
fi

echo
echo "Done. Launch the game as usual."
echo "Settings: TiltaConfig.command (macOS) or TiltaConfig.sh (Linux) in the game folder,"
echo "  or edit $GAME/tilta.properties - changes apply while the game runs."
echo "Mod log: lines starting with [tilta] in $GAME/logs/"
echo "Rollback: ./uninstall.command"
