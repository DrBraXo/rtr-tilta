#!/usr/bin/env python3
"""
Appends the strings of the new towers to localization/<lang>/text.yml.

The file lives OUTSIDE Core.jar, so it is edited in place, at install time.
Works as a text insertion, not through a YAML parser: the file has 13800 lines
of hand formatting, and rewriting it entirely through a parser is a sure way
to break the user's other translations.

Keys are checked and inserted SEPARATELY. There used to be one shared
"already patched" marker - the presence of supportBeacon. When the second
tower appeared, for those who had installed the previous version the file
counted as fully patched, and corpseReclaimer was never added: the game showed
the raw string object.building.corpseReclaimer.name instead of the name.

Encoding: latin-1 for reading and writing. This is not the "right" encoding of
the file (the game reads it as UTF-8) but a way to pass the bytes through: the
vanilla text.yml has one byte 0xFC (Wurzburg's Stoutfastness in ISO-8859-1) that
is not valid UTF-8. Reading as utf-8 crashed, reading with character replacement
would corrupt this byte on write. latin-1 maps bytes 1:1 both ways, so
everything except our insertions stays untouched.

Idempotent. The text.yml.tilta-backup backup is created once.
Usage: python3 patch_localization.py "<path to the game folder>"
"""
import pathlib
import re
import shutil
import sys

# Key -> short menu name, full name, description.
TOWERS = [
    {
        "key": "corpseReclaimer",
        "menu": "Corpse Reclaimer",
        "stages": [
            ("makeshift", "Makeshift Corpse Reclaimer",
             "Pops corpses within its radius, exactly as poking them by hand does, releasing their essence. Ignores the living."),
            ("base", "Corpse Reclaimer",
             "Widens the radius and shortens the pause between corpses."),
            ("established", "Established Corpse Reclaimer",
             "Widens the radius further and shortens the pause between corpses again."),
            ("fire", "Pyre Reclaimer",
             "Burns each corpse instead of merely popping it, searing every monster standing beside the pyre. A corpse becomes a trap."),
            ("ice", "Ossuary Reclaimer",
             "Reaches one step further and works one step faster than any other reclaimer, and adds nothing beyond that. Pure throughput."),
            ("poison", "Barrow Reclaimer",
             "Holds a rite over the dead it lays to rest, lifting the faith of every villager nearby and earning your god a little experience. The rite needs a corpse and keeps its own pause between readings, so it pays off where the dead actually fall. Produces no goods."),
        ],
    },
    {
        "key": "supportBeacon",
        "menu": "Support Beacon",
        "stages": [
            ("makeshift", "Makeshift Support Beacon",
             "Projects a resonance field that boosts the damage, firing speed AND firing range of nearby player towers, and keeps them from being distracted by mobs you are carrying with the grab spell. Consumes essence for every tower it covers, so a wide field needs a strong essence supply."),
            ("base", "Support Beacon",
             "Widens the field and adds a little more damage, firing speed and range to the towers it covers."),
            ("established", "Established Support Beacon",
             "Widens the field further and pushes the damage, firing speed and range bonus higher still."),
            ("fire", "Forge Beacon",
             "Adds raw damage on top of everything an established beacon already gives. The firing speed bonus is unchanged."),
            ("ice", "Metronome Beacon",
             "Adds rate of fire on top of everything an established beacon already gives. The damage bonus is unchanged."),
            ("lightning", "Conduit Beacon",
             "Adds no further numbers, and instead pumps its own essence into any covered tower whose reserve has dropped below half. A bow tower firing without pause drains around seventeen thousand essence a day, so a dry tower is a real problem."),
        ],
    },
    {
        "key": "roadCamp",
        "menu": "Road Camp",
        "stages": [
            ("makeshift", "Road Camp",
             "A throwaway work camp. Way makers inside its radius lay and repair road in half the time, and take the road jobs inside it before the ones outside. Has no staff and no upgrades on purpose: it is a tool, not a workplace - put it where you are building, then tear it down. Camps do not stack, so a second one next to the first adds nothing. For reference, a Way Maker Shack gives ten percent; this gives fifty."),
        ],
    },
    {
        "key": "foremanPost",
        "menu": "Foreman's Post",
        "stages": [
            ("makeshift", "Foreman's Post",
             "A site office with a blueprint table, a bell and a flag. While one stands, builders stop crowding a site: only as many go as there is work left, late ones turn back, and among equal-priority sites the nearest goes first. The chevron button in its panel sets a build focus: one build-menu tab (walls, defense, food, housing, civics, magic or industry) is built first, your build list stays as it is, and a blue chevron marks the post. No radius, no staff; a second one adds nothing. Paused or destroyed, builders go back to their old habits."),
        ],
    },
    {
        "key": "soulLantern",
        "menu": "Soul Lantern",
        "stages": [
            ("makeshift", "Makeshift Soul Lantern",
             "Calls wandering souls toward itself so you can find them without combing the map. Souls drift in on their own, keep wandering as they always did, and are neither held nor consumed - the lantern only gives them somewhere to gather. Soul wardens keep it running by praying here, which fills its tank: from half a tank up it calls at full strength, and as the tank runs dry the call fades, down to a quarter when empty. The building panel shows how strongly it calls right now. It is also the only place in the world that will store ghost dust."),
            ("base", "Soul Lantern",
             "Reaches considerably further and employs another warden."),
            ("established", "Established Soul Lantern",
             "Reaches furthest of all and holds a full complement of wardens. Souls from most of a settlement will find their way here."),
        ],
    },
    {
        "key": "soulAnchor",
        "menu": "Soul Anchor",
        "stages": [
            ("makeshift", "Makeshift Soul Anchor",
             "Every ten seconds it rips a random enemy out of its radius and drops it into the nearest Cullis Gate, which sacrifices it for essence. Both the enemy and the gate must be within the anchor's radius. It spends essence from its own tank for every soul it takes, so keep it supplied - and it pays off only on prey worth more than the toll. Beware: gates overload when fed too fast, so the anchor stops feeding one that is already strained, and more gates mean a higher sustained rate."),
            ("base", "Soul Anchor",
             "Cuts the pause between sacrifices from ten seconds to about 8.7."),
            ("established", "Established Soul Anchor",
             "Cuts the pause between sacrifices to about 7.3 seconds."),
            ("fire", "Maw Anchor",
             "Feeds faster and sometimes drags a second enemy into the gate within the same cycle. The gate pays for the greed in instability."),
            ("ice", "Sanctuary Anchor",
             "Still feeds the gate, and once per cycle it also snatches a badly wounded villager or golem out of danger, setting them down on the calmest tile inside its radius."),
            ("lightning", "Toll Anchor",
             "Every sacrifice yields half as much essence again as the gate normally gives for it, and the gate takes only half the usual instability, so a single gate survives much longer under the anchor."),
        ],
    },
    {
        "key": "waterCatapult",
        "menu": "Water Catapult",
        "stages": [
            ("makeshift", "Makeshift Water Catapult",
             "Lobs dirty water over walls and soaks every monster on the 3x3 patch where the shot lands; a soaked fire elemental cannot regenerate. It cannot aim closer than three tiles. Water masters carry the water to it, ten shots a bucket, and it adds one water master job of its own. Farms and the water purifier always come first: water reaches the catapult only once they are full, and buckets delivered to it stay there. From Upgrade 1 it also refills itself in the rain. The ice upgrade throws ice and burns essence."),
            ("base", "Water Catapult",
             "Hits harder, reloads faster and holds more water. From now on it also refills itself while it rains, about one shot every 13 seconds of rain, without taking water from anyone."),
            ("established", "Established Water Catapult",
             "Hits harder and reloads faster again, and holds the most water."),
            ("ice", "Ice Catapult",
             "Throws ice instead of water: heavier hits on the 3x3 core, a quarter of a hit on the ring around it, and the core slows fire elementals, specters and drones, which shrug off ordinary cold. Every ice shot burns 12 essence; with the tank empty it keeps throwing plain water."),
        ],
    },
]

