#!/usr/bin/env python3
"""
Verification of the built Core.jar against the vanilla one.

We check exactly what can silently break the game:
  1. MANIFEST.MF matches byte for byte (otherwise the jar-in-jar loader will not find Rsrc-Main-Class);
  2. all eight nested jars are in place and unchanged;
  3. EXACTLY the expected set of classes changed, nothing extra was lost;
  4. all our classes have major version 52 (Java 8);
  5. the patched classes really contain references to rtr/tilta/Tilta.

IMPORTANT about adding new checks: they MUST go at the end of the file, before the
summary is printed. The image checks block is wrapped in try/except ImportError (PIL may
be missing), and three times in a row a new check ended up inside that try — the file
stopped parsing with SyntaxError "expected except or finally".
"""
import json
import pathlib
import re
import sys
import subprocess
import tempfile
import shutil
import zipfile

ROOT = pathlib.Path(__file__).parent
VANILLA = ROOT / "vanilla/Core.jar"
DIST = ROOT / "dist/Core.jar"

# The set is computed from build/ rather than hardcoded: there are already over thirty classes,
# and a hand-written list became a source of false failures on every change.
# The point of the check stays the same: nothing may get into the jar beyond
# what we actually compiled.
BUILD = ROOT / "build"

# The non-classes the build puts into the jar: the mod version for the configurator and
# the class manifest for the startup integrity check (2.20.4).
MOD_RESOURCES = {"tilta/version.txt", "tilta/classes.sha256"}
_built = {
    str(f.relative_to(BUILD)).replace("\\", "/")
    for f in BUILD.rglob("*.class")
} | {r for r in MOD_RESOURCES if (BUILD / r).is_file()}

# Classes that must reference our code. The rest are rebuilt entirely
# from the decompiled source: their bytes differ from vanilla on their own.
MUST_REFERENCE_TILTA = {
    "rtr/objects/towerhead/towerheadflags/TowerHeadFlags.class",
    "rtr/missiles/MissileBase.class",
    "rtr/gui/states/shared/RightObjectDescriptionPanel.class",
    "rtr/gui/states/playstate/SelectedObjectPanel.class",
    "rtr/objects/towerhead/TowerBase.class",
    # PlayState is not here: it calls cycleTiltaFavourite() on the tower,
    # not Tilta directly. Its patch is checked in SEMANTIC_CHECKS.
}

# Direct semantic checks: file -> what must be in it.
SEMANTIC_CHECKS = {
    "rtr/map/MapTilesLoader.class": [b"tiltaUnknownTiles"],
    "rtr/map/MapTilesLoader$TileSet.class": [
        b"SUPPORT_BEACON", b"CORPSE_RECLAIMER", b"SOUL_ANCHOR",
        b"SUPPORT_BEACON_UPGRADE_2", b"CORPSE_RECLAIMER_UPGRADE_2", b"SOUL_ANCHOR_UPGRADE_2",
        # fourth tier: three branches per tower, like the vanilla ones
        b"SUPPORT_BEACON_UPGRADE_3_FIRE", b"SUPPORT_BEACON_UPGRADE_3_LIGHTNING",
        b"CORPSE_RECLAIMER_UPGRADE_3_POISON", b"SOUL_ANCHOR_UPGRADE_3_ICE",
        # 2.19.0: water catapult, four stages at rangePosition 99
        b"WATER_CATAPULT_UPGRADE_1", b"WATER_CATAPULT_UPGRADE_2", b"WATER_CATAPULT_UPGRADE_3_ICE",
    ],
    "rtr/objects/towerhead/TowerBase$TowerType.class": [
        b"SUPPORT_BEACON", b"CORPSE_RECLAIMER", b"SOUL_ANCHOR", b"WATER_CATAPULT",
    ],
    # TILTA-PATCH-12: the favourite target is stored in the object, otherwise it dies on
    # every tower upgrade, since createTower() builds a new TowerBase from scratch
    "rtr/objects/ObjectBase.class": [
        b"TowerSupportBeacon", b"TowerCorpseReclaimer", b"TowerSoulAnchor", b"TowerWaterCatapult",
        b"tiltaFavourite", b"getTiltaFavourite", b"setTiltaFavourite",
        # TILTA-PATCH-14: the gate instability cap lives in the object
        b"tiltaGateLimit", b"cycleTiltaGateLimit",
        # the saved percentage is pulled to the current ladder of modes,
        # otherwise an old save keeps the tower on the previous setting forever
        b"normalizeGateLimit",
    ],
    "rtr/objects/towerhead/TowerBase.class": [
        b"auraExtraTicks", b"tiltaFavourite", b"setTiltaFavourite",
    ],
    "rtr/objects/towerhead/TowerBow.class": [b"pickFavourite"],
    "rtr/objects/towerhead/TowerBallista.class": [b"pickFavourite"],
    "rtr/objects/towerhead/TowerGodBow.class": [b"pickFavourite"],
    # mob icon next to the Target label: drawn with the same renderSprite
    # the game uses for icons in the statistics panel
    "rtr/gui/states/playstate/SelectedObjectPanel.class": [
        b"tiltaTarget", b"Target: ", b"iconMob", b"renderSprite", b"setTiltaToolTipAbove",
        b"getTargetMobGroups", b"getMissileType",
        b"tiltaGate", b"Gate load: ", b"gateLimitLabel",
        # second line: the actual gate load and throughput
        b"Gate: ", b"tiltaGateStatus",
        # 2.19.0: catapult line and damage with the projectile type multiplier
        b"tiltaPanelLine", b"tiltaShotDamageMultiplier",
    ],
    # the T button tooltip is drawn above the cursor, otherwise it lands on the Target line
    "rtr/gui/buttons/GUIToolTipOverlay.class": [b"renderToolTipAbove", b"tiltaFrame"],
    "rtr/gui/buttons/GUIButton.class": [b"renderToolTipAbove", b"setTiltaToolTipAbove"],
    # vanilla enum constants must keep their order: 17 places call LEFT
    "rtr/gui/buttons/GUIToolTipOverlay$ToolTipPosition.class": [b"LEFT", b"RIGHT"],
    # hover description: both towers must be in the setHighlightedObject chain
    "rtr/gui/states/shared/RightObjectDescriptionPanel.class": [
        b"panelSupportBeacon", b"panelCorpseReclaimer", b"panelWaterCatapult", b"tiltaShotDamageMultiplier",
    ],
    "rtr/gui/states/playstate/RightPanel.class": [
        b"panelSupportBeacon", b"panelCorpseReclaimer",
        # TILTA-PATCH-16: the Soul Lantern button, on the Magic page since 2.20.3
        b"panelSoulLantern",
        b"panelWaterCatapult",
    ],
    "rtr/states/PlayState.class": [
        b"cycleTiltaFavourite", b"panelSupportBeacon", b"panelCorpseReclaimer", b"panelSoulAnchor",
        b"panelWaterCatapult",
    ],
    # Soul Anchor: the sacrifice goes through vanilla sacrificeToCullisGate, not through
    # a death I made up; the check catches a substituted mechanic
    "rtr/objects/towerhead/TowerSoulAnchor.class": [
        b"sacrificeToCullisGate", b"isCullisGate", b"move",
        # TILTA-PATCH-13: fourth tier branches
        b"runSanctuary", b"getThreatMap", b"runToll",
        # without visual feedback the tower worked silently and it was unclear
        # whether it fired at all
        b"runGrabEffects", b"newConstrictingEnergyRing", b"newEnergyBeam", b"MAGIC_RECALL",
        # the cap is computed AHEAD, otherwise a single 2000 sacrifice breaks the limit
        b"instabilityCost", b"tiltaGateStatus",
        # The panel must name the reason it is idle. When the status looked for a gate
        # WITH the cap applied, with hot gates it wrote "no gate in range":
        # the player saw four intact gates nearby and thought the tower was broken.
        # coolestGate searches WITHOUT the cap, cheapestVictimCost says how long to wait.
        b"coolestGate", b"cheapestVictimCost",
        # all panel numbers are computed over ALL gates: with one gate the old
        # version was right, with four it lied about both the rate and the wait
        b"scanGates",
        # the essence fee per soul is the only cost that grows with
        # the number of gates; without it the instability cap stops limiting anything
        b"soulAnchorEssencePerSoul", b"decreaseEnergy",
        # the prey is picked to fit the gate's remaining room: otherwise a random level 5 mob
        # (2000 each, a quarter of the bar) cancelled the cycle even with a weak one nearby
        b"bestHeadroom",
    ],
    "rtr/objects/towerhead/TowerSupportBeacon.class": [b"runConduit", b"conduitEnergyPerTower"],
    # TILTA-PATCH-15: the only place where the mod touches the game's own difficulty.
    # The multiplier must sit on the FINAL daily rate: earlier in the chain there is
    # a quadratic corruption boost, and the same 5% would turn into 10-14%.
    "rtr/spawning/SpawnModule.class": [b"monsterPressure", b"rtr/tilta/Tilta"],
    # TILTA-PATCH-16: Soul Lantern. The lure lives on the GHOST's side, in AIWander:
    # it is a choice of wander target, not a building action, so the house has not
    # a single line of per-tick logic. The checks keep both halves in place.
    # lanternLureWeight moved from AIWander to TiltaLantern: the roll is now weighted by
    # distance, and which house is closer is unknown from outside
    "rtr/mobs/ai/AIWander.class": [b"TiltaLantern", b"GHOST"],
    "rtr/tilta/TiltaLantern.class": [
        # TILTA_SOUL_WARDEN stays (prayBlocked separates the professions), but
        # getCurrentWorkers is REMOVED from here: this same check used to REQUIRE it,
        # i.e. it pinned the bug, a global profession counter by which one
        # warden anywhere lifted the penalty from all houses. Now the house staff
        # is its tank, and the check requires a smooth curve from the tank.
        b"TILTA_SOUL_WARDEN", b"lanternTankPenalty",
        # The call radius is ITS OWN, not the building's vanilla baseRange: baseRange is
        # the village radius, isInRange of all buildings is computed from it. While they were
        # one number, the house at stage three announced 56, a castle level.
        b"lanternLureRadius",
        # the call is heard across the whole map, but the weight grows with distance
        b"lanternLureWeight", b"randomInt",
        # A list of houses, NOT a full pass over the map objects. Measurements on the player's
        # save: 1395 objects, a call from the ghost AI, and on top of that it sat inside
        # the AIWander retry loop; the Mob section cost 30 ms per frame with a
        # maximum of 610 ms, regularly in every window. The check holds exactly this.
        b"getTiltaLanterns",
    ],
    "rtr/mobs/jobs/MobJobBase$MobJobType.class": [b"TILTA_SOUL_WARDEN", b"WAY_MAKER"],
    # The warden must have a vanilla job, otherwise the villager will not go to the house
    # at all: in vanilla employment is set by the canWorker* flags, not by custom AI.
    "rtr/mobs/jobs/MobJobSoulWarden.class": [b"GHOST_DUST", b"canWorkerStore"],
    "rtr/objects/objectflags/village/SoulLanternFlags.class": [
        b"TILTA_SOUL_WARDEN", b"GHOST_DUST", b"GOLD_INGOT",
        b"SOUL_LANTERN_UPGRADE_1", b"SOUL_LANTERN_UPGRADE_2",
    ],

    # Fallback strings inside the mod: without them an unpatched text.yml shows
    # the player the raw key object.building.<...>.name instead of the building name
    "rtr/tilta/TiltaText.class": [
        b"Pyre Reclaimer", b"Forge Beacon", b"Conduit Beacon",
        b"Sanctuary Anchor", b"Toll Anchor", b"object.building.soulAnchor.fire.name",
        b"Makeshift Water Catapult", b"Ice Catapult", b"object.building.waterCatapult.ice.name",
    ],
    # 2.19.0: water catapult. Factories and the head: without them the building will not stand
    # or will stand without a tower; the tower must charge from bucket trips and rain through
    # TiltaCatapult (the self-test checks them), not with its own formulas.
    "rtr/objects/objectflags/ObjectFlagFactory.class": [b"WaterCatapultFlags"],
    "rtr/objects/towerhead/towerheadflags/TowerHeadFlagFactory.class": [b"WaterCatapultTowerHeadFlags"],
    "rtr/map/tileSets/objects/WaterCatapult.class": [b"rtr/tilta/TiltaText", b"Upgrade3Ice"],
    "rtr/objects/towerhead/towerheadflags/WaterCatapultTowerHeadFlags.class": [
        b"catapultEssencePerShot", b"catapultRange", b"REINFORCED_WATER_CATAPULT_SHOT", b"ICE_CATAPULT_SHOT",
        b"HEAVY_WATER_CATAPULT_SHOT", b"MONSTER",
    ],
    "rtr/objects/objectflags/towers/WaterCatapultFlags.class": [
        b"DIRTY_WATER_BUCKET", b"WATER_MASTER", b"WELL", b"ESSENCE_COLLECTOR",
        b"WATER_CATAPULT_UPGRADE_1", b"WATER_CATAPULT_UPGRADE_2", b"WATER_CATAPULT_UPGRADE_3_ICE",
        b"canAcceptEssence", b"energyMax",
    ],
    "rtr/objects/towerhead/TowerWaterCatapult.class": [
        b"shotsFromWater", b"usesForShots", b"decreaseDirtyWater", b"increaseAmmo",
        b"RainCharge", b"isRaining", b"catapultRainTicksPerShot",
        b"towerCandidates", b"pickFavourite", b"densestTarget", b"inDeadZone", b"SLING_FIRE",
    ],
    "rtr/map/tileSets/objects/SoulAnchor.class": [b"rtr/tilta/TiltaText"],
    # The Barrow pays in faith, not items: vanilla influenceFaithInArea
    # plus god XP. The rite must run on its own barrowRiteTicks timer,
    # otherwise it turns into a constant stream of faith from every corpse.
    "rtr/objects/towerhead/TowerCorpseReclaimer.class": [
        b"CAPTURING_SOULS", b"pyreDamage",
        b"influenceFaithInArea", b"barrowRiteTicks", b"barrowFaithRadius",
        # A corpse with a bound soul must not be touched: the occultist captures the soul from the CORPSE
        # (AICaptureSoul.findWork takes getDeadMobsByGroups(VILLAGER) and requires
        # getBoundGhostBody() != null). While the tower also harvested villager corpses, the souls
        # kept wandering forever and the reliquary never filled.
        b"getBoundGhostBody",
        # and only enemy corpses: one check for a bound soul is not enough, because
        # the ghost is created inside AIDeath, i.e. ALREADY after isDead()
        b"MONSTER", b"getMobGroup", b"getDecayTick",
    ],
    "rtr/objects/objectflags/towers/SoulAnchorFlags.class": [
        b"EERIE_VESSEL", b"CRYLITHIUM", b"IRON_INGOT", b"BOARD", b"WOOD", b"ROCK",
        b"SOUL_ANCHOR_UPGRADE_1", b"SOUL_ANCHOR_UPGRADE_2",
        # essence tank: without canAcceptEssence carriers will not deliver essence,
        # the tank stays empty forever, and the tower simply stops working
        b"canAcceptEssence", b"energyMax",
    ],
    # a dead key came back to life: the beacon aura now really multiplies damage;
    # TILTA-PATCH-11: flight range follows the targeting radius;
    # without tiltaAdvanceTick the projectile again starts slowing down on the vanilla
    # schedule and the tower will waste ammo on an unreachable target
    "rtr/missiles/MissileBase.class": [
        b"auraDamageFor", b"missileReachMultiplier",
        b"applyTiltaTowerRange", b"restoreTiltaTickScale", b"tiltaAdvanceTick",
    ],
    # Static hits without a projectile, so the damage multiplier is applied right in the tower
    "rtr/objects/towerhead/TowerStatic.class": [b"rtr/tilta/Tilta", b"scaleUp", b"VILLAGER"],
    # Cost in the magic category palette (ROCK / CUT_STONE / CRYSTAL / CRYLITHIUM),
    # plus stages: without nextUpgradeType the upgrade button will not appear in the panel.
    # Keys are merged deliberately: the same dict key twice is a silently
    # lost check, Python would keep only the last one.
    "rtr/objects/objectflags/towers/SupportBeaconFlags.class": [
        b"ROCK", b"CUT_STONE", b"CRYSTAL", b"CRYLITHIUM", b"IRON_INGOT", b"ESSENCE_ALTAR",
        b"SUPPORT_BEACON_UPGRADE_1", b"SUPPORT_BEACON_UPGRADE_2",
    ],
    "rtr/objects/objectflags/towers/CorpseReclaimerFlags.class": [
        b"ROCK", b"CUT_STONE", b"CRYSTAL", b"ESSENCE_COLLECTOR",
        b"CORPSE_RECLAIMER_UPGRADE_1", b"CORPSE_RECLAIMER_UPGRADE_2",
    ],
}

# Guard against repeating this same mistake: compare the number of declared keys
# in the source with the number of keys in the dict. Python eats a duplicate silently.
def _assert_no_duplicate_keys(dict_name, d):
    import re
    src = pathlib.Path(__file__).read_text(encoding="utf-8")
    start = src.index(dict_name + " = {")
    depth = 0
    for i in range(start, len(src)):
        if src[i] == "{":
            depth += 1
        elif src[i] == "}":
            depth -= 1
            if depth == 0:
                break
    declared = re.findall(r'^\s{4}"([^"]+)":', src[start:i], re.M)
    if len(declared) != len(d):
        dupes = [k for k in set(declared) if declared.count(k) > 1]
        raise SystemExit(f"  FAIL в {dict_name} дубликат ключа: {dupes or declared}")


_assert_no_duplicate_keys("SEMANTIC_CHECKS", SEMANTIC_CHECKS)

# All three of our buildings must redeclare towerType in configConstruction,
# otherwise during an UPGRADE the panel treats them as non-towers: the target
# priority and gate cap buttons disappear, and baseRange drops to zero. We check the
# source, not the class: in bytecode the configConstruction branch is indistinguishable
# from configBuilt.
def _check_construction_keeps_tower():
    bad = []
    # On upgrade the catapult also needs the barrel, ammo and the water carrier slot: without them
    # it stops charging while under construction, and the water carrier pool loses a slot.
    extra = {"WaterCatapultFlags": ("this.ammoMax", "this.canBuildingFire", "this.workersProvided")}
    for name in ("SupportBeaconFlags", "CorpseReclaimerFlags", "SoulAnchorFlags", "WaterCatapultFlags"):
        src = ROOT / ("src/rtr/objects/objectflags/towers/%s.java" % name)
        if not src.is_file():
            bad.append(name + " (нет файла)")
            continue
        text = src.read_text(encoding="utf-8")
        start = text.find("protected void configConstruction()")
        end = text.find("protected void configBuilt()")
        body = text[start:end] if start >= 0 and end > start else ""
        if any(n not in body for n in ("this.towerType", "this.towerCoordinates") + extra.get(name, ())):
            bad.append(name)
    return bad


_construction_bad = _check_construction_keeps_tower()

# What must NOT be in the class. Catches a cost rollback to old values and
# two branches collapsing into one.
FORBIDDEN = {
    # hasFillArt with a single-column sprite sheet = a guaranteed NPE in
    # getTileLayer as soon as essence gets into the building. Learned the hard way.
    "rtr/objects/objectflags/towers/SoulAnchorFlags.class": [b"hasFillArt"],
    "rtr/objects/objectflags/towers/SupportBeaconFlags.class": [b"WOOD", b"BOARD", b"hasFillArt"],
    # CRYLITHIUM was deliberately removed from the ban: the fourth tier requires it, just as
    # vanilla BOW_TOWER_UPGRADE_3_* adds CRYLITHIUM to the third tier cost.
    # Wood, planks and iron are still foreign to the magic category.
    "rtr/objects/objectflags/towers/CorpseReclaimerFlags.class": [
        b"WOOD", b"BOARD", b"IRON_INGOT", b"hasFillArt",
        # a soul urn is the most expensive item in the game (baseValue 5000). While
        # the branch handed them out, the tower was a printing press: 4-18 urns per night.
        # This building no longer touches full or empty urns, and the ban
        # is here so the mechanic cannot come back by oversight.
        b"EERIE_VESSEL",
    ],
    "rtr/objects/towerhead/TowerCorpseReclaimer.class": [b"EERIE_VESSEL"],
    # The Soul Lantern is not a tower: with towerType the panel would draw empty damage
    # and reload lines and a target priority button with nothing to choose.
    "rtr/objects/objectflags/village/SoulLanternFlags.class": [b"towerType", b"hasFillArt"],
}

# tilta.properties must be pure ASCII. Java 8 reads .properties as
# ISO-8859-1, the installer on Windows PowerShell 5.1 runs in the console's ANSI
# code page, and the game prints its log in the POSIX locale: any Cyrillic in the file
# turns into garbage in at least one of the three places. The check is here
# because I already broke this once by writing Russian comments into it.
_cfg = ROOT / "tilta.properties"
_cfg_bytes = _cfg.read_bytes() if _cfg.is_file() else b""
_non_ascii = [i for i, c in enumerate(_cfg_bytes) if c > 0x7F]

errors = []
notes = []
# Checks that did NOT run (no PIL, no pwsh). Before 2.14.3 they sat in
# notes and printed as "ok": a skip looked like a passed check.
# Now they print as "skip", and with TILTA_VERIFY_STRICT=1 (that is how package.sh
# calls it when releasing) any skip is a failure: no release ships without checks.
skips = []


def fail(msg):
    errors.append(msg)


def major_version(data: bytes) -> int:
    return int.from_bytes(data[6:8], "big")


with zipfile.ZipFile(VANILLA) as van, zipfile.ZipFile(DIST) as dist:
    van_names = {i.filename for i in van.infolist() if not i.is_dir()}
    dist_names = {i.filename for i in dist.infolist() if not i.is_dir()}

    # 1. manifest
    if van.read("META-INF/MANIFEST.MF") != dist.read("META-INF/MANIFEST.MF"):
        fail("MANIFEST.MF изменился — jar-in-jar loader сломается")
    else:
        notes.append("MANIFEST.MF идентичен")

    # 2. nested jars
    nested = sorted(n for n in van_names if n.endswith(".jar"))
    if len(nested) != 8:
        fail(f"ожидал 8 вложенных jar-ов, нашёл {len(nested)}")
    for n in nested:
        if n not in dist_names:
            fail(f"потерян вложенный jar: {n}")
        elif van.read(n) != dist.read(n):
            fail(f"вложенный jar изменился: {n}")
    notes.append(f"вложенных jar-ов на месте: {len(nested)}")

    # 3. contents
    lost = van_names - dist_names
    if lost:
        fail(f"пропали записи из ванили: {sorted(lost)[:5]}")

    added = dist_names - van_names
    changed = {n for n in (van_names & dist_names) if van.read(n) != dist.read(n)}
    changed.discard("META-INF/MANIFEST.MF")
    touched = added | changed

    if not _built:
        fail("build/ пуст — verify запущен до компиляции?")
    unexpected = touched - _built
    if unexpected:
        fail(f"в jar попало то, чего нет в build/: {sorted(unexpected)[:5]}")
    else:
        notes.append(f"состав совпал с build/: {len(added)} новых, {len(changed)} изменённых")

    missing = _built - touched
    if missing:
        fail(f"скомпилировано, но не попало в jar: {sorted(missing)[:5]}")

    notes.append(f"всего записей: ваниль {len(van_names)}, сборка {len(dist_names)}")

    # major version + required references
    for name in sorted(n for n in touched if n.endswith(".class")):
        data = dist.read(name)
        if major_version(data) != 52:
            fail(f"{name}: major version {major_version(data)}, нужен 52 (Java 8)")
        if name in MUST_REFERENCE_TILTA and b"rtr/tilta/Tilta" not in data:
            fail(f"{name}: нет ссылки на rtr/tilta/Tilta — патч не применился")
    notes.append(f"major version 52 у всех {len(touched)} затронутых классов")

    # Mod version for the configurator: the jar and tilta-settings.json next to it must carry
    # the README title version, else the configurator wrongly says descriptions are from another version.
    _readme_version = re.search(r"^# Tilta (\S+)", (ROOT / "README.md").read_text(encoding="utf-8"), re.M).group(1)
    _jar_version = dist.read("tilta/version.txt").decode("utf-8").strip() if "tilta/version.txt" in dist_names else None
    _settings_file = DIST.parent / "tilta-settings.json"
    _settings_version = (json.loads(_settings_file.read_text(encoding="utf-8")).get("modVersion")
                         if _settings_file.is_file() else None)
    if _jar_version != _readme_version or _settings_version != _readme_version:
        fail(f"версия мода: README {_readme_version}, jar {_jar_version}, tilta-settings.json {_settings_version}")
    else:
        notes.append(f"версия {_readme_version} в jar и в tilta-settings.json")

    for name, needles in sorted(SEMANTIC_CHECKS.items()):
        if name not in dist_names:
            fail(f"{name}: нет в сборке")
            continue
        data = dist.read(name)
        for needle in needles:
            if needle not in data:
                fail(f"{name}: не найдено {needle.decode()}")
    notes.append(f"семантические проверки пройдены ({len(SEMANTIC_CHECKS)} файлов)")

    for name, needles in sorted(FORBIDDEN.items()):
        if name not in dist_names:
            fail(f"{name}: нет в сборке")
            continue
        data = dist.read(name)
        for needle in needles:
            if needle in data:
                fail(f"{name}: найдено запрещённое {needle.decode()}")
    notes.append(f"запретные проверки пройдены ({len(FORBIDDEN)} файлов)")

    if not _cfg.is_file():
        fail("нет tilta.properties — шаблон конфига не попадёт в архив")
    elif _non_ascii:
        line = _cfg_bytes[: _non_ascii[0]].count(b"\n") + 1
        fail(f"tilta.properties: не-ASCII байт в строке {line} "
             f"(всего {len(_non_ascii)}) — файл обязан быть чистым ASCII")
    else:
        notes.append(f"tilta.properties: чистый ASCII ({len(_cfg_bytes)} байт)")


# An empty row in a sprite sheet = a building invisible in that phase.
# Row 5 of a single-column sheet is CONSTRUCTION_PHASE_1, and when it was
# empty for Soul Anchor, the building vanished from the map for the whole start of construction,
# and the player saw it as if it had sunk into the ground.
try:
    from PIL import Image
    _empty = []
    for _f in sorted((ROOT / "assets/res/maps/base").glob("*.png")):
        _img = Image.open(_f).convert("RGBA")
        # any single-column sheet of eight cells: 2x2, catapult 3x3, 5x5, 7x7
        _cw, _ch = _img.size
        if _ch != _cw * 8:
            continue
        for _r in range(8):
            if _img.crop((0, _r * _cw, _cw, _r * _cw + _cw)).getbbox() is None:
                _empty.append("%s строка %d" % (_f.name, _r))
    if _empty:
        fail("пустые строки в листах спрайтов: " + ", ".join(_empty))
    else:
        notes.append("ни одной пустой строки в листах спрайтов")
except ImportError:
    skips.append("PIL нет, проверка листов спрайтов пропущена")


if _construction_bad:
    fail("configConstruction без towerType/towerCoordinates (у катапульты ещё ствол и водонос): "
         + ", ".join(_construction_bad) + " — во время апгрейда постройка перестанет считаться башней")
else:
    notes.append("во время апгрейда все четыре башни остаются башнями")

# Duplicate patcher insertions. PlayState.java accumulated sixteen copies of the
# G button handler, and a click cycled the mode right back to its starting value.
# The check runs on the source, not the class: in bytecode repeated calls
# of one method look legitimate and cannot be told apart from normal code.
_once = {
    "rtr/states/PlayState.java": ["cycleTiltaGateLimit", "cycleTiltaFavourite"],
}
for _name, _needles in _once.items():
    _f = ROOT / "src" / _name
    if not _f.is_file():
        fail(f"нет исходника {_name}")
        continue
    _src = _f.read_text(encoding="utf-8")
    for _n in _needles:
        _c = _src.count(_n)
        if _c != 1:
            fail(f"{_name}: {_n} встречается {_c} раз, а должен ровно один — "
                 "патчер вставил правку повторно")
notes.append("вставки патчера не задвоены")

# Minimap colour. It changed three times, each time because of a clash with another
# colour: first pure red (= the MONSTER colour), then light lavender
# (blended with purple colours and crystals on the ground). Now it is a hue shift
# of the vanilla turquoise towards green. The check keeps all three buildings on one
# colour and does not let red or purple come back.
_MINIMAP = (0, 225, 150)
for _name in ("CorpseReclaimer", "SupportBeacon", "SoulAnchor", "WaterCatapult"):
    _f = ROOT / "src/rtr/map/tileSets/objects" / (_name + ".java")
    if not _f.is_file():
        fail(f"нет тайлсета {_name}")
        continue
    _src = _f.read_text(encoding="utf-8")
    _m = __import__("re").search(r"this\.miniMapColor = new Color\(([^)]*)\);", _src)
    if _m is None:
        fail(f"{_name}: не нашёл miniMapColor")
        continue
    _raw = _m.group(1).replace(" ", "")
    if _raw != "%d,%d,%d" % _MINIMAP:
        fail(f"{_name}: цвет мини-карты {_raw}, ожидался {_MINIMAP} — "
             "все башни мода красятся одинаково, и не красным")
notes.append("цвет на мини-карте один у всех четырёх башен мода и не красный")

# Soul Lantern sheet geometry. The loader cuts the sheet as
#   getSubImage(x * objW * 16, y * objH * 16, objW * 16, objH * 16), hMax=1, vMax=8
# and, more importantly, switches on two-column fill mode on this condition alone
#   if (baseImage.getWidth() > objW * 16) hasFill = true
# So a sheet WIDER than one cell silently changes the building's mode, exactly the path
# where we already got an NPE in getTileLayer. We check the size byte for byte.
_LANTERN_TILES = 7
_LANTERN_W = _LANTERN_TILES * 16
try:
    from PIL import Image as _Img
    for _n in ("soulLantern", "soulLanternUpgrade1", "soulLanternUpgrade2"):
        for _layer in ("base", "collision", "data", "particle"):
            _f = ROOT / "assets/res/maps" / _layer / (_n + ".png")
            if not _f.is_file():
                fail(f"нет листа {_layer}/{_n}.png")
                continue
            _im = _Img.open(_f)
            if _im.size != (_LANTERN_W, _LANTERN_W * 8):
                fail(f"{_layer}/{_n}.png имеет размер {_im.size}, "
                     f"а загрузчик ждёт ровно {(_LANTERN_W, _LANTERN_W * 8)}")
    notes.append(f"листы дома созыва {_LANTERN_W}x{_LANTERN_W * 8}, fill-режим не включится")
