#!/usr/bin/env bash
# Tilta build: patch the decompiled vanilla classes, compile for Java 8,
# add the result to a COPY of the vanilla Core.jar.
#
# Why zip and not `jar uf`: Core.jar was built by Eclipse as jar-in-jar
# (Main-Class: JarRsrcLoader, eight nested jars, Rsrc-Class-Path).
# `jar` likes to rewrite MANIFEST.MF and kill that scheme; zip just appends entries.
set -euo pipefail

cd "$(dirname "$0")"
ROOT="$PWD"
VANILLA="$ROOT/vanilla/Core.jar"
LIBS="$ROOT/vanilla/libs"
BUILD="$ROOT/build"
DIST="$ROOT/dist"

[ -f "$VANILLA" ] || { echo "нет $VANILLA — положи ванильный Core.jar"; exit 1; }

# javac needs the nested jars as classpath: slick/lwjgl live INSIDE Core.jar
if [ ! -d "$LIBS" ]; then
    mkdir -p "$LIBS"
    (cd "$LIBS" && unzip -o -q "$VANILLA" '*.jar')
fi

CP="$VANILLA$(for j in "$LIBS"/*.jar; do printf ':%s' "$j"; done)"

echo "==> строки локализации (единый источник -> Java и install.ps1)"
python3 gen_text.py

echo "==> патчи"
python3 patch.py

echo "==> компиляция (--release 8, целевая JRE игры 1.8.0_202)"
rm -rf "$BUILD"; mkdir -p "$BUILD"
javac --release 8 -nowarn -proc:none -encoding UTF-8 -cp "$CP" -d "$BUILD" $(find src -name '*.java')

echo "==> сборка Core.jar"
rm -rf "$DIST"; mkdir -p "$DIST"
# The mod version goes into Core.jar (tilta/version.txt) and into tilta-settings.json next to it:
# the configurator compares them and warns if the descriptions come from another mod version.
MOD_VERSION=$(sed -n 's/^# Tilta \([^ ]*\).*/\1/p' README.md | head -1)
mkdir -p "$BUILD/tilta"
printf '%s\n' "$MOD_VERSION" > "$BUILD/tilta/version.txt"
python3 -c 'import json, sys
schema = json.load(open("config/schema.json", encoding="utf-8"))
schema["modVersion"] = sys.argv[1]
json.dump(schema, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)' "$MOD_VERSION" "$DIST/tilta-settings.json"
cp "$VANILLA" "$DIST/Core.jar"
(cd "$BUILD" && zip -q -r "$DIST/Core.jar" .)
# Startup integrity check (2.20.4): the sha256 of every mod class in the assembled jar.
# rtr.tilta.TiltaIntegrity compares them with the classes the game really loads and names in the
# game log any class another mod replaced. The file is a delta entry like tilta/version.txt, and
# its content depends on class bytes only, so builds from the public sources still match ours.
python3 make_delta.py --classes "$VANILLA" "$DIST/Core.jar" "$BUILD/tilta/classes.sha256"
(cd "$BUILD" && zip -q "$DIST/Core.jar" tilta/classes.sha256)

# The release does not ship the game's Core.jar (2.20.0): only entries that differ from vanilla,
# and a manifest with the sha256 of each. The installers merge them into the player's vanilla Core.jar.
echo "==> дельта Core.jar против ванили"
python3 make_delta.py "$VANILLA" "$DIST/Core.jar" "$MOD_VERSION" "$DIST/Core-delta.zip" "$DIST/Core-delta.sha256"

# Configurator: a separate jar for Java 8 (its JRE is in the game folder); the schema inside is
# a fallback copy in case tilta-settings.json is missing next to the game. The classes
# are compiled into a temp folder: in build/ they would end up inside Core.jar.
echo "==> конфигуратор TiltaConfig.jar (--release 8)"
CFG_CLASSES=$(mktemp -d)
javac --release 8 -nowarn -proc:none -encoding UTF-8 -d "$CFG_CLASSES" $(find configurator/src -name '*.java')
mkdir -p "$CFG_CLASSES/tilta/config"
cp config/schema.json "$CFG_CLASSES/tilta/config/schema.json"
jar --create --file "$DIST/TiltaConfig.jar" --main-class tilta.config.TiltaConfigApp -C "$CFG_CLASSES" .
rm -rf "$CFG_CLASSES"

echo "==> верификация"
python3 verify.py

echo "готово: $DIST/Core.jar"
