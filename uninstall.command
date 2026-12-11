#!/bin/sh
# Tilta uninstaller (macOS and Linux): restores the vanilla Core.jar from the backup.
# Run: double-click, or ./uninstall.command ["/path/to/Rise to Ruins"]
# Mod assets, the configurator and tilta.properties stay in place: vanilla does not read them,
# and a reinstall overwrites them anyway (docs/DEVLOG.ru.md, the catapult's «Что под капотом»).
set -eu

GAME="${1:-}"
if [ -z "$GAME" ]; then
    for candidate in \
        "$HOME/Library/Application Support/Steam/steamapps/common/Rise to Ruins" \
        "$HOME/.steam/steam/steamapps/common/Rise to Ruins" \
        "$HOME/.local/share/Steam/steamapps/common/Rise to Ruins"; do
        if [ -f "$candidate/Core.jar.vanilla" ] || [ -f "$candidate/Core.jar" ]; then
            GAME="$candidate"
            break
        fi
    done
fi
BACKUP="$GAME/Core.jar.vanilla"

echo "Tilta uninstaller"
echo "  game folder: ${GAME:-not found}"

if [ -z "$GAME" ] || [ ! -f "$BACKUP" ]; then
    echo
    echo "ERROR: no backup ${GAME:+at $BACKUP}"
    echo "Pass the game folder as an argument: ./uninstall.command \"/path/to/Rise to Ruins\""
    echo "or restore the game through Steam: Properties -> Installed Files -> Verify integrity."
    exit 1
fi

cp "$BACKUP" "$GAME/Core.jar"
rm -f "$BACKUP"
echo "  vanilla Core.jar restored, backup removed"
echo "  left in place (the game does not read them; delete by hand if you want):"
echo "    tilta.properties, TiltaConfig.*, tilta-settings.json, the mod's sprites in res/"
echo
echo "Done."
