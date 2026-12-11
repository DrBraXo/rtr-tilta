#!/usr/bin/env bash
# End-to-end install test (2.20.0). Stages the release exactly as package.sh ships it
# (stage-release.sh) and runs the real installers against fake game folders: vanilla
# Core.jar, localization/defaultEnglish, empty res/maps/*, res/GUI/gameState/images and
# res/towers, all under a path with spaces like the real "Rise to Ruins".
#
# install.command runs under bash with zip, and under sh with zip and unzip hidden (the
# python3 fallback); install.ps1 runs under pwsh. For each:
#   - fresh install: every entry of the installed Core.jar equals dist/Core.jar,
#     Core.jar.vanilla is vanilla, configurator, sprites, config and texts in place;
#   - reinstall over the installed mod (built from the backup): the same;
#   - uninstall: vanilla Core.jar back, backup gone, configurator and config left;
#   - refusals that must leave the game folder byte-for-byte untouched: a Core.jar of
#     an unknown build (also beside a vanilla backup left by an earlier install), a
#     damaged delta, and an injection that silently does nothing (the post-injection
#     check must catch it before Core.jar is replaced);
#   - --force / -Force on an unknown build: the delta lands on that jar.
#
# TILTA_TEST_LOCALIZATION=<game>/localization/defaultEnglish uses the real texts;
# by default the fixture test/fixtures/text.yml is used.
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$PWD"
PWSH="${PWSH:-$(command -v pwsh || echo /opt/pwsh/pwsh)}"
LOC="${TILTA_TEST_LOCALIZATION:-}"

for f in dist/Core.jar dist/Core-delta.zip dist/Core-delta.sha256 dist/TiltaConfig.jar dist/tilta-settings.json; do
    [ -f "$f" ] || { echo "  FAIL install test: no $f, run ./build.sh first"; exit 1; }
done

W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
REL="$W/release"
bash stage-release.sh "$REL" >/dev/null

fail=0
passed=0
ok() { printf '  ok   %s\n' "$1"; passed=$((passed + 1)); }
bad() { printf '  FAIL %s\n' "$1"; fail=1; }

cat > "$W/check.py" <<'PY'
"""Assertions on a fake game folder. Usage: check.py <mode> <game> <root> <release> [extra]."""
import hashlib
import json
import os
import pathlib
import sys
import zipfile

mode, game, root, release = sys.argv[1], pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]), pathlib.Path(sys.argv[4])
extra = sys.argv[5:]
problems = []
CONFIGURATOR = ["TiltaConfig.jar", "tilta-settings.json", "TiltaConfig.bat", "TiltaConfig.command", "TiltaConfig.sh"]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def entries(jar):
    with zipfile.ZipFile(jar) as z:
        names = z.namelist()
        if len(names) != len(set(names)):
            problems.append("%s has duplicate entries" % jar.name)
        return {n: z.read(n) for n in names}


def compare_jar(got_path, want):
    got = entries(got_path)
    lack, more = sorted(set(want) - set(got)), sorted(set(got) - set(want))
    differ = sorted(n for n in set(want) & set(got) if want[n] != got[n])
    if lack or more or differ:
        problems.append("Core.jar entries: %d missing %s, %d extra %s, %d differ %s"
                        % (len(lack), lack[:2], len(more), more[:2], len(differ), differ[:2]))
    return len(got)


def snapshot():
    return {str(p.relative_to(game)): sha(p) for p in sorted(game.rglob("*")) if p.is_file()}


