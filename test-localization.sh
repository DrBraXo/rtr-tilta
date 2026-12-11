#!/usr/bin/env bash
# Localization test of BOTH installers on one fixture.
#
# Why a separate test: game strings are appended by two different pieces of code -
# patch_localization.py on macOS and a table with logic in PowerShell inside
# install.ps1 on Windows. Twice only one of them got fixed,
# while the player was on the other system and saw raw keys in the game like
# object.building.corpseReclaimer.fire.name.
#
# Three scenarios are checked on each installer:
#   1. clean vanilla -> all stages appear, including the tier-4 branches;
#   2. a second run -> nothing changes (idempotence);
#   3. a file patched by an OLD version (three stages) -> the block is rewritten and
#      the branches appear. This is exactly the case the player had.
# Plus: CRLF is preserved, the YAML parses, foreign blocks are untouched.
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$PWD"
FIXTURE="$ROOT/test/fixtures/text.yml"
PWSH="${PWSH:-$(command -v pwsh || echo /opt/pwsh/pwsh)}"

fail=0
note() { printf '  %s\n' "$1"; }

prepare() {
    rm -rf "$1"; mkdir -p "$1/localization/defaultEnglish"
    cp "$FIXTURE" "$1/localization/defaultEnglish/text.yml"
    printf 'x' > "$1/localization/defaultEnglish/configuration.properties"
}

# Cuts only the localization block out of install.ps1: running the whole installer
# is not possible, it would go looking for Steam and replace Core.jar.
extract_ps() {
    python3 - "$1" <<'PY'
import pathlib, sys
t = pathlib.Path("install.ps1").read_text(encoding="utf-8")
start = t.index("# TILTA-GEN-LOC-BEGIN")
end = t.index('Write-Host ""\nWrite-Host "Done.')
pathlib.Path(sys.argv[1]).write_text(
    'param([string]$GameDir)\nfunction Say($m) { Write-Host "  $m" }\n' + t[start:end],
    encoding="utf-8")
PY
}

check() {
    python3 - "$1" "$2" <<'PY'
import pathlib, sys, yaml
path = pathlib.Path(sys.argv[1]) / "localization/defaultEnglish/text.yml"
label = sys.argv[2]
raw = path.read_bytes()
errs = []
if b"\r\n" not in raw:
    errs.append("CRLF потерян")
if raw.count(b"\n") != raw.count(b"\r\n"):
    errs.append("смешанные переводы строк")
try:
    d = yaml.safe_load(raw.decode("latin-1"))
except Exception as e:
    errs.append("YAML не разбирается: %s" % e)
    d = None
if d:
    b = d.get("object", {}).get("building", {})
    want = {
        "corpseReclaimer": {"makeshift", "base", "established", "fire", "ice", "poison"},
        "supportBeacon": {"makeshift", "base", "established", "fire", "ice", "lightning"},
        "soulAnchor": {"makeshift", "base", "established", "fire", "ice", "lightning"},
        "waterCatapult": {"makeshift", "base", "established", "ice"},
        "soulLantern": {"makeshift", "base", "established"},
        "roadCamp": {"makeshift"},
        "foremanPost": {"makeshift"},
    }
    for key, stages in want.items():
        got = set(b.get(key, {}).keys())
        if got != stages:
            errs.append("%s: стадии %s, ожидались %s" % (key, sorted(got), sorted(stages)))
            continue
        for st in stages:
            for field in ("name", "description"):
                txt = b[key][st].get(field, {}).get("text", "")
                if not txt or txt.startswith("object.building"):
                    errs.append("%s.%s.%s пустое" % (key, st, field))
    # foreign blocks are in place
    for other in ("cullisGate", "crystalMotivator", "essenceAltar"):
        if other not in b:
            errs.append("затёрт чужой блок %s" % other)
    menu = d.get("mapEditorPlayRightPanel", {}).get("button", {}).get("magic", {})
    for key in want:
        if key not in menu:
            errs.append("нет пункта меню %s" % key)
if errs:
    print("  FAIL %s: %s" % (label, "; ".join(errs)))
    sys.exit(1)
print("  ok   %s" % label)
PY
}

echo "==> macOS: patch_localization.py"
prepare /tmp/loc_py
python3 patch_localization.py /tmp/loc_py >/dev/null
check /tmp/loc_py "чистая установка" || fail=1
python3 patch_localization.py /tmp/loc_py | grep -q "already complete" \
    && note "ok   идемпотентность" || { note "FAIL повторный запуск что-то поменял"; fail=1; }

echo "==> macOS: апгрейд поверх старой версии"
prepare /tmp/loc_py_old
if [ -f /tmp/pack211/patch_localization.py ]; then
    python3 /tmp/pack211/patch_localization.py /tmp/loc_py_old >/dev/null
    python3 patch_localization.py /tmp/loc_py_old >/dev/null
    check /tmp/loc_py_old "апгрейд с трёх стадий" || fail=1
