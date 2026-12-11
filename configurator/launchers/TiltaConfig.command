#!/bin/sh
# Tilta configurator (macOS): runs TiltaConfig.jar with the game's own Java,
# like RtR.command runs the game; falls back to a Java installed on the system.
cd "$(dirname "$0")" || exit 1
JAVA=./jre/osx/bin/java
if [ ! -x "$JAVA" ]; then
    JAVA=java
    if ! command -v java >/dev/null 2>&1; then
        echo "Java not found: no jre/osx next to this file and no java on PATH."
        echo "Run TiltaConfig.command from the Rise to Ruins folder, or reinstall Tilta."
        exit 1
    fi
fi
exec "$JAVA" -jar TiltaConfig.jar "$@"
