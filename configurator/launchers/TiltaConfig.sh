#!/bin/sh
# Tilta configurator (Linux): runs TiltaConfig.jar with the game's own Java,
# like RtR.sh runs the game; falls back to a Java installed on the system.
DIR=$(dirname "$(readlink -f "$0")")
cd "$DIR" || exit 1
JAVA="$DIR/jre/linux64/bin/java"
if [ ! -x "$JAVA" ]; then
    JAVA=java
    if ! command -v java >/dev/null 2>&1; then
        echo "Java not found: no jre/linux64 next to this file and no java on PATH."
        echo "Run TiltaConfig.sh from the Rise to Ruins folder, or reinstall Tilta."
        exit 1
    fi
fi
exec "$JAVA" -jar "$DIR/TiltaConfig.jar" "$@"