else
    note "--   нет старого установщика для сравнения, шаг пропущен"
fi

if [ -x "$PWSH" ]; then
    echo "==> Windows: install.ps1"
    extract_ps /tmp/loc_only.ps1
    prepare /tmp/loc_ps
    "$PWSH" -NoProfile -File /tmp/loc_only.ps1 /tmp/loc_ps >/dev/null
    check /tmp/loc_ps "чистая установка" || fail=1
    "$PWSH" -NoProfile -File /tmp/loc_only.ps1 /tmp/loc_ps | grep -q "already complete" \
        && note "ok   идемпотентность" || { note "FAIL повторный запуск что-то поменял"; fail=1; }

    echo "==> Windows: апгрейд поверх старой версии"
    prepare /tmp/loc_ps_old
    python3 patch_localization.py /tmp/loc_ps_old >/dev/null 2>&1 || true
    # emulate the old state: drop the branches, keep three stages
    python3 - <<'PY'
import pathlib, re
p = pathlib.Path("/tmp/loc_ps_old/localization/defaultEnglish/text.yml")
t = p.read_bytes().decode("latin-1")
for stage in ("fire", "ice", "poison", "lightning"):
    t = re.sub(r"      %s:\r\n        name:\r\n          text: \"[^\"]*\"\r\n        description:\r\n          text: \"[^\"]*\"\r\n" % stage, "", t)
p.write_bytes(t.encode("latin-1"))
PY
    "$PWSH" -NoProfile -File /tmp/loc_only.ps1 /tmp/loc_ps_old >/dev/null
    check /tmp/loc_ps_old "апгрейд с трёх стадий" || fail=1

    echo "==> Windows: синтаксис install.ps1 целиком"
    # Updating the TEXT of an already installed mod: the description in the player's text.yml
    # is outdated, and the installer must rewrite it, not skip it "because the key exists".
    # That is how the fixed descriptions of the Soul Lantern and the camp reached the player in 2.14.1 -
    # the old Soul Lantern text claimed "an empty lantern calls no one", which had long been
    # untrue. Overwrite the fresh text with a known stale one and see what comes back.
    prepare /tmp/loc_ps_stale
    "$PWSH" -NoProfile -File /tmp/loc_only.ps1 /tmp/loc_ps_stale >/dev/null
    python3 - /tmp/loc_ps_stale/localization/defaultEnglish/text.yml <<'PY2'
# Line by line, not with a regex. The first version matched the block with
# (?:[ ]+.*\n)*? - leading spaces could go into either [ ]+ or .*, and on
# the menu block (it has no description) the engine fell into exponential backtracking:
# the test hung until the five-minute timeout killed it.
import pathlib, sys
p = pathlib.Path(sys.argv[1])
lines = p.read_text(encoding="latin-1").split("\n")
done = False
for k, line in enumerate(lines):
    if line.strip() != "soulLantern:":
        continue
    indent = len(line) - len(line.lstrip(" "))
    for m in range(k + 1, len(lines)):
        body = lines[m]
        if body.strip() and len(body) - len(body.lstrip(" ")) <= indent:
            break  # the block ended without a description (this is the menu block)
        if body.strip().startswith("description:"):
            pre = body[: body.index("description:")]
            lines[m] = pre + 'description: "STALE TEXT"'
            done = True
            break
    if done:
        break
assert done, "не нашёл описание дома созыва в text.yml"
p.write_text("\n".join(lines), encoding="latin-1")
PY2
    out=$("$PWSH" -NoProfile -File /tmp/loc_only.ps1 /tmp/loc_ps_stale)
    if grep -q "STALE TEXT" /tmp/loc_ps_stale/localization/defaultEnglish/text.yml; then
        note "FAIL устаревшее описание осталось в text.yml — правка текста до игрока не дойдёт"; fail=1
    elif echo "$out" | grep -q "soulLantern (object, block rewritten)"; then
        note "ok   устаревшее описание переписано, остальное не тронуто"
    else
        note "FAIL описание вернулось, но установщик не сказал, что переписал блок"; fail=1
    fi

    "$PWSH" -NoProfile -Command '
        $tokens = $null; $errors = $null
        [void][System.Management.Automation.Language.Parser]::ParseFile("install.ps1", [ref]$tokens, [ref]$errors)
        if ($errors.Count -gt 0) { $errors | ForEach-Object { Write-Host "  FAIL $_" }; exit 1 }
        Write-Host "  ok   install.ps1 разбирается парсером PowerShell"
    ' || fail=1
else
    note "--   pwsh не найден, установщик под Windows не проверен"
fi

if [ "$fail" != 0 ]; then
    echo "ЕСТЬ ПАДЕНИЯ"
    exit 1
fi
echo "локализация: все проверки пройдены"