except ImportError:
    skips.append("PIL нет, размер листов дома не проверен")

# Both installers must copy the house sprites. Without the file the game crashes while
# loading the tileset, and this is exactly the class of bug we already hit with
# localization: you fix one installer, and the player is on the other system.
for _inst in ("install.ps1", "install.command"):
    _f = ROOT / _inst
    if not _f.is_file():
        fail(f"нет установщика {_inst}")
        continue
    if "soulLantern" not in _f.read_text(encoding="utf-8"):
        fail(f"{_inst} не копирует спрайты дома созыва — игра упадёт на тайлсете")
notes.append("оба установщика знают про спрайты дома")

# name and description for EVERY one of our flags classes.
#
# A missing name is not cosmetic but an instant crash: the selected building Overlay
# calls Text.getWidth(objectFlags.getName(), ...), and getWidth does
# new StringBuilder(text) and throws an NPE on null right in the render loop. That is exactly
# how the game crashed the moment a Soul Lantern was placed.
for _flags in ("towers/SupportBeaconFlags", "towers/CorpseReclaimerFlags",
               "towers/SoulAnchorFlags", "village/SoulLanternFlags", "towers/WaterCatapultFlags"):
    _f = ROOT / "src/rtr/objects/objectflags" / (_flags + ".java")
    if not _f.is_file():
        fail(f"нет флагов {_flags}")
        continue
    _src = _f.read_text(encoding="utf-8")
    for _field in ("this.name = ", "this.description = "):
        if _field not in _src:
            fail(f"{_flags}: не выставлено {_field.strip()} — Overlay упадёт с NPE "
                 "при выделении постройки")
notes.append("у всех наших построек есть name и description")

# Cost must differ between stages. An upgrade costs only the DIFFERENCE
# (initConstruction remembers totalValuesOffset = getTotalValue()), so
# the same cost on all stages means a free upgrade and an EMPTY resource list
# in the upgrade panel. That is exactly what the player saw on the Soul Lantern.
for _flags, _cases in (("village/SoulLanternFlags", ("SOUL_LANTERN_UPGRADE_1", "SOUL_LANTERN_UPGRADE_2")),
                       ("towers/CorpseReclaimerFlags", ("CORPSE_RECLAIMER_UPGRADE_1",)),
                       ("towers/SupportBeaconFlags", ("SUPPORT_BEACON_UPGRADE_1",)),
                       ("towers/SoulAnchorFlags", ("SOUL_ANCHOR_UPGRADE_1",)),
                       ("towers/WaterCatapultFlags", ("WATER_CATAPULT_UPGRADE_1",))):
    _f = ROOT / "src/rtr/objects/objectflags" / (_flags + ".java")
    if not _f.is_file():
        fail(f"нет флагов {_flags}")
        continue
    _src = _f.read_text(encoding="utf-8")
    _n = _src.count("resourceBaseValues.put")
    if _n < 6:
        fail(f"{_flags}: всего {_n} строк resourceBaseValues — цена не расписана "
             "по стадиям, апгрейд будет бесплатным и без списка ресурсов")
notes.append("цена расписана по стадиям у всех многостадийных построек")

# Colours in particle layers must be EXACT markers from getParticleInt.
#
# This layer is not a picture but an emitter map: MapTilesLoader turns the exact pixel
# colour into an effect type, and the position into the spawn point. Our buildings had
# 0,250,0 and 250,0,0 there, misses of 50,250,50 and 250,50,50, so NOTHING
# was emitted, while the layer was formally "found". The check matches every colour against
# the list of markers extracted from MapTilesLoader itself.
try:
    import re as _re
    from PIL import Image as _I
    _mtl = (ROOT / "src/rtr/map/MapTilesLoader.java").read_text(encoding="utf-8")
    _markers = set()
    for _m in _re.finditer(r"static final Color \w+ = new Color\((\d+), (\d+), (\d+)\)", _mtl):
        _markers.add((int(_m.group(1)), int(_m.group(2)), int(_m.group(3))))
    if not _markers:
        fail("не нашёл ни одного маркера частиц в MapTilesLoader")
    _pdir = ROOT / "assets/res/maps/particle"
    _files = sorted(_pdir.glob("*.png"))
    if not _files:
        fail("нет ни одного particle-слоя")
    for _f in _files:
        _im = _I.open(_f).convert("RGBA")
        # get_flattened_data appeared in Pillow 12.1, which deprecates getdata.
        # The mac has an older Pillow, so we use whatever is there.
        _flat = (_im.get_flattened_data() if hasattr(_im, "get_flattened_data")
                 else _im.getdata())
        _bad = {p[:3] for p in _flat if p[3] != 0} - _markers
        if _bad:
            fail(f"particle/{_f.name}: цвета {sorted(_bad)} не маркеры — эффекта не будет")
        # emitters in construction rows: an unfinished building must not smoke
        # or spark. In the donor layer they were in all eight rows.
        _w, _h = _im.size
        _rows = {_y // _w for _y in range(_h) for _x in range(_w)
                 if _im.getpixel((_x, _y))[3] != 0}
        _stray = _rows - {0, 7}
        if _stray:
            fail(f"particle/{_f.name}: эмиттеры в строках стройки {sorted(_stray)}")
    notes.append(f"particle-слои ({len(_files)}) — настоящие маркеры, только строки 0 и 7")
except ImportError:
    skips.append("PIL нет, particle-слои не проверены")

# data layer: a bit field by coordinates inside a tile, not a picture.
# Offset +4 in row 0 means a CROP. Scaling the donor smeared
# markers across other offsets, some landed on +4, and the building declared its
# tiles as crops: the player saw the status "poorly watered" on the house.
# And shadow: without it buildings have no vertical volume. The loader reads
# res/maps/shadow/<file>.png only if the file exists, and we did not ship it at all.
try:
    from PIL import Image as _I2
    _base = sorted((ROOT / "assets/res/maps/base").glob("*.png"))
    for _f in _base:
        _n = _f.stem
        # all footprint tiles: sheet width = objW * 16 (catapult 3, camp 5, house and foreman's office 7)
        _tiles = _I2.open(_f).size[0] // 16
        _d = ROOT / "assets/res/maps/data" / (_n + ".png")
        if not _d.is_file():
            fail(f"нет data-слоя {_n}")
        else:
            _im = _I2.open(_d).convert("RGBA")
            _crops = [(tx, ty) for ty in range(_tiles) for tx in range(_tiles)
                      if _im.getpixel((tx * 16 + 4, ty * 16))[3] > 0]
            if _crops:
                fail(f"data/{_n}.png: смещение +4 занято в {_crops} — это флаг ПОСЕВА, "
                     "постройка получит статус фермы")
        _s = ROOT / "assets/res/maps/shadow" / (_n + ".png")
        if not _s.is_file():
            fail(f"нет shadow-слоя {_n} — постройка будет без вертикального объёма")
            continue
        _sm = _I2.open(_s).convert("RGBA")
        _lens = {_sm.getpixel((x, y))[1] // 5
                 for y in range(_tiles * 16) for x in range(_tiles * 16)
                 if _sm.getpixel((x, y))[3] > 0}
        if not _lens:
            fail(f"shadow/{_n}.png пустой")
        elif not _lens <= set(range(1, 50)):
            fail(f"shadow/{_n}.png: длины {sorted(_lens)} вне ванильного диапазона 1..49")
    # The 1..49 range is taken from ALL 381 vanilla shadow layers, not from housing alone.
    # It used to be 1..8, modelled on housing (3..9) and bowTower (5), and that was
    # a latent trap: vanilla TOWERS go much longer: ballistaTower 40..43,
    # banishTower up to 28, attractTower up to 24, castle up to 49. So the check forbade
    # exactly what is normal in vanilla for a tall building.
    # the house's prayer spot: without it AIPray discards the building and the wardens
    # count as employed but stand around the map instead of working in the building
    _ld = ROOT / "assets/res/maps/data/soulLantern.png"
    if _ld.is_file():
        _lim = _I2.open(_ld).convert("RGBA")
        _pray = [(tx, ty) for ty in range(7) for tx in range(7)
                 if _lim.getpixel((tx * 16 + 11, ty * 16))[3] > 0]
        if not _pray:
            fail("data/soulLantern.png: нет точки молитвы (+11) — смотрители не придут")
        # The prayer spot MUST be on a walkable tile. Column +0, rows 0..7 are
        # blocking flags; if any one is set, a villager will not stand there,
        # pathFinder returns null, and vanilla AIPray dereferences the result before
        # checking for null. That is exactly how the game crashed three seconds after loading:
        # the first warden took the only free spot, and the second
        # got a list of blocked ones.
        _blocked_pray = [(tx, ty) for (tx, ty) in _pray
                         if any(_lim.getpixel((tx * 16, ty * 16 + r))[3] > 0 for r in range(8))]
        if _blocked_pray:
            fail(f"data/soulLantern.png: точки молитвы на непроходимых тайлах "
                 f"{sorted(_blocked_pray)} — pathFinder вернёт null и игра упадёт в AIPray")
        # There must be enough spots for the whole staff, otherwise the last worker has nowhere to stand.
        _max_workers = 0
        _lf = (ROOT / "src/rtr/objects/objectflags/village/SoulLanternFlags.java").read_text(encoding="utf-8")
        _tj = (ROOT / "src/rtr/tilta/Tilta.java").read_text(encoding="utf-8")
        _w = re.search(r"DEF_LANTERN_WORKERS\s*=\s*(\d+)", _tj)
        _ws = re.search(r"DEF_LANTERN_WORKERS_STEP\s*=\s*(\d+)", _tj)
        if _w and _ws:
            _max_workers = int(_w.group(1)) + int(_ws.group(1)) * 2
        if _max_workers and len(_pray) < _max_workers:
            fail(f"data/soulLantern.png: точек молитвы {len(_pray)}, а смотрителей "
                 f"до {_max_workers} — последним негде работать")
    notes.append(f"data без флага посева и shadow есть у всех {len(_base)} построек")
except ImportError:
    skips.append("PIL нет, data и shadow не проверены")

# both installers must copy shadow: it is a NEW folder, and without it the
# layer simply does not appear in the game, and the loader silently does without a shadow
for _inst in ("install.ps1", "install.command"):
    if "shadow" not in (ROOT / _inst).read_text(encoding="utf-8"):
        fail(f"{_inst} не копирует папку shadow — тени не доедут до игры")
notes.append("оба установщика копируют shadow")


# --- The shipped tilta.properties must know ALL keys from the code.
#
# The installer does not overwrite the player's config, it MERGES: it takes the key set and all
# comments from the shipped file, and fills in the values from the old one.
# So the shipped file is the only source of both keys and documentation, and
# if the code knows a key but the file does not, the player simply never gets that setting.
#
# The check is not theoretical: this is exactly how the whole soulLantern block (nine keys)
# never made it into the shipped file for four releases in a row. The Soul Lantern
# settings ran on default values, and there was no way to see or change them
# at all.
_tilta_src = (ROOT / "src/rtr/tilta/Tilta.java").read_text(encoding="utf-8")
_code_keys = set(re.findall(r'KEY_[A-Z0-9_]+\s*=\s*"([^"]+)"', _tilta_src))
_cfg_keys = set(re.findall(r'^([A-Za-z0-9_.]+)\s*=', _cfg.read_text(encoding="latin-1"), re.M))
_missing = sorted(_code_keys - _cfg_keys)
if _missing:
    fail("tilta.properties не знает ключей, которые знает код: " + ", ".join(_missing)
         + " — установщик берёт набор ключей из ЭТОГО файла, "
           "значит у игрока этих настроек не будет вовсе")
_stale = sorted(_cfg_keys - _code_keys)
if _stale:
    fail("в tilta.properties есть ключи, которых нет в коде: " + ", ".join(_stale))
notes.append(f"tilta.properties покрывает все {len(_code_keys)} ключей кода")


# --- Prayer: the tank and the profession filter.
#
# Two breakages that added up to one observable symptom: wardens prayed at the occultists'
# altars, and the Soul Lantern stood empty.
#
# First: a building with a prayer spot MUST have energyMax > 0. AIPray
# discards a candidate on energy >= energyMax + energyInRoute, and with
# a zero tank that is always true: the building is invisible to prayer forever.
#
# Second: AIPray itself does not look at the building's workerJobType at all, so any
# second praying profession spills into other buildings. Our filter is needed, and
# it is needed in TWO places: in findWork (selection) and in pray (old assignments).
_PRAY_BUILDINGS = {
    "src/rtr/objects/objectflags/village/SoulLanternFlags.java": "soulLantern",
}
for _f in _PRAY_BUILDINGS:
    if "energyMax" not in (ROOT / _f).read_text(encoding="utf-8"):
        fail(f"{_f}: нет energyMax, а у постройки есть точка молитвы — "
             "AIPray никогда её не выберет (0 >= 0), работники уйдут в чужие здания")
_ap = ROOT / "src/rtr/mobs/ai/AIPray.java"
if not _ap.is_file():
    fail("нет src/rtr/mobs/ai/AIPray.java — фильтр профессии для молитвы не применён")
else:
    _apt = _ap.read_text(encoding="utf-8")
    _n_pray = _apt.count("TiltaLantern.prayBlocked")
    if _n_pray != 2:
        fail("AIPray.java: фильтр профессии должен стоять и в findWork, и в pray "
             f"(найдено {_n_pray} из 2)")
    # Vanilla NPE: getBuildingAtLocation(prayingSpot) stood ONE LINE ABOVE the
    # prayingSpot != null check, and getBuildingAtLocation(OrderedPair) immediately calls
    # o.getX(). The path to the prayer spot can disappear for any building at any
    # moment, so the order must stay fixed.
    if "ObjectBase thisBuilding = this.object.getBuildingAtLocation(prayingSpot);" in _apt:
        fail("AIPray.java: getBuildingAtLocation(prayingSpot) снова вызывается без "
             "проверки на null — это падение игры, когда путь к точке молитвы пропал")
    if "prayingSpot == null" not in _apt:
        fail("AIPray.java: нет проверки prayingSpot на null перед разыменованием")
notes.append("у молящихся построек есть бак, а у AIPray — фильтр профессии")

# --- The profiler and hot spot fixes.
#
# The profiler must cover ALL of the author's timing points. A remaining
# vanilla Utilities.endTimer is not just a lost section: it prints
# a line to the console every frame, and summed over a frame that output itself becomes
# the main slowdown, i.e. the profiler starts measuring itself.
_ps = (ROOT / "src/rtr/states/PlayState.java").read_text(encoding="utf-8")
for _leftover in ("Utilities.startTimer();", "Utilities.endTimer("):
    if _leftover in _ps:
        fail(f"PlayState.java: остался ванильный замер {_leftover} — "
             "он печатает в консоль каждый кадр и сам станет тормозом")
_stops = _ps.count("TiltaProf.stop(")
if _stops < 40:
    fail(f"PlayState.java: перекрыто всего {_stops} точек замера, ожидалось 40+")
if "TiltaProf.frame();" not in _ps:
    fail("PlayState.java: нет отметки кадра — без неё не отличить упор в CPU от упора в GPU")
notes.append(f"профилировщик перекрыл все точки замера ({_stops} участков)")

# Handshake flags with the particle thread. We replaced Thread.sleep with parkNanos, and
# the correctness of the vanilla loop relied precisely on sleep being a safe
# point. volatile removes that dependency; without it the wait loop is
# in principle allowed to never see a write from another thread and hang.
_pm = (ROOT / "src/rtr/particles/ParticleModule.java").read_text(encoding="utf-8")
if "Thread.sleep(2L)" in _pm:
    fail("ParticleModule.java: остался Thread.sleep(2) — ожидание кадра грубее, чем нужно")
for _flag in ("particleThreadRunning", "particlesTopRendering",
              "particlesBottomRendering", "particlesGUIRendering"):
    if f"private volatile boolean {_flag}" not in _pm:
        fail(f"ParticleModule.java: {_flag} не volatile, а ожидание больше не через "
             "Thread.sleep — цикл может не увидеть запись из другого потока")
notes.append("ожидание частиц мельче 2 мс, все четыре флага volatile")

# --- The soul lure must not sit inside the AIWander retry loop.
#
# This is the most expensive mistake of the project so far, and only measurements found it:
# calling the lure inside while (selectingBehavior) meant a full pass over all
# map objects on EVERY loop iteration, and the loop spins until a wander mode
# comes up, and blockGhost does not even take part in its exit condition.
#
# The check is textual because what must be checked is precisely the call's LOCATION:
# findLantern must be called before `while (selectingBehavior)`, not after.
_aw = (ROOT / "src/rtr/mobs/ai/AIWander.java").read_text(encoding="utf-8")
# Comments are stripped: they deliberately name both the method and what used to be
# here. Occurrences must be counted in the CODE, otherwise the check catches its own text.
_aw_full = _aw
_aw = re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/", "", _aw, flags=re.S))
# The entry point is now lureCenter, not findLantern: the house centre is computed inside
# TiltaLantern so that the vanilla file has not a single access to the
# functional point (it made the game crash, see TILTA-PATCH-24).
if "TiltaLantern.lureCenter" not in _aw:
    fail("AIWander.java: пропал вызов приманки душ")
elif _aw.index("TiltaLantern.lureCenter") > _aw.index("while (selectingBehavior)"):
    fail("AIWander.java: приманка вызывается ВНУТРИ цикла повторных попыток — "
         "это полный проход по домам на каждую итерацию, замеры показали 610 мс пики")
if _aw.count("TiltaLantern.lureCenter") != 1:
    fail(f"AIWander.java: приманка вызывается {_aw.count('TiltaLantern.lureCenter')} раз, "
         "должна ровно один раз на решение о блуждании")
_tl_once = (ROOT / "src/rtr/tilta/TiltaLantern.java").read_text(encoding="utf-8")
if _tl_once.count("findLantern(") < 2:
    fail("TiltaLantern: lureCenter не зовёт findLantern — приманка перестала искать дом")
_tl = (ROOT / "src/rtr/tilta/TiltaLantern.java").read_text(encoding="utf-8")
# Comments are stripped: they mention this call on purpose, describing
# what used to be here and why it must not be anymore. The CODE is what must be checked.
_tl_code = re.sub(r"/\*.*?\*/", "", _tl, flags=re.S)
_tl_code = re.sub(r"//[^\n]*", "", _tl_code)
if "getObjectsArrayList" in _tl_code:
    fail("TiltaLantern.java: снова полный проход по объектам карты вместо списка домов")
notes.append("приманка душ: один вызов до цикла, поиск по списку домов")

# --- The Soul Lantern must call souls during an upgrade too.
#
# SoulLanternFlags deliberately sets the previous stage's radius, staff and tank in
# configConstruction, just like vanilla BowTowerFlags, so the building does not
# switch off during the upgrade. A subType == BUILT check when collecting the list
# of houses silently cancelled this: in the player's save the house was upgrading to the third
# stage and called nobody with ten ghosts on the map.
#
# The condition must be on the RADIUS, not the stage: baseRange also excludes the very
# first construction, where configConstruction does not set a radius at all.
_om = (ROOT / "src/rtr/objects/ObjectModule.java").read_text(encoding="utf-8")
_lantern_block = _om[_om.index("tiltaLanterns.add"):] if "tiltaLanterns.add" in _om else ""
if not _lantern_block:
    fail("ObjectModule.java: пропал сбор списка домов созыва")
else:
    _cond = _om[:_om.index("this.tiltaLanterns.add")]
    _cond = _cond[_cond.rindex("if ("):]
    if "getBaseRange() > 0" not in _cond:
        fail("ObjectModule.java: список домов созыва собирается не по радиусу — "
             "дом перестанет звать души во время апгрейда")
    if "ObjectSubType.BUILT" in _cond:
        fail("ObjectModule.java: список домов созыва снова требует BUILT — "
             "приманка выключится на время апгрейда, хотя флаги её сохраняют")
notes.append("дом созыва зовёт души и во время апгрейда")

# --- Building bounds must match the drawn silhouette.
#
# The player reported that people walk through the house "as if it has no bounds": the list
# of blocking tiles was written by hand separately from the art and drifted from it:
# the fence, crates and the second tent were drawn but walkable.
#
# The rule "a tile is occupied if more than a quarter of its pixels are opaque with alpha
# above 128" was verified on vanilla housing: it gives exactly the same 12 tiles out of 49
# that the game's author placed there by hand. Here the same check is applied to
# our sheets so that the art and the bounds can no longer drift apart.
try:
    from PIL import Image as _I3
    for _n in ("soulLantern", "soulLanternUpgrade1", "soulLanternUpgrade2"):
        _b = _I3.open(ROOT / f"assets/res/maps/base/{_n}.png").convert("RGBA")
        _d = _I3.open(ROOT / f"assets/res/maps/data/{_n}.png").convert("RGBA")
        _pray = {(tx, ty) for ty in range(7) for tx in range(7)
                 if _d.getpixel((tx * 16 + 11, ty * 16))[3] > 0}
        _svc = _pray | {(4, 3), (3, 4)}
        _art = _b.load()
        _drawn = set()
        for ty in range(7):
            for tx in range(7):
                if (tx, ty) in _svc:
                    continue
                _k = sum(1 for dx in range(16) for dy in range(16)
                         if _art[tx * 16 + dx, ty * 16 + dy][3] > 128)
                if _k >= 64:
                    _drawn.add((tx, ty))
        _blocked = {(tx, ty) for ty in range(7) for tx in range(7)
                    if any(_d.getpixel((tx * 16, ty * 16 + r))[3] > 0 for r in range(8))}
        if _drawn != _blocked:
            fail(f"{_n}: нарисовано и заблокировано разное — "
                 f"нарисовано без блока {sorted(_drawn - _blocked)}, "
                 f"блок без рисунка {sorted(_blocked - _drawn)}; "
                 "именно так сквозь постройку и начинают ходить")
        # Vanilla housing sets three flags on an occupied tile: large, small, road.
        for (tx, ty) in _blocked:
            _rows = [r for r in range(8) if _d.getpixel((tx * 16, ty * 16 + r))[3] > 0]
            if _rows != [0, 1, 2]:
                fail(f"{_n}: тайл {(tx, ty)} имеет флаги {_rows}, а ваниль ставит [0, 1, 2]")
                break
    notes.append("границы построек совпадают с нарисованным силуэтом")


except ImportError:
    skips.append("PIL нет, границы не проверены")

# --- Our building's village radius must not be a castle.
#
# In vanilla baseRange is NOT a building parameter but the VILLAGE radius: RangeBuilder
# spreads RANGE_AND_DESIRABILITY over it, and from that map isInRange() of
# every building, desirability, corruption resistance and the threat map are computed.
#
# While the house lure was computed from baseRange, at stage three it announced 56,
# the level of an almost fully upgraded castle (32..60), four times the reliquary (12).
# One mid-tier building quietly worked as a second castle. The check keeps
# village range within vanilla buildings of its class.
_VANILLA_RANGE = {"Essence Altar": 6, "Reliquary": 12, "Housing": 16, "Ancillary": 28}
_MAX_OUR_RANGE = 16  # no more than housing
_m = re.search(r"DEF_LANTERN_RADIUS\s*=\s*(\d+)", _tilta_src)
_ms = re.search(r"DEF_LANTERN_RADIUS_STEP\s*=\s*(\d+)", _tilta_src)
if not (_m and _ms):
    fail("не нашёл DEF_LANTERN_RADIUS в Tilta.java — проверка радиуса деревни слепа")
else:
    _top = int(_m.group(1)) + int(_ms.group(1)) * 2
    if _top > _MAX_OUR_RANGE:
        fail(f"дом созыва объявляет радиус ДЕРЕВНИ {_top} тайлов — это ванильный "
             f"baseRange, по нему считается isInRange всех построек; ориентиры: "
             f"{_VANILLA_RANGE}. Похоже, радиус приманки снова слит с ним воедино")
    else:
        notes.append(f"радиус деревни у дома созыва {_top} тайлов, в рамках ванили")


# --- All towers must acquire targets through ONE hook of ours.
#
# The vanilla expression getMobsNearby(towerX, towerY, getDistance(), targetGroups)
# is repeated 37 times in 19 classes, and both beacon mechanics go through it: range
# extension and ignoring carried mobs. A missed spot means a tower that
# behaves differently under the beacon than its neighbour, and that is a non-reproducible bug.
#
# It also matters that both findTargetMob and verifyTargetMob are replaced. If the radius
# is extended only in the search, the tower takes a distant target and immediately drops it in
# verification: you get jitter instead of shooting.
_TOWER_OLD = ("this.mob.getMobsNearby(this.towerX, this.towerY, "
              "this.towerFlags.getDistance(), this.towerFlags.getTargetMobGroups())")
_left, _hooked, _files = 0, 0, 0
for _f in sorted((ROOT / "src/rtr/objects/towerhead").glob("Tower*.java")):
    _txt = _f.read_text(encoding="utf-8")
    _n = _txt.count(_TOWER_OLD)
    _h = _txt.count("TiltaTargeting.towerCandidates")
    if _n:
        fail(f"{_f.name}: {_n} мест берут цели в обход хука — под маяком эта башня "
             "будет вести себя не как соседние")
    _left += _n
    _hooked += _h
    if _h:
        _files += 1
if _hooked < 37:
    fail(f"через хук целей идёт только {_hooked} мест, ожидалось 37 — "
         "часть башен потеряла и дальность под маяком, и игнор таскаемых")
notes.append(f"цели башен: {_hooked} мест в {_files} классах через один хук")

# The aura must carry three multipliers, and the projectile must follow the range.
_tt = (ROOT / "src/rtr/tilta/TiltaTargeting.java").read_text(encoding="utf-8")
for _need in ("auraRangeFor", "isGrabbed", "auraIgnoresGrabbed", "auraLine"):
    if _need not in _tt:
        fail(f"TiltaTargeting.java: пропал {_need} — механика маяка неполная")
_mb = (ROOT / "src/rtr/missiles/MissileBase.java").read_text(encoding="utf-8")
if "auraRangeFor" not in _mb:
    fail("MissileBase.java: дальность полёта не тянется за аурой — башня под маяком "
         "будет целиться дальше, чем добивает снаряд, и стрелять в пустоту")
notes.append("аура маяка: дальность, игнор таскаемых и полёт снаряда согласованы")

# --- Every one of our sprites must be known to BOTH installers.
#
# In 2.10.0 the Road Camp shipped in a release without a single sprite file: they were in
# the repository, but package.sh built the file list FROM THE PREVIOUS archive and so
# physically could not add new ones. The game crashed on selecting the building in the menu with
# "Resource not found: res/maps/base/roadCamp.png", and the menu was black.
#
# package.sh now takes the list from the repository, but one safeguard is not enough: a file can
# get into the archive and still not reach the game if the installer does not know about it.
# This check holds the second half of the path.
_our_sprites = sorted({f.stem for f in (ROOT / "assets/res/maps/base").glob("*.png")})
_ps1 = (ROOT / "install.ps1").read_text(encoding="utf-8")
_cmd = (ROOT / "install.command").read_text(encoding="utf-8")
for _s in _our_sprites:
    # mentioning the name root is enough: the installers build stage names themselves
    _root_name = re.sub(r"(Upgrade\d.*)$", "", _s)
    for _inst, _txt in (("install.ps1", _ps1), ("install.command", _cmd)):
        if _root_name not in _txt:
            fail(f"{_inst} не знает про спрайт {_s} — файл попадёт в архив, "
                 "но не доедет до игры, и игра упадёт на Resource not found")
notes.append(f"оба установщика знают про все {len(_our_sprites)} листов спрайтов")

# --- Both installers must check the archive is complete BEFORE replacing the jar.
#
# The second half of the 2.10.0 defect: copying was under an "if the file exists" condition and
# when it was missing silently did nothing, while the jar had already been
# replaced by then. So the installer reported success, and the game crashed for the player.
# The completeness check must come BEFORE installing the jar, otherwise it is too late to complain.
_ps1_lines = _ps1.splitlines()
_cmd_lines = _cmd.splitlines()

def _first_line(lines, needle):
    for i, ln in enumerate(lines):
        if needle in ln:
            return i
    return None

# Since 2.20.0 the jar is not copied from the archive but built from the player's vanilla and the delta:
# the game folder is touched already at the first of three steps: backup, temporary jar next to
# Core.jar, replacement. The preflight check must come before all of them.
def _first_touch(lines, needles):
    found = [_first_line(lines, n) for n in needles]
    return None if None in found else min(found)

_PS1_TOUCH = ("Copy-Item -LiteralPath $gameJar -Destination $backup",
              "New-JarWithDelta $baseJar $deltaZip $manifest.Entries $tmpJar",
              "[System.IO.File]::Replace($tmpJar, $gameJar")
_CMD_TOUCH = ('cp "$GAME/Core.jar" "$BACKUP"', 'cp "$BASE" "$TMPJAR"', 'mv -f "$TMPJAR" "$GAME/Core.jar"')
_ps1_check = _first_line(_ps1_lines, "This archive is incomplete")
_ps1_jar = _first_touch(_ps1_lines, _PS1_TOUCH)
if _ps1_check is None:
    fail("install.ps1: нет предполётной проверки полноты архива — пропущенный "
         "спрайт снова уедет к игроку молча")
elif _ps1_jar is None:
    fail("install.ps1: не нашёл установку jar, порядок проверить нечем")
