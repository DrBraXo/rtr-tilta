# Tilta for Rise to Ruins

Tilta is an unofficial mod for [Rise to Ruins](https://store.steampowered.com/app/328080/)
(Update 2d, the current Steam version). It adds tower tuning, seven new buildings, a target
choice for towers and a settings window. One release works on Windows, macOS and Linux.

## Features

- **Tuning dials**: damage, firing range and attack speed of your towers, plus monster pressure
  and monster health for difficulty. Changes apply while the game runs, no restart needed.
- **New buildings**, most of them with upgrades:
  - **Support Beacon**: boosts the damage, attack speed and range of towers around it, paid in essence.
  - **Water Catapult**: area water damage that slows monsters, ice at the top stage.
  - **Corpse Reclaimer**: clears corpses in its radius.
  - **Soul Anchor**: throws a random monster in its radius into a Cullis Gate, which turns it into essence.
  - **Road Camp**: speeds up road building around it.
  - **Foreman's Post**: builders stop crowding onto a site that needs only a couple of hits, take the
    nearest site first, and can focus on one build tab.
  - **Soul Lantern** (beta, off by default): lures the souls of the dead toward it, so they are easier
    to resurrect.
- **Target priority**: pick a favourite monster type for a tower right in its panel.
- **Configurator**: every setting with a description, its default and the vanilla value. Each new
  building can be switched off.

## Install

1. Download `tilta-<version>.zip` from [Releases](../../releases/latest).
2. Unpack it into an empty folder outside the game folder.
3. Windows: double-click `install.bat`. macOS: run `./install.command` in Terminal.
   Linux: run `sh install.command`.

Full guide and troubleshooting: [INSTALL.md](INSTALL.md).

The release does not contain the game's files. The installer rebuilds `Core.jar` from your own
vanilla `Core.jar` plus the mod's changes, checks every changed entry against its checksum, keeps
the original as `Core.jar.vanilla`, and only then replaces the game's file. If anything does not
match, it stops and changes nothing.

## Settings

Run `TiltaConfig.bat` (Windows), `TiltaConfig.command` (macOS) or `TiltaConfig.sh` (Linux) from the
game folder, or edit `tilta.properties` there. Saved changes reach the game within a second.

## Uninstall

Run `uninstall.bat` (Windows) or `./uninstall.command` (macOS, Linux). It puts the original
`Core.jar` back. Saves that contain Tilta buildings load only while Tilta is installed, so
demolish those buildings first in saves you want to keep playing without the mod.

## Source code

Tilta patches the game's own classes, and its build tree currently contains decompiled game code,
which is not ours to publish. The source will appear here once the build works from your own copy
of the game instead.

## Legal

Rise to Ruins, its code and its art belong to its developer. Tilta is an unofficial fan mod and is
not affiliated with or endorsed by the developer. Releases ship only the mod's changes; the
installer applies them to your own copy of the game. The mod's own code is under the
[MIT license](LICENSE).
