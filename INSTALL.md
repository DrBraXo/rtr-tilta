# Installing Tilta for Rise to Ruins

Tilta adds tower tuning, seven new buildings, a target choice for towers and a
settings window (the configurator). One release works on Windows, macOS and Linux.

## Requirements

- **Rise to Ruins Update 2d** from Steam (the current Steam version). The installer
  checks your game's `Core.jar` and stops, changing nothing, if it is another build.
- Nothing else on Windows and macOS: the game brings its own Java.
- Linux: `zip` and `unzip`, or `python3` (most systems have them).
- Saves that contain Tilta buildings load only while Tilta is installed.

## Install

Unpack `tilta-<version>.zip` into an empty folder outside the game folder. Do not
unpack the files inside `mod/`; the installer uses them as they are.

**Windows**: double-click `install.bat`. It finds the game through Steam, also on
other drives. If the game is under `C:\Program Files (x86)`, right-click
`install.bat` and choose **Run as administrator**. If the game is not found:

    powershell -ExecutionPolicy Bypass -File install.ps1 "D:\SteamLibrary\steamapps\common\Rise to Ruins"

**macOS**: open Terminal in the unpacked folder and run

    chmod +x install.command uninstall.command
    ./install.command

**Linux**: the same in a terminal: `sh install.command`.

On macOS and Linux the default Steam folder is found automatically; otherwise pass
the game folder: `./install.command "/path/to/Rise to Ruins"`.

The installer keeps your original `Core.jar` as `Core.jar.vanilla` (an existing
backup is never overwritten), builds the new `Core.jar` from your own vanilla one
plus the mod's changes, checks every changed file against its checksum, and only
then replaces the game's `Core.jar`. It also copies the configurator, the sprites
and texts of the new buildings, and `tilta.properties`. To update Tilta later,
run the new release's installer; your settings are kept.

## Settings: the configurator

In the game folder (Steam: right-click Rise to Ruins > Manage > Browse local files):

- Windows: double-click `TiltaConfig.bat`
- macOS: `TiltaConfig.command`
- Linux: `TiltaConfig.sh`

Every setting shows a description, its default and the vanilla value. Saved changes
apply while the game runs, no restart needed. The same settings live in
`tilta.properties` in the game folder if you prefer a text editor.

Each new building has an "Available to build" switch at the top of its page; the
Soul Lantern is still in beta and starts switched off. Buildings already standing
keep working either way. The sliders cover each setting's usual range; values
typed into `tilta.properties` by hand may go further, up to the mod's own limits.

## Uninstall

Run `uninstall.bat` (Windows) or `./uninstall.command` (macOS, Linux; pass the game
folder if it is not found). It puts the original `Core.jar` back from
`Core.jar.vanilla`. `tilta.properties`, the `TiltaConfig` files and the sprites
stay; the game does not read them, delete them by hand if you like. Before you
uninstall, demolish Tilta buildings in saves you want to keep playing.

## Troubleshooting

- **"Game build differs" / "not the game build Tilta is made for"**: your `Core.jar`
  is not Update 2d (another game version, or another mod). In Steam: Properties >
  Installed Files > Verify integrity of game files, then run the installer again.
  To install onto that build anyway, at your own risk: `install.bat -Force` from a
  command prompt in the unpacked folder on Windows, `./install.command --force` on
  macOS and Linux.
- **"already contains Tilta but there is no vanilla backup"**: verify the game
  files in Steam as above, then install again.
- **"Cannot write to the game folder"**: close the game first (Windows locks
  `Core.jar` while it runs). Under Program Files, run `install.bat` as
  administrator. On macOS and Linux, check that you own the game folder.
- **"damaged", "incomplete" or "does not match"**: download the release again and
  unpack all of it into an empty folder. Your game was not changed.
- **macOS says a file "cannot be opened"**: right-click it and choose Open, or run
  it in Terminal, for example `sh TiltaConfig.command`.
- **"Java not found" from TiltaConfig**: start it from the game folder, which
  holds the game's own Java, or install Java 8 or newer.
- **Names like `object.building.soulAnchor.name` in the game** (macOS, Linux): the
  text patch needs `python3`; install it and run the installer again.
- **Tilta buildings show no description and cannot be placed**: another mod that
  patches `Core.jar` (for example RtR Additional Options) was installed after Tilta
  and replaced Tilta's classes. The game log (`logs/<date>.txt` in the game folder)
  names them in lines starting with `[tilta] WARNING`. Verify the game files in
  Steam as above, delete the other mod's files from the game folder, then run the
  Tilta installer again.
