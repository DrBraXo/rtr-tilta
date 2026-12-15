# Changelog

## 2.20.8

- The selected-tower panel no longer runs past its frame for any tower. With a second missile (Ice
  Ballista and the like) the Uncharged Damage block is one line under the Charged block, such as
  "Uncharged Piercing (144-230)", which saves a heading and a gap. The "Tilta: DMG / RNG / SPD" line,
  the same on every tower and already counted in the damage numbers, is drawn last and only while it
  still fits above the frame.

## 2.20.7

- The selected Ice Catapult panel fits again: the beacon line used to run off its bottom. The
  catapult's damage is one "Damage" block with an Ice and a Water line instead of separate Charged
  and Uncharged blocks, and Tilta's beacon and non-shooting-tower lines take 12 px like the other
  text lines (Target keeps 16 for its icon). Vanilla towers keep their layout.

## 2.20.6

- Foreman's Post: a "Completely random" focus mode, the last one on the chevron button. Builders and
  haulers take construction sites in a random order, ignoring the build priorities and the
  nearest-site rule. A builder keeps the site it picked until the work is done, so nothing is left
  half-built by the shuffling. The cap on builders per site stays.

## 2.20.5

- The Water Catapult's firing range is a setting, `catapult.range`, 15 tiles by default; it was a
  fixed 14. It is the base range: `tower.range.multiplier` and the beacon aura apply on top of it.
  The configurator shows it as Water Catapult > Firing range; the floor is 4, because the catapult
  never aims closer than 3 tiles.
- Radius settings of Tilta towers apply without a restart. The towers read the setting at once, but
  the range circle in their panel and the vanilla target search kept the radius from game start.

## 2.20.4

- Building descriptions are shorter and fit every panel that shows them. The Soul Anchor's text ran
  out of the build-menu panel, the Water Catapult's ran far outside the tooltip over a placed
  building, and three upgrade texts overlapped "Construction Requirements" in the upgrade panel.
  Lengths were measured with the game's own text wrapping; `verify.py` now rejects texts that would
  not fit. A few claims that were no longer true were corrected: Soul Anchor upgrade timings,
  Sanctuary rescues villagers only, and the Forge and Metronome beacons raise both bonuses.
- At startup Tilta checks that its game classes in `Core.jar` are still its own, against checksums
  written at build time. Another mod that patches `Core.jar`, such as RtR Additional Options, can
  replace some of them. If it has, the game log lists them in `[tilta] WARNING:` lines with the fix.
  Such mods cannot be combined with Tilta. README and INSTALL.md say so.
- Configurator: the building switches' hints start with "When off," instead of a bare "Off:", which
  read like the current state.
- Build menu: descriptions of up to five lines get exactly the vanilla space again. Tilta's support
  for longer texts had moved vanilla five-line descriptions 6 px down.

## 2.20.3

- The Soul Lantern moved to the Magic page of the build menu, next to the Reliquary, and the Road
  Camp moved to Civics, next to the Way Maker Shack. Both had landed on Defense > Miscellaneous only
  because that was the next free cell. In Skirmish, Civics gets a second page for the camp.
- The Foreman's Post focus modes follow the build tabs, so "Magic" now includes the Soul Lantern and
  "Civics" the Road Camp; "Defense" no longer pushes them forward.
- The README in the download is now English; the Russian development log lives in `docs/`.

## 2.20.2

The source code is public. No gameplay changes: same features and settings as 2.20.1.

- The repository holds the mod's full source. The game classes the mod edits are decompiled from
  your own copy of the game by `prepare.sh` and patched by `patch.py`; see "Building from source"
  in the README.
- The first version's seven files moved from Fernflower to CFR, so the whole build needs a single
  decompiler. Every class was compared with the previous build: the mod's edits are the same; only
  equivalent decompiler constructs in vanilla code and the line-number tables differ.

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