if mode == "installed":
    count = compare_jar(game / "Core.jar", entries(root / "dist/Core.jar"))
    base = pathlib.Path(extra[0]) if extra else root / "vanilla/Core.jar"
    if not (game / "Core.jar.vanilla").is_file() or sha(game / "Core.jar.vanilla") != sha(base):
        problems.append("Core.jar.vanilla is not the original jar")
    for name in CONFIGURATOR:
        if not (game / name).is_file() or sha(game / name) != sha(release / "mod" / name):
            problems.append("%s missing or not the release copy" % name)
    for p in sorted((release / "assets").rglob("*")):
        if p.is_file():
            target = game / p.relative_to(release / "assets")
            if not target.is_file() or sha(target) != sha(p):
                problems.append("asset not installed: %s" % p.relative_to(release))
                break
    jar_version = zipfile.ZipFile(game / "Core.jar").read("tilta/version.txt").decode().strip()
    settings_version = json.loads((game / "tilta-settings.json").read_text(encoding="utf-8"))["modVersion"]
    if jar_version != settings_version:
        problems.append("Core.jar says Tilta %s, tilta-settings.json %s" % (jar_version, settings_version))
    if not (game / "tilta.properties").is_file():
        problems.append("tilta.properties not installed")
    if b"supportBeacon:" not in (game / "localization/defaultEnglish/text.yml").read_bytes():
        problems.append("text.yml not patched")
    if (game / "Core.jar.tilta-new").exists():
        problems.append("temporary Core.jar.tilta-new left behind")
    if os.environ.get("CHECK_EXEC") == "1":
        for name in ("TiltaConfig.command", "TiltaConfig.sh"):
            if not os.access(game / name, os.X_OK):
                problems.append("%s is not executable" % name)
    summary = "%d entries equal dist/Core.jar, Tilta %s" % (count, jar_version)
elif mode == "forced":
    want = entries(pathlib.Path(extra[0]))
    want.update(entries(root / "dist/Core-delta.zip"))
    compare_jar(game / "Core.jar", want)
    if sha(game / "Core.jar.vanilla") != sha(pathlib.Path(extra[0])):
        problems.append("Core.jar.vanilla is not the unknown jar it was forced onto")
    summary = "delta landed on the unknown jar, which is kept as the backup"
elif mode == "uninstalled":
    if sha(game / "Core.jar") != sha(root / "vanilla/Core.jar"):
        problems.append("Core.jar is not vanilla after uninstall")
    if (game / "Core.jar.vanilla").exists():
        problems.append("Core.jar.vanilla still there")
    for name in CONFIGURATOR + ["tilta.properties"]:
        if not (game / name).is_file():
            problems.append("%s removed, but mod files are left in place by design" % name)
    summary = "vanilla Core.jar restored, backup removed, config and configurator left"
elif mode == "snapshot":
    pathlib.Path(extra[0]).write_text(json.dumps(snapshot()))
    summary = "snapshot"
elif mode == "untouched":
    before = json.loads(pathlib.Path(extra[0]).read_text())
    after = snapshot()
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    if changed:
        problems.append("game folder changed: %s" % changed[:4])
    summary = "game folder byte-for-byte untouched"
else:
    sys.exit("unknown mode " + mode)

for p in problems:
    print(p)
if not problems:
    print(summary)
sys.exit(1 if problems else 0)
PY

check() { python3 "$W/check.py" "$1" "$2" "$ROOT" "$REL" "${@:3}"; }

make_game() {
    mkdir -p "$1/localization/defaultEnglish" "$1/res/GUI/gameState/images" "$1/res/towers"
    for layer in base collision data particle shadow; do mkdir -p "$1/res/maps/$layer"; done
    cp vanilla/Core.jar "$1/Core.jar"
    if [ -n "$LOC" ]; then
        cp "$LOC/text.yml" "$LOC/configuration.properties" "$1/localization/defaultEnglish/"
    else
        cp test/fixtures/text.yml "$1/localization/defaultEnglish/text.yml"
        printf 'x' > "$1/localization/defaultEnglish/configuration.properties"
    fi
}

# A Core.jar of an "unknown build": vanilla plus one foreign entry.
UNKNOWN="$W/unknown-Core.jar"
python3 - "$ROOT/vanilla/Core.jar" "$UNKNOWN" <<'PY'
import shutil, sys, zipfile
shutil.copyfile(sys.argv[1], sys.argv[2])
with zipfile.ZipFile(sys.argv[2], "a") as z:
    z.writestr("rtr/UnknownBuild.txt", "not Update 2d\n")
PY

# A release copy whose delta does not match its manifest (one flipped checksum digit).
DAMAGED="$W/release-damaged"
cp -R "$REL" "$DAMAGED"
python3 - "$DAMAGED/mod/Core-delta.sha256" <<'PY'
import pathlib, re, sys
p = pathlib.Path(sys.argv[1])
lines = p.read_text().splitlines(True)
i = next(k for k, ln in enumerate(lines) if re.match(r"^[0-9a-f]{64}  rtr/", ln))
lines[i] = ("0" if lines[i][0] != "0" else "1") + lines[i][1:]
p.write_text("".join(lines))
PY