elif _ps1_check > _ps1_jar:
    fail("install.ps1: проверка полноты стоит ПОСЛЕ подмены jar — жаловаться "
         "уже поздно, игра сломана")

_cmd_check = _first_line(_cmd_lines, "this archive is incomplete")
_cmd_jar = _first_touch(_cmd_lines, _CMD_TOUCH)
if _cmd_check is None:
    fail("install.command: нет предполётной проверки полноты архива")
elif _cmd_jar is None:
    fail("install.command: не нашёл установку jar, порядок проверить нечем")
elif _cmd_check > _cmd_jar:
    fail("install.command: проверка полноты стоит ПОСЛЕ подмены jar")

# There must be ONE list of sheets in each installer, otherwise copying and
# checking drift apart: the check passes on its list, copying skips
# a file on its own.
if _ps1.count("$branches = @{") != 1:
    fail(f"install.ps1: список веток объявлен {_ps1.count('$branches = @{')} раз — "
         "проверка и копирование разъедутся")
if _cmd.count("for t in supportBeacon corpseReclaimer soulAnchor; do") != 1:
    fail("install.command: список башен объявлен не один раз — проверка и "
         "копирование разъедутся")
notes.append("установщики проверяют полноту архива до подмены jar, список листов один")

# --- package.sh must build the contents FROM THE REPOSITORY, not from the previous archive.
# The root cause of 2.10.0. A list from the previous release cannot add a new
# file, and at the same time makes the final "contents match" check always succeed.
# Since 2.20.0 the list lives in stage-release.sh: test-install.sh exercises the same layout.
_pkg = (ROOT / "package.sh").read_text(encoding="utf-8")
_stage_sh = (ROOT / "stage-release.sh").read_text(encoding="utf-8") if (ROOT / "stage-release.sh").is_file() else ""
if "find assets -type f" not in _stage_sh:
    fail("stage-release.sh: состав архива не берётся из репозитория (find assets) — "
         "новые файлы снова не попадут в релиз")
if re.search(r'FILES=\$\(unzip', _pkg) or "$(unzip" in _stage_sh:
    fail("package.sh: список файлов снова строится из прошлого архива — "
         "это дефект 2.10.0, новые файлы физически не смогут попасть в релиз")
if "comm -23" not in _pkg:
    fail("package.sh: нет проверки на ПОТЕРЮ файлов относительно прошлого релиза")
notes.append("stage-release.sh: состав из репозитория; package.sh: прошлый релиз только страховка от потерь")

# --- No mechanics through getFunctionalXOnMap(), ACROSS ALL of src, not just
#     our folder.
#
# ObjectBase.functionalCoordinates is set in EXACTLY one place in the game: from
# the sprite data layer, by the flag in column +10 of row 0. Measured on the real game:
# 29 sheets out of 481 have the flag: combobulators, courier stations, lightning rods,
# gate stones. For all others, our buildings included, the field stays null, and
# getFunctionalXOnMap() throws a NullPointerException.
#
# The previous version of this check looked only at src/rtr/tilta and precisely because of that
# missed the second call, in the insertion into vanilla AIWander. It was NOT in
# try/catch, so the game crashed:
#
#   at rtr.objects.ObjectBase.getFunctionalXOnMap(ObjectBase.java:258)
#   at rtr.mobs.ai.AIWander.findWanderCoordinates(AIWander.java:110)
#
# And it started crashing because of the lure fix: before 2.11.0 findLantern
# returned null and this line never ran.
#
# The rule is now: exactly two files are allowed, with exactly as many calls
# as vanilla has there. ObjectBase is vanilla itself. TowerSoulAnchor is ours, but
# all its calls sit behind an isCullisGate() filter, gate stones do have the flag,
# and vanilla does the same (AIGrabbed, ResourceBase). Any new place is a bug:
# take the centre from TiltaRange.
_FUNC_ALLOWED = {
    "rtr/objects/ObjectBase.java": 56,
    "rtr/objects/towerhead/TowerSoulAnchor.java": 14,
}
_func_bad = []
for _f in sorted((ROOT / "src").rglob("*.java")):
    _rel = str(_f.relative_to(ROOT / "src"))
    _txt = _f.read_text(encoding="utf-8")
    _code = re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/", "", _txt, flags=re.S))
    _n = len(re.findall(r"getFunctional[XY]OnMap", _code))
    if _n == 0:
        continue
    _want = _FUNC_ALLOWED.get(_rel)
    if _want is None:
        _func_bad.append(f"{_rel}: {_n} вызовов, а этот файл вообще не в списке")
    elif _n != _want:
        _func_bad.append(f"{_rel}: {_n} вызовов вместо {_want}")
if _func_bad:
    fail("функциональная точка: " + "; ".join(_func_bad)
         + ". У наших построек её НЕТ, вызов бросит NPE. Центр — TiltaRange."
         " Если вызов правомерен (вратный камень под isCullisGate), поправь"
         " _FUNC_ALLOWED и напиши почему")
# All calls in TowerSoulAnchor must be on a GATE STONE, not on any
# building. Two kinds of proof are accepted:
#   1. an isCullisGate() filter stands just above: that is how object passes are built;
#   2. the receiver is named gate: the file's convention for "an already checked stone".
# The second is not an empty formality: below it is checked that EVERY producer
# of the gate variable is a method that itself filters by isCullisGate.
_tsa_txt = (ROOT / "src/rtr/objects/towerhead/TowerSoulAnchor.java").read_text(encoding="utf-8")
_tsa = _tsa_txt.splitlines()
for _i, _l in enumerate(_tsa):
    if "getFunctional" not in _l or _l.strip().startswith("//"):
        continue
    if re.search(r"\bgate\.getFunctional", _l):
        continue
    if not any("isCullisGate" in _b for _b in _tsa[max(0, _i - 16):_i]):
        fail(f"TowerSoulAnchor.java:{_i + 1}: функциональная точка не по вратному "
             "камню — у обычной постройки её нет, будет NPE")

# Where gate comes from: every producer must filter by isCullisGate.
_producers = set(re.findall(r"ObjectBase gate = this\.(\w+)\(", _tsa_txt))
_producers |= set(re.findall(r"ObjectBase gate = (\w+)\(", _tsa_txt))
if not _producers:
    fail("TowerSoulAnchor: не нашёл, откуда берётся gate — проверить нечего, "
         "а значит проверка перестала что-то гарантировать")
def _method_body(txt, name):
    r"""Method body by COUNTING BRACES, not by a regex.

    The first version searched for r"(?:private|public).*?\bname\s*\(" with re.S, and `.*?`
    jumped across lines: the match started at someone else's private and
    ended at a CALL of this.findGate(...), after which the next block was
    taken for the method body. The check complained about findGate, where the filter
    is in its place. Braces do not lie.
    """
    m = re.search(r"^\s*(?:private|public|protected)[\w<>\[\], .]*?\b"
                  + re.escape(name) + r"\s*\([^)]*\)[^{;]*\{", txt, re.M)
    if m is None:
        return None
    i = txt.index("{", m.start())
    depth = 0
    for j in range(i, len(txt)):
        if txt[j] == "{":
            depth += 1
        elif txt[j] == "}":
            depth -= 1
            if depth == 0:
                return txt[i:j + 1]
    return None

for _m in sorted(_producers):
    _body = _method_body(_tsa_txt, _m)
    if _body is None:
        fail(f"TowerSoulAnchor: не нашёл тело {_m}(), откуда берётся gate")
    elif "isCullisGate" not in _body:
        fail(f"TowerSoulAnchor.{_m}(): отдаёт gate без фильтра isCullisGate — "
             "значит в gate может прийти обычная постройка, у которой нет "
             "функциональной точки")
notes.append(f"функциональная точка: только ваниль и вратные камни ({len(_FUNC_ALLOWED)} файла)")

# The soul lure must go through lureCenter, not call the point itself.
_aiw = (ROOT / "src/rtr/mobs/ai/AIWander.java").read_text(encoding="utf-8")
if "TiltaLantern.lureCenter" not in _aiw:
    fail("AIWander: приманка не идёт через TiltaLantern.lureCenter — центр дома "
         "будет взят мимо TiltaRange")
if "warnOnce(\"lantern.wander\"" not in _aiw:
    fail("AIWander: вставка приманки без warnOnce — падение в ИИ моба уронит игру "
         "молча для меня и громко для игрока")
notes.append("приманка душ в AIWander: центр через lureCenter, вставка под защитой")

# --- install.ps1 must parse NOT ONLY ON MY MACHINE, but on Windows too.
#
# History: I stuffed a function, a preflight check and a here-string into it, checked it
# with a Python bracket counter, then installed pwsh and parsed it: "clean". But for the player
# the installer failed with "missing closing )" and garbage instead of text.
#
# Cause: the file was UTF-8 WITHOUT BOM, and Windows PowerShell 5.1 reads such a file in
# the SYSTEM ANSI code page (cp1251 on Russian Windows). Byte 0x98, the second half
# of the Cyrillic letter I (U+0418) in UTF-8, is undefined in cp1251, and it broke a string literal with
# the Cyrillic name of the marker file. pwsh 7 on Linux does not see this: it reads
# UTF-8 by default and so it agreed.
#
# Three requirements, each closing its own layer:
#   1. BOM, so Windows PowerShell reads the file as UTF-8;
#   2. no Cyrillic in STRING LITERALS; comments are fine, they are harmless
#      even when turned into garbage;
#   3. the file must parse even if it was read as cp1251 and cp866,
#      i.e. even if the BOM gets lost on the way.
_ps_files = ("install.ps1", "uninstall.ps1")
_pwsh = None
for _c in ("/opt/pwsh/pwsh", "pwsh", "powershell"):
    if shutil.which(_c) or pathlib.Path(_c).exists():
        _pwsh = _c
        break

for _f in _ps_files:
    _raw = (ROOT / _f).read_bytes()
    if not _raw.startswith(b"\xef\xbb\xbf"):
        fail(f"{_f}: нет BOM. Windows PowerShell 5.1 прочитает файл в системной "
             "ANSI-кодировке, кириллица станет мусором, а на первом же байте 0x98 "
             "сломается разбор — игрок увидит «нет закрывающей )»")
    if _raw.count(b"\r\n") == 0:
        fail(f"{_f}: нет CRLF — файл собран в Linux и уедет под винду с LF")
    _txt = _raw.decode("utf-8-sig")
    _code = re.sub(r"#[^\n]*", "", _txt)
    for _m in re.finditer(r'"[^"\n]*"', _code):
        if any(ord(_c2) > 127 for _c2 in _m.group(0)):
            fail(f"{_f}: не-ASCII в строковом литерале {_m.group(0)[:40]!r} — "
                 "именно на таком литерале установщик и упал у игрока. "
                 "Комментарии по-русски можно, литералы — только ASCII")
notes.append("установщики: BOM, CRLF, литералы только ASCII")

if _pwsh is None:
    skips.append("разбор install.ps1 пропущен: pwsh не найден")
else:
    # The path goes INSIDE the command, not as a separate argument: pwsh -Command glues
    # the rest of the line into the same command, and the first version of this check honestly
    # RAN the installer instead of parsing it: its banner showed up in the output.
    def _ps_parse_cmd(path):
        return (
            "$e=$null;$t=$null;"
            "[void][System.Management.Automation.Language.Parser]::ParseFile("
            f"'{path}',[ref]$t,[ref]$e);"
            'if($e.Count -gt 0){$e|%{"{0}:{1}" -f $_.Extent.StartLineNumber,$_.Message}}'
        )

    _ps_bad = []
    _tmp = pathlib.Path(tempfile.mkdtemp())
    for _f in _ps_files:
        _raw = (ROOT / _f).read_bytes()
        # as is
        _cases = [("как есть", ROOT / _f)]
        # and how Windows will read it if the BOM gets lost
        for _cp in ("cp1251", "cp866"):
            _sim = _tmp / f"{_f}.{_cp}.ps1"
            _sim.write_text(_raw[3:].decode(_cp, errors="replace"), encoding="utf-8-sig")
            _cases.append((f"прочитан как {_cp}", _sim))
        for _label, _path in _cases:
            _r = subprocess.run([_pwsh, "-NoProfile", "-Command", _ps_parse_cmd(_path)],
                                capture_output=True, text=True, timeout=180)
            if _r.stdout.strip():
                _ps_bad.append(f"{_f} ({_label}): " + _r.stdout.strip().splitlines()[0])
    shutil.rmtree(_tmp, ignore_errors=True)
    if _ps_bad:
        fail("PowerShell не разбирает установщик: " + "; ".join(_ps_bad))
    else:
        notes.append("установщики разбираются PowerShell-ом: как есть, и как cp1251, и как cp866")

# --- Both installers must recognise the src archive.
# A player unpacked tilta-<v>-src.zip, saw a source tree and decided that
# the installation broke and "a bunch of random files appeared". "Core.jar not found"
# does not explain this, so a marker is put into src, and the installers recognise it.
_marker = "SOURCE-ARCHIVE-DO-NOT-INSTALL.txt"
if _marker not in (ROOT / "package.sh").read_text(encoding="utf-8"):
    fail(f"package.sh не кладёт маркер {_marker} в src-архив")
for _f in ("install.ps1", "install.command"):
    if _marker not in (ROOT / _f).read_text(encoding="utf-8"):
        fail(f"{_f} не узнаёт src-архив — игрок опять получит загадочное "
             "«нет Core.jar» вместо понятного «это исходники»")
notes.append("src-архив помечен, оба установщика его узнают и отказываются ставить")

# --- Road Camp: speed on BOTH job types and priority in three places.
#
# Measured on vanilla AI: AIAttemptWork enters the chain at AIPatrolVillage and falls
# through failBranch, the order is (numbers are positions in the chain):
#   12 RepairRoadWork  ->  13 RoadWork  ->  ...  ->  26 DeliverRoadConstructionResource
# So REPAIR is above laying, and material delivery is 13 steps below laying.
# A tile enters the repair queue at roadDurability <= 1000 of 2000, and in a developed
# village this queue never empties. Therefore:
#   1. REPAIRING_ROAD must be sped up too, otherwise the camp speeds up the rarer work;
#   2. the chain priority cannot be reordered, but the CHOICE of tile within a type can.
_rc = (ROOT / "src/rtr/tilta/TiltaRoadCamp.java").read_text(encoding="utf-8")
for _n in ("REPAIRING_ROAD", "preferCamp", "campOnly", "covers"):
    if _n not in _rc:
        fail(f"TiltaRoadCamp: пропал {_n} — лагерь перестал делать то, для чего сделан")
_sites = {
    "src/rtr/mobs/ai/AIRoadWork.java": "preferCamp",
    "src/rtr/mobs/ai/AIRepairRoadWork.java": "preferCamp",
    "src/rtr/mobs/ai/AIDeliverRoadConstructionResource.java": "campOnly",
}
for _f, _need in _sites.items():
    _txt = (ROOT / _f).read_text(encoding="utf-8")
    if f"TiltaRoadCamp.{_need}" not in _txt:
        fail(f"{_f}: нет {_need} — тайлы в радиусе лагеря перестали идти первыми")
# Delivery MUST fall back to the full list: otherwise an unreachable tile inside the radius
# blocks delivery entirely, and the road builder goes off hauling rubbish.
_dl = (ROOT / "src/rtr/mobs/ai/AIDeliverRoadConstructionResource.java").read_text(encoding="utf-8")
_dl_code = re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/", "", _dl, flags=re.S))
if _dl_code.count("this.pathFinder.searchFor(this.thisMob.getTileX()") < 2:
    fail("AIDeliverRoadConstructionResource: нет отката на полный список тайлов — "
         "недостижимый тайл в радиусе лагеря заблокирует подвоз материалов")
if "if (deliveryOut == null)" not in _dl_code:
    fail("AIDeliverRoadConstructionResource: откат не по условию deliveryOut == null")
# Speed must hook onto BOTH types, otherwise the camp misses the main work.
_mj = (ROOT / "src/rtr/mobs/jobs/MobJobModule.java").read_text(encoding="utf-8")
if _mj.count("TiltaRoadCamp.roadSpeedPercent") != 2:
    fail(f"MobJobModule: хук лагеря стоит {_mj.count('TiltaRoadCamp.roadSpeedPercent')} "
         "раз, нужно два — на BUILDING_ROAD и на REPAIRING_ROAD")
notes.append("лагерь: скорость на укладку и починку, приоритет тайлов в трёх точках выбора")
# --- A swallowed exception must be audible.
#
# The second half of the same defect: catch (Throwable) in a hot spot is the right
# protection (the mod has no right to crash the game from mob AI), but an empty catch turns
# a failure into a silent zero. Every catch either calls warnOnce or explicitly names
# the variable ignored, which shows the silence is intentional.
_tilta_srcs = sorted((ROOT / "src/rtr/tilta").glob("*.java"))
_silent = []
for _f in _tilta_srcs:
    _txt = _f.read_text(encoding="utf-8")
    for _m in re.finditer(r"catch \((?:final )?Throwable (\w+)\) \{(.*?)\n(\s*)\}", _txt, re.S):
        _name, _body = _m.group(1), _m.group(2)
        if _name == "ignored":
            continue
        if ("warnOnce" in _body or "line(" in _body or "Console.out" in _body
                or "System.out.println" in _body):
            continue
        _line = _txt[:_m.start()].count("\n") + 1
        _silent.append(f"{_f.name}:{_line}")
if _silent:
    fail("бесшумный catch (Throwable) — отказ станет невидимым, как в 2.10.0: "
         + ", ".join(_silent) + ". Либо warnOnce, либо назови переменную ignored")
notes.append("каждый проглоченный Throwable либо слышен, либо явно назван ignored")

# --- The drawn radius and the working one must come from one place.
_range = (ROOT / "src/rtr/tilta/TiltaRange.java").read_text(encoding="utf-8")
if "(int) Math.sqrt(dx * dx + dy * dy) < radius" not in _range:
    fail("TiltaRange.inside: выражение разошлось с ванильным. В Utilities."
         "createRangeMap и в MobModule.getMobsNearby стоит "
         "(int)sqrt(dx*dx+dy*dy) < d — любое отличие рассыпает совпадение "
         "нарисованного круга и рабочей зоны по краю")
_dm = (ROOT / "src/rtr/DataModule.java").read_text(encoding="utf-8")
if "TiltaRange.radiusOf(objectType)" not in _dm:
    fail("DataModule.renderObjectOutline: не рисует радиус наших построек — "
         "при установке лагеря игрок снова не увидит зону покрытия")
_ov = (ROOT / "src/rtr/gui/states/playstate/Overlay.java").read_text(encoding="utf-8")
if "TiltaRange.radiusOf(o)" not in _ov:
    fail("playstate/Overlay: не рисует радиус наших построек у выделенной постройки")
if "TiltaRange.centerX(o)" not in _ov:
    fail("playstate/Overlay: круг рисуется не от центра из TiltaRange — "
         "нарисованное разойдётся с работающим")
notes.append("радиус наших построек виден и при установке, и у выделенной, из одного центра")

# --- The beacon aura must reach towers that do not shoot.
#
# The beacon adds any building with a tower to its target list (VILLAGER, BUILT, not a beacon)
# and CHARGES essence for it: targets.size() * auraEnergyPerTower(). But three of our four
# towers choose targets with their own code and their own cycle counter, so neither damage
# (it is in the projectile), nor radius (it is in towerCandidates), nor speed (it is in
# auraExtraTicks via fireRateTick) reached them. The player paid for nothing.
for _f, _need in (
        ("src/rtr/objects/towerhead/TowerCorpseReclaimer.java", ("auraScaledDelay", "auraScaledRadius")),
        ("src/rtr/objects/towerhead/TowerSoulAnchor.java", ("auraScaledDelay", "auraScaledRadius")),
):
    _txt = (ROOT / _f).read_text(encoding="utf-8")
    for _n in _need:
        if _n not in _txt:
            fail(f"{_f}: нет {_n} — маяк берёт за эту башню эссенцию и не даёт "
                 "ничего, потому что своим счётчиком цикла она мимо auraExtraTicks")
notes.append("аура маяка доходит до утилизатора и анкора: и темп, и радиус")

# --- The panel must show towers that do not shoot.
#
# Our whole block sat inside if (...canTargetMob()), and the reclaimer, anchor and
# beacon have this flag false: the player saw emptiness instead of the radius, rate and aura line.
_sop = (ROOT / "src/rtr/gui/states/playstate/SelectedObjectPanel.java").read_text(encoding="utf-8")
if "TiltaTargeting.utilityLine" not in _sop:
    fail("SelectedObjectPanel: нет строки радиуса и темпа для нестреляющих башен — "
         "у утилизатора снова будет пустая панель")
_lines = _sop.splitlines()

def _indent_of(needle):
    for _l in _lines:
        if needle in _l:
            return len(_l) - len(_l.lstrip())
    return None

_ind_target = _indent_of("TiltaTargeting.label(selectedObject")
_ind_util = _indent_of("TiltaTargeting.utilityLine")
_ind_aura = _indent_of("TiltaTargeting.auraLine(selectedObject)")
if _ind_target is None or _ind_util is None or _ind_aura is None:
    fail("SelectedObjectPanel: не нашёл строки панели, порядок проверить нечем")
else:
    # the target line lives INSIDE the canTargetMob block and so is indented deeper;
    # our two must stand outside it, i.e. with a smaller indent
    if _ind_util >= _ind_target:
        fail("SelectedObjectPanel: строка радиуса/темпа отбита не меньше строки цели "
             "— значит она внутри блока canTargetMob и для утилизатора не покажется")
    if _ind_aura >= _ind_target:
        fail("SelectedObjectPanel: строка ауры внутри блока canTargetMob — "
             "нестреляющие башни её не увидят, хотя маяк за них платит")
notes.append("панель показывает радиус, темп и ауру и у нестреляющих башен")

# --- There must be no placeholders in the rate.
# The reclaimer and beacon had reloadRate = 60, fireRate = 60, i.e.
# getFullReloadRate() returned 120, a number out of thin air, and the panel showed it as
# Reload Time, although the real cycle lives somewhere else entirely.
_crf = (ROOT / "src/rtr/objects/towerhead/towerheadflags/CorpseReclaimerTowerHeadFlags.java").read_text(encoding="utf-8")
if "reclaimerPeriodTicksAverage" not in _crf:
    fail("CorpseReclaimerTowerHeadFlags: темп не берётся из настоящего цикла — "
         "панель покажет цифру, которая ни с чем не совпадает")
_sbf = (ROOT / "src/rtr/objects/towerhead/towerheadflags/SupportBeaconTowerHeadFlags.java").read_text(encoding="utf-8")
if "SCAN_PERIOD" not in _sbf:
    fail("SupportBeaconTowerHeadFlags: темп не берётся из SCAN_PERIOD маяка")
for _f, _txt in (("CorpseReclaimerTowerHeadFlags", _crf), ("SupportBeaconTowerHeadFlags", _sbf)):
    if "this.fireRate = 60;" in _txt:
        fail(f"{_f}: fireRate = 60 у башни без выстрела — getFullReloadRate() "
             "сложит его с паузой и покажет вдвое больше настоящего")
notes.append("темп нестреляющих башен в панели — настоящий, а не заглушка")

# --- The Soul Lantern staff is read from ITS tank, not from the village. (TILTA-PATCH-26)
#
# Two steps back there were two penalties here, and both lied. The first was by
# getCurrentWorkers(TILTA_SOUL_WARDEN), a global profession counter: one
# warden in any corner of the map lifted the penalty from ALL houses, empty ones included.
# The second was the threshold energy < cost, i.e. "tank empty": a hundred calls at full power and
# then a jump to four times weaker. And they multiplied up to x16.
#
# Fixing it with "this house's staff" via getOccupants() is WRONG: I suggested that in August,
# and it would have been worse: occupants in vanilla are RESIDENTS (filled by
# AIFindHome/AIFindBetterHome), a work building's list is always empty, and the penalty
# would hang forever. Vanilla has no "worker to building" link at all: workersProvided
# only adds slots to the shared profession pool.
_tl = (ROOT / "src/rtr/tilta/TiltaLantern.java").read_text(encoding="utf-8")
_tl_code = re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/", "", _tl, flags=re.S))
if "getCurrentWorkers" in _tl_code:
    fail("TiltaLantern: вернулся глобальный счётчик смотрителей — один смотритель "
         "на карте снова снимет штраф со всех домов созыва, включая пустые")
if "getOccupants" in _tl_code:
    fail("TiltaLantern: штат дома по getOccupants() — это ЖИЛЬЦЫ, а не работники; "
         "у дома созыва список всегда пуст, и штраф висел бы вечно")
if "lanternTankPenalty" not in _tl_code:
    fail("TiltaLantern: зов не читает плавную кривую от бака")
if "o.getEnergy() < cost" in _tl_code:
    fail("TiltaLantern: вернулся порог «бак пуст» — сто зовов в полную силу и "
         "обрыв вчетверо без предупреждения")
notes.append("дом созыва: штат по своему баку, кривая плавная, глобального счётчика нет")

# --- Panel lines must be WIRED IN, not just written.
#
# TiltaRoadCamp.panelLine() had been written since 2.10.0, documented ("otherwise
# the building would look as if it does nothing") and never called.
# Any public static String panelLine( in our classes must have a call from
# outside its own file.
for _f in sorted((ROOT / "src/rtr/tilta").glob("*.java")):
    _txt = _f.read_text(encoding="utf-8")
    if "public static String panelLine(" not in _txt:
        continue
    _cls = _f.stem
    _used = False
    for _g in (ROOT / "src").rglob("*.java"):
        if _g == _f:
            continue
        if f"{_cls}.panelLine(" in _g.read_text(encoding="utf-8"):
            _used = True
            break
    if not _used:
        fail(f"{_cls}.panelLine() написан, но нигде не вызван — игрок эту "
             "строку никогда не увидит")
notes.append("все строки панели наших построек подключены к панели")

# --- Every one of our build menu buttons must be registered in ALL
#     three places. (TILTA-PATCH-27)
#
# A building button in this game lives in three independent places, and none is
# derived from another:
#   1. RightPanel: the GUIPanelButton field and drawing on the menu page;
#   2. PlayState: the click: gui.intersects(..., "panelX") -> setPlacementObject;
#   3. RightObjectDescriptionPanel: HOVER: a hand-written chain
#      intersectingButton.equals("panelX") -> setHighlightedObject(TileSet.X).
# Without the third the button is drawn and places the building, but on hover the panel does not
# know what to show: no description, no requirements. The Soul Lantern lived like this since
# 2.4.0, the Road Camp since 2.10.0, until the player noticed.
_rp = (ROOT / "src/rtr/gui/states/playstate/RightPanel.java").read_text(encoding="utf-8")
_ps = (ROOT / "src/rtr/states/PlayState.java").read_text(encoding="utf-8")
_rd = (ROOT / "src/rtr/gui/states/shared/RightObjectDescriptionPanel.java").read_text(encoding="utf-8")
_our_buttons = re.findall(r"GUIPanelButton (panel\w+);\s*//\s*TILTA", _rp)
if not _our_buttons:
    fail("RightPanel: не нашёл ни одной нашей кнопки меню — проверка ослепла")
for _b in _our_buttons:
    if f'"{_b}"' not in _ps:
        fail(f"PlayState: кнопка {_b} не обрабатывает клик — постройку нельзя поставить")
    if f'intersectingButton.equals("{_b}")' not in _rd:
        fail(f"RightObjectDescriptionPanel: кнопка {_b} не разобрана при наведении — "
             "в меню строительства не будет ни описания, ни требований")
notes.append(f"все наши кнопки меню ({len(_our_buttons)}) зарегистрированы в трёх местах: "
             "меню, клик, наведение")

# --- 2.14.3: the circle and the mechanics of our towers use one radius formula.
#
# The patched TowerHeadFlags.getDistance() multiplies the radius by the global
# tower.range.multiplier knob if targetMobGroups contains MONSTER. The circle is drawn
# from it. The anchor declared MONSTER, but the mechanics took the nominal radius without
# the multiplier: at range=1.5 it drew 15 and worked at 10. Rule: a tower that
# declares MONSTER must apply towerRangeMultiplier in the mechanics too; a tower
# that does not declare it must not (otherwise it drifts the other way).
_TOWERS = {
    "SoulAnchor": ("tiltaRadius", "TowerSoulAnchor"),
    "CorpseReclaimer": ("findCorpse", "TowerCorpseReclaimer"),
    "SupportBeacon": ("collectNeighbourTowers", "TowerSupportBeacon"),
}
for _flags, (_meth, _head) in _TOWERS.items():
    _ft = (ROOT / f"src/rtr/objects/towerhead/towerheadflags/{_flags}TowerHeadFlags.java").read_text(encoding="utf-8")
    _ht = (ROOT / f"src/rtr/objects/towerhead/{_head}.java").read_text(encoding="utf-8")
    _i = _ht.find(f" {_meth}(")
    if _i < 0:
        fail(f"{_head}: не нашёл {_meth}() — проверка радиуса ослепла")
        continue
    _body = _ht[_i:_ht.find("\n    }\n", _i)]
    _declares = "targetMobGroups.add(MobBase.MobGroup.MONSTER)" in _ft
    _scales = "towerRangeMultiplier()" in _body
    if _declares and not _scales:
        fail(f"{_head}.{_meth}: круг рисуется с tower.range.multiplier (флаги объявляют MONSTER), "
             "а механика его не применяет — нарисовано одно, работает другое")
    if _scales and not _declares:
        fail(f"{_head}.{_meth}: механика множит на tower.range.multiplier, а круг — нет")
notes.append("радиус наших башен: круг и механика по одной формуле, с одной крутилкой")

