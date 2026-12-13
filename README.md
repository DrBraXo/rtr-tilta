# Tilta 2.20.6 for Rise to Ruins

Tilta is an unofficial mod for [Rise to Ruins](https://store.steampowered.com/app/328080/)
(Update 2d, the current Steam version). It adds tower tuning, seven new buildings, a target
choice for towers and a settings window. One release works on Windows, macOS and Linux.

## About

Hi! I wanted to give Rise to Ruins more to build and more to play with: new buildings and new
mechanics. Personally, I wanted the game to lean more towards tower defense, with fewer moments
where you have to deal with every enemy by hand.

I built this mod and decompiled the game with the help of Claude Code. The ideas are mine, but
without AI I would never have gotten into modding at all.

The default settings are tuned for my own play style, and so far I'm the only one who has played
with the mod. So suggestions, bug reports and anything that feels rough or unfinished are very
welcome: just open an issue here.

That's also why the mod comes with a configurator (thanks again, Claude Code): every setting has
a description, its default and the vanilla value, so everyone can make the game interesting for
themselves. The new towers make the game somewhat easier, so enemy pressure is raised by default.
Turn it down or up to taste.

And you can always go back to vanilla: the uninstaller restores the original game files 🙂
(Saves that contain Tilta buildings need the mod to load, so demolish those buildings first if you
want to keep playing such a save without it.)

## Features

- **Tuning dials**: damage, firing range and attack speed of your towers, plus monster pressure
  and monster health for difficulty. Every Tilta tower also has its own base radius, applied before
  those multipliers. Changes apply while the game runs, no restart needed.
- **New buildings**, most of them with upgrades:
  - **Support Beacon**: boosts the damage, attack speed and range of towers around it, paid in essence.
  - **Water Catapult**: splash shots of dirty water that stop fire elementals regenerating; at the top
    stage it throws ice, which slows fire elementals, specters and drones.
  - **Corpse Reclaimer**: clears corpses in its radius.
  - **Soul Anchor**: throws a random monster in its radius into a Cullis Gate, which turns it into essence.
  - **Road Camp**: speeds up road building around it.
  - **Foreman's Post**: builders stop crowding onto a site that needs only a couple of hits, take the
    nearest site first, and can focus on one build tab or build in a completely random order.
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

Tilta replaces game classes inside `Core.jar`, so it cannot be combined with other mods that do the
same, such as RtR Additional Options: whichever is installed last takes those classes over. If Tilta
buildings show no description and cannot be placed, see Troubleshooting in
[INSTALL.md](INSTALL.md#troubleshooting).

## Settings

Run `TiltaConfig.bat` (Windows), `TiltaConfig.command` (macOS) or `TiltaConfig.sh` (Linux) from the
game folder, or edit `tilta.properties` there. Saved changes reach the game within a second.

## Uninstall

Run `uninstall.bat` (Windows) or `./uninstall.command` (macOS, Linux). It puts the original
`Core.jar` back. Saves that contain Tilta buildings load only while Tilta is installed, so
demolish those buildings first in saves you want to keep playing without the mod.

## Building from source

Tilta edits some of the game's own classes. This repository holds only the mod's code: the game
classes it edits are decompiled on your machine from your own copy of the game, and `patch.py`
applies the mod's edits to them. Decompiled game code never leaves your machine (`.gitignore`).

Requirements: bash, Python 3, `zip` and `unzip`, a JDK 9 or newer (it builds Java 8 bytecode),
[CFR 0.152](https://github.com/leibnitz27/cfr/releases/tag/0.152) and Rise to Ruins Update 2d.

    bash prepare.sh "<game folder>/Core.jar" cfr-0.152.jar
    bash build.sh

If Tilta is already installed, pass `Core.jar.vanilla` from the game folder instead of `Core.jar`.
`prepare.sh` checks that the jar is vanilla Update 2d and that CFR is exactly 0.152: the patch
anchors match that version's output. `build.sh` leaves the mod in `dist/`: the full `Core.jar`, the
delta and manifest the installers use, and the configurator. `bash run-tests.sh` runs the self-tests
and checks (Pillow is needed for the sprite checks).

What is where:

- `src/rtr/tilta/`: the mod's systems (settings, targeting, aura, foreman, profiler, texts);
  the new buildings, their flags and missiles live next to the game's own classes in `src/rtr/`.
- `patch.py`: every edit of a game class, as anchor and replacement text against CFR output.
  The anchors are small fragments of decompiled game code, as in any source patch.
  `vanilla-classes.txt` lists the game classes it touches.
- `configurator/`, `config/schema.json`: the settings window and the settings it shows.
- `install.*`, `uninstall.*`, `make_delta.py`, `stage-release.sh`, `package.sh`: release and installers.
- `verify.py`, `test/`, `test-*.sh`, `sim_*.py`: checks, self-tests and small simulations.
- `docs/DEVLOG.ru.md`: the development log in Russian, with design notes and post-mortems of every
  bug that reached a player.

## Legal

Rise to Ruins, its code and its art belong to its developer. Tilta is an unofficial fan mod and is
not affiliated with or endorsed by the developer. Releases ship only the mod's changes; the
installer applies them to your own copy of the game, and the source build decompiles your own copy.
The mod's own code is under the [MIT license](LICENSE); it does not cover the game.
