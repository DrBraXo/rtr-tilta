#!/usr/bin/env bash
# All Tilta checks in one command. Self-test phases run in DIFFERENT JVMs and in
# DIFFERENT empty directories: Tilta caches the config it found in a static, and mixing
# "no file" with "file present" inside one process would be unfair.
set -euo pipefail

cd "$(dirname "$0")"
ROOT="$PWD"
CP="$ROOT/dist/Core.jar$(for j in "$ROOT"/vanilla/libs/*.jar; do printf ':%s' "$j"; done)"

[ -f "$ROOT/dist/Core.jar" ] || { echo "нет dist/Core.jar — сначала ./build.sh"; exit 1; }

echo "==> компиляция тестов"
rm -rf "$ROOT/testbuild"; mkdir -p "$ROOT/testbuild"
javac --release 8 -nowarn -encoding UTF-8 -cp "$CP" -d "$ROOT/testbuild" test/*.java

fail=0
for phase in math fresh template live; do
    echo "==> самотест: $phase"
    d=$(mktemp -d)
    # -Dfile.encoding=UTF-8: in a POSIX locale Cyrillic in the output would otherwise become '?'
    (cd "$d" && java -Dfile.encoding=UTF-8 -cp "$ROOT/testbuild:$CP" TiltaSelfTest "$phase") || fail=1
    rm -rf "$d"
done

echo "==> симуляция дальности полёта снарядов"
python3 "$ROOT/sim_reach.py" | tail -20 || fail=1

echo "==> симуляция якоря: темп и экономика при N гейтах"
python3 "$ROOT/sim_anchor.py" | tail -12 || fail=1

echo "==> симуляция давления монстров"
python3 "$ROOT/sim_pressure.py" | tail -8 || fail=1

echo "==> нормировка плотности частиц по разрешению"
python3 "$ROOT/sim_particles.py" | tail -16 || fail=1

echo "==> локализация обоих установщиков"
"$ROOT/test-localization.sh" | tail -14 || fail=1

echo "==> установка с нуля, поверх мода и удаление: оба установщика на поддельных папках игры"
"$ROOT/test-install.sh" || fail=1

echo "==> дым-тест профилировщика (58 участков x сотни кадров)"
# The profiler is called 58 times on EVERY frame, so a bug in it is not
# "inaccurate numbers" but a crash right on entering a game. The test runs it live:
# enables it via the config, runs frames, reads the CSV and checks that the sum of sections
# does not exceed the frame time, and that disabling it via the config really silences the output.
PROFDIR="$(mktemp -d)"
java -Dfile.encoding=UTF-8 -Dtilta.profTestDir="$PROFDIR" \
     -cp "$ROOT/testbuild:$CP" ProfTest 2>&1 | grep -v "config loaded\|language files" | tail -14 || fail=1
rm -rf "$PROFDIR"

echo "==> сборка с нуля: свежий CFR + patch.py"
"$ROOT/test-from-scratch.sh" || fail=1

echo "==> линк-чек собранного jar"
java -Dfile.encoding=UTF-8 -cp "$ROOT/testbuild:$CP" LinkCheck "$ROOT/dist/Core.jar" "$ROOT/vanilla/libs" || fail=1

echo "==> проверка целостности: классы Tilta подменены чужим модом, класс пропал, jar без манифеста"
# Another mod written into Core.jar after Tilta silently takes Tilta's classes over;
# TiltaIntegrity must name every one of them in the game log (2.20.4).
java -Dfile.encoding=UTF-8 -cp "$ROOT/testbuild:$CP" IntegrityTest \
     "$ROOT/dist/Core.jar" "$ROOT/dist/Core-delta.sha256" "$ROOT/vanilla/Core.jar" || fail=1

if [ "$fail" != 0 ]; then
    echo "ЕСТЬ ПАДЕНИЯ"
    exit 1
fi
echo "все проверки пройдены"