# --- 2.20.5: the radius of our towers in the panel follows the config without a restart.
#
# Head flags are built once per tower type and stage and cached for the whole game, so a radius
# set in configTower stayed in the panel circle and in the vanilla target search until a restart,
# while the towers themselves already read the config on every call. Each of our heads overrides
# getDistance() and reads its config getter there, and scales by tower.range.multiplier exactly
# when it declares MONSTER, the rule of the patched TowerHeadFlags.getDistance().
_LIVE_RADIUS = {
    "WaterCatapult": "Tilta.catapultRange()",
    "SoulAnchor": "Tilta.soulAnchorRadius()",
    "CorpseReclaimer": "Tilta.reclaimerRadius(",
    "SupportBeacon": "Tilta.auraRadius(",
}
for _flags, _getter in _LIVE_RADIUS.items():
    _ft = (ROOT / f"src/rtr/objects/towerhead/towerheadflags/{_flags}TowerHeadFlags.java").read_text(encoding="utf-8")
    _i = _ft.find("public int getDistance() {")
    if _i < 0:
        fail(f"{_flags}TowerHeadFlags: нет getDistance() — радиус в панели не подхватит конфиг до перезапуска")
        continue
    _body = _ft[_i:_ft.find("\n    }\n", _i)]
    if _getter not in _body:
        fail(f"{_flags}TowerHeadFlags.getDistance: не читает {_getter} — радиус застынет на значении при запуске")
    _declares = "targetMobGroups.add(MobBase.MobGroup.MONSTER)" in _ft
    if ("towerRangeMultiplier()" in _body) != _declares:
        fail(f"{_flags}TowerHeadFlags.getDistance: tower.range.multiplier "
             + ("не применяется, хотя голова объявляет MONSTER" if _declares
                else "применяется, хотя голова не объявляет MONSTER"))
notes.append("радиус наших башен в панели — из конфига на ходу; tower.range только у бьющих MONSTER")

# --- 2.14.3: every mod building can be demolished.
#
# Without allowDismantle the panel has no demolish button, and a placed Soul Lantern or
# camp cannot be removed at all. It is also the only way to go back to vanilla with
# a save: the vanilla game crashes on unknown tiles (see docs/DEVLOG.ru.md).
_nd = []
for _f in sorted((ROOT / "src/rtr/objects/objectflags").rglob("*Flags.java")):
    _tx = _f.read_text(encoding="utf-8")
    if "extends ObjectFlags" not in _tx:
        continue
    if "this.allowDismantle = true;" not in _tx:
        _nd.append(_f.name)
if _nd:
    fail(f"постройки мода без сноса: {', '.join(_nd)} — поставил и не убрать")
notes.append("все постройки мода сносятся")

# --- 2.14.3: the beacon does not buff or charge for paused towers.
_bt = (ROOT / "src/rtr/objects/towerhead/TowerSupportBeacon.java").read_text(encoding="utf-8")
_i = _bt.find("private ArrayList<Integer> collectNeighbourTowers(")
_body = _bt[_i:_bt.find("\n    }\n", _i)] if _i >= 0 else ""
if not _body:
    fail("TowerSupportBeacon: не нашёл collectNeighbourTowers — проверка паузы ослепла")
elif ".isPaused()" not in _body:
    fail("маяк считает башни на паузе: берёт за них эссенцию и бафает то, что не стреляет")
notes.append("маяк пропускает башни на паузе")

# --- 2.14.3: the toll is a percentage of the VANILLA payout, formula verbatim from vanilla.
#
# The extra used to be fixed (1 + bonus / 25 orbs of 4) with a key that had
# "Percent" in its name. I check: the payout formula in TowerSoulAnchor matches the one
# in ObjectBase.sacrificeToCullisGate, and there is no fixed extra.
_st = (ROOT / "src/rtr/objects/towerhead/TowerSoulAnchor.java").read_text(encoding="utf-8")
_ob = (ROOT / "src/rtr/objects/ObjectBase.java").read_text(encoding="utf-8")
_m = re.search(r"essenceAmount = \((m\.getLevel\(\) \* m\.getMobFlags\(\)\.getExperienceMultiplier\(\) \+ m\.getExperience\(\))\) / 25;\s*essenceAmount \*= 4;", _ob)
if not _m:
    fail("ObjectBase: не нашёл ванильную формулу эссенции за жертву — проверка мыта ослепла")
else:
    if f"int raw = ({_m.group(1)}) / 25;" not in _st or "raw * 4" not in _st:
        fail("TowerSoulAnchor.sacrificeEssence разошёлся с ванильной формулой гейта — "
             "процент мыта считается не от того, что видит игрок")
_rt = _st[_st.find("private void runToll("):]
_rt = _rt[:_rt.find("\n    }\n")]
if "bonus / 25" in _rt or "tollEssence(" not in _rt:
    fail("мыт снова фиксированный: runToll не зовёт tollEssence от ванильной выдачи")
if "sacrificeEssence(victim)" not in _st:
    fail("ванильная выдача не считается до жертвы — после неё моба уже нет")
notes.append("мыт: процент от ванильной выдачи гейта, формула совпадает с ванилью")

# --- 2.14.3: the devlog does not promise that saves survive removing the mod.
# Since 2.20.3 the Russian log lives in docs/DEVLOG.ru.md; README.md is the English one for players.
_readme = (ROOT / "docs/DEVLOG.ru.md").read_text(encoding="utf-8")
# I look for the promise itself in the limitations list (an item starts with "- "), not the words:
# the 2.14.3 section quotes the old line while telling that it was a lie.
if re.search(r"^- .*сейвы не ломает", _readme, re.M):
    fail("docs/DEVLOG.ru.md обещает «сейвы не ломает» — ложь: ванильная игра падает на тайлах наших построек")
notes.append("docs/DEVLOG.ru.md честен про сейвы и удаление мода")

# --- 2.15.0: both zoom-out places in the game go through TiltaZoom.
#
# The wheel and the key are two independent places in PlayState. Miss one and
# the extra step works only from the keyboard (or only from the wheel), which
# looks like a game bug, not a mod bug.
_ps_txt = (ROOT / "src/rtr/states/PlayState.java").read_text(encoding="utf-8")
if "ScaleControl.decreaseWorldScale()" in _ps_txt:
    fail("PlayState: осталось ванильное отдаление в обход TiltaZoom — лишний шаг будет не везде")
if _ps_txt.count("TiltaZoom.zoomOut()") != 2:
    fail(f"PlayState: TiltaZoom.zoomOut() вызван {_ps_txt.count('TiltaZoom.zoomOut()')} раз, ждали 2 (колесо и клавиша)")
notes.append("отдаление камеры: колесо и клавиша идут через TiltaZoom")

# --- 2.16.0: every resource in our buildings' cost can be BUILT with by someone.
#
# Soul Anchor asked for a soul urn (EERIE_VESSEL) since the first version, but a builder
# could not build with it: canWorkerBuild is wood, planks, stone, blocks, crystal,
# crylithium, iron. The urn was brought, it lay at the site, and construction was stuck at
# 98% forever while the builders left for other sites. Found from the player's save.
# The builder's list is read from the REAL game class (javap), not typed in by hand.
_jp = shutil.which("javap")
if _jp is None:
    skips.append("javap нет — не проверено, умеют ли строители строить ценой наших построек")
else:
    _bc = subprocess.run([_jp, "-c", "-p", "-cp", str(VANILLA), "rtr.mobs.jobs.MobJobBuilder"],
                         capture_output=True, text=True).stdout
    _builder = set()
    _cur = None
    for _ln in _bc.splitlines():
        _m = re.search(r"getfield .*// Field (\w+):", _ln)
        if _m:
            _cur = _m.group(1)
            continue
        _m = re.search(r"getstatic .*ResourceType\.(\w+):", _ln)
        if _m and _cur == "canWorkerBuild":
            _builder.add(_m.group(1))
    if "WOOD" not in _builder:
        fail("не разобрал canWorkerBuild строителя из javap — проверка ослепла")
    _mjb = (ROOT / "src/rtr/mobs/jobs/MobJobBase.java").read_text(encoding="utf-8")
    # TILTA-PATCH-30: types the builder invests beyond the vanilla list
    _m = re.search(r"TILTA-PATCH-30[^\n]*\n\s*if \(([^{]*)\)\s*\{\s*return this\.canWorkWith\(this\.canWorkerBuild, ResourceModule\.ResourceType\.WOOD\)", _mjb)
    if _m:
        _builder |= set(re.findall(r"ResourceType\.(\w+)", _m.group(1)))
    _bad = {}
    _priced = set()
    for _f in sorted((ROOT / "src/rtr/objects/objectflags").rglob("*Flags.java")):
        _tx = _f.read_text(encoding="utf-8")
        if "extends ObjectFlags" not in _tx:
            continue
        _costs = set(re.findall(r"resourceBaseValues\.put\(ResourceModule\.ResourceType\.(\w+),", _tx))
        if _costs:
            _priced.add(_f.name)
        for _r in _costs:
            if _r not in _builder:
                _bad.setdefault(_f.name, set()).add(_r)
    for _fn, _rs in _bad.items():
        fail(f"{_fn}: в цене {sorted(_rs)}, а строить этим не умеет никто — стройка встанет "
             "навсегда на последнем ресурсе")
    # 2.19.0: the catapult must get into the reconciliation, not drop out of the parsing
    if "WaterCatapultFlags.java" not in _priced:
        fail("canWorkerBuild: цена WaterCatapultFlags не разобрана — сверка с ресурсами строителя её не видит")
    notes.append(f"всё из цены наших построек строитель умеет вложить ({len(_builder)} ресурсов)")

# --- 2.16.0: the Foreman's Office. Three hooks in the builder AI, all silent without it.
_bw = (ROOT / "src/rtr/mobs/ai/AIBuildWork.java").read_text(encoding="utf-8")
for _need in ("TiltaForeman.tooManyBuilders(", "TiltaForeman.shouldTurnBack(",
              "TiltaForeman.nearestWithinGroups("):
    if _need not in _bw:
        fail(f"AIBuildWork: нет {_need} — прорабская не делает того, ради чего построена")
_i = _bw.find("private boolean workerCountTooHigh(ObjectBase o) {")
_head = _bw[_i:_i + 600]
if "TiltaForeman.active()" not in _head:
    fail("AIBuildWork.workerCountTooHigh: подмена проверки не закрыта TiltaForeman.active() — "
         "строители умнеют и без прорабской")
_tf = (ROOT / "src/rtr/tilta/TiltaForeman.java").read_text(encoding="utf-8")
for _meth in ("shouldTurnBack", "nearestWithinGroups"):
    _b = _tf[_tf.find(f"public static {'boolean' if _meth == 'shouldTurnBack' else 'void'} {_meth}("):]
    _b = _b[:_b.find("\n    }\n")]
    if "active()" not in _b:
        fail(f"TiltaForeman.{_meth} работает и без прорабской — должно молчать, пока её нет")
# 2.16.1: the "go/stay" decision is by the hit layout including the road, and one
# and the same layout for assignment and turning back (otherwise two grab the same spot)
if "public static int[] allocate(" not in _tf:
    fail("TiltaForeman: нет раскладки ударов allocate() — строители снова идут за 200 тайлов ради одного удара")
for _meth in ("tooManyBuilders", "shouldTurnBack"):
    _b = _tf[_tf.find(f"public static boolean {_meth}("):]
    _b = _b[:_b.find("\n    }\n")]
    if "keeps(me, o, builders)" not in _b:
        fail(f"TiltaForeman.{_meth} решает не через общий keeps() — назначение и разворот разъедутся")
_k = _tf[_tf.find("private static boolean keeps("):]
_k = _k[:_k.find("\n    }\n")]
for _need in ("eta[i] = eta(m, o)", "eta[mine] = eta(me, o)", "allocate(eta, hit, id, hits)",
              "hit[i] = hitTicks(m, -1)"):
    if _need not in _k:
        fail(f"TiltaForeman.keeps: нет «{_need}» — расклад без дороги или без темпа")
# the list of foreman's offices is collected only from finished ones
_om = (ROOT / "src/rtr/objects/ObjectModule.java").read_text(encoding="utf-8")
if not re.search(r"TileSet\.FOREMAN_POST\s*&& objectFlags\.getSubType\(\) == ObjectBase\.ObjectSubType\.BUILT\)\s*\{\s*this\.tiltaForemanPosts\.add", _om):
    fail("ObjectModule: прорабская попадает в список не только достроенной — умнеют от стройки")
# the cost is exactly the one the player named
_fp = (ROOT / "src/rtr/objects/objectflags/village/ForemanPostFlags.java").read_text(encoding="utf-8")
_cost = dict((k, int(v)) for k, v in re.findall(r"ResourceType\.(\w+), (\d+)\)", _fp))
_want = {"WOOD": 20, "BOARD": 5, "CUT_STONE": 10, "ROCK": 5, "CRYSTAL": 10, "CRYLITHIUM": 2, "IRON_INGOT": 5}
if _cost != _want:
    fail(f"ForemanPostFlags: цена {_cost}, а игрок назначил {_want}")
if "baseRange" in re.sub(r"//.*|/\*[\s\S]*?\*/", "", _fp):
    fail("ForemanPostFlags: выставлен baseRange — это радиус ДЕРЕВНИ, прорабская стала бы вторым замком")
notes.append("прорабская: три хука в ИИ строителя, все молчат без неё, цена по просьбе игрока")

# --- 2.16.1: the build priority order is written to the save and read back.
# Vanilla does not save it: after a reload the "anchor on top" ends up somewhere in
# the middle of the list, and the builders "ignore it". Three places, useless without any one.
_om = (ROOT / "src/rtr/objects/ObjectModule.java").read_text(encoding="utf-8")
for _need, _why in (
        ("dataMap.put(rtr.tilta.TiltaPriority.KEY, rtr.tilta.TiltaPriority.encode(", "порядок не пишется в сейв"),
        ("rtr.tilta.TiltaPriority.remember(dataMap.getOrDefault(", "порядок не читается из сейва"),
        ("rtr.tilta.TiltaPriority.applyPending(this.objectGroupedPriorityList)", "прочитанный порядок не применяется")):
    if _need not in _om:
        fail(f"ObjectModule: {_why} — приоритет снова живёт до перезагрузки")
_i = _om.find("rtr.tilta.TiltaPriority.applyPending(")
_j = _om.find("this.objectMasterBuildingPriorityList.addAll(arrayList)")
if not (0 <= _i < _j):
    fail("ObjectModule: порядок применяется ПОСЛЕ сборки общего списка — строители его не увидят")
notes.append("приоритет строительства переживает сохранение и загрузку")

# --- 2.17.0: Foreman's Office focus (TILTA-PATCH-32).
#
# (1) Categories are exactly the menu tabs. The lists in TiltaFocus are matched against the
#     RightPanel pages: if a building is added to the menu and forgotten here, focus will not lift it.
_rp = (ROOT / "src/rtr/gui/states/playstate/RightPanel.java").read_text(encoding="utf-8")
_tfo = (ROOT / "src/rtr/tilta/TiltaFocus.java").read_text(encoding="utf-8")
_pages = {
    "WALLS": ("RIGHT_GATES_AND_WALLS",),
    "DEFENSE": ("RIGHT_DEFENSE",),
    "FOOD": ("RIGHT_FOOD_AND_WATER",),
    "HOUSING": ("RIGHT_HOUSING",),
    "CIVICS": ("RIGHT_CIVICS",),
    "MAGIC": ("RIGHT_MAGIC",),
    "INDUSTRY": ("RIGHT_HARVESTING", "RIGHT_MANUFACTURING", "RIGHT_REFINING"),
}
# page block: from "if (this.panelCurrentPage == GUIPanelPage.X" to the next such if
_blocks = re.split(r"(?=if \(this\.panelCurrentPage == GUIEnums\.GUIPanelPage\.)", _rp)
_menu = {}
for _b in _blocks:
    _m = re.match(r"if \(this\.panelCurrentPage == GUIEnums\.GUIPanelPage\.(\w+)\)", _b)
    if not _m:
        continue
    _page = _m.group(1)
    # only the building buttons of this page, not the tail of the file after it
    _b = _b[:_b.find("\n        }\n")] if "\n        }\n" in _b else _b
    for _cat, _prefixes in _pages.items():
        if any(_page == _p or _page.startswith(_p + "_") for _p in _prefixes):
            # since 2.20.0 mod buildings are drawn via the toggle: tiltaBuildButton(this.panelX, TileSet.X, ...)
            _menu.setdefault(_cat, set()).update(re.findall(
                r"(?:objectCount\(|tiltaBuildButton\(this\.\w+, )MapTilesLoader\.TileSet\.(\w+)", _b))
for _cat in _pages:
    _m = re.search(r"static final String\[\] " + _cat + r" = \{([^}]*)\}", _tfo)
    _have = set(re.findall(r'"(\w+)"', _m.group(1))) if _m else set()
    _want = _menu.get(_cat, set())
    if not _want:
        fail(f"verify: на страницах меню {_pages[_cat]} не нашлось ни одной постройки — разбор RightPanel сломан")
    elif _have != _want:
        fail(f"TiltaFocus.{_cat} расходится с меню строительства: "
             f"нет в фокусе {sorted(_want - _have)}, лишние {sorted(_have - _want)}")
# (2) Where the focus is applied: AFTER the shared list is built, in sortPriorityList itself.
_om = (ROOT / "src/rtr/objects/ObjectModule.java").read_text(encoding="utf-8")
_sp = _om[_om.find("private void sortPriorityList()"):]
_sp = _sp[:_sp.find("\n    }\n")]
_i = _sp.find("this.objectMasterBuildingPriorityList.addAll(arrayList)")
_j = _sp.find("rtr.tilta.TiltaFocus.apply(this.objectMasterBuildingPriorityList)")
if not (0 <= _i < _j):
    fail("ObjectModule.sortPriorityList: фокус не применяется после сборки общего списка — строители его не увидят")
if "TiltaFocus.apply(this.objectGroupedPriorityList" in _om:
    fail("ObjectModule: фокус переставляет ГРУППЫ игрока — испортит его список и сейв")
for _need, _why in (
        ("dataMap.put(rtr.tilta.TiltaFocus.KEY, rtr.tilta.TiltaFocus.encode())", "режим не пишется в сейв"),
        ("rtr.tilta.TiltaFocus.load(dataMap.getOrDefault((Object)rtr.tilta.TiltaFocus.KEY", "режим не читается из сейва")):
    if _need not in _om:
        fail(f"ObjectModule: {_why}")
_me = _om[_om.find("protected void loadMapEditor()"):]
_me = _me[:_me.find("\n    }\n")]
if "rtr.tilta.TiltaFocus.load(null)" not in _me:
    fail("ObjectModule.loadMapEditor: фокус не сбрасывается — новая игра унаследует режим прошлой")
# (3) Trap: at the moment of sortPriorityList the foreman's office list is empty, active() is always "no".
_ap = _tfo[_tfo.find("public static void apply("):]
_ap = _ap[:_ap.find("\n    }\n")]
if "active()" in re.sub(r"//.*|/\*[\s\S]*?\*/", "", _ap):
    fail("TiltaFocus.apply спрашивает TiltaForeman.active() — в sortPriorityList список прорабских пуст, фокус не включится никогда")
if "isForemanPost(" not in _ap or "ObjectSubType.BUILT" not in _ap or "isPaused()" not in _ap:
    fail("TiltaFocus.apply: не ищет в списке достроенную прорабскую не на паузе")
# (3b) Completely random (2.20.6): apply shuffles the common list once a Foreman's Post works, and
#      the nearest-first sort of the builders stands aside, otherwise the nearest site wins again.
_ap = _tfo[_tfo.find("public static void apply(ArrayList<ObjectBase> list)"):]
_ap = _ap[:_ap.find("\n    }\n")]
if "m == Mode.RANDOM" not in _ap or "Collections.shuffle(list, RANDOM_ORDER)" not in _ap:
    fail("TiltaFocus.apply: режим Completely random не перемешивает общий список стройки")
_tfm = (ROOT / "src/rtr/tilta/TiltaForeman.java").read_text(encoding="utf-8")
_nw = _tfm[_tfm.find("public static void nearestWithinGroups("):]
_nw = _nw[:_nw.find("\n    }\n")]
if "TiltaFocus.Mode.RANDOM" not in _nw:
    fail("TiltaForeman.nearestWithinGroups не уступает Completely random — строители снова пойдут к ближайшей стройке")
notes.append("Completely random: общий список стройки перемешан, сортировка по расстоянию не вмешивается")

# --- 2.20.8: the right column of the selected-building panel stays inside its fixed-height frame.
# A second missile is one "Uncharged" line under the first block (PATCH-49), and the Tilta
# multipliers line, the same on every tower, is drawn last and only if it still fits (PATCH-50).
_sop = (ROOT / "src/rtr/gui/states/playstate/SelectedObjectPanel.java").read_text(encoding="utf-8")
_i_aura = _sop.find("String tiltaAura = rtr.tilta.TiltaTargeting.auraLine(selectedObject);")
_i_mods = _sop.find("if (tiltaMods != null && row3ListY <= rtr.tilta.TiltaPanel.lastLineTop(this.panel.getHeight()))")
if _i_aura < 0 or _i_mods < _i_aura:
    fail("SelectedObjectPanel: строка множителей Tilta не последняя или без проверки места — "
         "у башни со вторым снарядом под маяком панель снова вылезет за рамку")
if 'Text.getText("playSelectedObjectPanel.unchargedDamage")' in _sop:
    fail("SelectedObjectPanel: снова отдельный блок Uncharged Damage с заголовком — места под наши строки не хватит")
notes.append("панель выбранной башни: второй снаряд одной строкой, множители Tilta последними и только если влезают")
# (4) Icon: on the Foreman's Office whenever the mode is not Default (the player's request), in
#     the slot after pause/demolish; the ring is there too.
_si = _tfo[_tfo.find("public static boolean showIconOn("):]
_si = _si[:_si.find("\n    }\n")]
_si_code = re.sub(r"//.*|/\*[\s\S]*?\*/", "", _si)
if "Mode.DEFAULT" not in _si_code or "isForemanPost(" not in _si_code:
    fail("TiltaFocus.showIconOn: значок не по правилу «прорабская и режим не Default»")
for _bad in ("BUILT", "isPaused", "active()"):
    if _bad in _si_code:
        fail(f"TiltaFocus.showIconOn: значок зависит от {_bad} — игрок просил показывать его ВСЕГДА, когда режим не Default")
_ob = (ROOT / "src/rtr/objects/ObjectBase.java").read_text(encoding="utf-8")
_ri = _ob[_ob.find("private void renderOverlayIcons("):]
_ri = _ri[:_ri.find("\n    }\n")]
if "TiltaFocus.showIconOn(this)" not in _ri or "TiltaFocus.icon()" not in _ri \
        or "TiltaFocus.iconSlot(this.paused, subType == ObjectSubType.DISMANTLE)" not in _ri:
    fail("ObjectBase.renderOverlayIcons: значок фокуса не рисуется или налезает на паузу/снос")
_ui = _ob[_ob.find("private void updateOverlayIcons("):]
_ui = _ui[:_ui.find("\n    }\n")]
if "TiltaFocus.showIconOn(this)" not in _ui or "TiltaFocus.iconSlot(" not in _ui:
    fail("ObjectBase.updateOverlayIcons: нет кольца у значка фокуса")
# (5) Button and line in the panel, click in PlayState.
_sop = (ROOT / "src/rtr/gui/states/playstate/SelectedObjectPanel.java").read_text(encoding="utf-8")
if not re.search(r"isForemanPost\(selectedObjectFlags\.getBaseType\(\)\)\) \{\s*this\.tiltaFocus\.render\(", _sop):
    fail("SelectedObjectPanel: кнопка фокуса рисуется не только у прорабской (или не рисуется вовсе)")
if "this.guiButtons.add(this.tiltaFocus)" not in _sop:
    fail("SelectedObjectPanel: кнопка фокуса не зарегистрирована — клик не дойдёт")
if "rtr.tilta.TiltaFocus.panelLine(selectedObject)" not in _sop:
    fail("SelectedObjectPanel: нет строки «Focus:» в панели прорабской")
_ps = (ROOT / "src/rtr/states/PlayState.java").read_text(encoding="utf-8")
if not re.search(r'"tiltaFocus"\)\) \{[\s\S]{0,400}?isForemanPost\([\s\S]{0,200}?TiltaFocus\.cycle\(rightClick\)', _ps):
    fail("PlayState: клик по «F» не листает режим (или листает у чужой постройки)")
notes.append("фокус прорабской: категории = вкладки меню, только общий список, сейв, значок всегда при не-Default")

# --- 2.17.1: our button tooltips must fit into the game's frame.
# GUIToolTipOverlay picks one of 12 frames toolTipDescription1..12 by the number of
# lines (wrapped at 142 px in the BODY font, that is ~22-27 characters). The frame does not grow
# longer, and the text runs on, over the selected object panel. That happened with
# "F" in 2.17.0 (player's screenshot) and, as it turned out, with "G" since 2.2.x.
# Wrapping here is greedy by words at 24 characters (with a margin), the limit is 9 lines
# with 12 in the frame.
def _tt_lines(s, n=24):
    lines, cur = [], ""
    for w in s.split():
        if not cur:
            cur = w
        elif len(cur) + 1 + len(w) <= n:
            cur += " " + w
        else:
            lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])
_tt_found = 0
for _f in sorted((ROOT / "src/rtr").rglob("*.java")):
    _txt = _f.read_text(encoding="utf-8")
    for _m in re.finditer(r'setToolTip\(\s*"([^"]*)"\s*,\s*"([^"]*)"', _txt):
        _tt_found += 1
        _n = len(_tt_lines(_m.group(2)))
        if _n > 9:
            fail(f"{_f.name}: подсказка «{_m.group(1)}» — {_n} строк при рамке игры до 12 (лимит 9 с запасом): "
                 "текст вылезет из рамки поверх панели. Сократи, подробности — в README или описание постройки")
if _tt_found < 3:
    fail(f"verify: нашлось всего {_tt_found} наших подсказок с текстом — разбор сломан (ждали T, G, F)")
notes.append(f"подсказки кнопок ({_tt_found}) влезают в рамку игры")

# Building descriptions must fit every panel that shows them (2.20.4). All three wrap with the
# game's own Text.wrapString(text, BODY, 1, width), 15 px a line, and none of them grows its art:
#   - build-menu hover panel (RightObjectDescriptionPanel, width 230), first stage only. PATCH-6
#     moves the rows under the text down, so in 2.20.3 the 12-line Soul Anchor text pushed Range
#     Generated, Desirability and Accepts Essence onto and below the bottom edge (the player's
#     screenshot). That panel holds 9 lines: limit 8;
#   - upgrade panel (vanilla SelectedObjectUpgradePanel, width 230), every later stage: a fixed
#     81 px, so a sixth line runs into "Construction Requirements": limit 5;
#   - map tooltip over a placed building (GUIToolTipOverlay, width 142), every stage: frames for
#     1..12 lines, a 13th runs out of the frame (the Water Catapult report): limit 11.
# Characters stand in for lines here: the exact count needs the game's font. Each cap is the
# shortest text that breaks a line limit of its kind, minus one. Measured on 2026-12-12 with the
# game's Text.wrapString on its JRE 1.8.0_202 and defaultEnglish (JDK 21 gives the same caps) over
# every word-boundary prefix of the 305 vanilla building descriptions and the 27 of Tilta 2.20.3
# and 2.20.4, 7581 texts:
#   - first stage: 235 characters already wrap to 12 lines at width 142 (a prefix of the 2.20.3
#     Soul Lantern text), so 234; at width 230 a 9th line needs at least 318;
#   - later stages: 193 characters already wrap to 6 lines at width 230 (a prefix of the 2.20.3
#     Conduit Beacon text), so 192.
# How it was measured, in detail: docs/DEVLOG.ru.md, "Описания построек короче (2.20.4)".
_DESC_FIRST_STAGE_MAX_CHARS = 234
_DESC_LATER_STAGE_MAX_CHARS = 192
sys.path.insert(0, str(ROOT))
import patch_localization as _pl
_desc_bad = []
for _t in _pl.TOWERS:
    for _i, (_stage, _name, _desc) in enumerate(_t["stages"]):
        _where = f"{_t['key']}/{_stage}"
        # '~' is a line break for wrapString and '$' starts a colour code: either one breaks the
        # characters-for-lines estimate; text.yml is written in latin1, so printable ASCII only.
        if not all(" " <= _c <= "~" for _c in _desc) or "~" in _desc or "$" in _desc:
            _desc_bad.append(f"{_where}: не печатный ASCII, «~» или «$» — «~» игра читает как перенос "
                             "строки, «$» как код цвета, а text.yml пишется в latin1")
        if _i == 0 and len(_desc) > _DESC_FIRST_STAGE_MAX_CHARS:
            _desc_bad.append(f"{_where}: {len(_desc)} символов при пределе {_DESC_FIRST_STAGE_MAX_CHARS} "
                             "для первой стадии — подсказка над постройкой на карте может не влезть в 11 "
                             "строк и вылезет из рамки, а в меню строительства уйдут за рамку нижние строки. "
                             "Сократи, подробности — в README или дневник")
        elif _i > 0 and len(_desc) > _DESC_LATER_STAGE_MAX_CHARS:
            _desc_bad.append(f"{_where}: {len(_desc)} символов при пределе {_DESC_LATER_STAGE_MAX_CHARS} "
                             "для апгрейда — в панели апгрейда под текст ровно 5 строк, шестая налезет "
                             "на Construction Requirements. Сократи, подробности — в README или дневник")
for _b in _desc_bad:
    fail(f"patch_localization: описание {_b}")
if not _desc_bad:
    notes.append(f"описания построек влезают в панели: первая стадия до {_DESC_FIRST_STAGE_MAX_CHARS} "
                 f"символов, апгрейды до {_DESC_LATER_STAGE_MAX_CHARS} (меню, панель апгрейда, подсказка на карте)")