# Mod professions. Separate from TOWERS: they have a different path in text.yml
# (mobJob.<key>.single / .plural / .description) and no stages.
JOBS = [
    {
        "key": "tiltaSoulWarden",
        "single": "Soul Warden",
        "plural": "Soul Wardens",
        "description": "Keeps the rite at a Soul Lantern, which is what calls wandering souls toward it - an unstaffed lantern calls no one. Wardens also haul and store ghost dust, the one resource in the world that no other building will accept.",
    },
]

# Mod missile names (missileName.<key>). They are visible only in the game's debug
# panel (cycling missile types in RightPanel), so, like the professions,
# they live only in the TiltaText fallback table: nobody writes them to text.yml.
MISSILES = [
    ("waterCatapultShot", "Water Catapult Shot"),
    ("heavyWaterCatapultShot", "Heavy Water Catapult Shot"),
    ("reinforcedWaterCatapultShot", "Reinforced Water Catapult Shot"),
    ("iceCatapultShot", "Ice Catapult Shot"),
]

# Short name in the "magic" category (alongside Crystal Motivator, Cullis Gate, Essence Altar).
# 6-space indent: mapEditorPlayRightPanel -> button -> magic -> <key>.
MENU_ANCHOR = '      crystalMotivator:\n        text: "Crystal Motivator"\n'

# Full name and description: object -> building -> <key>, 4-space indent.
# This is exactly the path the game reads: Text.getText("object.building." + systemName + ".name")
# looks up the key object.building.<systemName>.name.text.
OBJ_ANCHOR = '    crystalMotivator:\n      name:\n        text: "Crystal Motivator"\n'