# A release copy whose install.ps1 "injects" nothing: only the check after injection
# stands between that and a broken game.
NOINJECT="$W/release-noinject"
cp -R "$REL" "$NOINJECT"
python3 - "$NOINJECT/install.ps1" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
t = p.read_bytes()
old = b"    New-JarWithDelta $baseJar $deltaZip $manifest.Entries $tmpJar\r\n"
assert t.count(old) == 1
p.write_bytes(t.replace(old, b"    Copy-Item -LiteralPath $baseJar -Destination $tmpJar -Force\r\n"))
PY

# A release copy whose install.ps1 injects the way the first draft did, by editing a copy
# of the base in ZipArchive Update mode. The delta entries come out right, but .NET
# rewrites the untouched entries of this jar at wrong offsets (they carry PK 07 08 data
# descriptors), and Java cannot read them. Only the whole-jar check catches that.
UPDATEMODE="$W/release-updatemode"
cp -R "$REL" "$UPDATEMODE"
python3 - "$UPDATEMODE/install.ps1" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
t = p.read_bytes()
old = b"    New-JarWithDelta $baseJar $deltaZip $manifest.Entries $tmpJar\r\n"
new = (b"    Copy-Item -LiteralPath $baseJar -Destination $tmpJar -Force\r\n"
       b"    $u = [System.IO.Compression.ZipFile]::Open($tmpJar, [System.IO.Compression.ZipArchiveMode]::Update)\r\n"
       b"    $d = [System.IO.Compression.ZipFile]::OpenRead($deltaZip)\r\n"
       b"    foreach ($e in $manifest.Entries) {\r\n"
       b"        $o = $u.GetEntry($e.Name); if ($null -ne $o) { $o.Delete() }\r\n"
       b"        $c = $u.CreateEntry($e.Name)\r\n"
       b"        if (-not $e.Name.EndsWith('/')) { $i = $d.GetEntry($e.Name).Open(); $w = $c.Open(); $i.CopyTo($w); $w.Dispose(); $i.Dispose() }\r\n"
       b"    }\r\n"
       b"    $d.Dispose(); $u.Dispose()\r\n")
assert t.count(old) == 1
p.write_bytes(t.replace(old, new))
PY

# PATH without zip and unzip, for the python3 fallback of install.command.
NOZIP="$W/nozip-bin"
mkdir -p "$NOZIP"
IFS=: read -r -a path_dirs <<< "$PATH"
for d in "${path_dirs[@]}"; do
    [ -d "$d" ] || continue
    for exe in "$d"/*; do
        name=${exe##*/}
        case "$name" in zip|unzip) continue ;; esac
        [ -x "$exe" ] && [ ! -e "$NOZIP/$name" ] && ln -s "$exe" "$NOZIP/$name"
    done
done
# PATH whose zip does nothing and reports success.
FAKEZIP="$W/fakezip-bin"
mkdir -p "$FAKEZIP"
printf '#!/bin/sh\nexit 0\n' > "$FAKEZIP/zip"
chmod +x "$FAKEZIP/zip"

# run_installer <kind> <release> <game> [--force]; kind: bash | sh-nozip | sh-fakezip | pwsh
run_installer() {
    local kind="$1" rel="$2" game="$3" force="${4:-}"
    case "$kind" in
        bash) bash "$rel/install.command" ${force:+--force} "$game" ;;
        sh-nozip) PATH="$NOZIP" sh "$rel/install.command" ${force:+--force} "$game" ;;
        sh-fakezip) PATH="$FAKEZIP:$PATH" sh "$rel/install.command" ${force:+--force} "$game" ;;
        pwsh) "$PWSH" -NoProfile -File "$rel/install.ps1" -GameDir "$game" ${force:+-Force} ;;
    esac
}
run_uninstaller() {
    case "$1" in
        pwsh) "$PWSH" -NoProfile -File "$REL/uninstall.ps1" -GameDir "$2" ;;
        *) sh "$REL/uninstall.command" "$2" ;;
    esac
}

# expect_ok <label> <log> <check mode> <game> [check args...] -- the run already happened
expect_check() {
    local label="$1" log="$2"
    shift 2
    if out=$(check "$@" 2>&1); then ok "$label: $out"; else bad "$label: $out (log: $(tail -3 "$log" | tr '\n' ' '))"; fi
}