# --- 2.17.2: focus for carriers (TILTA-PATCH-33). A vanilla carrier takes
# a RANDOM needed resource; the focus moves the resources of its sites forward, after
# the shuffle (otherwise it gets erased) and before the choice. There must be no idling: the list
# is only reordered, nothing is dropped, and if a resource is not in stock
# the vanilla loop takes the next one.
_dc = (ROOT / "src/rtr/mobs/ai/AIDeliverConstructionResource.java").read_text(encoding="utf-8")
_fw = _dc[_dc.find("private void findWork()"):]
_fw = _fw[:_fw.find("\n    }\n")]
_s = _fw.find("Collections.shuffle(canDeliverResources);")
_p = _fw.find("rtr.tilta.TiltaFocus.preferFocusTypes(canDeliverResources, validConstruction)")
_l = _fw.find("for (ResourceModule.ResourceType deliveryType : canDeliverResources)")
if not (0 <= _s < _p < _l):
    fail("AIDeliverConstructionResource: ресурсы фокуса ставятся не между перемешиванием и выбором — носильщики фокус не видят")
if "if (validStoresByTypeLowestPriorityArray.size() == 0 && resourcesOnGroundByTypeArray.size() == 0) continue;" not in _fw:
    fail("AIDeliverConstructionResource: пропал ванильный переход к следующему ресурсу — при фокусе носильщик встанет без дела")
_pf = _tfo = (ROOT / "src/rtr/tilta/TiltaFocus.java").read_text(encoding="utf-8")
_pf = _pf[_pf.find("public static void preferFocusTypes("):]
_pf = _pf[:_pf.find("\n    }\n")]
_pfc = re.sub(r"//.*|/\*[\s\S]*?\*/", "", _pf)
if "Mode.DEFAULT" not in _pfc or "TiltaForeman.active()" not in _pfc:
    fail("TiltaFocus.preferFocusTypes: работает без проверки Default/прорабской — носильщики сбиты и без фокуса")
for _bad in (".remove(", ".clear()", ".subList("):
    # there is no reason to allow clear on the copy: the method only reorders via set
    if "types" + _bad in _pfc:
        fail(f"TiltaFocus.preferFocusTypes: types{_bad} — ресурсы выкидываются из выбора, носильщик может встать без дела")
if "types.set(i, copy.get(order[i]))" not in _pfc:
    fail("TiltaFocus.preferFocusTypes: перестановка не через partition — порядок ресурсов фокуса или остальных ломается")
notes.append("фокус для носильщиков: ресурсы фокуса вперёд после перемешивания, остальные не выкинуты")

# --- 2.17.3: the October 8 crash in vanilla AICombatBuildings (TILTA-PATCH-34).
# A shooter with a target but no aim point (secondaryCoordinates) crashed with an NPE.
# Every place where the point is dereferenced must come after the guard.
_cb = (ROOT / "src/rtr/mobs/ai/AICombatBuildings.java").read_text(encoding="utf-8")
def _cb_body(name):
    i = _cb.find(f"private {name}")
    if i < 0:
        return ""
    b = _cb[i:]
    return b[:b.find("\n    }\n")]
_guard = "rtr.tilta.TiltaCombat.ensureRangedAim(this.thisMob)"
_users = {}
for _m in re.finditer(r"\n    (?:private|public|protected) [^\n(]*?(\w+)\(", _cb):
    _name = _m.group(1)
    _b = _cb[_m.start():]
    _b = _b[:_b.find("\n    }\n")]
    if "getSecondaryCoordinates()" in _b:
        _users[_name] = _b
_guarded = {"attackBuildingRanged", "getBestRangedCoordinates"}
for _name, _b in _users.items():
    if _name in _guarded:
        _g = _b.find(_guard)
        _u = _b.find("getSecondaryCoordinates()")
        if not (0 <= _g < _u):
            fail(f"AICombatBuildings.{_name}: точку прицела берут до страховки — вернётся краш 8 октября")
    elif _name == "verifyRangedTarget":
        # called only from attackBuildingRanged, already after the guard
        _calls = [m.start() for m in re.finditer(r"this\.verifyRangedTarget\(", _cb)]
        _arb = _cb.find("private void attackBuildingRanged()")
        _arb_end = _arb + len(_users.get("attackBuildingRanged", ""))
        if not _calls or any(not (_arb <= c <= _arb_end) for c in _calls):
            fail("AICombatBuildings.verifyRangedTarget зовётся не только из attackBuildingRanged — там нет страховки точки прицела")
    else:
        fail(f"AICombatBuildings.{_name}: новое место, где разыменовывают точку прицела, без страховки TiltaCombat")
if len(_users) < 3:
    fail(f"verify: в AICombatBuildings нашлось {len(_users)} мест с точкой прицела, ждали 3 — разбор сломан")
notes.append("ИИ «атаковать постройку»: точка прицела стрелка всегда под страховкой (краш 8 октября)")

# --- 2.17.4: holes in the Road Camp platform. The camp is built from the platform
# of the vanilla ballista; the "remove the weapon and winch" frames cut to transparency
# the bottom of the rim's north block and the whole east block: the player saw grass at the top and
# on the right. Rule: everything opaque on the vanilla ballista is also opaque on
# the finished camp (row 0) and the abandoned one (row 7).
try:
    from PIL import Image as _Irc
    if not (ROOT / "artsrc/vanilla/ballistaTower.png").exists():
        # 2.20.2: the public sources have no vanilla art, prepare.sh puts it in from the game
        # folder. No folder next to Core.jar means no donor: an honest skip, not a failure.
        raise ImportError("artsrc/vanilla/ballistaTower.png")
    _ball = _Irc.open(ROOT / "artsrc/vanilla/ballistaTower.png").convert("RGBA").crop((0, 0, 80, 80))
    _rc = _Irc.open(ROOT / "assets/res/maps/base/roadCamp.png").convert("RGBA")
    _bp = _ball.load()
    for _row, _what in ((0, "готовый"), (7, "брошенный")):
        _cell = _rc.crop((0, 80 * _row, 80, 80 * _row + 80)).load()
        _holes = [(x, y) for y in range(80) for x in range(80)
                  if _bp[x, y][3] > 0 and _cell[x, y][3] == 0]
        if _holes:
            _xs = [h[0] for h in _holes]
            _ys = [h[1] for h in _holes]
            fail(f"roadCamp ({_what}): {len(_holes)} прозрачных пикселей внутри платформы баллисты "
                 f"(x {min(_xs)}..{max(_xs)}, y {min(_ys)}..{max(_ys)}) — сквозь лагерь видна трава")
    notes.append("дорожный лагерь: платформа без дыр, силуэт не меньше ванильной баллисты")
except ImportError as _why:
    skips.append(f"дыры в платформе лагеря не проверены: нет {_why}")

# --- 2.17.4: our round buttons have icons, not letters (TILTA-PATCH-35).
# The player took the letters T/G/F for keys, and there are no keys. And nowhere in player-visible
# texts do we write "press F" and the like.
_sop = (ROOT / "src/rtr/gui/states/playstate/SelectedObjectPanel.java").read_text(encoding="utf-8")
_bare = re.findall(r'new GUIRoundButton\("(tilta\w+)",\s*"[^"]*",\s*\d\)', _sop)
if _bare:
    fail(f"SelectedObjectPanel: кнопки {_bare} без значка — игра нарисует букву, её примут за клавишу")
_iconed = re.findall(r'new GUIRoundButton\("(tilta\w+)",\s*"[^"]*",\s*rtr\.tilta\.TiltaIcons\.\w+,\s*\d\)', _sop)
if sorted(_iconed) != ["tiltaFocus", "tiltaGate", "tiltaTarget"]:
    fail(f"SelectedObjectPanel: кнопки со значками {sorted(_iconed)}, ждали tiltaFocus, tiltaGate, tiltaTarget")
_grb = (ROOT / "src/rtr/gui/buttons/GUIRoundButton.java").read_text(encoding="utf-8")
_rnd = _grb[_grb.find("public void render("):]
_rnd = _rnd[:_rnd.find("\n    }\n")]
_bi = _rnd.find("rtr.tilta.TiltaIcons.image(this.tiltaIcon)")
_fd = _rnd.find("this.buttonFrame.draw(")
if not (0 <= _bi < _fd) or "this.hasImage = true;" not in _rnd:
    fail("GUIRoundButton.render: значок не подставляется до отрисовки — на кнопке останется буква")
_visible = []
for _f in ("src/rtr/tilta/TiltaFocus.java", "src/rtr/gui/states/playstate/SelectedObjectPanel.java",
           "patch_localization.py"):
    _txt = (ROOT / _f).read_text(encoding="utf-8")
    _code = re.sub(r"//[^\n]*|/\*[\s\S]*?\*/|^\s*#[^\n]*", "", _txt, flags=re.M)
    for _s in re.findall(r'"((?:[^"\\]|\\.)*)"', _code):
        if re.search(r"\b[Pp]ress [A-Z]\b|\b[A-Z] button\b|\bhotkey\b|\bshortcut\b", _s):
            _visible.append(f"{_f}: «{_s[:60]}»")
if _visible:
    fail("видимый игроку текст ссылается на клавишу, которой нет: " + "; ".join(_visible[:3]))
notes.append("наши круглые кнопки со значками, в текстах нет «press F» — клавиш у них нет")

# --- 2.17.4: tower radius circle = the radius at which it really searches for a target.
# Under a beacon the target search ran at the aura radius, while the selection circle and the
# coverage map drew the nominal one (player: "the bullet tower next to a beacon has a circle smaller
# than the real one"). Both drawings must take TiltaTargeting.shownRange.
_ov = (ROOT / "src/rtr/gui/states/playstate/Overlay.java").read_text(encoding="utf-8")
_dm = (ROOT / "src/rtr/DataModule.java").read_text(encoding="utf-8")
if "o.getTower().getTowerFlags().getDistance()" in _ov:
    fail("Overlay: круг выделенной башни снова по паспортному радиусу — под маяком он меньше настоящего")
if "Utilities.createRangeMap(rtr.tilta.TiltaTargeting.shownRange(o))" not in _ov:
    fail("Overlay: круг выделенной башни не через TiltaTargeting.shownRange")
_trm = _dm[_dm.find("DataDisplayMode.TOWER_RANGE_MAP) {"):]
_trm = _trm[:_trm.find("GL11.glBlendFunc")]
if "t.getTowerFlags().getDistance()" in _trm or "rtr.tilta.TiltaTargeting.shownRange(o)" not in _trm:
    fail("DataModule: карта покрытия башен не через TiltaTargeting.shownRange — под маяком покрытие занижено")
_tt = (ROOT / "src/rtr/tilta/TiltaTargeting.java").read_text(encoding="utf-8")
_tc = _tt[_tt.find("public static java.util.ArrayList<MobBase> towerCandidates("):]
_tc = _tc[:_tc.find("\n    }\n")]
if "auraTowerRange(tower.getID(), distance)" not in _tc:
    fail("TiltaTargeting.towerCandidates: радиус под аурой считается не той формулой, что круг")
# Which towers the aura really extends: those that in src search for a target via
# towerCandidates or Tilta.auraScaledRadius. The other tower classes from Core.jar
# must be in the auraRangeApplies exceptions, otherwise the circle lies the other way.
_src_towers = {p.stem for p in (ROOT / "src/rtr/objects/towerhead").glob("Tower*.java")}
_jar_towers = set()
try:
    import zipfile as _zf
    with _zf.ZipFile(ROOT / "vanilla/Core.jar") as _z:
        for _n in _z.namelist():
            _m = re.fullmatch(r"rtr/objects/towerhead/(Tower\w+)\.class", _n)
            if _m and "$" not in _n:
                _jar_towers.add(_m.group(1))
except Exception as _e:
    fail(f"verify: не прочитал список башен из Core.jar: {_e}")
_ar = _tt[_tt.find("public static boolean auraRangeApplies("):]
_ar = _ar[:_ar.find("\n    }\n")]
_excluded = set(re.findall(r"instanceof rtr\.objects\.towerhead\.(Tower\w+)", _ar))
for _cls in sorted(_src_towers | _jar_towers):
    if _cls in ("TowerBase", "TowerSupportBeacon"):
        continue  # the base and the beacon itself (beacons do not buff each other)
    if _cls in _src_towers:
        _txt = (ROOT / f"src/rtr/objects/towerhead/{_cls}.java").read_text(encoding="utf-8")
        _uses = "TiltaTargeting.towerCandidates(" in _txt or "Tilta.auraScaledRadius(" in _txt
        if not _uses and _cls not in _excluded:
            fail(f"{_cls}: ищет цель без ауры, а круг рисуется с аурой — добавь в исключения auraRangeApplies")
        if _uses and _cls in _excluded:
            fail(f"{_cls}: ищет цель с аурой, а круг рисуется без неё — убери из исключений auraRangeApplies")
    elif _cls not in _excluded:
        fail(f"{_cls}: ванильный класс башни ищет цель мимо towerCandidates — добавь в исключения auraRangeApplies")
notes.append("круг радиуса башни и карта покрытия — тот же радиус, что в поиске цели, с аурой маяка")

# --- 2.17.5: monster health multiplier (TILTA-PATCH-37). Every monster class
# from Core.jar must override calculateHitPointsMax: the vanilla
# recalculation (strength * 3) fires on every level, and a class without the insertion
# would silently stay vanilla.
_mon_jar = set()
try:
    import zipfile as _zf2
    with _zf2.ZipFile(ROOT / "vanilla/Core.jar") as _z2:
        for _n in _z2.namelist():
            _m = re.fullmatch(r"rtr/mobs/monsters/(\w+)\.class", _n)
            if _m and not _m.group(1).endswith("Flags"):
                _mon_jar.add(_m.group(1))
except Exception as _e:
    fail(f"verify: не прочитал классы монстров из Core.jar: {_e}")
for _cls in sorted(_mon_jar):
    _f = ROOT / f"src/rtr/mobs/monsters/{_cls}.java"
    if not _f.is_file():
        fail(f"{_cls}: класса монстра нет в src — его здоровье не множится")
        continue
    _t = _f.read_text(encoding="utf-8")
    _ov = _t[_t.find("public void calculateHitPointsMax()"):] if "public void calculateHitPointsMax()" in _t else ""
    _ov = _ov[:_ov.find("\n    }\n")]
    _s = _ov.find("super.calculateHitPointsMax();")
    _h = _ov.find("rtr.tilta.TiltaMonsters.hitPointsMax(this, this.hitPointsMax)")
    if not (0 <= _s < _h):
        fail(f"{_cls}: calculateHitPointsMax не множит здоровье после ванильного пересчёта")
if len(_mon_jar) < 20:
    fail(f"verify: в Core.jar нашлось {len(_mon_jar)} классов монстров, ждали 22 — разбор сломан")
_tm = (ROOT / "src/rtr/tilta/TiltaMonsters.java").read_text(encoding="utf-8")
if "MobBase.MobGroup.MONSTER" not in _tm:
    fail("TiltaMonsters: множитель не ограничен группой MONSTER — очарованные тоже раздуются")
notes.append(f"здоровье монстров: все {len(_mon_jar)} классов множат HP на каждом пересчёте")

# --- 2.17.6: Harvest spell crash (TILTA-PATCH-38). harvestResource
# returns null when the resource value on a cell is stuck but the resource tile
# is already gone; vanilla SpellHarvest put that null on the ground.
_sh = (ROOT / "src/rtr/influence/SpellHarvest.java").read_text(encoding="utf-8")
_hi = _sh.find("ResourceBase resourceSelection = this.resource.harvestResource(")
_ni = _sh.find("if (resourceSelection == null) {", _hi)
_ui = _sh.find("this.resource.setResourcesOnGround(drop.getX(), drop.getY(), resourceSelection);")
_ei = _sh.find("} else {", _ni)
if not (0 <= _hi < _ni < _ei < _ui):
    fail("SpellHarvest: результат harvestResource кладут на землю без проверки на null — вернётся краш 8 октября")
if "this.resource.updateResourceMap(o.getX(), o.getY());" not in _sh[_ni:_ei]:
    fail("SpellHarvest: залипшая клетка не синхронизируется — заклинание будет выбирать её снова и снова")
notes.append("заклинание Harvest не кладёт на землю пустой сбор (краш 8 октября)")

# --- Pressure on corruption monsters (TILTA-PATCH-39/40, 2.18.0).
#
# Corruption spawns monsters in three places, and the pressure must be on all three, otherwise
# some "corruption" monsters follow vanilla. And only on them: events (blood rain,
# meteors, slime splitting) the player asked not to touch.
_ob = (ROOT / "src/rtr/objects/ObjectBase.java").read_text(encoding="utf-8")
_cm = (ROOT / "src/rtr/spawning/CorruptionModule.java").read_text(encoding="utf-8")
if "monsterAmount = rtr.tilta.Tilta.pressureCount(monsterAmount);" not in _ob:
    fail("ObjectBase.takeDamage: защитники порченой постройки идут без давления")
if "totalDrones = rtr.tilta.Tilta.pressureCap(totalDrones);" not in _cm:
    fail("CorruptionModule.spawnDronesUpdate: потолок дронов без давления")
if "rtr.tilta.Tilta.pressureCount(1)" not in _cm:
    fail("CorruptionModule.corruptionRetract: монстр отступающей порчи без давления")
_pressure_allowed = {"src/rtr/objects/ObjectBase.java", "src/rtr/spawning/CorruptionModule.java",
                     "src/rtr/tilta/Tilta.java"}
for _p in sorted((ROOT / "src").rglob("*.java")):
    _rel = _p.relative_to(ROOT).as_posix()
    if _rel not in _pressure_allowed and ("pressureCount(" in (_t := _p.read_text(encoding="utf-8")) or "pressureCap(" in _t):
        fail(f"{_rel}: давление на монстров вне порчи — события игрок просил не трогать")
notes.append("давление стоит на всех трёх источниках порчи и только на них")

# --- 2.19.0: water catapult: projectiles (TILTA-PATCH-41) and statuses (TILTA-PATCH-42).
#
# A projectile type without a prototype crashes the game: MissileFactory.getNewInstance takes the
# prototype's class and throws an NPE on null, past its catch. Without art the projectile is invisible.
# New types go strictly at the end of the enum: that way vanilla ordinals do not shift.
_mm = (ROOT / "src/rtr/missiles/MissileModule.java").read_text(encoding="utf-8")
_mf = (ROOT / "src/rtr/missiles/MissileFactory.java").read_text(encoding="utf-8")
_tt_text = (ROOT / "src/rtr/tilta/TiltaText.java").read_text(encoding="utf-8")
_enum = _mm[_mm.find("public static enum MissileType {"):]
_consts = re.findall(r"^ {8}([A-Z][A-Z0-9_]*)\(", _enum[:_enum.find(";\n")], re.M)
# Type -> (projectile class, name key, missiles.png cell, damage type, prefix
# of damage constants in TiltaCatapult). Order is by stage: BASE, U1, U2, ICE.
_CATAPULT_SHOTS = {
    "WATER_CATAPULT_SHOT": ("MissileWaterCatapultShot", "waterCatapultShot", "getSprite(0, 3)", "WATER", "WATER"),
    "HEAVY_WATER_CATAPULT_SHOT": ("MissileHeavyWaterCatapultShot", "heavyWaterCatapultShot", "getSprite(0, 3)",
                                  "WATER", "HEAVY"),
    "REINFORCED_WATER_CATAPULT_SHOT": ("MissileReinforcedWaterCatapultShot", "reinforcedWaterCatapultShot",
                                       "getSprite(0, 3)", "WATER", "REINFORCED"),
    "ICE_CATAPULT_SHOT": ("MissileIceCatapultShot", "iceCatapultShot", "getSprite(3, 3)", "ICE", "ICE"),
}
if len(_consts) < 58:
    fail(f"MissileType: разобрано {len(_consts)} констант, у ванили их 58 — разбор сломан")
elif _consts[-len(_CATAPULT_SHOTS):] != list(_CATAPULT_SHOTS):
    fail("MissileType: снаряды катапульты не в конце enum или не в порядке словаря ТЗ: "
         + ", ".join(_consts[-len(_CATAPULT_SHOTS):]))
# Factory prototypes are checked as "type -> class" pairs, not by line presence: swapping
# classes swaps the stages' damage (getNewInstance takes the prototype's class), and the panels
# show the same mixed-up numbers. A repeated put would silently overwrite the EnumMap.
_proto_pairs = re.findall(r"m = new ([\w.]+)\(\);\s*m\.initMissile\(0, 0\);\s*"
                          r"this\.missileInstances\.put\(MissileModule\.MissileType\.(\w+), m\);", _mf)
_proto = {_t: _c.rsplit(".", 1)[-1] for _c, _t in _proto_pairs}
_puts = _mf.count("this.missileInstances.put(")
if len(_proto_pairs) != _puts or len(_proto) != _puts:
    fail(f"MissileFactory: {_puts} put, разобрано пар {len(_proto_pairs)}, типов {len(_proto)} — "
         "дубль put молча перезапишет прототип, или разбор сломан")
for _c in _consts:
    if _c not in _proto:
        fail(f"MissileFactory: у {_c} нет прототипа — getNewInstance упадёт NPE")
    if f"this.missileImages.put(MissileType.{_c}, " not in _mm:
        fail(f"MissileModule.initModule: у {_c} нет картинки — снаряд будет невидим")
for _c, (_cls, _key, _cell, _dmg, _pfx) in _CATAPULT_SHOTS.items():
    _src = ROOT / f"src/rtr/missiles/catapult/{_cls}.java"
    _t = _src.read_text(encoding="utf-8") if _src.is_file() else ""
    if f"this.missileType = MissileModule.MissileType.{_c};" not in _t:
        fail(f"{_cls}: не задаёт тип {_c} — прототип и снаряд разойдутся")
    for _b in ("Min", "Max"):
        if f"this.damageTypes{_b}.put(MobBase.DamageType.{_dmg}, TiltaCatapult.{_pfx}_{_b.upper()});" not in _t:
            fail(f"{_cls}: урон не {_dmg} из TiltaCatapult.{_pfx}_{_b.upper()} — стадия разойдётся уроном с ТЗ")
    if _proto.get(_c) != _cls:
        fail(f"MissileFactory: прототип {_c} — {_proto.get(_c)}, ждали {_cls}: стадии поменяются уроном")
    if f"this.missileImages.put(MissileType.{_c}, this.missileBaseSpriteSheet.{_cell});" not in _mm:
        fail(f"MissileModule: у {_c} не ванильная клетка {_cell}")
    if not re.search(rf'^ {{8}}{_c}\(rtr\.tilta\.TiltaText\.get\("missileName\.{_key}"\)\)[,;]$', _enum, re.M) \
            or f'"missileName.{_key}"' not in _tt_text:
        fail(f"{_c}: имя не через TiltaText по ключу missileName.{_key} или нет запасной строки")

# The stage projectile in the head. A swapped case is seen neither by SEMANTIC_CHECKS (it has only
# name bytes) nor by the self-test with LinkCheck: the stages would silently swap damage.
_hf = (ROOT / "src/rtr/objects/towerhead/towerheadflags/WaterCatapultTowerHeadFlags.java").read_text(encoding="utf-8")
_mfor = _hf[_hf.find("missileFor(int stage) {"):]
_mfor = _mfor[:_mfor.find("\n    }\n")]
_stage_cases = dict(re.findall(r"case (\d+):\s*return MissileModule\.MissileType\.(\w+);", _mfor))
_stage_shots = [_stage_cases.get(str(_i)) for _i in range(len(_CATAPULT_SHOTS) - 1)] \
    + re.findall(r"default:\s*return MissileModule\.MissileType\.(\w+);", _mfor)
if _stage_shots != list(_CATAPULT_SHOTS) or len(_stage_cases) != len(_CATAPULT_SHOTS) - 1:
    fail("WaterCatapultTowerHeadFlags.missileFor: по стадиям " + ", ".join(map(str, _stage_shots))
         + ", ждали " + ", ".join(_CATAPULT_SHOTS) + " — стадии поменяются уроном")
# without essence ice shoots U2 water, and only on ICE
_alt = re.findall(r"if \(stage == STAGE_ICE\) \{(?:(?!\n        \}).)*?"
                  r"this\.altMissileType = MissileModule\.MissileType\.(\w+);", _hf, re.S)
if _alt != [list(_CATAPULT_SHOTS)[2]] or _hf.count("this.altMissileType =") != 1:
    fail(f"WaterCatapultTowerHeadFlags: запасной снаряд льда {_alt}, ждали только {list(_CATAPULT_SHOTS)[2]} "
         "под stage == STAGE_ICE")

# Splash centred on the impact tile and only on the target group: getMobsNearby without a group
# would hit villagers, and a centre from targetMob misses where the ball landed. Buildings
# get no splash: every hit on a corrupted building spawns defenders.
_cs = (ROOT / "src/rtr/missiles/catapult/MissileCatapultShotBase.java").read_text(encoding="utf-8")
_calls = re.findall(r"getMobsNearby\(([^()]*)\)", _cs)
if len(_calls) != 2 or any(len(_a.split(",")) != 4 or "targetMob" in _a or "group" not in _a for _a in _calls):
    fail("MissileCatapultShotBase: getMobsNearby без группы или с центром от цели: " + "; ".join(_calls))
if "getObjectsNearby" in _cs:
    fail("MissileCatapultShotBase: сплеш по постройкам — порча будет рожать защитников на каждом соседе")
_upd = _cs[_cs.find("public void update()"):]
if not _upd.split("{", 1)[1].lstrip().startswith("super.update();"):
    fail("MissileCatapultShotBase.update: super.update() не первым — нет часов снаряда и зажима тайла")
if "return Tilta.catapultDamageMultiplier();" not in _cs:
    fail("MissileCatapultShotBase: catapult.damage.multiplier не доходит до снаряда")
_mbx = (ROOT / "src/rtr/missiles/MissileBase.java").read_text(encoding="utf-8")
if "Tilta.auraDamageFor(this.firingObject.getID()) * this.tiltaShotDamageMultiplier();" not in _mbx:
    fail("MissileBase.applyTiltaTowerDamage: множитель типа снаряда не в общем scaleUp")

# Statuses: vanilla speed calculation first, then icing; a soaked mob's regen
# is zeroed BEFORE vanilla updateStatistics, otherwise it manages to heal.
for _cls in ("FireElemental", "Specter", "SpecterChild", "Drone"):
    _t = (ROOT / f"src/rtr/mobs/monsters/{_cls}.java").read_text(encoding="utf-8")
    _v = _t[_t.find("protected void calculatedCurrentVelocity()"):] if "protected void calculatedCurrentVelocity()" in _t else ""
    _v = _v[:_v.find("\n    }\n")]
    _s = _v.find("super.calculatedCurrentVelocity();")
    _c = _v.find("rtr.tilta.TiltaStatus.chilledVelocity(this, this.currentVelocity)")
    # super on the first line: anything before it the vanilla calculation overwrites
    _first = _v.split("{", 1)[1].lstrip() if "{" in _v else ""
    if not (0 <= _s < _c) or not _first.startswith("super.calculatedCurrentVelocity();"):
        fail(f"{_cls}.calculatedCurrentVelocity: super не первым или обледенение не после ванильного расчёта")
_fe = (ROOT / "src/rtr/mobs/monsters/FireElemental.java").read_text(encoding="utf-8")
_us = _fe[_fe.find("protected void updateStatistics()"):] if "protected void updateStatistics()" in _fe else ""
_us = _us[:_us.find("\n    }\n")]
if not (0 <= _us.find("this.healthRegenRateTick = 0;") < _us.find("super.updateStatistics();")):
    fail("FireElemental.updateStatistics: реген промокшего не обнулён до ванильного счёта")
if "this.weather.isRaining() || rtr.tilta.TiltaStatus.isSoaked(this)" not in _fe:
    fail("FireElemental.renderParticles: промокший не парит — статус не виден игроку")
notes.append(f"снаряды катапульты: {len(_CATAPULT_SHOTS)} типа в конце enum, у всех {len(_consts)} "
             "типов прототип и картинка; тип связан с классом, уроном, именем и стадией; "
             "сплеш по группе цели; статусы после ванильного расчёта")

# --- 2.19.0: water catapult: water, water carrier slot, shots, art.
#
# Catapult water is a "parallel line" (player's decision, 12.11): dirty buckets
# are carried by water carriers, and food never loses water because of the tower. Three things hold this,
# and all three are checked against the bytecode of the built jar, not the source:
#   1. no pump and no clean water. canCatchRain / canGenerateWater / increaseWater /
#      increaseDirtyWater are its own water source; WATER_BUCKET / WATER_BOTTLE are
#      clean water, and a building with it is a fountain for the thirsty; consumeStores eats
#      the whole bucket; hasFillArt on a single-column sheet crashes getTileLayer;
#   2. the dirty water storage priority is strictly lower than that of EVERY vanilla
#      building that stores it. Redistribution only moves up in
#      priority (AIRedistributeResources): the farm and purifier take from the tower,
#      the tower from them never. The keepers and their priorities come from the vanilla jar;
#   3. the water carrier slot at each stage is a slot in the shared WATER_MASTER pool: more
#      water carriers. Vanilla has no "water carrier to building" link: any carrier's bucket
#      goes to the highest priority with free room (AIStoreResourceInHand), and
#      the tower gets the surplus after the farms and the purifier.
_CLEAN_WATER = "чистая вода сделала бы башню фонтаном для жаждущих"
_OWN_WATER = "своей воды у башни нет: вёдра носят водоносы, а дождь заряжает ствол, не вёдра"
_WATER_FORBIDDEN = (
    (rb"(?<![A-Za-z0-9_])WATER_BUCKET", "WATER_BUCKET", _CLEAN_WATER),
    (rb"WATER_BOTTLE", "WATER_BOTTLE", _CLEAN_WATER),
    (rb"canCatchRain", "canCatchRain", _OWN_WATER),
    (rb"canGenerateWater", "canGenerateWater", _OWN_WATER),
    (rb"increaseWater", "increaseWater", _OWN_WATER),
    (rb"increaseDirtyWater", "increaseDirtyWater", _OWN_WATER),
    (rb"consumeStores", "consumeStores", "съедает ведро целиком, заряжать надо ходами ведра"),
    (rb"hasFillArt", "hasFillArt", "лист одноколоночный, fill-режим уронит getTileLayer"),
)
_CATAPULT_WATER_CLASSES = (
    "rtr/objects/objectflags/towers/WaterCatapultFlags.class",
    "rtr/objects/towerhead/TowerWaterCatapult.class",
    "rtr/tilta/TiltaCatapult.class",
    "rtr/tilta/TiltaCatapult$RainCharge.class",
)
with zipfile.ZipFile(DIST) as _dz:
    _dz_names = set(_dz.namelist())
    for _cls in _CATAPULT_WATER_CLASSES:
        if _cls not in _dz_names:
            fail(f"{_cls}: нет в сборке")
            continue
        _data = _dz.read(_cls)
        for _pat, _token, _why in _WATER_FORBIDDEN:
            if re.search(_pat, _data):
                fail(f"{_cls}: найдено запрещённое {_token} — {_why}")