def menu_block(t):
    return '      %s:\n        text: "%s"\n' % (t["key"], t["menu"])


def obj_block(t):
    """All stages in one block: makeshift / base / established plus three
    fourth-tier branches - the same way the vanilla bow holds fire / poison / ice."""
    out = "    %s:\n" % t["key"]
    for stage, name, desc in t["stages"]:
        out += '      %s:\n        name:\n          text: "%s"\n        description:\n          text: "%s"\n' % (
            stage, name, desc)
    return out + "\n"


def read_exact(path: pathlib.Path) -> str:
    # newline="" is required: without it Python's text mode itself turns
    # \r\n into \n on READING, and we would not know the file had CRLF - and then
    # would rewrite all 13800 lines to LF.
    with open(path, "r", encoding="latin-1", newline="") as f:
        return f.read()


def write_exact(path: pathlib.Path, text: str) -> None:
    with open(path, "w", encoding="latin-1", newline="") as f:
        f.write(text)


# A flat block without stages - that is how mod versions before 2.0 inserted it.
# The key is in the file, but makeshift/base/established are not in it, so a
# "key is present" check is not enough: the game would show the raw string again.
FLAT_BLOCK = r'''^[ ]{4}%s:\n[ ]{6}name:\n[ ]{8}text: "[^"]*"\n[ ]{6}description:\n[ ]{8}text: "[^"]*"\n'''


def upgrade_flat_blocks(text, added):
    """Replaces our old single-stage blocks with three-stage ones."""
    for t in TOWERS:
        rx = re.compile(FLAT_BLOCK % re.escape(t["key"]), re.M)
        if rx.search(text):
            text = rx.sub(lambda m: obj_block(t).rstrip("\n") + "\n", text, count=1)
            added.append("%s (object, стадии вместо плоского блока)" % t["key"])
    return text


def replace_block(text, indent, key, new_block):
    """
    Replace OUR block entirely if it is already in the file.

    This used to be "key present -> skip", and it broke on every extension: a
    file patched by the three-stage version did not get the fourth-tier
    branches, and the game showed the raw key
    object.building.supportBeacon.fire.name instead of the name. Checking that
    the key exists is not enough - the content has to be compared, so we always
    overwrite our own block.

    The block boundary is found line by line, not with a regex: the nesting
    inside is arbitrary, and a greedy regular expression ate neighbouring
    buildings.
    """
    lines = text.split("\n")
    head = "%s%s:" % (indent, key)
    for i, line in enumerate(lines):
        if line.rstrip() != head:
            continue
        j = i + 1
        while j < len(lines):
            nxt = lines[j]
            if nxt.strip() == "":
                j += 1
                continue
            # stop as soon as the indent returns to the key level or above
            if len(nxt) - len(nxt.lstrip(" ")) <= len(indent):
                break
            j += 1
        old_block = "\n".join(lines[i:j]) + "\n"
        if old_block == new_block:
            return text, False
        return "\n".join(lines[:i]) + "\n" + new_block + "\n".join(lines[j:]), True
    return text, None


def patch_file(path: pathlib.Path):
    raw = read_exact(path)
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")

    added = []
    text = upgrade_flat_blocks(text, added)
    for anchor, block, indent in ((MENU_ANCHOR, menu_block, "      "),
                                  (OBJ_ANCHOR, obj_block, "    ")):
        for t in TOWERS:
            what = "menu" if indent == "      " else "object"
            text, changed = replace_block(text, indent, t["key"], block(t))
            if changed is True:
                added.append("%s (%s, блок обновлён)" % (t["key"], what))
                continue
            if changed is False:
                continue
            if text.count(anchor) != 1:
                return "ANCHOR NOT FOUND (%dx), skipped: %s" % (
                    text.count(anchor), anchor.splitlines()[0].strip())
            text = text.replace(anchor, block(t) + anchor, 1)
            added.append("%s (%s)" % (t["key"], what))

    if not added:
        return "already complete"

    backup = path.with_suffix(path.suffix + ".tilta-backup")
    if not backup.exists():
        shutil.copy2(path, backup)

    if crlf:
        text = text.replace("\n", "\r\n")
    write_exact(path, text)
    return "added: " + ", ".join(added)


def main():
    if len(sys.argv) < 2:
        print("usage: patch_localization.py <game folder>")
        sys.exit(1)
    game = pathlib.Path(sys.argv[1])
    loc = game / "localization"
    if not loc.is_dir():
        print("no localization folder in %s" % game)
        sys.exit(1)

    touched = 0
    for yml in sorted(loc.glob("*/text.yml")):
        result = patch_file(yml)
        print("  %s/text.yml: %s" % (yml.parent.name, result))
        if result.startswith("added"):
            touched += 1
    print("languages patched: %d" % touched)


if __name__ == "__main__":
    main()