refusal() {  # refusal <label> <kind> <release> <game> <must-say>
    local label="$1" kind="$2" rel="$3" game="$4" say="$5" log="$W/log.$RANDOM"
    check snapshot "$game" "$W/snap" >/dev/null
    if run_installer "$kind" "$rel" "$game" >"$log" 2>&1; then
        bad "$label: the installer succeeded, it must refuse"
    elif ! grep -E -q -- "$say" "$log"; then
        bad "$label: refused without \"$say\": $(grep -m1 ERROR "$log" || tail -1 "$log")"
    else
        expect_check "$label" "$log" untouched "$game" "$W/snap"
    fi
}

suite() {  # suite <kind>
    local kind="$1" game="$W/games/$1/Rise to Ruins" log="$W/$1.log"
    make_game "$game"
    if [ "$kind" = pwsh ]; then export CHECK_EXEC=0; else export CHECK_EXEC=1; fi
    if run_installer "$kind" "$REL" "$game" >"$log" 2>&1; then
        expect_check "$kind fresh install" "$log" installed "$game"
    else
        bad "$kind fresh install exited non-zero: $(grep -m1 ERROR "$log" || tail -1 "$log")"
    fi
    if run_installer "$kind" "$REL" "$game" >"$log" 2>&1 && grep -q "Core.jar.vanilla" "$log"; then
        expect_check "$kind reinstall over the mod" "$log" installed "$game"
    else
        bad "$kind reinstall: $(grep -m1 ERROR "$log" || tail -1 "$log")"
    fi
    if run_uninstaller "$kind" "$game" >"$log" 2>&1; then
        expect_check "$kind uninstall" "$log" uninstalled "$game"
    else
        bad "$kind uninstall exited non-zero: $(tail -1 "$log")"
    fi

    local unknown="$W/games/$1-unknown/Rise to Ruins"
    make_game "$unknown"
    cp "$UNKNOWN" "$unknown/Core.jar"
    refusal "$kind refuses an unknown build" "$kind" "$REL" "$unknown" "not the game build|Game build differs"
    if run_installer "$kind" "$REL" "$unknown" force >"$log" 2>&1; then
        expect_check "$kind forced onto an unknown build" "$log" forced "$unknown" "$UNKNOWN"
    else
        bad "$kind forced install: $(grep -m1 ERROR "$log" || tail -1 "$log")"
    fi

    # A foreign Core.jar (a Steam update, another mod) beside the vanilla backup of an
    # earlier install: building 2d from that backup would silently replace it.
    local stale="$W/games/$1-stale/Rise to Ruins"
    make_game "$stale"
    cp "$UNKNOWN" "$stale/Core.jar"
    cp vanilla/Core.jar "$stale/Core.jar.vanilla"
    refusal "$kind refuses an unknown build beside a vanilla backup" "$kind" "$REL" "$stale" \
        "not the game build|Game build differs"

    local damaged="$W/games/$1-damaged/Rise to Ruins"
    make_game "$damaged"
    refusal "$kind refuses a damaged delta" "$kind" "$DAMAGED" "$damaged" "damaged"
}

echo "==> install.command under bash (zip + unzip)"
suite bash
echo "==> install.command under sh without zip and unzip (python3 zipfile)"
if command -v python3 >/dev/null 2>&1; then suite sh-nozip; else bad "python3 missing"; fi
echo "==> install.command whose zip injects nothing"
g="$W/games/fakezip/Rise to Ruins"
make_game "$g"
refusal "the check after injection stops a no-op zip" sh-fakezip "$REL" "$g" "failed the integrity check"

if [ -x "$PWSH" ]; then
    echo "==> install.ps1 under pwsh"
    suite pwsh
    g="$W/games/pwsh-noinject/Rise to Ruins"
    make_game "$g"
    refusal "the check after injection stops an install.ps1 that injects nothing" pwsh "$NOINJECT" "$g" \
        "failed the integrity check"
    g="$W/games/pwsh-updatemode/Rise to Ruins"
    make_game "$g"
    refusal "the whole-jar check stops ZipArchive Update mode (breaks untouched entries)" pwsh "$UPDATEMODE" "$g" \
        "failed the integrity check"
else
    bad "pwsh not found ($PWSH): install.ps1 not tested"
fi

if [ "$fail" != 0 ]; then
    echo "  install test: FAILURES above"
    exit 1
fi
echo "  install test: all $passed checks passed"