notes.append("катапульта: ни насоса, ни чистой воды, ни consumeStores, ни hasFillArt")

# Where water carriers come from is a hint, like the vanilla farm's. Required would hang
# "Requires Well" over every finished catapult, although it has its own water carrier slot.
_wcf = (ROOT / "src/rtr/objects/objectflags/towers/WaterCatapultFlags.java").read_text(encoding="utf-8")
_water_hint = r"\b(?:WELL|RAIN_CATCHER|WATER_PURIFIER)\b"
if any(re.search(_water_hint, _r) for _r in re.findall(r"requiredSupportBuildings\.add\(([^;]*)\);", _wcf)):
    fail("WaterCatapultFlags: источник водоносов в required — над каждой готовой башней «Requires ...»")
elif not any(re.search(_water_hint, _r) for _r in re.findall(r"recommendedSupportBuildings\.add\(([^;]*)\);", _wcf)):
    fail("WaterCatapultFlags: нет подсказки, откуда берутся водоносы (recommended, как у фермы)")
else:
    notes.append("катапульта: источник водоносов — подсказка, а не требование")


def _javap(classpath, classes, *flags):
    """javap over several classes in one run: {class name: lines}."""
    out = subprocess.run([_jp, *flags, "-cp", str(classpath), *classes],
                         capture_output=True, text=True).stdout
    parts, cur = {}, None
    for ln in out.splitlines():
        m = re.match(r"^\S.*?\b(?:class|enum|interface) ([\w.$]+)", ln)
        if m and not ln.startswith("Compiled from"):
            cur = m.group(1)
            parts[cur] = []
        elif cur is not None:
            parts[cur].append(ln)
    return parts


def _javap_methods(lines):
    """Method bodies from javap -c: {method header: instruction lines}."""
    methods, cur = {}, None
    for ln in lines:
        if re.match(r"^  \S.*\(.*\).*;$", ln) or ln.strip() == "static {};":
            cur = ln.strip()
            methods[cur] = []
        elif cur is not None:
            methods[cur].append(ln)
    return methods


_PRIORITY_TYPE = r"Lrtr/objects/ObjectBase\$ResourceStorePriority;"


def _store_priorities(methods):
    """Pairs (resource, priority) from buildingStorePriority.put(Type.X, priority).

    The priority is either an enum constant or the class's own static final field; then
    its value is taken from static {} (that is the catapult case: DIRTY_WATER_PRIORITY).
    """
    clinit = methods.get("static {};", [])
    statics = {}
    for a, b in zip(clinit, clinit[1:]):
        ma = re.search(r"getstatic .*// Field rtr/objects/ObjectBase\$ResourceStorePriority\.(\w+):", a)
        mb = re.search(r"putstatic .*// Field (\w+):" + _PRIORITY_TYPE, b)
        if ma and mb:
            statics[mb.group(1)] = ma.group(1)
    pairs = []
    for code in methods.values():
        for a, b, c in zip(code, code[1:], code[2:]):
            if not re.search(r"getfield .*// Field buildingStorePriority:", a):
                continue
            mt = re.search(r"getstatic .*ResourceModule\$ResourceType\.(\w+):", b)
            mp = re.search(r"getstatic .*// Field (?:([\w/$]+)\.)?(\w+):" + _PRIORITY_TYPE, c)
            if mt and mp:
                pairs.append((mt.group(1), mp.group(2) if mp.group(1) else statics.get(mp.group(2), "?")))
    return pairs


def _pushed_int(line):
    """Number from iconst/bipush/sipush; None if not a constant."""
    m = re.search(r"\b(?:iconst_(m1|\d)|bipush\s+(-?\d+)|sipush\s+(-?\d+))\s*$", line)
    if not m:
        return None
    raw = m.group(1) or m.group(2) or m.group(3)
    return -1 if raw == "m1" else int(raw)


def _static_int_arrays(methods):
    """int[] from static {}: {field: values} by the pairs "value, iastore"."""
    arrays, values = {}, []
    code = methods.get("static {};", [])
    for a, b in zip(code, code[1:]):
        if b.split()[-1:] == ["iastore"]:
            values.append(_pushed_int(a))
        m = re.search(r"putstatic .*// Field (\w+):\[I$", b)
        if m:
            arrays[m.group(1)], values = values, []
    return arrays


def _put_ints(methods, method, field):
    """Constants the method stores into an int field: [10] for this.ammoMax = 10."""
    code = methods.get(method, [])
    return [_pushed_int(a) for a, b in zip(code, code[1:]) if "putfield" in b and f"// Field {field}:I" in b]


def _instructions(code):
    """Body instructions from javap -c: [(offset, opcode, tail)]."""
    found = (re.match(r"^\s*(\d+): ([a-z]\w*)\s*(.*)$", ln) for ln in code)
    return [(int(m.group(1)), m.group(2), m.group(3)) for m in found if m]


def _path_if_true(code, call):
    """The first two opcodes of the path the method takes if the boolean call returned true.

    javac puts ifeq after such a call (true goes on down the text) or ifne (true is
    a jump). None if there is no call or no branch after it.
    """
    ins = _instructions(code)
    at = next((k for k, i in enumerate(ins) if call in i[2]), None)
    if at is None or at + 1 >= len(ins):
        return None
    _off, op, arg = ins[at + 1]
    if op == "ifeq":
        return [i[1] for i in ins[at + 2:at + 4]]
    if op == "ifne":
        dest = next((k for k, i in enumerate(ins) if i[0] == int(arg.split()[0])), None)
        return None if dest is None else [i[1] for i in ins[dest:dest + 2]]
    return None


_CATAPULT_FLAGS = "rtr.objects.objectflags.towers.WaterCatapultFlags"
_CATAPULT_TOWER = "rtr.objects.towerhead.TowerWaterCatapult"
_CATAPULT_HEAD = "rtr.objects.towerhead.towerheadflags.WaterCatapultTowerHeadFlags"
if _jp is None:
    skips.append("javap нет — не сверены приоритет воды катапульты, место водоноса, числа ТЗ, выстрелы башни "
                 "и мёртвая зона у цели-постройки")
else:
    with zipfile.ZipFile(VANILLA) as _vz:
        _holders = sorted(n[:-len(".class")].replace("/", ".") for n in _vz.namelist()
                          if n.startswith("rtr/objects/objectflags/") and n.endswith("Flags.class")
                          and b"DIRTY_WATER_BUCKET" in _vz.read(n))
    _order_cls = "rtr.objects.ObjectBase$ResourceStorePriority"
    _bucket_cls = "rtr.resources.templates.ResourceTemplateDirtyWaterBucket"
    _vj = _javap(VANILLA, _holders + [_order_cls, _bucket_cls], "-c", "-p")
    _order = re.findall(r"public static final rtr\.objects\.ObjectBase\$ResourceStorePriority (\w+);",
                        "\n".join(_vj.get(_order_cls, [])))
    _vanilla_water = {}
    for _h in _holders:
        for _t, _p in _store_priorities(_javap_methods(_vj.get(_h, []))):
            if _t == "DIRTY_WATER_BUCKET":
                _vanilla_water.setdefault(_h.rsplit(".", 1)[1], set()).add(_p)
    _cj = _javap(DIST, [_CATAPULT_FLAGS, _CATAPULT_TOWER, _CATAPULT_HEAD], "-c", "-p")
    _cfm = _javap_methods(_cj.get(_CATAPULT_FLAGS, []))
    _cat_water = {_p for _t, _p in _store_priorities(_cfm) if _t == "DIRTY_WATER_BUCKET"}
    if _order[:1] != ["VERY_HIGH"] or len(_order) != 5:
        fail(f"не разобрал порядок ResourceStorePriority из javap ({_order}) — сверка приоритета ослепла")
    elif not _vanilla_water:
        fail("ни одной ванильной постройки с грязной водой не нашлось — сверка приоритета ослепла")
    elif not _cat_water or not _cat_water <= set(_order):
        fail(f"WaterCatapultFlags: приоритет грязной воды не разобран ({sorted(_cat_water)}) — "
             "сверять с фермой и очистителем нечего")
    else:
        for _h, _ps in sorted(_vanilla_water.items()):
            for _vp in sorted(_ps):
                for _p in sorted(_cat_water):
                    if _order.index(_p) <= _order.index(_vp):
                        fail(f"WaterCatapultFlags: грязная вода {_p}, а у ванильного {_h} {_vp} — не строго ниже: "
                             "башня станет забирать воду у еды (перераспределение везёт вверх по приоритету)")
    _bucket = [c for code in _javap_methods(_vj.get(_bucket_cls, [])).values() for c in zip(code, code[1:])]
    if not any(_pushed_int(a) == 1 and "putfield" in b and "dontAddMisc:Z" in b for a, b in _bucket):
        fail("грязная вода без dontAddMisc — её начнут хранить общие склады; сверь с ними приоритет катапульты")
    _held = ", ".join(f"{_h} {'/'.join(sorted(_ps))}" for _h, _ps in sorted(_vanilla_water.items()))
    notes.append(f"катапульта хранит грязную воду с {'/'.join(sorted(_cat_water))} — строго ниже ванильных "
                 f"хранителей ({_held}); склады её не берут")

    # Water carrier slot: workerJobType = WATER_MASTER and workersProvided >= 1 in both
    # config methods (an upgrade under construction keeps the previous stage, like the bow).
    for _m in ("protected void configBuilt();", "protected void configConstruction();"):
        _code = _cfm.get(_m, [])
        _job = any("putfield" in b and "workerJobType:" in b and "MobJobType.WATER_MASTER:" in a
                   for a, b in zip(_code, _code[1:]))
        _slots = [_pushed_int(a) for a, b in zip(_code, _code[1:])
                  if "putfield" in b and "workersProvided:I" in b]
        if not _job or not _slots or any(s is None or s < 1 for s in _slots):
            fail(f"WaterCatapultFlags.{_m.split()[2].rstrip(';')} не даёт места водоноса (WATER_MASTER, "
                 f"workersProvided {_slots}) — пул водоносов не вырастет, и излишка воды для башни станет меньше")
    notes.append("катапульта даёт место водоноса и готовой, и на стройке апгрейда")

    # Numbers from the spec table: a typo in a constant would pass the whole build green. Damage
    # is held by the self-test (TiltaCatapult); storage, barrel, tank, range and rate are held here.
    _hfm = _javap_methods(_cj.get(_CATAPULT_HEAD, []))
    _tz_numbers = (
        ("склад вёдер BASE/U1/U2/ICE", _static_int_arrays(_cfm).get("BUCKETS"), [6, 8, 10, 10]),
        ("ствол готовой", _put_ints(_cfm, "protected void configBuilt();", "ammoMax"), [10]),
        ("ствол на стройке апгрейда", _put_ints(_cfm, "protected void configConstruction();", "ammoMax"), [10]),
        ("бак льда", _put_ints(_cfm, "protected void configBuilt();", "energyMax"), [250]),
        # 2.20.5: the range moved to the config (catapult.range), default 15 at the player's request
        # (the 2.19.0 table said 14); that the head reads it is held by the live-radius check.
        ("дальность по умолчанию (catapult.range)",
         [int(_m.group(1)) for _m in [re.search(r"static final int DEF_CATAPULT_RANGE = (\d+);",
          (ROOT / "src/rtr/tilta/Tilta.java").read_text(encoding="utf-8"))] if _m], [15]),
        ("перезарядка по стадиям", _static_int_arrays(_hfm).get("RELOAD_RATE"), [200, 175, 150, 150]),
        ("выстрел по стадиям", _static_int_arrays(_hfm).get("FIRE_RATE"), [150, 125, 100, 100]),
    )
    for _what, _got, _want in _tz_numbers:
        if _got != _want:
            fail(f"катапульта: {_what} {_got}, по ТЗ {_want}")
    notes.append("катапульта: склад, ствол, бак, дальность и темп — числа таблицы ТЗ")

    # Shots only through newMissile overloads with the building as shooter: only they call
    # setFiringObject (mod multipliers, beacon aura, range clock). And the head through
    # TiltaHeadSheet in BOTH constructors: TowerBase(YMLDataMap) takes the sheet by its
    # type, TowerSpriteLoader has no catapult, and a save would crash on sprite.isStopped().
    # The custom sheet, ice and the sling fallback live in TiltaHeadSheet, so the tower itself
    # does not call createTowerSpriteSheet.
    _tw = _javap_methods(_cj.get(_CATAPULT_TOWER, []))
    _ctors = [h for h in _tw if _CATAPULT_TOWER + "(" in h]
    if len(_ctors) != 2:
        fail(f"TowerWaterCatapult: конструкторов {len(_ctors)}, ждали 2 — новая башня и из сейва")
    for _h in _ctors:
        _ops = [(_op, _arg) for _off, _op, _arg in _instructions(_tw[_h])]
        _made = next((k for k, (_op, _arg) in enumerate(_ops)
                      if _op == "invokestatic" and "Method rtr/tilta/TiltaHeadSheet.create:" in _arg), None)
        _after = _ops[_made + 1:] if _made is not None else []
        _to_head = bool(_after) and _after[0][0] == "putfield" \
            and "Field head:Lrtr/tilta/TiltaHeadSheet$Head;" in _after[0][1]
        _to_sprite = any("TiltaHeadSheet$Head.sprite:" in a[1] and b[0] == "putfield" and "Field sprite:" in b[1]
                         for a, b in zip(_after, _after[1:]))
        if not (_to_head and _to_sprite) or any("createTowerSpriteSheet" in _arg for _op, _arg in _ops):
            fail(f"TowerWaterCatapult({_h[_h.index('(') + 1:_h.index(')')]}): голова не через "
                 "TiltaHeadSheet.create -> head -> sprite — без своего листа, льда и отката на пращу, "
                 "а загруженный сейв падает на sprite.isStopped()")
    _fired = [m.group(1) for code in _tw.values() for ln in code
              for m in [re.search(r"Method rtr/missiles/MissileModule\.newMissile:\(([^)]*)\)", ln)] if m]
    _by_building = {"IILrtr/objects/ObjectBase;Lrtr/mobs/MobBase;Lrtr/missiles/MissileModule$MissileType;",
                    "IILrtr/objects/ObjectBase;Lrtr/objects/ObjectBase;IILrtr/missiles/MissileModule$MissileType;"}
    if not _fired:
        fail("TowerWaterCatapult: ни одного newMissile — разбор сломан или башня не стреляет")
    for _d in sorted(set(_fired) - _by_building):
        fail(f"TowerWaterCatapult: newMissile({_d}) — стрелок не постройка, мимо setFiringObject: "
             "без множителей мода, ауры маяка и часов дальности")
    notes.append(f"катапульта: {len(_fired)} выстрела только с постройкой-стрелком, голова через TiltaHeadSheet "
                 "в обоих конструкторах")

    # While a monster is in the dead zone, corruption is not a target: hitting it spawns defenders, and
    # they would go for the tower that is already being hit at close range. javac will not notice
    # a missing call (the private method just becomes unused), and SEMANTIC_CHECKS tokens also
    # hold findTargetMob, so the "call returned true" path is checked in both methods.
    _dz_call = "Method monsterInDeadZone:()Z"
    _dz_exits = (
        ("protected void findTargetObject();", ["return"], "ищет порчу"),
        ("protected boolean verifyTargetObject() throws org.newdawn.slick.SlickException;",
         ["iconst_0", "ireturn"], "держит порчу целью"),
    )
    for _h, _exit, _what in _dz_exits:
        _name = _h.split("(")[0].split()[-1]
        if _h not in _tw:
            fail(f"TowerWaterCatapult: нет {_name} — проверка мёртвой зоны ослепла")
            continue
        _dz_path = _path_if_true(_tw[_h], _dz_call)
        if _dz_path is None or _dz_path[:len(_exit)] != _exit:
            fail(f"TowerWaterCatapult.{_name} {_what} при монстре в мёртвой зоне "
                 f"({'вызова нет' if _dz_path is None else f'путь {_dz_path}'}, ждали {_exit}) — "
                 "защитники порчи пойдут на башню, которую бьют вплотную")
        elif _dz_call not in next((i[2] for i in _instructions(_tw[_h])
                                   if "getObjectsNearby" in i[2] or _dz_call in i[2]), ""):
            fail(f"TowerWaterCatapult.{_name}: мёртвая зона проверяется после поиска построек")
    _dz_body = _tw.get("private boolean monsterInDeadZone();")
    if _dz_body is None:
        fail("TowerWaterCatapult: нет monsterInDeadZone — проверка мёртвой зоны ослепла")
    elif not any("TiltaTargeting.towerCandidates" in ln for ln in _dz_body) \
            or _path_if_true(_dz_body, "Method inDeadZone:(Lrtr/mobs/MobBase;)Z") != ["iconst_1", "ireturn"]:
        fail("TowerWaterCatapult.monsterInDeadZone: не «есть кандидат towerCandidates в мёртвой зоне»")
    notes.append("катапульта не трогает порчу, пока монстр в мёртвой зоне: ни поиском, ни удержанием цели")

    # Catapult buckets are locked (2.19.1): both for redistribution to farms
    # and the purifier (the water carrier and organiser take only full buckets) and for couriers, the source
    # is decided by these two ObjectBase methods. The lock must be the first call and answer
    # "no", otherwise a farm short on water carries off what was brought to the tower.
    _ob = _javap_methods(_javap(DIST, ["rtr.objects.ObjectBase"], "-c", "-p").get("rtr.objects.ObjectBase", []))
    _lock_call = "WaterCatapultFlags.keepsBuckets:"
    for _h in ("public boolean isResourceAvailable(rtr.resources.ResourceModule$ResourceType);",
               "public boolean isFullResourceAvailable(rtr.resources.ResourceModule$ResourceType);"):
        _name = _h.split("(")[0].split()[-1]
        _code = _ob.get(_h)
        if _code is None:
            fail(f"ObjectBase: нет {_name} — проверка замка вёдер катапульты ослепла")
            continue
        _first = next((i for i in _instructions(_code) if i[1].startswith("invoke")), None)
        if _first is None or _lock_call not in _first[2]:
            fail(f"ObjectBase.{_name}: замок вёдер катапульты не первым вызовом — ферма и курьеры унесут вёдра")
        elif _path_if_true(_code, _lock_call) != ["iconst_0", "ireturn"]:
            fail(f"ObjectBase.{_name}: при замке не «return false» — вёдра катапульты уносят")
    _kb = _javap_methods(_cj.get(_CATAPULT_FLAGS, [])).get(
        "public static boolean keepsBuckets(rtr.objects.objectflags.ObjectFlags, "
        "rtr.resources.ResourceModule$ResourceType, boolean);")
    if _kb is None:
        fail("WaterCatapultFlags: нет keepsBuckets — проверка замка вёдер ослепла")
    elif not (any("DIRTY_WATER_BUCKET" in ln for ln in _kb)
              and any("instanceof" in ln and "WaterCatapultFlags" in ln for ln in _kb)
              and any("ABANDONED" in ln for ln in _kb)
              and any("TiltaCatapult.keepsBuckets" in ln for ln in _kb)):
        fail("WaterCatapultFlags.keepsBuckets: не «грязная вода, катапульта, TiltaCatapult.keepsBuckets(снос, руина)»")
    notes.append("вёдра катапульты под замком: isResourceAvailable и isFullResourceAvailable первым делом отвечают «нет»")

# Settings schema (config/schema.json) is what the configurator shows the player. Ranges have two
# layers (2.20.0): narrow in the schema, for the slider; a wide clamp in Tilta.java for hand-editing
# the file ("whoever wants to break the game can do it through the file"). Check: the same keys and
# type as in the Tilta.java parsing and the template; the schema range INSIDE the code clamp (else the
# editor offers a value the mod silently clips); the schema default inside its range; the template
# value in tilta.properties equals the schema default.
_tilta_src = re.sub(r"\s+", " ", (ROOT / "src/rtr/tilta/Tilta.java").read_text(encoding="utf-8"))
_consts = dict(re.findall(r"static final (?:int|float|double|long|boolean) (\w+) = ([^;]+);", _tilta_src))
_keys = dict(re.findall(r'static final String (KEY_\w+) = "([^"]+)";', _tilta_src))
def _const(expr):
    expr = expr.strip()
    while expr in _consts:
        expr = _consts[expr].strip()
    if expr in ("true", "false"):
        return expr == "true"
    # A sum (2.20.5): MIN_CATAPULT_RANGE = TiltaCatapult.DEAD_ZONE + 1. Spaces around the operator,
    # as the code writes it, keep a negative literal like -1 from being split.
    _parts = re.split(r"\s+([+-])\s+", expr)
    if len(_parts) > 1:
        _total = _const(_parts[0])
        for _op, _term in zip(_parts[1::2], _parts[2::2]):
            _total = _total + _const(_term) if _op == "+" else _total - _const(_term)
        return _total
    # A constant of another rtr.tilta class, e.g. TiltaCatapult.DEAD_ZONE.
    _other = re.fullmatch(r"(Tilta\w*)\.([A-Z_]\w*)", expr)
    if _other:
        _src = re.sub(r"\s+", " ", (ROOT / f"src/rtr/tilta/{_other.group(1)}.java").read_text(encoding="utf-8"))
        _values = dict(re.findall(r"static final (?:int|float|double|long) (\w+) = ([^;]+);", _src))
        return float(_values[_other.group(2)].strip().rstrip("fFdDlL"))
    return float(expr.rstrip("fFdDlL"))
_parsed = {}
for _m in re.finditer(r"(clampRange\()?(parseInt|parseMultiplier|parseStep|parseBoolean)\(p\.getProperty\((KEY_\w+)\)([^;]*?)\)(, ([^,;]+), ([^;)]+)\))?;", _tilta_src):
    _wrapped, _kind, _kname, _rest, _, _lo, _hi = _m.groups()
    _args = [a.strip() for a in _rest.split(",") if a.strip()]
    if _kind == "parseInt":
        _parsed[_keys[_kname]] = ("int", _const(_args[1]), _const(_args[2]))
    elif _kind == "parseBoolean":
        _parsed[_keys[_kname]] = ("bool", None, None)
    elif _kind == "parseMultiplier":
        _parsed[_keys[_kname]] = ("float", _const("MIN_MULTIPLIER"), _const("MAX_MULTIPLIER"))
    else:
        _parsed[_keys[_kname]] = ("float", 0.0, _const("MAX_MULTIPLIER"))
    if _wrapped:
        _parsed[_keys[_kname]] = ("float", _const(_lo), _const(_hi))
_template = dict(re.findall(r"^([a-zA-Z][\w.]*)=(.*)$", (ROOT / "tilta.properties").read_text(encoding="utf-8"), re.M))
_schema = json.loads((ROOT / "config/schema.json").read_text(encoding="utf-8"))
_schema_keys = {s["key"]: s for s in _schema["settings"]}
_drift = []
_eps = 1e-6
for _k in sorted(set(_parsed) | set(_schema_keys) | set(_template)):
    _s, _p = _schema_keys.get(_k), _parsed.get(_k)
    if _s is None or _p is None or _k not in _template:
        _drift.append(f"{_k}: схема {'есть' if _s else 'нет'}, Tilta.java {'есть' if _p else 'нет'}, шаблон {'есть' if _k in _template else 'нет'}")
        continue
    _kind, _lo, _hi = _p
    if _s["type"] != _kind:
        _drift.append(f"{_k}: тип в схеме {_s['type']}, в Tilta.java {_kind}")
        continue
    _tv = _template[_k].strip()
    if _kind == "bool":
        if not isinstance(_s["default"], bool) or _tv.lower() != str(_s["default"]).lower():
            _drift.append(f"{_k}: умолчание схемы {_s['default']}, шаблон {_tv}")
        continue
    _smin, _smax, _sdef = _s.get("min"), _s.get("max"), _s.get("default")
    if not all(isinstance(_v, (int, float)) and not isinstance(_v, bool) for _v in (_smin, _smax, _sdef)):
        _drift.append(f"{_k}: в схеме нет числовых min/max/default")
        continue
    if _smin > _smax:
        _drift.append(f"{_k}: диапазон схемы перевёрнут {_smin}..{_smax}")
    elif _smin < _lo - _eps or _smax > _hi + _eps:
        _drift.append(f"{_k}: диапазон схемы {_smin}..{_smax} шире зажима Tilta.java {_lo}..{_hi}")
    if not (_smin - _eps <= _sdef <= _smax + _eps):
        _drift.append(f"{_k}: умолчание схемы {_sdef} вне её диапазона {_smin}..{_smax}")
    try:
        _tnum = float(_tv)
    except ValueError:
        _tnum = None
    if _tnum is None or abs(_tnum - float(_sdef)) > _eps:
        _drift.append(f"{_k}: умолчание схемы {_sdef}, шаблон {_tv}")
if _drift:
    fail(f"схема настроек разошлась с кодом ({len(_drift)}): " + "; ".join(_drift[:6]))
else:
    _narrow = sum(1 for _k, _s in _schema_keys.items() if _s["type"] != "bool"
                  and (_s["min"] > _parsed[_k][1] + _eps or _s["max"] < _parsed[_k][2] - _eps))
    notes.append(f"схема настроек: {len(_schema_keys)} ключей те же, что в Tilta.java и шаблоне; диапазоны "
                 f"конфигуратора внутри зажимов кода ({_narrow} уже их), умолчания внутри диапазонов и равны шаблону")

# Target choice only on towers where it works (2.19.2). The gate was canTargetMob, and
# the button went to the recombobulator (targets its own golems), Static and Banish (cannot do a
# favourite target) and corrupted towers. The list in TiltaTargeting must match the towers
# that call pickFavourite: otherwise a new tower is left without a button or gets an empty one.
_tt_src = (ROOT / "src/rtr/tilta/TiltaTargeting.java").read_text(encoding="utf-8")
_fav_m = re.search(r"FAVOURITE_TOWERS = EnumSet\.of\((.*?)\);", _tt_src, re.S)
_fav_set = set(re.findall(r"TowerType\.([A-Z_]+)", _fav_m.group(1))) if _fav_m else set()
_fav_users = {}
for _tf in sorted((ROOT / "src/rtr/objects/towerhead").glob("Tower*.java")):
    _txt = _tf.read_text(encoding="utf-8")
    if "pickFavourite(" in _txt:
        _fav_users[_tf.stem] = set(re.findall(r"TowerType\.([A-Z_]+)", _txt))
_fav_bad = [f"{_c} ({'/'.join(sorted(_ts)) or 'нет TowerType'})" for _c, _ts in _fav_users.items() if len(_ts) != 1]
_fav_from_users = {next(iter(_ts)) for _ts in _fav_users.values() if len(_ts) == 1}
if not _fav_m or not _fav_users:
    fail("TiltaTargeting: не нашёл FAVOURITE_TOWERS или башен с pickFavourite — проверка кнопки цели ослепла")
elif _fav_bad:
    fail(f"башня с pickFavourite ссылается не ровно на один TowerType: {', '.join(_fav_bad)} — список кнопки цели не сверить")
elif _fav_set != _fav_from_users:
    fail(f"кнопка цели: FAVOURITE_TOWERS {sorted(_fav_set)} не совпадает с башнями, где работает pickFavourite "
         f"{sorted(_fav_from_users)}: лишней — пустая кнопка, недостающей — нет кнопки")
_sop_src = (ROOT / "src/rtr/gui/states/playstate/SelectedObjectPanel.java").read_text(encoding="utf-8").splitlines()
_ps_src = (ROOT / "src/rtr/states/PlayState.java").read_text(encoding="utf-8").splitlines()
def _guard_above(lines, needle):
    """The condition line above the first line with needle (comments are skipped)."""
    at = next((k for k, ln in enumerate(lines) if needle in ln), None)
    if at is None:
        return None
    k = at - 1
    while k >= 0 and lines[k].strip().startswith("//"):
        k -= 1
    return lines[k] if k >= 0 else None
for _what, _lines, _needle in (
        ("кнопка", _sop_src, "this.tiltaTarget.render("),
        ("строка Target", _sop_src, "rtr.tilta.TiltaTargeting.iconMob("),
        ("клик", _ps_src, "getTower().cycleTiltaFavourite(rightClick)")):
    _g = _guard_above(_lines, _needle)
    if _g is None:
        fail(f"выбор цели: не нашёл «{_needle}» — проверка гейта ({_what}) ослепла")
    elif "TiltaTargeting.hasFavourite(" not in _g:
        fail(f"выбор цели: {_what} гейтится не TiltaTargeting.hasFavourite ({_g.strip()[:90]}) — "
             "вернётся кнопка у рекомбобулятора, Static, Banish и порченых башен")
notes.append(f"выбор цели только у {len(_fav_set)} башен с pickFavourite: кнопка, строка Target и клик")

# The hire widget in the building panel is hidden only for the catapult: its lines run
# into its column. Outpost U2 is also a tower with workers (bow and rangers), it
# must keep the widget, as in vanilla and in 2.18.0. There are three branches with the widget: residents,
# golems and the general one; the general one's condition is the line before its first render. Since 2.20.2
# the file is from CFR, not Fernflower: CFR's chain is flat, and the catapult is an empty branch right
# before the general one, and the general one's condition is exactly "has a job", with no other exceptions.
_SOP_CATAPULT = ("} else if (objectJobType != MobJobBase.MobJobType.NONE && selectedObject.getTower() "
                 "instanceof rtr.objects.towerhead.TowerWaterCatapult) {")
