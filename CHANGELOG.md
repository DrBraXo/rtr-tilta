# Changelog

## 2.20.1

Fixes from a code review:

- Soul Anchor, Maw branch: no longer sacrifices the same monster twice in one cycle, which paid
  double essence, god XP and gate instability for one soul.
- Corpse Reclaimer keeps its configured period. The random delay was re-rolled every tick, so the
  cycle ran at about 70 ticks instead of 60-120.
- Support Beacon now speeds up the Static tower and boosts its damage. Before, it charged essence
  for Static and gave it only range.
- Defense > Miscellaneous has six cells again, like every other page of the build menu.
- Installer: a foreign `Core.jar` (a game update or another mod) next to the vanilla backup of an
  earlier install is no longer silently replaced; the installer stops instead. With `--force` /
  `-Force` it now says that this `Core.jar` will not be backed up.
- macOS without Command Line Tools: the installer no longer stops right after replacing
  `Core.jar` when `python3` is only the system stub. It finishes and says how to get the building
  names.
- The configurator reads `on`, `1`, `yes` and whole numbers the same way the game does.
- Foreman's Post also sorts two sites of the same type nearest-first.

## 2.20.0

First public build:

- The release no longer ships the game's `Core.jar`. The installers rebuild it from your vanilla
  jar plus the mod's changes and check every entry.
- `TiltaConfig`, a settings window with a description, default and vanilla value for every setting.
- Every new building can be switched off. The Soul Lantern is now a beta and starts switched off.
- New defaults: difficulty x1.5; towers x1.15 damage, x1.15 range, x1.1 attack speed.

Earlier versions were private builds.