_SOP_GENERAL = "} else if (objectJobType != MobJobBase.MobJobType.NONE) {"
_sop_lines = (ROOT / "src/rtr/gui/states/playstate/SelectedObjectPanel.java").read_text(encoding="utf-8").splitlines()
_hire_at = [_i for _i in range(1, len(_sop_lines)) if "this.desiredWorkerDecrease.render(" in _sop_lines[_i]]
_hire = [_sop_lines[_i - 1].strip() for _i in _hire_at]
if len(_hire) != 3:
    fail(f"SelectedObjectPanel: веток виджета найма {len(_hire)}, ждали 3 — разбор сломан")
elif _hire[2] != _SOP_GENERAL or not _sop_lines[_hire_at[2] - 2].strip().startswith(_SOP_CATAPULT):
    fail("SelectedObjectPanel: общий виджет найма спрятан не только у катапульты (" + _hire[2][:70]
         + ") — аванпост U2 потеряет найм рейнджеров")
else:
    notes.append("виджет найма спрятан только у катапульты, у аванпоста U2 он как в ванили")

# Art: 4 stages x 5 layers of 48x384 (one 3x3 column of eight cells; wider and
# the loader switches on fill mode) and a 170x50 menu icon, all RGBA. And every sheet
# must be in BOTH installers by name, the icon in both lists of each
# (the completeness check before replacing the jar and the copying itself).
_CATAPULT_SPRITES = ("waterCatapult", "waterCatapultUpgrade1", "waterCatapultUpgrade2", "waterCatapultUpgrade3Ice")
try:
    from PIL import Image as _Icat
    _art_bad = []
    for _layer in ("base", "collision", "data", "particle", "shadow"):
        for _n in _CATAPULT_SPRITES:
            _f = ROOT / "assets/res/maps" / _layer / (_n + ".png")
            if not _f.is_file():
                _art_bad.append(f"нет {_layer}/{_n}.png")
                continue
            with _Icat.open(_f) as _im:
                if _im.size != (48, 384) or _im.mode != "RGBA":
                    _art_bad.append(f"{_layer}/{_n}.png {_im.size} {_im.mode}")
    _icon = ROOT / "assets/res/GUI/gameState/images/waterCatapult.png"
    if not _icon.is_file():
        _art_bad.append("нет иконки GUI/gameState/images/waterCatapult.png")
    else:
        with _Icat.open(_icon) as _im:
            if _im.size != (170, 50) or _im.mode != "RGBA":
                _art_bad.append(f"иконка {_im.size} {_im.mode}")
    if _art_bad:
        fail("арт катапульты: " + "; ".join(_art_bad) + " — ждали листы 48x384 и иконку 170x50, RGBA")
    else:
        notes.append(f"арт катапульты: {len(_CATAPULT_SPRITES) * 5} листов 48x384 и иконка 170x50, RGBA")
except ImportError:
    skips.append("PIL нет, размеры арта катапульты не проверены")

_ps1_names = _ps1[_ps1.find("function Get-TiltaSpriteNames"):]
_ps1_names = _ps1_names[:_ps1_names.find("return $names")]
_ps1_known = set(re.findall(r'\$names \+= "(\w+)"', _ps1_names))
# the installer builds stage names itself: foreach ($sfx in @("", "Upgrade1", ...)) { $names += "root$sfx" }
for _m in re.finditer(r'foreach \(\$sfx in @\(([^)]*)\)\) \{ \$names \+= "(\w+)\$sfx" \}', _ps1_names):
    _ps1_known |= {_m.group(2) + _s for _s in re.findall(r'"(\w*)"', _m.group(1))}
_cmd_names = _cmd[_cmd.find("tilta_sprite_names() {"):]
_cmd_names = set(re.findall(r"[\w]+", _cmd_names[:_cmd_names.find('echo "$objs"')]))
for _n in _CATAPULT_SPRITES:
    if _n not in _ps1_known:
        fail(f"install.ps1: Get-TiltaSpriteNames не знает {_n} — лист не доедет до игры, Resource not found")
    if _n not in _cmd_names:
        fail(f"install.command: tilta_sprite_names не знает {_n} — лист не доедет до игры, Resource not found")
_ps1_icons = [ln for ln in _ps1.splitlines() if re.search(r'foreach \(\$obj in @\("supportBeacon"', ln)]
_cmd_icons = [ln for ln in _cmd.splitlines() if re.search(r"for obj in supportBeacon corpseReclaimer ", ln)]
for _inst, _lines in (("install.ps1", _ps1_icons), ("install.command", _cmd_icons)):
    if len(_lines) < 2 or any(not re.search(r"\bwaterCatapult\b", ln) for ln in _lines):
        fail(f"{_inst}: иконки waterCatapult нет в обоих списках иконок ({len(_lines)} списков) — "
             "кнопка меню будет пустой или установщик не заметит, что её нет")
notes.append("оба установщика знают все четыре листа катапульты и её иконку в обоих списках")

# --- Water catapult head (2.19.0): its own sheets res/towers/waterCatapult.png and
# waterCatapultIce.png, the TiltaHeadSheet loader, texture switching in
# TowerWaterCatapult.render.
#
# ObjectModule.renderTowers binds towers.png ONCE for all heads (startUse =
# bind + glBegin), and heads are drawn with drawEmbedded without their own binding. Without
# switching, a frame of our sheet would take pixels from towers.png, and switching without
# restoring in finally breaks the next head and endUse in renderTowers.
_HEAD_NAMES = ("waterCatapult", "waterCatapultIce")
_HEAD_DIR = ROOT / "assets/res/towers"
_HEAD_CLASS = "rtr.tilta.TiltaHeadSheet"
_IMAGE_USE = re.compile(r"Method org/newdawn/slick/Image\.(startUse|endUse):")


def _exception_table(code):
    """[(from, to, target, type)] from javap -c in table order: the JVM takes the first match."""
    found = (re.match(r"^\s+(\d+)\s+(\d+)\s+(\d+)\s+(any|Class \S+)\s*$", ln) for ln in code)
    return [(int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)) for m in found if m]


def _catch_all(table, offset):
    """Where any exception from offset goes: the first any/Throwable covering the place."""
    return next((target for start, end, target, kind in table
                 if start <= offset < end and kind in ("any", "Class java/lang/Throwable")), None)


def _image_use_at(ins, k):
    """(Head field, startUse/endUse) at instruction k, or None: the receiver is the getfield before the call."""
    m = _IMAGE_USE.search(ins[k][2])
    if not m:
        return None
    field = re.search(r"TiltaHeadSheet\$Head\.(\w+):", ins[k - 1][2]) if k > 0 else None
    return (field.group(1) if field else "?", m.group(1))


def _image_uses(ins, table, start, thrown):
    """Image.startUse/endUse calls from start to the method exit: [(Head field, call)].

    thrown: the path of an exception thrown at start. The path is straight: goto is a jump,
    athrow goes to the handler, return is the exit. We do not expect branches in finally: if one
    is met, None, the analysis is not usable.
    """
    at = {off: k for k, (off, _op, _arg) in enumerate(ins)}
    k = at.get(_catch_all(table, start)) if thrown else at.get(start)
    uses = []
    for _ in range(len(ins)):
        if k is None:
            return uses
        off, op, arg = ins[k]
        if _image_use_at(ins, k):
            uses.append(_image_use_at(ins, k))
        if op == "goto":
            k = at.get(int(arg.split()[0]))
        elif op == "athrow":
            k = at.get(_catch_all(table, off))
        elif op.endswith("return"):
            return uses
        elif op.startswith("if") or op.endswith("switch"):
            return None
        else:
            k += 1
    return None


if _jp is None:
    skips.append("javap нет — голова катапульты не проверена: загрузчик TiltaHeadSheet и переключение текстуры")
else:
    _hj = _javap(DIST, [_CATAPULT_TOWER, _HEAD_CLASS], "-c", "-p")
    _render = _javap_methods(_hj.get(_CATAPULT_TOWER, [])).get("public void render() throws org.newdawn.slick.SlickException;")
    _want_in = [("towers", "endUse"), ("sheet", "startUse")]
    _want_out = [("sheet", "endUse"), ("towers", "startUse")]
    if _render is None:
        fail("TowerWaterCatapult: render() не переопределён — кадры своего листа возьмут пиксели towers.png, "
             "его renderTowers привязал на все головы")
    else:
        _ins = _instructions(_render)
        _table = _exception_table(_render)
        _uses = [(o, a) for o, op, a in _ins if _IMAGE_USE.search(a)]
        _gate = next((o for o, op, a in _ins if "TiltaHeadSheet$Head.ownSheet:" in a), None)
        _drawn = [k for k, (o, op, a) in enumerate(_ins)
                  if op == "invokespecial" and "TowerBase.render:()V" in a and _catch_all(_table, o) is not None]
        if not _uses:
            fail("TowerWaterCatapult.render: текстура не переключается — кадры своего листа возьмут пиксели towers.png")
        elif _gate is None or _gate > _uses[0][0]:
            fail("TowerWaterCatapult.render: переключение без ownSheet() — у головы пращи своего листа нет, "
                 "и её кадры из towers.png перестанут рисоваться")
        elif len(_drawn) != 1:
            fail(f"TowerWaterCatapult.render: super.render() со своим листом под finally {len(_drawn)} раз, ждали 1 — "
                 "исключение в голове не вернёт towers.png в use, и упадёт весь рендер голов")
        else:
            _at = _ins[_drawn[0]][0]
            _before = [_image_use_at(_ins, k) for k in range(_drawn[0]) if _image_use_at(_ins, k)]
            _paths = {"обычный": _image_uses(_ins, _table, _ins[_drawn[0] + 1][0], False),
                      "исключение": _image_uses(_ins, _table, _at, True)}
            _bad = {k: v for k, v in _paths.items() if v != _want_out}
            if _before != _want_in:
                fail(f"TowerWaterCatapult.render: до super.render() {_before}, ждали {_want_in} — "
                     "startUse своего листа бросит, пока в use towers.png")
            elif _bad:
                fail("TowerWaterCatapult.render: после super.render() путь "
                     + "; ".join(f"{k} {v}" for k, v in _bad.items()) + f", ждали {_want_out} — "
                     "towers.png не вернётся в use, упадут следующая голова и endUse в renderTowers")
            else:
                notes.append("катапульта: свой лист головы рисуется со своей текстурой, towers.png возвращается "
                             "в finally и на обычном пути, и на пути исключения")

    _hsm = _javap_methods(_hj.get(_HEAD_CLASS, []))
    _hs_all = [ln for code in _hsm.values() for ln in code]
    _create = next((c for h, c in _hsm.items() if " create(rtr.objects.ObjectModule, int)" in h), [])
    _size = next((c for h, c in _hsm.items() if " validSize(int, int)" in h), [])
    _loads = [c for c in _hsm.values() if any("Method rtr/ImageLoader.getImage:" in ln for ln in c)]
    _hs_ok = True
    if not any("TowerBase$TowerType.SLING:" in a and "ObjectModule.createTowerSpriteSheet:" in b
               for a, b in zip(_create, _create[1:])):
        _hs_ok = False
        fail("TiltaHeadSheet.create: нет отката на голову пращи (TowerType.SLING) — без своего листа "
             "башня останется без головы")
    if not {256, 128} <= {_pushed_int(ln) for ln in _size} or not any(
            all(any(x in ln for ln in c) for x in ("Image.getWidth:", "Image.getHeight:", "Method validSize:(II)Z"))
            for c in _loads):
        _hs_ok = False
        fail("TiltaHeadSheet: лист не сверяется с 256x128 — на другом размере TowerSprite упадёт (8x4 кадра по 32) "
             "или собьёт тайминг перезарядки")
    if not _loads or any('Method org/newdawn/slick/Image."<init>"' in ln for ln in _hs_all):
        _hs_ok = False
        fail("TiltaHeadSheet: лист не через ImageLoader.getImage — new Image даёт фильтр LINEAR (мыло при повороте) "
             "и мимо кеша")
    elif not all(next((k for k, ln in enumerate(c) if "java/io/File.isFile:" in ln or "java/io/File.exists:" in ln), len(c))
                 < next(k for k, ln in enumerate(c) if "Method rtr/ImageLoader.getImage:" in ln) for c in _loads):
        _hs_ok = False
        fail("TiltaHeadSheet: ImageLoader.getImage без проверки, что файл есть — «Resource not found» "
             "вместо отката на голову пращи")
    with zipfile.ZipFile(DIST) as _hz:
        _hs_bytes = _hz.read("rtr/tilta/TiltaHeadSheet.class") if "rtr/tilta/TiltaHeadSheet.class" in _hz.namelist() else b""
    _lost = [_n for _n in _HEAD_NAMES if ("res/towers/%s.png" % _n).encode() not in _hs_bytes]
    if _lost:
        _hs_ok = False
        fail(f"TiltaHeadSheet: не грузит res/towers/{', '.join(_lost)}.png — а установщики кладут именно эти листы")
    if _hs_ok:
        notes.append("TiltaHeadSheet: оба листа из res/towers через ImageLoader, только если файл есть и ровно "
                     "256x128, откат — голова пращи")


def _head_sheet_problems(path):
    """The head sheet as the game sees it: TowerSprite cuts 8x4 frames of 32 and rotates them around (16,16)."""
    import math
    from PIL import Image as _Ih
    with _Ih.open(path) as raw:
        mode, size = raw.mode, raw.size
        px = raw.convert("RGBA").load()
    problems = []
    if mode != "RGBA":
        problems.append(f"режим {mode}, нужен RGBA — палитра и RGB теряют альфу")
    if size != (256, 128):
        return problems + [f"размер {size[0]}x{size[1]}, нужен 256x128 — TowerSprite режет 8x4 кадра по 32; "
                           "игра откатится на соседний лист или голову пращи"]
    anims = ("FACE_LOADED", "FACE_UNLOADED", "FIRE", "RELOAD")
    frames = {}
    for row in range(4):
        for col in range(8):
            # visible: colour does not matter for transparent ones, frame i = y * 32 + x
            cell = [px[col * 32 + x, row * 32 + y] for y in range(32) for x in range(32)]
            frames[row, col] = [p if p[3] else (0, 0, 0, 0) for p in cell]
    empty = [f"{anims[r]}[{c}]" for (r, c), f in sorted(frames.items()) if not any(p[3] for p in f)]
    if empty:
        problems.append(f"пустые кадры {', '.join(empty)} — голова пропадёт на этих кадрах")
    for row in (0, 1):
        moving = [c for c in range(1, 8) if frames[row, c] != frames[row, 0]]
        if moving:
            problems.append(f"{anims[row]}: кадры {moving} не равны кадру 0 — петля 24 тика замигает")
    # restart() starts FIRE and RELOAD from frame 1, the edge frames are joins with FACE
    joints = (("FIRE[0] = FACE_LOADED", (2, 0), (0, 0)), ("RELOAD[0] = FACE_UNLOADED", (3, 0), (1, 0)),
              ("FIRE[7] = FACE_UNLOADED", (2, 7), (1, 0)), ("RELOAD[7] = FACE_LOADED", (3, 7), (0, 0)))
    for text, a, b in joints:
        d = sum(1 for p, q in zip(frames[a], frames[b]) if p != q)
        if d:
            problems.append(f"стык {text} расходится на {d} px — скачок кадра при смене анимации")
    far, odd = 0.0, set()
    for f in frames.values():
        for i, p in enumerate(f):
            if p[3]:
                far = max(far, math.hypot(i % 32 + 0.5 - 16, i // 32 + 0.5 - 16))
                if p[3] != 255 and p != (0, 0, 0, 128):
                    odd.add(p)
    if far > 14:
        problems.append(f"пиксель в {far:.1f} px от оси (16,16), предел 14 — голова вылезет за двор 3x3")
    if odd:
        problems.append(f"альфа кроме 0/255 и тени (0,0,0,128): {sorted(odd)[:3]} — полупрозрачная голова "
                        "и тень под ней тоже полупрозрачна")
    return problems


try:
    import PIL
    _sheets_ok = True
    for _n in _HEAD_NAMES:
        _f = _HEAD_DIR / (_n + ".png")
        if not _f.is_file():
            _sheets_ok = False
            fail(f"голова катапульты: нет assets/res/towers/{_n}.png — установщикам нечего ставить, "
                 "в игре откат на голову пращи")
            continue
        for _p in _head_sheet_problems(_f):
            _sheets_ok = False
            fail(f"голова катапульты {_n}.png: {_p}")
    if _sheets_ok:
        notes.append("голова катапульты: оба листа 256x128 RGBA, 32 непустых кадра, FACE без мигания, стыки, "
                     "r <= 14 от оси, альфа 0/255")
except ImportError:
    skips.append("PIL нет, листы головы катапульты не проверены")

# vanilla loads towers.png once and never reloads it: shipping it would mean
# overwriting the player's head sheet. The heads folder has only the catapult sheets.
_head_extra = sorted(p.name for p in _HEAD_DIR.iterdir()
                     if p.name != ".DS_Store" and p.name not in {n + ".png" for n in _HEAD_NAMES}) \
    if _HEAD_DIR.is_dir() else []
if "towers.png" in _head_extra:
    fail("assets/res/towers/towers.png: ванильный лист голов не поставляем — установщик затёр бы towers.png игрока")
elif _head_extra:
    fail(f"assets/res/towers: лишнее {_head_extra} — туда идут только листы головы катапульты")
else:
    notes.append("assets/res/towers: только два листа головы катапульты, towers.png не поставляется")


def _installer_loops(lines, head, end):
    """Loops over $obj/obj in the installer: [(line, names, body with the two lines before)]."""
    loops = []
    for i, ln in enumerate(lines):
        m = re.match(head, ln)
        if m:
            stop = next((j for j in range(i + 1, len(lines)) if lines[j].rstrip() == m.group(1) + end), len(lines))
            loops.append((i, re.findall(r"\w+", m.group(2)), "\n".join(lines[max(0, i - 2):stop + 1])))
    return loops


# Both sheets are in both installers and in the preflight BEFORE replacing the jar (like the
# res/maps sprites), and in the copy to <game>/res/towers. No other names are there.
_head_installers = (
    ("install.ps1", _installer_loops(_ps1_lines, r'^(\s*)foreach \(\$obj in @\(([^)]*)\)\) \{', "}"),
     _ps1_jar,
     ("$missing +=", '$assetsRoot "res\\towers\\$obj.png"'), ("Copy-Item", '$GameDir "res\\towers"')),
    ("install.command", _installer_loops(_cmd_lines, r"^(\s*)for obj in ([\w ]+); do", "done"),
     _cmd_jar,
     ("missing=", "$HERE/assets/res/towers/$obj.png"), ("cp ", "$GAME/res/towers")),
)
for _inst, _loops, _jar, _pre, _copy in _head_installers:
    _heads = [(i, names, body) for i, names, body in _loops if "res/towers" in body.replace("\\", "/")]
    _names = sorted({tuple(sorted(names)) for i, names, body in _heads})
    if _names != [tuple(sorted(_HEAD_NAMES))]:
        fail(f"{_inst}: в циклах голов катапульты {_names}, ждали один список {sorted(_HEAD_NAMES)} — "
             "towers.png не поставляем, а без ледяного листа ICE берёт обычный")
    elif _jar is None or not any(i < _jar and all(x in body for x in _pre) for i, names, body in _heads):
        fail(f"{_inst}: листы головы катапульты не проверяются до подмены jar — неполный архив встанет молча")
    elif not any(i > _jar and all(x in body for x in _copy) for i, names, body in _heads):
        fail(f"{_inst}: листы головы катапульты не копируются в <игра>/res/towers — в игре голова пращи")
    else:
        notes.append(f"{_inst}: оба листа головы катапульты проверяются до подмены jar и копируются в res/towers")


# --- 2.20.0: a release without the game's Core.jar: delta, configurator, installers.
#
# Core.jar is a game file, not a mod file, and it must not be distributed. The release ships
# mod/Core-delta.zip (entries of the built jar that are absent from vanilla or that differ
# from it) and the manifest mod/Core-delta.sha256: mod version, sha256 of the vanilla
# Core.jar and sha256 of every entry. The installers merge the delta into the player's vanilla
# Core.jar, verify every entry and only then atomically replace the jar.
import hashlib as _hashlib
import os as _os_delta

_DELTA = DIST.parent / "Core-delta.zip"
_DELTA_MANIFEST = DIST.parent / "Core-delta.sha256"
_vanilla_file_sha = _hashlib.sha256(VANILLA.read_bytes()).hexdigest()

# The expected delta is computed here from scratch, from vanilla and the built jar, not by the code of
# make_delta.py: otherwise a generator bug would match itself.
with zipfile.ZipFile(VANILLA) as _van_d, zipfile.ZipFile(DIST) as _dist_d:
    _van_d_names = set(_van_d.namelist())
    _delta_want = {}
    for _i in _dist_d.infolist():
        _b = _dist_d.read(_i)
        if _i.filename not in _van_d_names or _van_d.read(_i.filename) != _b:
            _delta_want[_i.filename] = _b

_delta_bad = []
if not _DELTA.is_file() or not _DELTA_MANIFEST.is_file():
    _delta_bad.append("нет dist/Core-delta.zip или dist/Core-delta.sha256 — build.sh не собрал дельту")
else:
    with zipfile.ZipFile(_DELTA) as _dz:
        _dz_names = _dz.namelist()
        _delta_have = {n: _dz.read(n) for n in set(_dz_names)}
    if len(_dz_names) != len(set(_dz_names)):
        _delta_bad.append("в Core-delta.zip повторяются записи")
    _lack = sorted(set(_delta_want) - set(_delta_have))
    _extra = sorted(set(_delta_have) - set(_delta_want))
    _stale = sorted(n for n in set(_delta_want) & set(_delta_have) if _delta_want[n] != _delta_have[n])
    if _lack:
        _delta_bad.append(f"в Core-delta.zip не хватает {len(_lack)} изменённых/новых записей: {_lack[:3]}")
    if _extra:
        _delta_bad.append(f"в Core-delta.zip лишние записи, равные ванили или чужие: {_extra[:3]}")
    if _stale:
        _delta_bad.append(f"в Core-delta.zip содержимое не как в dist/Core.jar: {_stale[:3]}")
    try:
        _mlines = _DELTA_MANIFEST.read_text(encoding="ascii").splitlines()
    except UnicodeDecodeError:
        _mlines = []
        _delta_bad.append("Core-delta.sha256 не ASCII — установщик под винду его не разберёт")
    _m_version = [ln[len("version "):] for ln in _mlines if ln.startswith("version ")]
    _m_base = [ln[len("base "):] for ln in _mlines if ln.startswith("base ")]
    _m_entries = [re.fullmatch(r"([0-9a-f]{64})  (\S+)", ln) for ln in _mlines
                  if ln and not ln.startswith(("#", "version ", "base "))]
    if _m_version != [_readme_version]:
        _delta_bad.append(f"версия в манифесте {_m_version}, а README {_readme_version}")
    if _m_base != [_vanilla_file_sha]:
        _delta_bad.append(f"база в манифесте {_m_base}, а sha256 vanilla/Core.jar {_vanilla_file_sha}")
    if not all(_m_entries):
        _delta_bad.append("в манифесте строки не формата «sha256  запись»")
    _m_sha = {}
    for _m in filter(None, _m_entries):
        if _m.group(2) in _m_sha:
            _delta_bad.append(f"в манифесте дважды {_m.group(2)}")
        _m_sha[_m.group(2)] = _m.group(1)
    if set(_m_sha) != set(_delta_want):
        _delta_bad.append(f"манифест перечисляет не те записи: нет {sorted(set(_delta_want) - set(_m_sha))[:3]}, "
                          f"лишние {sorted(set(_m_sha) - set(_delta_want))[:3]}")
    _wrong_sha = sorted(n for n in set(_m_sha) & set(_delta_want)
                        if _m_sha[n] != _hashlib.sha256(_delta_want[n]).hexdigest())
    if _wrong_sha:
        _delta_bad.append(f"sha256 в манифесте не от записей dist/Core.jar: {_wrong_sha[:3]}")
# Names without spaces, wildcards or backslashes: install.command passes them to unzip
# as an argument list, and the manifest splits a line on two spaces.
_odd_names = sorted(n for n in _delta_want if not re.fullmatch(r"[A-Za-z0-9_$.\-]+(/[A-Za-z0-9_$.\-]+)*/?", n)
                    or ".." in n.split("/"))
if _odd_names:
    _delta_bad.append(f"имена записей, которые установщик не переварит: {_odd_names[:3]}")
_forbidden_in_delta = sorted(n for n in _delta_want if n == "META-INF/MANIFEST.MF" or n.endswith(".jar"))
if _forbidden_in_delta:
    _delta_bad.append(f"в дельту попали манифест или вложенные jar: {_forbidden_in_delta}")
if _delta_bad:
    fail("дельта Core.jar: " + "; ".join(_delta_bad[:5]))
else:
    _delta_dirs = sum(1 for n in _delta_want if n.endswith("/"))
    notes.append(f"дельта = ровно {len(_delta_want)} новых и изменённых записей jar ({_delta_dirs} из них папки), "
                 f"манифест {_readme_version}: база — ванильный Core.jar, sha256 у каждой записи")

# TiltaConfig.jar: runs on the game's JRE 1.8.0_202, so classes are major 52 only, Main-Class
# in the manifest and the schema inside (a fallback copy if tilta-settings.json is not next to it).
_CFG_JAR = DIST.parent / "TiltaConfig.jar"
_cfg_bad = []
if not _CFG_JAR.is_file():
    _cfg_bad.append("нет dist/TiltaConfig.jar")
else:
    with zipfile.ZipFile(_CFG_JAR) as _cj:
        _cj_names = set(_cj.namelist())
        _cj_manifest = _cj.read("META-INF/MANIFEST.MF").decode("utf-8", "replace") \
            if "META-INF/MANIFEST.MF" in _cj_names else ""
        if not re.search(r"^Main-Class: tilta\.config\.TiltaConfigApp\r?$", _cj_manifest, re.M):
            _cfg_bad.append("в манифесте нет Main-Class: tilta.config.TiltaConfigApp")
        for _n in sorted(_cj_names):
            if _n.endswith(".class") and major_version(_cj.read(_n)) != 52:
                _cfg_bad.append(f"{_n}: major {major_version(_cj.read(_n))}, JRE игры понимает 52")
        _cj_sources = {"tilta/config/" + _p.stem + ".class"
                       for _p in (ROOT / "configurator/src/tilta/config").glob("*.java")}
        if _cj_sources - _cj_names:
            _cfg_bad.append(f"не скомпилированы {sorted(_cj_sources - _cj_names)}")
        if "tilta/config/schema.json" not in _cj_names:
            _cfg_bad.append("внутри нет tilta/config/schema.json")
        elif _cj.read("tilta/config/schema.json") != (ROOT / "config/schema.json").read_bytes():
            _cfg_bad.append("tilta/config/schema.json внутри не равна config/schema.json")
if _cfg_bad:
    fail("TiltaConfig.jar: " + "; ".join(_cfg_bad[:5]))
else:
    notes.append("TiltaConfig.jar: Main-Class, все классы под Java 8, схема внутри равна config/schema.json")

# Configurator launchers follow RtR.bat / RtR.command / RtR.sh: the game's Java, and if
# it is missing, the system one. .bat is ASCII + CRLF and javaw via start (no console window),
# .command and .sh are LF and executable.
_LAUNCHERS = {
    "TiltaConfig.bat": ("crlf", ("jre\\windows64\\bin\\javaw.exe", "where javaw", 'start ""', "TiltaConfig.jar")),
    "TiltaConfig.command": ("lf", ("./jre/osx/bin/java", "command -v java", "TiltaConfig.jar")),
    "TiltaConfig.sh": ("lf", ("/jre/linux64/bin/java", "command -v java", "TiltaConfig.jar")),
}
_launch_dir = ROOT / "configurator/launchers"
_launch_bad = []
_launch_found = sorted(p.name for p in _launch_dir.iterdir() if p.name != ".DS_Store") if _launch_dir.is_dir() else []
if _launch_found != sorted(_LAUNCHERS):
    _launch_bad.append(f"в configurator/launchers {_launch_found}, ждали {sorted(_LAUNCHERS)}")
for _name, (_eol, _needles) in sorted(_LAUNCHERS.items()):
    _lf = _launch_dir / _name
    if not _lf.is_file():
        continue
    _raw = _lf.read_bytes()
    if any(_c > 0x7F for _c in _raw):
        _launch_bad.append(f"{_name}: не-ASCII")
    if _eol == "crlf" and _raw.count(b"\n") != _raw.count(b"\r\n"):
        _launch_bad.append(f"{_name}: не CRLF — cmd.exe на LF рвёт строки")
    if _eol == "lf" and b"\r" in _raw:
        _launch_bad.append(f"{_name}: CRLF — /bin/sh споткнётся о \\r")
    if _eol == "lf" and not _raw.startswith(b"#!/bin/sh\n"):
        _launch_bad.append(f"{_name}: нет #!/bin/sh в первой строке")
    if _eol == "lf" and not _os_delta.access(_lf, _os_delta.X_OK):
        _launch_bad.append(f"{_name}: нет права на запуск")
    _text = _raw.decode("ascii", "replace")
    for _needle in _needles:
        if _needle not in _text:
            _launch_bad.append(f"{_name}: нет «{_needle}»")
if _launch_bad:
    fail("запускалки конфигуратора: " + "; ".join(_launch_bad[:5]))
else:
    notes.append("запускалки конфигуратора: Java игры с откатом на системную; .bat — javaw, CRLF; .command/.sh — LF, +x")


# Installers: delta instead of jar, base is vanilla Update 2d, every entry verified BEFORE
# the atomic replacement, the backup is not overwritten, the configurator is in the preflight and the copy.
def _installer_problems(name, text, lines, spec):
    bad = []
    m = re.search(spec["vanilla"], text, re.M)
    if not m or m.group(1).lower() != _vanilla_file_sha:
        bad.append(f"VANILLA_SHA не равна sha256 vanilla/Core.jar ({m.group(1) if m else 'нет'})")
    if "PATCHED_SHA" in text or re.search(spec["bundled"], text):
        bad.append("снова ищет готовый Core.jar рядом с собой (PATCHED_SHA / копия jar из архива)")
    for needle in ("Core-delta.zip", "Core-delta.sha256", spec["mod_dir"]):
        if needle not in text:
            bad.append(f"нет «{needle}»")
    at = {key: _first_line(lines, needle) for key, needle in spec["steps"].items()}
    touch = _first_touch(lines, spec["touch"])
    if None in at.values() or touch is None:
        bad.append("не нашёл шаги " + ", ".join(k for k, v in at.items() if v is None) + ("" if touch is not None else " и подмену jar"))
    else:
        if not at["delta_check"] < touch:
            bad.append("дельта сверяется с манифестом не до того, как тронута папка игры")
        if not at["inject"] < at["verify"] <= at["fail_branch"] < at["swap"]:
            bad.append("собранный jar не сверяется с манифестом ДО подмены Core.jar")
        if spec["cleanup"] not in "\n".join(lines[at["fail_branch"]:at["fail_branch"] + 3]):
            bad.append("при несовпадении временный jar не удаляется сразу")
        if spec["swap_needle"] not in lines[at["swap"]]:
            bad.append(f"подмена не через «{spec['swap_needle']}»")
        # the whole jar must be verified too: a tool can corrupt entries the delta did not touch
        if not all(needle in text for needle in spec["whole_jar"]):
            bad.append("собранный jar не проверяется целиком (читается ли каждая запись, ровно ли база + дельта)")
    for needle in spec["forbidden"]:
        if needle in text:
            bad.append(f"«{needle}» — так собранный jar выходит битым")
    backup_copy = _first_line(lines, spec["backup_copy"])
    window = "\n".join(lines[max(0, (backup_copy or 0) - 8):(backup_copy or 0)])
    if backup_copy is None or spec["backup_if"] not in window or spec["else"] not in window:
        bad.append("бэкап Core.jar.vanilla пишется не только когда его нет — оригинал можно потерять")
    decl = [i for i, ln in enumerate(lines) if re.match(spec["list_decl"], ln)]
    if len(decl) != 1:
        bad.append(f"список файлов конфигуратора объявлен {len(decl)} раз")
    else:
        listed = set(re.findall(r"[\w.-]+\.(?:jar|json|bat|command|sh)", "\n".join(lines[decl[0]:decl[0] + 3])))
        want = {"TiltaConfig.jar", "tilta-settings.json"} | set(_LAUNCHERS)
        if listed != want:
            bad.append(f"список конфигуратора {sorted(listed)}, ждали {sorted(want)}")
        uses = [i for i, ln in enumerate(lines) if spec["list_use"] in ln and i != decl[0]]
        bodies = {i: "\n".join(lines[i:i + 3]) for i in uses}
        if touch is None or not any(i < touch and spec["pre_body"] in b for i, b in bodies.items()):
            bad.append("файлы конфигуратора не в предполётной проверке до подмены jar")
        if at.get("swap") is None or not any(i > at["swap"] and spec["copy_body"] in b for i, b in bodies.items()):
            bad.append("файлы конфигуратора не копируются в папку игры после подмены jar")
    return bad


_INSTALLER_SPECS = {
    "install.ps1": dict(
        vanilla=r'^\$VANILLA_SHA = "([0-9A-Fa-f]{64})"', bundled=r'Join-Path \$Here "Core\.jar"', mod_dir='Join-Path $Here "mod"',
        steps={"delta_check": "Test-ZipEntries $deltaZip $manifest.Entries -Exact",
               "inject": "New-JarWithDelta $baseJar $deltaZip",
               "verify": "$jarProblems = @(Test-ZipEntries $tmpJar $manifest.Entries)",
               "fail_branch": "if ($jarProblems.Count -gt 0) {",
               "swap": "[System.IO.File]::Replace($tmpJar, $gameJar"},
        touch=_PS1_TOUCH, cleanup="Remove-Item -LiteralPath $tmpJar", swap_needle="[NullString]::Value",
        # Update rewrites the jar with broken entry offsets (PK 07 08): Java fails on the LOC header
        whole_jar=("@(Test-JarIntact $tmpJar $baseJar $manifest.Entries)",), forbidden=("ZipArchiveMode]::Update",),
        backup_copy="Copy-Item -LiteralPath $gameJar -Destination $backup", backup_if="if (Test-Path -LiteralPath $backup) {",
        **{"else": "} else {"},
        list_decl=r"^function Get-TiltaConfiguratorFiles \{", list_use="(Get-TiltaConfiguratorFiles)",
        pre_body="$missing +=", copy_body="Copy-Item -LiteralPath (Join-Path $ModDir $f) -Destination (Join-Path $GameDir $f)"),
    "install.command": dict(
        vanilla=r"^VANILLA_SHA=([0-9a-f]{64})$", bundled=r"\$HERE/Core\.jar", mod_dir='MOD="$HERE/mod"',
        steps={"delta_check": 'hash_tree "$WORK/delta"',
               "inject": 'zip -q -r "$TMPJAR" .',
               "verify": 'if ! verify_jar "$TMPJAR" "$BASE"; then',
               "fail_branch": 'if ! verify_jar "$TMPJAR" "$BASE"; then',
               "swap": 'mv -f "$TMPJAR" "$GAME/Core.jar"'},
        touch=_CMD_TOUCH, cleanup='rm -f "$TMPJAR"', swap_needle="mv -f",
        whole_jar=('unzip -tqq "$1"', 'cmp -s "$WORK/want.names" -', "archive.testzip()"), forbidden=(),
        backup_copy='cp "$GAME/Core.jar" "$BACKUP"', backup_if='if [ -f "$BACKUP" ]; then',
        **{"else": "else"},
        list_decl=r"^tilta_configurator_files\(\) \{", list_use="$(tilta_configurator_files)",
        pre_body='missing="$missing mod/$f"', copy_body='cp "$MOD/$f" "$GAME/$f"'),
}
for _inst_name, _inst_spec in _INSTALLER_SPECS.items():
    _inst_text = _ps1 if _inst_name == "install.ps1" else _cmd
    _inst_bad = _installer_problems(_inst_name, _inst_text, _inst_text.splitlines(), _inst_spec)
    # the zip-less fallback of install.command (python3 zipfile) must check the same thing
    if _inst_name == "install.command":
        for _needle in ('"$WORK/delta.py" check "$DELTA" "$WORK/manifest" exact', '"$WORK/delta.py" inject',
                        '"$WORK/delta.py" check "$1" "$WORK/manifest" subset "$2"'):
            if _needle not in _inst_text:
                _inst_bad.append(f"запасной путь python3 без «{_needle}»")
    if _inst_bad:
        fail(f"{_inst_name}: " + "; ".join(_inst_bad[:4]))
    else:
        notes.append(f"{_inst_name}: дельта на ванили Update 2d, каждая запись сверена до атомарной подмены, "
                     "бэкап не перезаписывается, конфигуратор в предполёте и в копировании")

# The release is assembled by stage-release.sh: we run it for real and look at the result:
# the game's Core.jar is not there, mod/ is exactly what the build produced, all assets, exec bits set.
_rel_bad = []
_rel_tmp = pathlib.Path(tempfile.mkdtemp())
try:
    _rel = _rel_tmp / "release"
    _r = subprocess.run(["bash", str(ROOT / "stage-release.sh"), str(_rel)], capture_output=True, text=True, timeout=300)
    if _r.returncode != 0:
        _rel_bad.append("stage-release.sh упал: " + (_r.stdout + _r.stderr).strip().splitlines()[-1:][0]
                        if (_r.stdout + _r.stderr).strip() else "stage-release.sh упал молча")
    else:
        _rel_files = {str(p.relative_to(_rel)) for p in _rel.rglob("*") if p.is_file()}
        _jars = sorted(f for f in _rel_files if f.split("/")[-1] == "Core.jar")
        if _jars:
            _rel_bad.append(f"в релизе есть {_jars} — это файл игры, релиз его не везёт")
        _rel_want = {"INSTALL.md", "README.md", "install.ps1", "install.bat", "install.command", "uninstall.ps1",
                     "uninstall.bat", "uninstall.command", "patch_localization.py", "tilta.properties"}
        _rel_mod = {"mod/" + f: DIST.parent / f for f in ("Core-delta.zip", "Core-delta.sha256", "TiltaConfig.jar", "tilta-settings.json")}
        _rel_mod.update({"mod/" + f: _launch_dir / f for f in _LAUNCHERS})
        _rel_assets = {str(p.relative_to(ROOT)) for p in (ROOT / "assets").rglob("*") if p.is_file() and p.name != ".DS_Store"}
        _rel_lack = sorted((_rel_want | set(_rel_mod) | _rel_assets) - _rel_files)
        if _rel_lack:
            _rel_bad.append(f"в релизе нет {_rel_lack[:4]}")
        _rel_diff = sorted(f for f, src in _rel_mod.items() if f in _rel_files and (_rel / f).read_bytes() != src.read_bytes())
        if _rel_diff:
            _rel_bad.append(f"в релизе не те файлы, что собраны: {_rel_diff}")
        _rel_noexec = sorted(f for f in ("install.command", "uninstall.command", "mod/TiltaConfig.command", "mod/TiltaConfig.sh")
                             if f in _rel_files and not _os_delta.access(_rel / f, _os_delta.X_OK))
        if _rel_noexec:
            _rel_bad.append(f"без права на запуск: {_rel_noexec}")
finally:
    shutil.rmtree(_rel_tmp, ignore_errors=True)
# package.sh zips exactly this layout, checks that Core.jar is not in the archive, and puts
# the whole tree into the src archive: Cowork compares tilta-source with it file by file.
if 'bash stage-release.sh "$STAGE/rel"' not in _pkg or 'REL="tilta-$V.zip"' not in _pkg:
    _rel_bad.append("package.sh зипует не раскладку stage-release.sh или не в tilta-<v>.zip")
if "Core\\.jar$" not in _pkg:
    _rel_bad.append("package.sh не проверяет, что Core.jar в готовом архиве нет")
_src_copy = "\n".join(ln for ln in _pkg.splitlines() if re.match(r'\s*cp (-r )?[^\n]*"\$STAGE/src/"', ln))
_src_patterns = [tok[2:] if tok.startswith("./") else tok for tok in re.findall(r"[^\s\"]+", _src_copy)
                 if tok not in ("cp", "-r", "$STAGE/src/")] + ["vanilla", "SOURCE-ARCHIVE-DO-NOT-INSTALL.txt"]
# The public repository adds its own files (license, changelog, git) and a contributor
# may keep build logs; none of them belong to the private src archive. docs/ is part of the tree.
_tree_top = sorted(p.name for p in ROOT.iterdir()
                   if p.name not in ("build", "dist", "testbuild", ".DS_Store", "__pycache__",
                                     ".git", ".gitignore", ".gitattributes", "LICENSE", "CHANGELOG.md")
                   and not re.fullmatch(r"tilta-.*\.zip", p.name) and not p.name.endswith(".log"))
_not_in_src = [n for n in _tree_top if not any(__import__("fnmatch").fnmatch(n, pat) for pat in _src_patterns)]
if _not_in_src:
    _rel_bad.append(f"package.sh не кладёт в src-архив {_not_in_src} — дерево разойдётся с архивом")
if "diff -r" not in _pkg:
    _rel_bad.append("package.sh не сверяет src-архив с деревом")
if _rel_bad:
    fail("релиз: " + "; ".join(_rel_bad[:4]))
else:
    notes.append(f"релиз (stage-release.sh): Core.jar игры нет, mod/ = дельта, манифест и конфигуратор из dist, "
                 f"{len(_rel_assets)} ассетов; src-архив берёт всё дерево ({len(_tree_top)} верхних имён)")

# INSTALL.md is for players from Nexus and GitHub: English only (ASCII), requirements,
# all three systems, the configurator, removal and "wrong game version".
_install_md = ROOT / "INSTALL.md"
_md_raw = _install_md.read_bytes() if _install_md.is_file() else b""
_md_need = ("Update 2d", "install.bat", "install.command", "TiltaConfig.bat", "TiltaConfig.command",
            "TiltaConfig.sh", "uninstall", "-Force", "--force")
_md_bad = [f"нет «{n}»" for n in _md_need if n.encode() not in _md_raw]
if not _md_raw:
    _md_bad = ["нет INSTALL.md"]
elif any(_c > 0x7F for _c in _md_raw):
    _md_bad.append("не-ASCII — гайд для игроков пишется по-английски")
if _md_bad:
    fail("INSTALL.md: " + "; ".join(_md_bad[:4]))
else:
    notes.append("INSTALL.md: ASCII, требования, три системы, конфигуратор, удаление, «не та версия»")

# README.md ships in the player zip and is the front page on GitHub: English only.
# The Russian log is docs/DEVLOG.ru.md (2.20.3).
_readme_cyr = [i + 1 for i, ln in enumerate((ROOT / "README.md").read_text(encoding="utf-8").splitlines())
               if re.search(r"[\u0400-\u04FF]", ln)]
if _readme_cyr:
    fail(f"README.md: кириллица в строках {_readme_cyr[:5]} — README для игроков по-английски, лог в docs/DEVLOG.ru.md")
else:
    notes.append("README.md по-английски, русский лог в docs/DEVLOG.ru.md")

# Shell scripts must parse with the shell they will be run by: installers and
# launchers with /bin/sh (dash on Debian/Ubuntu), build scripts with bash (3.2 on the mac).
# package.sh 2.20.0 at first did not parse with bash 3.2: a case with ")" inside $(...).
_sh_bad = []
_sh_jobs = [("sh", f) for f in ("install.command", "uninstall.command", "configurator/launchers/TiltaConfig.command",
                                "configurator/launchers/TiltaConfig.sh")]
_sh_jobs += [("bash", f) for f in ("build.sh", "package.sh", "stage-release.sh", "run-tests.sh", "test-install.sh",
                                   "test-localization.sh", "test-from-scratch.sh")]
for _shell, _f in _sh_jobs:
    if shutil.which(_shell) is None:
        skips.append(f"{_shell} не найден, {_f} не разобран")
        continue
    _r = subprocess.run([_shell, "-n", str(ROOT / _f)], capture_output=True, text=True, timeout=60)
    if _r.returncode != 0:
        _sh_bad.append(f"{_f} ({_shell} -n): " + (_r.stderr.strip().splitlines() or ["?"])[0])
if _sh_bad:
    fail("шелл-скрипты не разбираются: " + "; ".join(_sh_bad[:3]))
else:
    notes.append(f"шелл-скрипты разбираются: {len(_sh_jobs)} файлов, установщики и запускалки — через sh -n")

# Mod building toggles (TILTA-PATCH-47, 2.20.0): <prefix>.enabled for every mod building.
# false: no button in the menu (an empty cell), clicking and hovering its spot do nothing, a placement
# in progress is cancelled; existing buildings keep working. The whole chain is checked: the key is
# parsed in Tilta.java with the intended default, TiltaBuildMenu routes the tileset and button to its
# getter, in the schema the toggle is the first setting of the building's module, and the menu, click,
# hover and placement all ask the toggle. Drop any link and a disabled building can be placed again.
_BUILD_TOGGLES = {
    # tileset: (RightPanel button, key, schema module, default)
    "SUPPORT_BEACON": ("panelSupportBeacon", "beacon.enabled", "beacon", True),
    "CORPSE_RECLAIMER": ("panelCorpseReclaimer", "reclaimer.enabled", "reclaimer", True),
    "SOUL_ANCHOR": ("panelSoulAnchor", "soulAnchor.enabled", "anchor", True),
    "WATER_CATAPULT": ("panelWaterCatapult", "catapult.enabled", "catapult", True),
    "SOUL_LANTERN": ("panelSoulLantern", "soulLantern.enabled", "lantern", False),
    "ROAD_CAMP": ("panelRoadCamp", "roadCamp.enabled", "roadCamp", True),
    "FOREMAN_POST": ("panelForemanPost", "foremanPost.enabled", "foreman", True),
}
_bt_bad = []
_bt_rp = (ROOT / "src/rtr/gui/states/playstate/RightPanel.java").read_text(encoding="utf-8")
_bt_ps = (ROOT / "src/rtr/states/PlayState.java").read_text(encoding="utf-8")
_bt_rd = (ROOT / "src/rtr/gui/states/shared/RightObjectDescriptionPanel.java").read_text(encoding="utf-8")
_bt_menu_file = ROOT / "src/rtr/tilta/TiltaBuildMenu.java"
_bt_menu = _bt_menu_file.read_text(encoding="utf-8") if _bt_menu_file.is_file() else ""
_bt_tilta = (ROOT / "src/rtr/tilta/Tilta.java").read_text(encoding="utf-8")
_bt_schema = json.loads((ROOT / "config/schema.json").read_text(encoding="utf-8"))
# every one of our menu buttons has a toggle: a new building without one will not pass
_bt_buttons = set(re.findall(r"GUIPanelButton (panel\w+);\s*//\s*TILTA", _bt_rp))
_bt_known = {_v[0] for _v in _BUILD_TOGGLES.values()}
if _bt_buttons != _bt_known:
    _bt_bad.append(f"кнопки меню мода {sorted(_bt_buttons - _bt_known)} без выключателя"
                   if _bt_buttons - _bt_known else f"выключатели у кнопок, которых нет: {sorted(_bt_known - _bt_buttons)}")
_bt_key_names = {_v: _k for _k, _v in re.findall(r'static final String (KEY_\w+) = "([^"]+)";', _bt_tilta)}
_bt_defs = dict(re.findall(r"static final boolean (DEF_\w+) = (true|false);", _bt_tilta))
for _tile, (_button, _key, _module, _default) in sorted(_BUILD_TOGGLES.items()):
    _pm = re.search(r"(\w+) = parseBoolean\(p\.getProperty\(" + re.escape(_bt_key_names.get(_key, "?"))
                    + r"\), (DEF_\w+)\);", _bt_tilta)
    if _pm is None:
        _bt_bad.append(f"{_key} не разобран в Tilta.java")
        continue
    _field, _def = _pm.groups()
    if _bt_defs.get(_def) != str(_default).lower():
        _bt_bad.append(f"{_key}: умолчание в Tilta.java {_bt_defs.get(_def)}, ждали {str(_default).lower()}")
    _getters = re.findall(r"public static boolean (\w+)\(\) \{\s*refreshIfNeeded\(\);\s*return " + _field
                          + r";\s*\}", _bt_tilta)
    if len(_getters) != 1:
        _bt_bad.append(f"{_key}: геттеров поля {_field} в Tilta.java {len(_getters)}, нужен один"
                       + (f" ({', '.join(_getters)})" if _getters else ""))
        continue
    if not re.search(r'case "' + _tile + r'":\s*return Tilta\.' + _getters[0] + r"\(\);", _bt_menu):
        _bt_bad.append(f"TiltaBuildMenu: {_tile} не ведёт к {_key}")
    if not re.search(r'case "' + _button + r'":\s*return "' + _tile + '";', _bt_menu):
        _bt_bad.append(f"TiltaBuildMenu: кнопка {_button} не ведёт к {_tile}")
    _first = next((_s for _s in _bt_schema["settings"] if _s["module"] == _module), None)
    if _first is None or _first["key"] != _key:
        _bt_bad.append(f"в схеме {_key} не первым в модуле {_module}")
    if f"this.{_button}.render(" in _bt_rp:
        _bt_bad.append(f"RightPanel рисует {_button} мимо выключателя")
    if f"this.tiltaBuildButton(this.{_button}, MapTilesLoader.TileSet.{_tile}," not in _bt_rp:
        _bt_bad.append(f"RightPanel не рисует {_button} через tiltaBuildButton с TileSet.{_tile}")
# menu: a disabled one is an empty cell instead of a button
_bt_helper = re.search(r"private void tiltaBuildButton\(GUIPanelButton button, MapTilesLoader\.TileSet type, "
                       r"int x, int y, boolean debug\) \{(.*?)\n    \}\n", _bt_rp, re.S)
if _bt_helper is None or not re.search(r"^\s*if \(rtr\.tilta\.TiltaBuildMenu\.allows\(type\)\) \{\s*button\.render\("
                                       r"[^;]*;\s*\} else \{\s*this\.renderBlankPanels\(1, ", _bt_helper.group(1)):
    _bt_bad.append("RightPanel.tiltaBuildButton рисует кнопку без TiltaBuildMenu.allows или без пустой ячейки")
# click: first thing in controlsMousePressedRightPanel
if not re.search(r"private void controlsMousePressedRightPanel\(boolean rightClick\) throws SlickException \{\s*"
                 r"(//[^\n]*\n\s*)*if \(rtr\.tilta\.TiltaBuildMenu\.hidden\(this\.gui\.getRightPanel\(\)"
                 r"\.getIntersects\(\)\)\) \{\s*return;\s*\}", _bt_ps):
    _bt_bad.append("клик в PlayState не спрашивает выключатель первым делом")
# placement: one started before disabling is cancelled before any placeObject
_bt_down = _bt_ps.find("private void controlsMouseDownInterfaceMode()")
_bt_down_end = _bt_ps.find("\n    }\n", _bt_down)
_bt_guard = re.search(r"if \(this\.gui\.getGUIData\(\)\.getInterfaceMode\(\) == GUIEnums\.InterfaceMode\.OBJECT\s*"
                      r"&& !rtr\.tilta\.TiltaBuildMenu\.allows\(this\.gui\.getGUIData\(\)\.getPlacementObjectType\(\)\)\)"
                      r" \{\s*this\.cancelTasks\(\);\s*\}", _bt_ps[_bt_down:_bt_down_end] if _bt_down >= 0 else "")
_bt_places = [_m.start() for _m in re.finditer(r"map\.placeObject\(", _bt_ps)]
if _bt_guard is None or not _bt_places or any(not (_bt_down + _bt_guard.end() < _p < _bt_down_end)
                                               for _p in _bt_places):
    _bt_bad.append("постановка в PlayState не отменяет выключенную постройку до placeObject")
# hover: before the button parsing
if not re.search(r"if \(intersectingButton == null \|\| !intersectsMask\) \{\s*this\.resetHighlightedObject\(\);\s*"
                 r"\} else if \(rtr\.tilta\.TiltaBuildMenu\.hidden\(intersectingButton\)\) \{[^\n]*\n\s*"
                 r"this\.resetHighlightedObject\(\);", _bt_rd):
    _bt_bad.append("наведение в RightObjectDescriptionPanel не спрашивает выключатель до разбора кнопок")
if _bt_bad:
    fail("выключатели построек: " + "; ".join(_bt_bad[:4]))
else:
    notes.append(f"выключатели построек: {len(_BUILD_TOGGLES)} построек — ключ и умолчание в Tilta.java, "
                 "TiltaBuildMenu, первым в схеме; меню, клик, наведение и постановка через выключатель")

# Schema and configurator (2.20.0): there is no advanced flag anymore, all settings are always shown; every
# setting has a module, every module has settings; a group (a subheading like Tier 4) is
# contiguous: the configurator adds a subheading on group change, a split group would get it twice.
# Configurator labels without emoji: the game's Java 8 has no such font, the magnifier drew as a square.
_sl_bad = []
_sl_modules = [_m["id"] for _m in _bt_schema["modules"]]
_sl_settings = _bt_schema["settings"]
if len(set(_sl_modules)) != len(_sl_modules):
    _sl_bad.append("id модулей повторяются")
_sl_adv = sorted(_s["key"] for _s in _sl_settings if "advanced" in _s)
if _sl_adv:
    _sl_bad.append(f"снова флаг advanced: {_sl_adv[:3]}")
_sl_orphans = sorted(_s["key"] for _s in _sl_settings if _s["module"] not in _sl_modules)
if _sl_orphans:
    _sl_bad.append(f"настройки без модуля: {_sl_orphans[:3]}")
_sl_empty = [_m for _m in _sl_modules if not any(_s["module"] == _m for _s in _sl_settings)]
if _sl_empty:
    _sl_bad.append(f"модули без настроек: {_sl_empty}")
for _m in _sl_modules:
    _sl_seen, _sl_prev = set(), None
    for _s in [_x for _x in _sl_settings if _x["module"] == _m]:
        _g = _s.get("group")
        if _g is not None and _g != _sl_prev and _g in _sl_seen:
            _sl_bad.append(f"группа «{_g}» в модуле {_m} разорвана ({_s['key']}) — подзаголовок встанет дважды")
        if _g is not None:
            _sl_seen.add(_g)
        _sl_prev = _g
_sl_cfg = "\n".join(_p.read_text(encoding="utf-8") for _p in sorted((ROOT / "configurator/src").rglob("*.java")))
if '"advanced"' in _sl_cfg or "showAdvanced" in _sl_cfg:
    _sl_bad.append("конфигуратор снова прячет настройки за advanced")
if re.search(r"\\u[dD][89abAB][0-9a-fA-F]{2}", _sl_cfg) or any(ord(_c) > 0xFFFF for _c in _sl_cfg):
    _sl_bad.append("в конфигураторе эмодзи — у Java 8 игры для них нет шрифта")
if _sl_bad:
    fail("схема и конфигуратор: " + "; ".join(_sl_bad[:4]))
else:
    _sl_groups = sum(1 for _m in _sl_modules if any(_s.get("group") for _s in _sl_settings if _s["module"] == _m))
    notes.append(f"схема и конфигуратор: {len(_sl_settings)} настроек в {len(_sl_modules)} модулях, все видны "
                 f"(без advanced), группы подряд ({_sl_groups} модулей с подзаголовком), подписи без эмодзи")

# --- 2.20.4: startup integrity check of Tilta's classes (rtr.tilta.TiltaIntegrity).
#
# A mod written into Core.jar after Tilta takes the patched classes over without a sign: RtR
# Additional Options replaced 8 of them, the menu still drew Tilta's buttons, but hovering showed
# no description and clicking placed nothing. tilta/classes.sha256 in the jar lists the sha256 of
# every mod class, and TiltaIntegrity compares them at the first config refresh. The list must be
# exactly the classes of the delta: a class left out is never checked, a stale hash warns about an
# intact class. The check starts before the config file is looked for, else without
# tilta.properties it would never run.
_ti_bad = []
_ti_line = re.compile(r"([0-9a-f]{64})  (\S+\.class)")
with zipfile.ZipFile(DIST) as _ti_jar:
    _ti_jar_names = set(_ti_jar.namelist())
    _ti_raw = _ti_jar.read("tilta/classes.sha256") if "tilta/classes.sha256" in _ti_jar_names else None
if "rtr/tilta/TiltaIntegrity.class" not in _ti_jar_names:
    _ti_bad.append("в dist/Core.jar нет rtr/tilta/TiltaIntegrity.class — проверять некому")
_ti_want = {}
if _DELTA_MANIFEST.is_file():
    for _ln in _DELTA_MANIFEST.read_text(encoding="ascii", errors="replace").splitlines():
        _m = _ti_line.fullmatch(_ln)
        if _m:
            _ti_want[_m.group(2)] = _m.group(1)
if _ti_raw is None:
    _ti_bad.append("в dist/Core.jar нет tilta/classes.sha256 — проверке целостности не с чем сверять")
elif any(_c > 0x7F for _c in _ti_raw) or b"\r" in _ti_raw:
    _ti_bad.append("tilta/classes.sha256 не ASCII с LF")
else:
    _ti_have = [_ti_line.fullmatch(_ln) for _ln in _ti_raw.decode("ascii").split("\n")
                if _ln and not _ln.startswith("#")]
    _ti_names = [_m.group(2) for _m in _ti_have if _m]
    _ti_map = {_m.group(2): _m.group(1) for _m in _ti_have if _m}
    if not all(_ti_have):
        _ti_bad.append("в tilta/classes.sha256 строки не формата «sha256  класс»")
    if _ti_names != sorted(_ti_names) or len(_ti_names) != len(_ti_map):
        _ti_bad.append("tilta/classes.sha256 не отсортирован по имени или называет класс дважды")
    if not _ti_want:
        _ti_bad.append("в dist/Core-delta.sha256 нет классов — сверять не с чем")
    elif _ti_map != _ti_want:
        _ti_bad.append("tilta/classes.sha256 не совпадает с классами манифеста дельты: "
                       f"нет {sorted(set(_ti_want) - set(_ti_map))[:3]}, лишние {sorted(set(_ti_map) - set(_ti_want))[:3]}, "
                       f"другой sha256 у {sorted(_n for _n in set(_ti_map) & set(_ti_want) if _ti_map[_n] != _ti_want[_n])[:3]}")
_ti_body = _method_body((ROOT / "src/rtr/tilta/Tilta.java").read_text(encoding="utf-8"), "refreshIfNeeded") or ""
if not (0 <= _ti_body.find("nextCheckAt = now") < _ti_body.find("TiltaIntegrity.startOnce();")
        < _ti_body.find("resolveFile()")):
    _ti_bad.append("Tilta.refreshIfNeeded не зовёт TiltaIntegrity.startOnce() сразу после nextCheckAt, до поиска "
                   "tilta.properties — без файла конфига проверка не запустится")
if _ti_bad:
    fail("проверка целостности: " + "; ".join(_ti_bad[:4]))
else:
    notes.append(f"проверка целостности: tilta/classes.sha256 в jar = {len(_ti_want)} классов манифеста дельты, "
                 "TiltaIntegrity в jar, запуск из refreshIfNeeded до поиска конфига")

for n in notes:
    print(f"  ok   {n}")
for s in skips:
    print(f"  skip {s}")
for e in errors:
    print(f"  FAIL {e}")

import os as _os
if skips and _os.environ.get("TILTA_VERIFY_STRICT") == "1":
    print(f"  FAIL строгий режим: {len(skips)} проверок не выполнено — релиз без них не выпускается")
    sys.exit(1)
if errors:
    sys.exit(1)
_tail = f", пропущено {len(skips)}" if skips else ""
print(f"  верификация пройдена ({len(notes)} проверок{_tail})")
