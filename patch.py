#!/usr/bin/env python3
"""
Applies the Tilta edits to the decompiled vanilla sources.

Idempotent: if the marker is already there, the file is skipped.
Any anchor mismatch -> we fail with an error instead of patching blindly.
"""
import re
import sys
import pathlib

SRC = pathlib.Path(__file__).parent / "src"
MARK = "TILTA-PATCH"


def patch(path: pathlib.Path, edits, need_import=None):
    text = path.read_text(encoding="utf-8")
    if MARK in text:
        print(f"  = {path.name}: уже пропатчен, пропуск")
        return
    if need_import and need_import not in text:
        # insert the import after the last existing import
        lines = text.split("\n")
        last = max(i for i, l in enumerate(lines) if l.startswith("import "))
        lines.insert(last + 1, need_import)
        text = "\n".join(lines)
    for old, new in edits:
        if old not in text:
            sys.exit(f"ОШИБКА: якорь не найден в {path}:\n---\n{old}\n---")
        if text.count(old) != 1:
            sys.exit(f"ОШИБКА: якорь неуникален ({text.count(old)}x) в {path}:\n{old}")
        text = text.replace(old, new, 1)
    path.write_text(text, encoding="utf-8")
    print(f"  + {path.name}: пропатчен ({len(edits)} правок)")


MARK_CFR_VALUES = "TILTA-CFR-FIX"


MONSTER_HP_MARK = "TILTA-PATCH-37"


def patch_monster_health(src_dir: pathlib.Path):
    """
    Monster health multiplier (TILTA-PATCH-37, 2.17.5).

    The game RECOMPUTES a mob's max HP: MobBase.calculateHitPointsMax()
    (hitPointsMax = strength * 3) is called from calculateStats() on every
    stat change — spawn, level, strength. Monsters level up when they
    hit buildings (awardXP), so multiplying HP once at spawn is
    useless: the bonus would be lost at the first level. The method is public and not final,
    so it can be overridden in every monster class, and the multiplier
    survives any recomputation.

    The monster classes are all in rtr/mobs/monsters (22 of them, each sets
    mobGroup = MONSTER). We do not pull MobBase into src: it is 6900 lines, and its
    decompile cannot be checked for equality with vanilla as strictly as these small ones.

    Along the way, a CFR artifact: the classes have no explicit constructor, and the implicit one
    cannot declare SlickException, which the MobBase constructor throws. javac
    fails; we restore the constructor as it is in the bytecode.
    """
    d = src_dir / "rtr/mobs/monsters"
    files = sorted(p for p in d.glob("*.java") if not p.stem.endswith("Flags"))
    if len(files) < 20:
        sys.exit(f"ОШИБКА: классов монстров в {d} всего {len(files)} — разбор сломан")
    changed = 0
    for p in files:
        name = p.stem
        text = p.read_text(encoding="utf-8")
        orig = text
        head = f"public class {name}\nextends MobBase {{\n"
        if head not in text:
            sys.exit(f"ОШИБКА: {p.name}: не нашёл объявление класса — CFR вывел иначе")
        if f"public {name}()" not in text:
            text = text.replace(head, head
                + f"    public {name}() throws SlickException {{ // TILTA-CFR-FIX-CTOR: as in the bytecode\n"
                + "    }\n\n", 1)
        if MONSTER_HP_MARK not in text:
            end = text.rstrip().rfind("}")
            text = (text[:end]
                + "\n    @Override\n"
                + "    public void calculateHitPointsMax() {\n"
                + "        super.calculateHitPointsMax();\n"
                + f"        this.hitPointsMax = rtr.tilta.TiltaMonsters.hitPointsMax(this, this.hitPointsMax); // {MONSTER_HP_MARK}: health multiplier\n"
                + "    }\n"
                + text[end:])
        if "import org.newdawn.slick.SlickException;" not in text:
            text = text.replace("import rtr.mobs.MobBase;", "import org.newdawn.slick.SlickException;\nimport rtr.mobs.MobBase;", 1)
        if text != orig:
            p.write_text(text, encoding="utf-8")
            changed += 1
    print(f"  + monsters: {changed} из {len(files)} классов" if changed
          else f"  = monsters: {MONSTER_HP_MARK[:28]}... уже есть, пропуск")



def patch_data_module_values(path: pathlib.Path):
    """Fix of a CFR artifact in DataModule: one Object variable for seven maps.

    CFR merged seven arrays of different types into one local `Object values;` and then
    indexes it as an array — such code does not compile at all. The type
    is restored from the actual getter.

    A separate function rather than a list of anchors, for the same reason as the
    profiler: the edit is mechanical and must be COUNTED. Earlier this fix
    lived only as a manual edit right in src, i.e. patch.py lied that it
    reproduces src completely.
    """
    text = path.read_text(encoding="utf-8")
    if MARK_CFR_VALUES in text:
        print(f"  = {path.name}: {MARK_CFR_VALUES} уже есть, пропуск")
        return
    types = {
        "getEssenceBuildupMap()": "int[][]",
        "getLightValueMap()": "int[][]",
        "getPathMap()": "byte[][]",
        "getTrafficAmount()": "int[][]",
        "getRoadDurability()": "int[][]",
        "getRangeMap(": "int[][]",
        "getThreatMap()": "byte[][]",
    }
    lines = text.split("\n")
    out, decls = [], 0
    for line in lines:
        if line.strip() == "Object values;":
            indent = line[: len(line) - len(line.lstrip())]
            out.append(f"{indent}// {MARK_CFR_VALUES}: CFR merged seven maps of different types into one")
            out.append(f"{indent}// Object variable; the type is restored from the getter, the declaration")
            out.append(f"{indent}// moved into each block separately.")
            continue
        m = re.match(r"^(\s*)values = this\.(.+);$", line)
        if m:
            t = next((v for k, v in types.items() if k in m.group(2)), None)
            if t is None:
                sys.exit(f"ОШИБКА: незнакомая карта в {path}: {m.group(2)[:60]}")
            out.append(f"{m.group(1)}{t} values = this.{m.group(2)};")
            decls += 1
            continue
        out.append(line)
    if decls != len(types):
        sys.exit(f"ОШИБКА: в {path} нашлось {decls} присваиваний values, ждали {len(types)}")
    path.write_text("\n".join(out), encoding="utf-8")
    print(f"  + {path.name}: тип восстановлен у {decls} карт")


def patch_cfr_void_fixes(src_dir: pathlib.Path):
    """
    Fixes of CFR artifacts without which a fresh decompile does not compile (2.14.3).

    They lived only in src/ as manual edits marked "DECOMPILATION FIX" and did not get
    into the patcher — exactly like the DataModule fix earlier. On the patched src this is not
    visible; on a fresh CFR javac failed with «illegal start of expression» on
    `void var...` declarations, which CFR writes when it loses a variable's type.

    Each replacement fires ONLY if the broken text is in the file: on an already
    fixed src the function does nothing, and that is the idempotency.
    """
    # --- ObjectModule.sortPriorityList: one counter split into `void var2_6;`
    #     and a dead `int n`. Restore a single int n.
    om = src_dir / "rtr/objects/ObjectModule.java"
    text = om.read_text(encoding="utf-8")
    if "void var2_6;" in text:
        start = text.index("    private void sortPriorityList() {")
        end = text.index("\n    }\n", start)
        body = text[start:end]
        body = body.replace(
            "        void var2_6;\n",
            "        // Restored by hand after decompilation: CFR split one counter\n"
            "        // of a reverse loop in two (`void n;` plus `int n`) and left\n"
            "        // a declaration of type void, which javac rejects.\n", 1)
        body = body.replace("(int)var2_6", "n").replace("var2_6", "n")
        text = text[:start] + body + text[end:]
        text = text.replace("    /*\n     * WARNING - void declaration\n     */\n"
                            "    private void sortPriorityList() {",
                            "    private void sortPriorityList() {", 1)
        if "var2_6" in text:
            sys.exit("ОШИБКА: ObjectModule — починка void var2_6 не дочистила файл")
        om.write_text(text, encoding="utf-8")
        print("  + ObjectModule.java: починен void-счётчик CFR")

    ob = src_dir / "rtr/objects/ObjectBase.java"
    text = ob.read_text(encoding="utf-8")
    fixes = [
        # counters of two combobulator effect loops
        ("                void var11_27;\n"
         "                void var11_25;\n"
         "                boolean bl = false;\n",
         "                // DECOMPILATION FIX: CFR lost the loop counter types (was \"void var11_25;\"\n"
         "                // and separate \"boolean bl = false;\"), restored from the increments below.\n"
         "                int var11_25 = 0;\n"
         "                int var11_27 = 0;\n"),
        ("                boolean bl2 = false;\n"
         "                while (var11_27 < 100) {",
         "                while (var11_27 < 100) {"),
        # array of building requirements
        ("                Object object = a;\n",
         "                // DECOMPILATION FIX: CFR lost the concrete type, leaving a raw Object\n"
         "                MapTilesLoader.TileSet[] object = a;\n"),
        # raw list of gold sacks
        ("        ArrayList searchCoins = new ArrayList();\n",
         "        // DECOMPILATION FIX: CFR lost the concrete type, leaving a raw ArrayList\n"
         "        ArrayList<ResourceBase> searchCoins = new ArrayList<ResourceBase>();\n"),
    ]
    changed = 0
    for old, new in fixes:
        if old in text:
            if text.count(old) != 1:
                sys.exit(f"ОШИБКА: ObjectBase — артефакт CFR неуникален:\n{old}")
            text = text.replace(old, new, 1)
            changed += 1
    if re.search(r"^\s*void var\w+;", text, re.M):
        sys.exit("ОШИБКА: ObjectBase — остались объявления void от CFR, javac их не примет")
    if changed:
        ob.write_text(text, encoding="utf-8")
        print(f"  + ObjectBase.java: починено артефактов CFR: {changed}")

    # --- Raw Enum[]: CFR declares one enumArray for all enums in
    #     a method and reads from it without a cast. Add a cast to the left-hand type,
    #     the same way it was done by hand in src (ObjectBase, MobModule,
    #     TowerHeadFlagFactory, ParticleModule, PlayState).
    enum_read = re.compile(r"^(\s*)([\w.]+) (\w+) = (enumArray\d*)\[(\w+)\];", re.M)
    for f in sorted(src_dir.rglob("*.java")):
        text = f.read_text(encoding="utf-8")
        if "Enum[] enumArray" not in text:
            continue
        # Cast only reads from arrays declared as a RAW Enum[]: for
        # typed ones (TileSet[] enumArray) the cast is redundant, and there is no
        # reason to touch them.
        raw = set(re.findall(r"\bEnum\[\] (enumArray\d*) =", text))
        def _cast(m):
            if m.group(4) not in raw or m.group(2) == "Enum":
                return m.group(0)
            return f"{m.group(1)}{m.group(2)} {m.group(3)} = ({m.group(2)}){m.group(4)}[{m.group(5)}];"
        new_text = enum_read.sub(_cast, text)
        n = 0 if new_text == text else sum(1 for a, b in zip(text.split("\n"), new_text.split("\n")) if a != b)
        if n:
            f.write_text(new_text, encoding="utf-8")
            print(f"  + {f.name}: приведение сырого Enum[] CFR ({n})")

    # --- Ternary of int literals into byte[][]: without a cast javac treats it as
    #     int («possible lossy conversion»). Exactly one place: MapTilesLoader.
    mtl = src_dir / "rtr/map/MapTilesLoader.java"
    text = mtl.read_text(encoding="utf-8")
    bad = re.search(r"^(\s*)tileOut\[w\]\[h\] = (colorCheck\.equals.*);$", text, re.M)
    if bad:
        text = text[:bad.start()] + f"{bad.group(1)}tileOut[w][h] = (byte)({bad.group(2)});" + text[bad.end():]
        mtl.write_text(text, encoding="utf-8")
        print("  + MapTilesLoader.java: приведение тернарника к byte (артефакт CFR)")


def patch_extra(path: pathlib.Path, edits, mark: str, need_import=None):
    """Like patch(), but checks ITS OWN marker: the file could have been patched by another edit."""
    text = path.read_text(encoding="utf-8")
    if mark in text:
        # The marker is found, but is it THIS patch? Our marker is shared per
        # version, not per edit, so it may be in the file for a completely
        # different reason: a comment, a neighbouring patch, a manual note.
        #
        # That is exactly what happened: in DataModule.java I left a comment about the fix
        # of a CFR artifact with the word TILTA-PATCH-22, and the placement radius patch
        # was silently skipped. The build passed, the tests passed, and the player
        # again would not have seen the circle. A skip must be confirmed by the inserted
        # text, otherwise it is a marker collision and an error.
        #
        # We cannot compare the whole new text: later patches edit already inserted
        # text (the tower target replacement rewrites 37 places, including inside our
        # insertions), and then new would not be found verbatim in a correctly patched file.
        #
        # So I look for a signature: the line FROM THE INSERTION that carries the marker. It
        # is unique to this edit, because it is the edit's own comment, and
        # other patches have no reason to rewrite it.
        sig = None
        for _, new_text in edits:
            for ln in new_text.split("\n"):
                if mark in ln:
                    sig = ln.strip()
                    break
            if sig:
                break
        if sig is None:
            sys.exit(f"ОШИБКА: у правки в {path} маркер {mark} не попал во вставку — "
                     "следующая сборка вставит её заново")
        if sig in text:
            print(f"  = {path.name}: {mark[:28]}... уже есть, пропуск")
            return
        sys.exit(
            f"ОШИБКА: в {path} маркер {mark} есть, а подписи правки нет:\n"
            f"  {sig[:100]}\n"
            "Столкновение маркеров: патч был бы молча пропущен. Дай правке свой маркер")
    if need_import and need_import not in text:
        lines = text.split("\n")
        last = max(i for i, l in enumerate(lines) if l.startswith("import "))
        lines.insert(last + 1, need_import)
        text = "\n".join(lines)
    for old, new in edits:
        if old not in text:
            sys.exit(f"ОШИБКА: якорь не найден в {path}:\n{old[:120]}")
        if text.count(old) != 1:
            sys.exit(f"ОШИБКА: якорь неуникален ({text.count(old)}x) в {path}")
        text = text.replace(old, new, 1)
    # The marker MUST end up in the file after the insertion, otherwise the next build
    # will not see the edit and will insert it again. That is exactly how PlayState.java
    # accumulated sixteen copies of the G button handler: the anchor stayed in
    # the text after the replacement, and the insertion had no marker. A click cycled the mode
    # sixteen times on a ladder of four values: 16 % 4 = 0, and the button
    # looked dead. The check catches this whole class of errors right
    # at the first build, not ten releases later.
    if mark not in text:
        sys.exit(f"ОШИБКА: в {path} нет маркера {mark!r} после вставки — "
                 "добавь его в текст правки, иначе патч будет дублироваться")
    path.write_text(text, encoding="utf-8")
    print(f"  + {path.name}: {len(edits)} правок ({mark[:28]}...)")


# ---------------------------------------------------------------- TowerHeadFlags
# Range and attack speed. We patch ONLY the base class getters,
# so all 12 tower types pick up the edit with no changes in subclasses.
# The filter targetMobGroups.contains(MONSTER) separates the player towers from
# corrupted towers (those target VILLAGER) - we do not buff the enemy.
tower_head_flags = [
    (
        """    public int getDistance() {
        return this.distance;
    }""",
        """    public int getDistance() {
        // TILTA-PATCH: firing radius of the player towers
        if (this.targetMobGroups != null && this.targetMobGroups.contains(MobBase.MobGroup.MONSTER)) {
            return Tilta.scaleUp(this.distance, Tilta.towerRangeMultiplier());
        }

        return this.distance;
    }""",
    ),
    (
        """    public int getReloadRate() {
        return this.reloadRate;
    }""",
        """    public int getReloadRate() {
        // TILTA-PATCH: reload of the player towers
        if (this.targetMobGroups != null && this.targetMobGroups.contains(MobBase.MobGroup.MONSTER)) {
            return Tilta.scaleCycleReload(this.reloadRate, this.fireRate, Tilta.towerAttackSpeedMultiplier());
        }

        return this.reloadRate;
    }""",
    ),
    (
        """    public int getFireRate() {
        return this.fireRate;
    }""",
        """    public int getFireRate() {
        // TILTA-PATCH: delay between shots of the player towers
        if (this.targetMobGroups != null && this.targetMobGroups.contains(MobBase.MobGroup.MONSTER)) {
            return Tilta.scaleCycleFire(this.reloadRate, this.fireRate, Tilta.towerAttackSpeedMultiplier());
        }

        return this.fireRate;
    }""",
    ),
    (
        # Vanilla reads FIELDS, not getters, so without this edit the full reload
        # cycle is not sped up. This is exactly where the other mod on Nexus falls short.
        """    public int getFullReloadRate() {
        return this.fireRate + this.reloadRate;
    }""",
        """    public int getFullReloadRate() {
        // TILTA-PATCH: was this.fireRate + this.reloadRate (reading fields, bypassing getters)
        return this.getFireRate() + this.getReloadRate();
    }""",
    ),
]

# ---------------------------------------------------------------- MissileBase
# Damage lives not in the tower but in the missile: EnumMap damageTypesMin/Max.
# The hook point is setFiringObject, because only there is it known
# that the shot came from a player building.
# MissileFactory.getNewInstance() does Class.forName().newInstance(),
# so there is no pooling and no compounding can happen. The tiltaDamageApplied flag
# is insurance in case a pool appears in a future version of the game.
# CFR writes nested types in full (MobBase.DamageCause), while the mod insertions
# call them by short name, with the same imports Fernflower had.
missile_base = [
    (
        """import rtr.mobs.MobModule;
""",
        """import rtr.mobs.MobModule;
import rtr.mobs.MobBase.DamageCause;
import rtr.mobs.MobBase.DamageType;
import rtr.mobs.MobBase.MobGroup;
""",
    ),
    (
        """    public void setFiringObject(ObjectBase o) {
        this.firingObject = o;
    }""",
        """    public void setFiringObject(ObjectBase o) {
        this.firingObject = o;
        this.applyTiltaTowerDamage();
    }

    // TILTA-PATCH: damage multiplier of the player towers
    private void applyTiltaTowerDamage() {
        try {
            if (this.tiltaDamageApplied) {
                return;
            }

            if (this.damageCause != DamageCause.TOWER) {
                return;
            }

            if (this.firingObject == null || this.firingObject.getObjectFlags().getMobGroup() != MobGroup.VILLAGER) {
                return;
            }

            this.tiltaDamageApplied = true;
            float m = Tilta.towerDamageMultiplier();
            if (m == 1.0F) {
                return;
            }

            for (DamageType t : this.damageTypesMin.keySet()) {
                Integer v = this.damageTypesMin.get(t);
                this.damageTypesMin.put(t, Tilta.scaleUp(v == null ? 1 : v.intValue(), m));
            }

            for (DamageType t : this.damageTypesMax.keySet()) {
                Integer v = this.damageTypesMax.get(t);
                this.damageTypesMax.put(t, Tilta.scaleUp(v == null ? 1 : v.intValue(), m));
            }
        } catch (Throwable var5) {
            // the mod has no right to crash the game
        }
    }""",
    ),
    (
        """    public void loadMissile(int id, YMLDataMap dataMap) {""",
        """    public void loadMissile(int id, YMLDataMap dataMap) {
        // TILTA-PATCH: missile damage from the save is already multiplied, do not apply it twice
        this.tiltaDamageApplied = true;""",
    ),
]


# ---------------------------------------------------------------- UI: tower description panel
# The panels get the missile via MissileFactory.getMissileInstance(), a template
# on which setFiringObject was never called, so the combat damage multiplier
# is not applied to it and the vanilla UI would show wrong numbers.
# Range and reload time need no edit: they are read via
# getDistance() / getFullReloadRate(), and those are already patched.
right_object_description_panel = [
    (
        """                    Text.setVariableText("damageMinimum", towerMissle.getDamageTypesMin().get((Object)d));
                    Text.setVariableText("damageMaximum", towerMissle.getDamageTypesMax().get((Object)d));""",
        """                    // TILTA-PATCH: show damage with the multiplier applied
                    Text.setVariableText("damageMinimum", Tilta.displayDamage(towerMissle.getDamageTypesMin().get(d)));
                    Text.setVariableText("damageMaximum", Tilta.displayDamage(towerMissle.getDamageTypesMax().get(d)));""",
    ),
    (
        """                        Text.setVariableText("damageMinimum", towerSubMissile.getDamageTypesMin().get((Object)d));
                        Text.setVariableText("damageMaximum", towerSubMissile.getDamageTypesMax().get((Object)d));""",
        """                        // TILTA-PATCH: same for the alternate missile
                        Text.setVariableText("damageMinimum", Tilta.displayDamage(towerSubMissile.getDamageTypesMin().get(d)));
                        Text.setVariableText("damageMaximum", Tilta.displayDamage(towerSubMissile.getDamageTypesMax().get(d)));""",
    ),
    (
        # Insert the modifiers line right after "Firing range".
        """            this.font.drawString(this.x + alignX + 40, this.y + alignY - 1, Text.getText("playRightObjectDescriptionPanel.firingRange"), Text.FontType.BODY, 1);
            alignY += 24;""",
        """            this.font.drawString(this.x + alignX + 40, this.y + alignY - 1, Text.getText("playRightObjectDescriptionPanel.firingRange"), Text.FontType.BODY, 1);
            // TILTA-PATCH: line of active modifiers, hidden on vanilla values
            String tiltaModifiers = Tilta.modifierLine();
            if (tiltaModifiers != null) {
                alignY += 16;
                this.font.drawString(this.x + alignX + 40, this.y + alignY - 1, tiltaModifiers, Text.FontType.BODY, 1);
            }
            alignY += 24;""",
    ),
]

# ---------------------------------------------------------------- UI: selected object panel
# Here damage is built by concatenation right inside drawString, so we wrap the values.
# This panel has no range or reload, so the modifiers line is not added here.
selected_object_panel = [
    # The insertions below assume imports of nested types, as Fernflower placed them;
    # CFR writes these types through the outer class and adds no such imports.
    (
        """import rtr.system.ScaleControl;
""",
        """import rtr.system.ScaleControl;
import rtr.font.Text.FontType;
import rtr.gui.buttons.GUIToolTipOverlay.ToolTipPosition;
import rtr.mobs.MobBase.MobGroup;
import rtr.objects.towerhead.TowerBase.TowerType;
""",
    ),
    (
        """                            this.font.drawString(this.x + 315, this.y + row3ListY + 31, "$GRE1" + d.getText() + " $RED0(" + towerMissle.getDamageTypesMin().get((Object)d) + "-" + towerMissle.getDamageTypesMax().get((Object)d) + ")", Text.FontType.BODY, 1);""",
        """                            this.font.drawString(this.x + 315, this.y + row3ListY + 31, "$GRE1"
                                + d.getText()
                                + " $RED0("
                                + Tilta.displayDamage(towerMissle.getDamageTypesMin().get(d)) // TILTA-PATCH
                                + "-"
                                + Tilta.displayDamage(towerMissle.getDamageTypesMax().get(d))
                                + ")", Text.FontType.BODY, 1);""",
    ),
    (
        """                                this.font.drawString(this.x + 315, this.y + row3ListY + 31, "$GRE1" + d.getText() + " $RED0(" + towerSubMissile.getDamageTypesMin().get((Object)d) + "-" + towerSubMissile.getDamageTypesMax().get((Object)d) + ")", Text.FontType.BODY, 1);""",
        """                                this.font.drawString(this.x + 315, this.y + row3ListY + 31, "$GRE1"
                                    + d.getText()
                                    + " $RED0("
                                    + Tilta.displayDamage(towerSubMissile.getDamageTypesMin().get(d)) // TILTA-PATCH
                                    + "-"
                                    + Tilta.displayDamage(towerSubMissile.getDamageTypesMax().get(d))
                                    + ")", Text.FontType.BODY, 1);""",
    ),
]


def add_aura_field(path: pathlib.Path):
    """Tick counter for the aura. Separate, so as not to depend on the order of edits."""
    text = path.read_text(encoding="utf-8")
    # Check the DECLARATION, not the name: the update() edit inserts a reference to
    # this.tiltaAuraCarry before this function is called, and the check by name
    # on a fresh decompile always considered the field «already there», so javac failed with
    # «cannot find symbol». On the patched src this is invisible: the field is already there.
    if "Tilta.AuraCarry tiltaAuraCarry" in text:
        return
    anchor = "    public void update() throws SlickException {"
    field = "    private final Tilta.AuraCarry tiltaAuraCarry = new Tilta.AuraCarry(); // fractional part of the extra aura ticks\n\n"
    if anchor not in text:
        sys.exit("ОШИБКА: не нашёл куда вставить tiltaAuraCarry")
    text = text.replace(anchor, field + anchor, 1)
    path.write_text(text, encoding="utf-8")


def add_field(path: pathlib.Path):
    """Idempotency flag field. Separate, so as not to depend on the order of edits."""
    text = path.read_text(encoding="utf-8")
    if "tiltaDamageApplied" in text and "private boolean tiltaDamageApplied" in text:
        return
    anchor = "    public void setFiringObject(ObjectBase o) {"
    field = "    private boolean tiltaDamageApplied = false;\n\n"
    if anchor not in text:
        sys.exit("ОШИБКА: не нашёл куда вставить поле tiltaDamageApplied")
    text = text.replace(anchor, field + anchor, 1)
    path.write_text(text, encoding="utf-8")


# ================================================================ NEW TOWER: Support Beacon
# Registration of the new object type and tower. All six points below were verified
# experimentally: the corresponding vanilla classes rebuild from the
# decompile with zero errors (see src-tower/ and the DECOMPILATION FIX comments).
#
# TowerSpriteLoader is NOT patched: vanilla MOTIVATOR is not registered there either,
# createNewTowerSprite() returns null, and the tower lives normally without a rotating head.

# rangePosition 93: vanilla objects occupy 0..92, no collisions.
map_tiles_loader = [
    (
        """        MUSHROOMS(new Mushrooms(MapTilesLoader.access$1(23, 0)), MUSHROOMS_ACCENT, MUSHROOMS_COLLECTED);""",
        """        MUSHROOMS(new Mushrooms(MapTilesLoader.access$1(23, 0)), MUSHROOMS_ACCENT, MUSHROOMS_COLLECTED),
        // TILTA-PATCH: new object. rangePosition 93 is free (vanilla occupies 0..92).
        SUPPORT_BEACON(new rtr.map.tileSets.objects.SupportBeacon(MapTilesLoader.access$0(93, 0)));""",
    ),
]

tower_base_enum = [
    (
        """    public static enum TowerType {
        ELEMENTAL_BOLT,""",
        """    public static enum TowerType {
        SUPPORT_BEACON, // TILTA-PATCH: beacon tower, boosts neighbouring towers
        ELEMENTAL_BOLT,""",
    ),
]

tower_head_flag_factory = [
    (
        """            this.towerHeadFlags.get((Object)TowerBase.TowerType.STATIC).put((TowerBase.TowerUpgradeStage)subType, new StaticTowerHeadFlags((TowerBase.TowerUpgradeStage)subType));""",
        """            this.towerHeadFlags.get((Object)TowerBase.TowerType.STATIC).put((TowerBase.TowerUpgradeStage)subType, new StaticTowerHeadFlags((TowerBase.TowerUpgradeStage)subType));
            // TILTA-PATCH
            this.towerHeadFlags.get((Object)TowerBase.TowerType.SUPPORT_BEACON).put((TowerBase.TowerUpgradeStage)subType, new SupportBeaconTowerHeadFlags((TowerBase.TowerUpgradeStage)subType));""",
    ),
]

object_flag_factory = [
    (
        """            this.objectFlags.get((Object)MapTilesLoader.TileSet.BOW_TOWER).put((ObjectBase.ObjectSubType)subType, new BowTowerFlags(MapTilesLoader.TileSet.BOW_TOWER, (ObjectBase.ObjectSubType)subType));""",
        """            this.objectFlags.get((Object)MapTilesLoader.TileSet.BOW_TOWER).put((ObjectBase.ObjectSubType)subType, new BowTowerFlags(MapTilesLoader.TileSet.BOW_TOWER, (ObjectBase.ObjectSubType)subType));
            // TILTA-PATCH
            this.objectFlags.get((Object)MapTilesLoader.TileSet.SUPPORT_BEACON).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SupportBeaconFlags(MapTilesLoader.TileSet.SUPPORT_BEACON, (ObjectBase.ObjectSubType)subType));""",
    ),
]

# Two switches: loading from a save and creating a new tower.
object_base_tower = [
    (
        """            this.tower = new TowerCorruptedPoisonPhantomDart(dataMap, this);
        } else {
            System.out.println("ERROR LOADING TOWER TYPE");""",
        """            this.tower = new TowerCorruptedPoisonPhantomDart(dataMap, this);
        } else if (t == TowerBase.TowerType.SUPPORT_BEACON) { // TILTA-PATCH
            this.tower = new rtr.objects.towerhead.TowerSupportBeacon(dataMap, this);
        } else {
            System.out.println("ERROR LOADING TOWER TYPE");""",
    ),
    (
        """            this.tower = new TowerCorruptedPoisonPhantomDart(towerX, towerY, this);
        }
    }""",
        """            this.tower = new TowerCorruptedPoisonPhantomDart(towerX, towerY, this);
        } else if (towerType == TowerBase.TowerType.SUPPORT_BEACON) { // TILTA-PATCH
            this.tower = new rtr.objects.towerhead.TowerSupportBeacon(towerX, towerY, this);
        }
    }""",
    ),
]

# Aura: extra reload ticks for towers under the beacon.
tower_base_aura = [
    (
        """    public void update() throws SlickException {""",
        """    public void update() throws SlickException {
        // TILTA-PATCH: the Support Beacon aura speeds up reload.
        // This cannot be done via towerFlags - it is one shared object per type+stage.
        if (this.tower != null) {
            int tiltaExtra = Tilta.auraExtraTicks(this.tiltaAuraCarry, this.tower.getID());
            if (tiltaExtra > 0) {
                // only to the counter of the running phase: the other one is idle at that time or
                // is reset every tick, and adding to it doubled the speed-up
                if (this.reloaded) {
                    this.fireRateTick += tiltaExtra;
                } else {
                    this.reloadRateTick += tiltaExtra;
                }
            }
        }
""",
    ),
]


# ================================================================ TARGET PRIORITY
# A layer ON TOP of vanilla selection: if a mob of the chosen type is in range - hit it,
# otherwise the stock logic runs (collision and anti-overkill filters, the split into
# high/regular/low by vulnerability to the damage type, the nearest within a group).
# The setting is PER tower, so it lives in TowerBase and is written to the save.

tower_base_targeting = [
    (
        """    public YMLDataMap getRegionalSaveData() {
        TowerUpgradeStage upgradeStage;
        YMLDataMap dataMap = new YMLDataMap();
        dataMap.put("version", Game.getVersion());""",
        """    public YMLDataMap getRegionalSaveData() {
        TowerUpgradeStage upgradeStage;
        YMLDataMap dataMap = new YMLDataMap();
        dataMap.put("version", Game.getVersion());
        // TILTA-PATCH: favourite target of this tower goes into the save
        if (this.tiltaFavourite != null && !rtr.tilta.TiltaTargeting.ANY.equals(this.tiltaFavourite)) {
            dataMap.put("tiltaFavourite", this.tiltaFavourite);
        }""",
    ),
    (
        """    public TowerBase(YMLDataMap dataMap, ObjectBase towerObject) throws SlickException {
        String towerTypeString = dataMap.getOrDefault((Object)"towerType", "null");""",
        """    public TowerBase(YMLDataMap dataMap, ObjectBase towerObject) throws SlickException {
        // TILTA-PATCH: read the favourite target from the save
        this.tiltaFavourite = dataMap.getOrDefault((Object)"tiltaFavourite", rtr.tilta.TiltaTargeting.ANY);
        String towerTypeString = dataMap.getOrDefault((Object)"towerType", "null");""",
    ),
]


def add_targeting_members(path):
    """Field and accessors of the favourite target. Separate, so as not to depend on the order of edits."""
    text = path.read_text(encoding="utf-8")
    if "protected String tiltaFavourite" in text:
        return
    anchor = "    public YMLDataMap getRegionalSaveData() {"
    members = """    protected String tiltaFavourite = rtr.tilta.TiltaTargeting.ANY;

    public String getTiltaFavourite() {
        return this.tiltaFavourite == null ? rtr.tilta.TiltaTargeting.ANY : this.tiltaFavourite;
    }

    public void cycleTiltaFavourite(boolean back) {
        this.tiltaFavourite = rtr.tilta.TiltaTargeting.cycle(this.getTiltaFavourite(), back);
    }

"""
    if anchor not in text:
        sys.exit("ОШИБКА: не нашёл куда вставить поля targeting")
    text = text.replace(anchor, members + anchor, 1)
    path.write_text(text, encoding="utf-8")


# Insertion into findTargetMob of every shooting tower. The anchor is the same in all eight.
TARGETING_ANCHOR = """            ArrayList<MobBase> highPriorityTargets = new ArrayList<MobBase>();"""
TARGETING_INSERT = """            // TILTA-PATCH: priority by the selected mob type, on top of the vanilla selection
            MobBase tiltaPick = rtr.tilta.TiltaTargeting.pickFavourite(
                    mobList, this.tiltaFavourite, this.towerX, this.towerY, this.mob);
            if (tiltaPick != null) {
                this.targetMob = tiltaPick;
                this.updateTargetDirection(this.targetMob.getCenterPixelX(true), this.targetMob.getCenterPixelY(true));
                return;
            }
            ArrayList<MobBase> highPriorityTargets = new ArrayList<MobBase>();"""

SHOOTING_TOWERS = [
    "TowerBow", "TowerBallista", "TowerBullet", "TowerSling",
    "TowerSpray", "TowerPhantomDart", "TowerElementalBolt", "TowerGodBow",
]


# --- the favourite target button in the selected object panel.
# No custom art needed: GUIRoundButton without res/GUI/buttonRound/<text>.png
# falls back to drawing text. We draw it left of the pause button (x+506).
selected_object_panel_targeting = [
    (
        """    private GUIRoundButton pause;""",
        """    private GUIRoundButton tiltaTarget; // TILTA-PATCH
    private GUIRoundButton pause;""",
    ),
    (
        """        this.pause = new GUIRoundButton("pause", "buttonPause", 1);""",
        """        // TILTA-PATCH: favourite target cycling, left click forward, right click back
        this.tiltaTarget = new GUIRoundButton("tiltaTarget", "T", 1);
        this.tiltaTarget.setToolTip("Preferred target", "Left click: next target type. Right click: previous. The tower shoots this type first, otherwise it uses the default logic.", ToolTipPosition.LEFT);
        this.guiButtons.add(this.tiltaTarget);
        this.pause = new GUIRoundButton("pause", "buttonPause", 1);""",
    ),
    (
        """        if (selectedObjectFlags.allowPause()) {
            if (selectedObject.isPaused()) {
                this.resume.render(this.g, this.mouse, this.x + 506, this.y + 10, debug);""",
        """        // TILTA-PATCH: the button exists only on towers that shoot at monsters
        if (selectedObject.getTower() != null
                && selectedObject.getTower().getTowerFlags() != null
                && selectedObject.getTower().getTowerFlags().canTargetMob()) {
            this.tiltaTarget.render(this.g, this.mouse, this.x + 486, this.y + 10, debug);
            this.font.drawString(
                (float)(this.x + 315),
                (float)(this.y + 300),
                "$GRE1Target: $RED0" + rtr.tilta.TiltaTargeting.label(selectedObject.getTower().getTiltaFavourite()),
                FontType.BODY,
                1
            );
        }

        if (selectedObjectFlags.allowPause()) {
            if (selectedObject.isPaused()) {
                this.resume.render(this.g, this.mouse, this.x + 506, this.y + 10, debug);""",
    ),
]

# --- click handler. Vanilla pattern: gui.intersects(panel, "button name").
# rightClick is already passed into the method, we use it for cycling backwards.
play_state_targeting = [
    (
        """    private void controlsMousePressedSelectedObjectPanel(boolean rightClick) throws SlickException {
        ObjectBase selectedBuilding;""",
        """    private void controlsMousePressedSelectedObjectPanel(boolean rightClick) throws SlickException {
        ObjectBase selectedBuilding;
        // TILTA-PATCH: favourite target cycling for the selected tower
        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_SELECTED_OBJECT_PANEL, "tiltaTarget")) {
            ObjectBase tiltaSelected = this.gui.getGUIData().getSelectedObject();
            if (tiltaSelected != null && tiltaSelected.getTower() != null) {
                tiltaSelected.getTower().cycleTiltaFavourite(rightClick);
                sound.playSound(SoundModule.SoundType.BUTTON_CLICK);
            }
        }""",
    ),
]


# --- build button in the menu. The build menu is assembled SEPARATELY from the enum:
# RightPanel holds a GUIPanelButton field for every building and renders them
# in pages (GUIPanelPage). Towers live on RIGHT_DEFENSE_TOWERS_1 and _2;
# the second page had renderBlankPanels(2), i.e. two free slots.
# The label comes from the key already inserted into the magic section.
right_panel_beacon = [
    (
        """    private GUIPanelButton panelBowTower;""",
        """    private GUIPanelButton panelSupportBeacon; // TILTA-PATCH
    private GUIPanelButton panelBowTower;""",
    ),
    (
        """        this.panelBowTower = new GUIPanelButton("panelBowTower", 1, "bowTower", Text.getText("mapEditorPlayRightPanel.button.towers.bowTower"), false);""",
        """        // TILTA-PATCH: beacon build button
        this.panelSupportBeacon = new GUIPanelButton("panelSupportBeacon", 1, "supportBeacon", Text.getText("mapEditorPlayRightPanel.button.magic.supportBeacon"), false);
        this.guiButtons.add(this.panelSupportBeacon);
        this.panelBowTower = new GUIPanelButton("panelBowTower", 1, "bowTower", Text.getText("mapEditorPlayRightPanel.button.towers.bowTower"), false);""",
    ),
    (
        """            yShift += this.panelStaticTower.getHeight();
            yShift = this.renderBlankPanels(2, this.x, this.y, yShift, this.g);""",
        """            // TILTA-PATCH: beacon on the second towers page, there were two free slots
            this.panelSupportBeacon.render(this.g, this.mouse, this.x, this.y + 28 + (yShift += this.panelStaticTower.getHeight()), this.object.objectCount(MapTilesLoader.TileSet.SUPPORT_BEACON, true), false, debug);
            yShift += this.panelSupportBeacon.getHeight();
            yShift = this.renderBlankPanels(1, this.x, this.y, yShift, this.g);""",
    ),
]

play_state_beacon = [
    (
        """        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelBowTower")) {""",
        """        // TILTA-PATCH: beacon placement
        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelSupportBeacon")) {
            this.gui.getGUIData().setPlacementObject(MapTilesLoader.TileSet.SUPPORT_BEACON, ObjectBase.ObjectSubType.CONSTRUCTION, ObjectBase.ObjectSubType.BUILT);
            this.gui.select(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelSupportBeacon");
            sound.playSound(SoundModule.SoundType.BUTTON_CLICK);
        }
        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelBowTower")) {""",
    ),
]


# --- SECOND NEW TOWER: Corpse Reclaimer (rangePosition 94)
map_tiles_loader_reclaimer = [
    (
        """        SUPPORT_BEACON(new rtr.map.tileSets.objects.SupportBeacon(MapTilesLoader.access$0(93, 0)));""",
        """        SUPPORT_BEACON(new rtr.map.tileSets.objects.SupportBeacon(MapTilesLoader.access$0(93, 0))),
        // TILTA-PATCH-2: corpse reclaimer
        CORPSE_RECLAIMER(new rtr.map.tileSets.objects.CorpseReclaimer(MapTilesLoader.access$0(94, 0)));""",
    ),
]

tower_base_enum_reclaimer = [
    (
        """        SUPPORT_BEACON, // TILTA-PATCH: beacon tower, boosts neighbouring towers""",
        """        SUPPORT_BEACON, // TILTA-PATCH: beacon tower, boosts neighbouring towers
        CORPSE_RECLAIMER, // TILTA-PATCH-2: corpse reclaimer""",
    ),
]

tower_head_flag_factory_reclaimer = [
    (
        """            this.towerHeadFlags.get((Object)TowerBase.TowerType.SUPPORT_BEACON).put((TowerBase.TowerUpgradeStage)subType, new SupportBeaconTowerHeadFlags((TowerBase.TowerUpgradeStage)subType));""",
        """            this.towerHeadFlags.get((Object)TowerBase.TowerType.SUPPORT_BEACON).put((TowerBase.TowerUpgradeStage)subType, new SupportBeaconTowerHeadFlags((TowerBase.TowerUpgradeStage)subType));
            // TILTA-PATCH-2
            this.towerHeadFlags.get((Object)TowerBase.TowerType.CORPSE_RECLAIMER).put((TowerBase.TowerUpgradeStage)subType, new CorpseReclaimerTowerHeadFlags((TowerBase.TowerUpgradeStage)subType));""",
    ),
]

object_flag_factory_reclaimer = [
    (
        """            this.objectFlags.get((Object)MapTilesLoader.TileSet.SUPPORT_BEACON).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SupportBeaconFlags(MapTilesLoader.TileSet.SUPPORT_BEACON, (ObjectBase.ObjectSubType)subType));""",
        """            this.objectFlags.get((Object)MapTilesLoader.TileSet.SUPPORT_BEACON).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SupportBeaconFlags(MapTilesLoader.TileSet.SUPPORT_BEACON, (ObjectBase.ObjectSubType)subType));
            // TILTA-PATCH-2
            this.objectFlags.get((Object)MapTilesLoader.TileSet.CORPSE_RECLAIMER).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.CorpseReclaimerFlags(MapTilesLoader.TileSet.CORPSE_RECLAIMER, (ObjectBase.ObjectSubType)subType));""",
    ),
]

object_base_reclaimer = [
    (
        """        } else if (t == TowerBase.TowerType.SUPPORT_BEACON) { // TILTA-PATCH
            this.tower = new rtr.objects.towerhead.TowerSupportBeacon(dataMap, this);""",
        """        } else if (t == TowerBase.TowerType.SUPPORT_BEACON) { // TILTA-PATCH
            this.tower = new rtr.objects.towerhead.TowerSupportBeacon(dataMap, this);
        } else if (t == TowerBase.TowerType.CORPSE_RECLAIMER) { // TILTA-PATCH-2
            this.tower = new rtr.objects.towerhead.TowerCorpseReclaimer(dataMap, this);""",
    ),
    (
        """        } else if (towerType == TowerBase.TowerType.SUPPORT_BEACON) { // TILTA-PATCH
            this.tower = new rtr.objects.towerhead.TowerSupportBeacon(towerX, towerY, this);""",
        """        } else if (towerType == TowerBase.TowerType.SUPPORT_BEACON) { // TILTA-PATCH
            this.tower = new rtr.objects.towerhead.TowerSupportBeacon(towerX, towerY, this);
        } else if (towerType == TowerBase.TowerType.CORPSE_RECLAIMER) { // TILTA-PATCH-2
            this.tower = new rtr.objects.towerhead.TowerCorpseReclaimer(towerX, towerY, this);""",
    ),
]

# In the menu: on the Defence -> Miscellaneous page, which had renderBlankPanels(4).
right_panel_reclaimer = [
    (
        """    private GUIPanelButton panelSupportBeacon; // TILTA-PATCH""",
        """    private GUIPanelButton panelCorpseReclaimer; // TILTA-PATCH-2
    private GUIPanelButton panelSupportBeacon; // TILTA-PATCH""",
    ),
    (
        """        // TILTA-PATCH: beacon build button""",
        """        // TILTA-PATCH-2: corpse reclaimer build button
        this.panelCorpseReclaimer = new GUIPanelButton("panelCorpseReclaimer", 1, "corpseReclaimer", Text.getText("mapEditorPlayRightPanel.button.magic.corpseReclaimer"), false);
        this.guiButtons.add(this.panelCorpseReclaimer);
        // TILTA-PATCH: beacon build button""",
    ),
    (
        """            yShift += this.panelRecombobulatorTower.getHeight();
            yShift = this.renderBlankPanels(4, this.x, this.y, yShift, this.g);""",
        """            // TILTA-PATCH-2: corpse reclaimer on the Miscellaneous page
            this.panelCorpseReclaimer.render(this.g, this.mouse, this.x, this.y + 28 + (yShift += this.panelRecombobulatorTower.getHeight()), this.object.objectCount(MapTilesLoader.TileSet.CORPSE_RECLAIMER, true), false, debug);
            yShift += this.panelCorpseReclaimer.getHeight();
            yShift = this.renderBlankPanels(3, this.x, this.y, yShift, this.g);""",
    ),
]

play_state_reclaimer = [
    (
        """        // TILTA-PATCH: beacon placement""",
        """        // TILTA-PATCH-2: corpse reclaimer placement
        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelCorpseReclaimer")) {
            this.gui.getGUIData().setPlacementObject(MapTilesLoader.TileSet.CORPSE_RECLAIMER, ObjectBase.ObjectSubType.CONSTRUCTION, ObjectBase.ObjectSubType.BUILT);
            this.gui.select(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelCorpseReclaimer");
            sound.playSound(SoundModule.SoundType.BUTTON_CLICK);
        }
        // TILTA-PATCH: beacon placement""",
    ),
]


# --- FIXES FROM SCREENSHOTS (TILTA-PATCH-3)
# 1) The modifiers line and target priority are now in the SELECTED tower panel.
#    Target used to be drawn at (x+315, y+300) while the panel is ~200px tall, so
#    the line went outside it and was invisible. Now we use row3ListY,
#    the same row counter the panel uses to lay out the damage block.
# 2) New towers showed no description on hover: RightObjectDescriptionPanel
#    maps the hovered button name to a TileSet by hand, with a long if/else chain,
#    and our entries were not there.
selected_object_panel_fix = [
    (
        """            this.tiltaTarget.render(this.g, this.mouse, this.x + 486, this.y + 10, debug);
            this.font.drawString(
                (float)(this.x + 315),
                (float)(this.y + 300),
                "$GRE1Target: $RED0" + rtr.tilta.TiltaTargeting.label(selectedObject.getTower().getTiltaFavourite()),
                FontType.BODY,
                1
            );""",
        """            // TILTA-PATCH-3: the label itself moved down, to the damage block
            this.tiltaTarget.render(this.g, this.mouse, this.x + 486, this.y + 10, debug);""",
    ),
    (
        """                boolean hasGeneral = false;
                boolean hasHarvest = false;""",
        """                // TILTA-PATCH-3: mod modifiers and target priority, in the panel row flow
                if (selectedObject.getTower() != null) {
                    String tiltaMods = Tilta.modifierLine();
                    if (tiltaMods != null) {
                        this.font.drawString((float)(this.x + 315), (float)(this.y + row3ListY + 31), tiltaMods, FontType.BODY, 1);
                        row3ListY += 12;
                    }

                    if (selectedObject.getTower().getTowerFlags() != null && selectedObject.getTower().getTowerFlags().canTargetMob()) {
                        rtr.mobs.MobBase tiltaIcon = rtr.tilta.TiltaTargeting.iconMob(selectedObject.getTower().getTiltaFavourite());
                        int tiltaTextX = this.x + 315;
                        if (tiltaIcon != null) {
                            // this is how the game draws mob icons in the statistics panel
                            tiltaIcon.renderSprite(this.g, tiltaTextX, this.y + row3ListY + 26, debug);
                            tiltaTextX += 20;
                        }

                        this.font.drawString(
                            (float)tiltaTextX,
                            (float)(this.y + row3ListY + 31),
                            "$GRE1Target: $RED0" + rtr.tilta.TiltaTargeting.label(selectedObject.getTower().getTiltaFavourite()),
                            FontType.BODY,
                            1
                        );
                        row3ListY += 16;
                    }
                }

                boolean hasGeneral = false;
                boolean hasHarvest = false;""",
    ),
]

right_object_description_fix = [
    (
        """            } else if (intersectingButton.equals("panelBowTower")) {
                this.setHighlightedObject(MapTilesLoader.TileSet.BOW_TOWER);""",
        """            } else if (intersectingButton.equals("panelSupportBeacon")) { // TILTA-PATCH-3
                this.setHighlightedObject(MapTilesLoader.TileSet.SUPPORT_BEACON);
            } else if (intersectingButton.equals("panelCorpseReclaimer")) { // TILTA-PATCH-3
                this.setHighlightedObject(MapTilesLoader.TileSet.CORPSE_RECLAIMER);
            } else if (intersectingButton.equals("panelBowTower")) {
                this.setHighlightedObject(MapTilesLoader.TileSet.BOW_TOWER);""",
    ),
]


# --- TOOLTIP ABOVE THE CURSOR (TILTA-PATCH-4)
# On the T button the tooltip covered the Target line, because the game draws every
# tooltip at mouse.getY() + 24, i.e. BELOW the cursor, and the selected object
# panel already sits at the bottom of the screen. The vertical in ToolTipPosition is not configurable:
# the enum has only LEFT and RIGHT.
#
# renderToolTip already has an overload with xOffset/yOffset, we use it,
# computing the frame height by the same logic vanilla uses to pick it.
# Default behaviour does not change: the shift is enabled only by a flag on the button.
tooltip_overlay = [
    (
        """    private int getOffsetX(int drawX, Image frame) {""",
        """    /**
     * Same as renderToolTip, but the tooltip goes ABOVE the cursor: its bottom is 24px
     * above it. Needed for buttons in panels at the bottom edge of the screen, where a normal
     * tooltip would land right on the panel content.
     */
    public void renderToolTipAbove(
        Graphics g, Rectangle mouse, ToolTipPosition toolTipPosition, String title, String description, boolean debug
    ) { // TILTA-PATCH-4
        Image frame = this.tiltaFrame(title, description);
        if (frame == null) {
            this.renderToolTip(g, mouse, toolTipPosition, title, description, debug);
            return;
        }

        int wanted = (int)mouse.getY() - 24 - frame.getHeight();
        if (wanted < 12) {
            wanted = 12; // do not go past the top edge, even if the cursor is at the very top
        }

        // IMPORTANT: renderToolTip first clamps Y from below via getOffsetY, and only
        // then adds yOffset. The selected object panel sits at the bottom of the screen,
        // so the clamp does kick in there. So the offset is computed from the already
        // clamped value, otherwise the tooltip goes higher than needed.
        int base = this.getOffsetY((int)mouse.getY() + 24, frame);
        this.renderToolTip(g, mouse, toolTipPosition, 0, wanted - base, title, description, debug);
    }

    /** The same frame renderToolTip picks for this title/description pair. */
    private Image tiltaFrame(String title, String description) { // TILTA-PATCH-4
        try {
            if (description != null && !description.equals("")) {
                int height = Text.wrapString(description, FontType.BODY, 1, 142).split("~").length
                    * Text.getHeight(description, FontType.BODY, 1);
                return this.toolTipDescriptionFrames[tiltaClampIndex(height / 15 - 1, this.toolTipDescriptionFrames.length)];
            }

            return this.toolTipFrames[tiltaClampIndex(Text.getWidth(title, FontType.BODY, 1) / 10 - 2, this.toolTipFrames.length)];
        } catch (Throwable t) {
            return null; // the mod has no right to crash the game over a tooltip
        }
    }

    private static int tiltaClampIndex(int i, int length) { // TILTA-PATCH-4
        if (i < 0) {
            return 0;
        }

        return i > length - 1 ? length - 1 : i;
    }

    private int getOffsetX(int drawX, Image frame) {""",
    ),
]

gui_button_tooltip = [
    (
        """    protected GUIToolTipOverlay.ToolTipPosition toolTipPosition = GUIToolTipOverlay.ToolTipPosition.RIGHT;""",
        """    protected GUIToolTipOverlay.ToolTipPosition toolTipPosition = GUIToolTipOverlay.ToolTipPosition.RIGHT;
    /** false = vanilla behaviour, tooltip below the cursor. */
    protected boolean tiltaToolTipAbove = false; // TILTA-PATCH-4""",
    ),
    (
        """    public void renderDescriptionToolTip(Rectangle mouse, Graphics g) throws SlickException {
        if (!mouse.intersects(this.intersectBox)) {
            return;
        }
        if (this.toolTip != null) {
            this.toolTip.renderToolTip(g, mouse, this.toolTipPosition, this.toolTipTitle, this.toolTipDescription, false);
        }
    }""",
        """    public void setTiltaToolTipAbove(boolean above) { // TILTA-PATCH-4
        this.tiltaToolTipAbove = above;
    }

    public void renderDescriptionToolTip(Rectangle mouse, Graphics g) throws SlickException {
        if (!mouse.intersects(this.intersectBox)) {
            return;
        }
        if (this.toolTip != null) {
            if (this.tiltaToolTipAbove) { // TILTA-PATCH-4
                this.toolTip.renderToolTipAbove(g, mouse, this.toolTipPosition, this.toolTipTitle, this.toolTipDescription, false);
            } else {
                this.toolTip.renderToolTip(g, mouse, this.toolTipPosition, this.toolTipTitle, this.toolTipDescription, false);
            }
        }
    }""",
    ),
]

# T button: tooltip above the cursor + the mob icon drops into the text strip.
# The mob sprite is 16x16, the visible body sits at offset +1..+13 inside the frame
# (mobBoxGUI.setBounds(x + 4, y + 1, 8, 12)), so a frame at +30 puts the body
# exactly into the text strip, which is drawn at +31.
selected_object_panel_fix2 = [
    (
        """        this.tiltaTarget.setToolTip("Preferred target", "Left click: next target type. Right click: previous. The tower shoots this type first, otherwise it uses the default logic.", ToolTipPosition.LEFT);""",
        """        this.tiltaTarget.setToolTip("Preferred target", "Left click: next target type. Right click: previous. The tower shoots this type first, otherwise it uses the default logic.", ToolTipPosition.LEFT);
        // TILTA-PATCH-4: panel at the screen bottom, tooltip below the cursor covered Target
        this.tiltaTarget.setTiltaToolTipAbove(true);""",
    ),
    (
        """                            tiltaIcon.renderSprite(this.g, tiltaTextX, this.y + row3ListY + 26, debug);""",
        """                            tiltaIcon.renderSprite(this.g, tiltaTextX, this.y + row3ListY + 30, debug); // TILTA-PATCH-4""",
    ),
]


# --- SOUL ANCHOR AND UPGRADE STAGES (TILTA-PATCH-5)
# A third tower plus upgrades for the first two. Registration is the same as before,
# only now each tower has three TileSets: the base one and two upgrades.
# GID is computed as 200000000 + 200000 * rangePosition + 10000 * subPosition,
# i.e. each rangePosition gets 20 subpositions, so the stages fit.
soul_anchor_tilesets = [
    (
        """        // TILTA-PATCH: new object. rangePosition 93 is free (vanilla occupies 0..92).
        SUPPORT_BEACON(new rtr.map.tileSets.objects.SupportBeacon(MapTilesLoader.access$0(93, 0))),
        // TILTA-PATCH-2: corpse reclaimer
        CORPSE_RECLAIMER(new rtr.map.tileSets.objects.CorpseReclaimer(MapTilesLoader.access$0(94, 0)));""",
        """        // TILTA-PATCH: new object. rangePosition 93 is free (vanilla occupies 0..92).
        // TILTA-PATCH-5: all three of our towers got upgrade stages, so
        // each has three entries, the same as vanilla BanishTower and BowTower.
        SUPPORT_BEACON(new rtr.map.tileSets.objects.SupportBeacon(MapTilesLoader.access$0(93, 0), 0)),
        SUPPORT_BEACON_UPGRADE_1(new rtr.map.tileSets.objects.SupportBeacon(MapTilesLoader.access$0(93, 1), 1)),
        SUPPORT_BEACON_UPGRADE_2(new rtr.map.tileSets.objects.SupportBeacon(MapTilesLoader.access$0(93, 2), 2)),
        // TILTA-PATCH-2: corpse reclaimer
        CORPSE_RECLAIMER(new rtr.map.tileSets.objects.CorpseReclaimer(MapTilesLoader.access$0(94, 0), 0)),
        CORPSE_RECLAIMER_UPGRADE_1(new rtr.map.tileSets.objects.CorpseReclaimer(MapTilesLoader.access$0(94, 1), 1)),
        CORPSE_RECLAIMER_UPGRADE_2(new rtr.map.tileSets.objects.CorpseReclaimer(MapTilesLoader.access$0(94, 2), 2)),
        // TILTA-PATCH-5: Soul Anchor, rangePosition 95
        SOUL_ANCHOR(new rtr.map.tileSets.objects.SoulAnchor(MapTilesLoader.access$0(95, 0), 0)),
        SOUL_ANCHOR_UPGRADE_1(new rtr.map.tileSets.objects.SoulAnchor(MapTilesLoader.access$0(95, 1), 1)),
        SOUL_ANCHOR_UPGRADE_2(new rtr.map.tileSets.objects.SoulAnchor(MapTilesLoader.access$0(95, 2), 2));""",
    ),
]

soul_anchor_tower_type = [
    (
        """        CORPSE_RECLAIMER, // TILTA-PATCH-2: corpse reclaimer""",
        """        CORPSE_RECLAIMER, // TILTA-PATCH-2: corpse reclaimer
        SOUL_ANCHOR, // TILTA-PATCH-5: throws the enemy into Cullis Gate""",
    ),
]

soul_anchor_head_flags = [
    (
        """            this.towerHeadFlags.get((Object)TowerBase.TowerType.CORPSE_RECLAIMER).put((TowerBase.TowerUpgradeStage)subType, new CorpseReclaimerTowerHeadFlags((TowerBase.TowerUpgradeStage)subType));""",
        """            this.towerHeadFlags.get((Object)TowerBase.TowerType.CORPSE_RECLAIMER).put((TowerBase.TowerUpgradeStage)subType, new CorpseReclaimerTowerHeadFlags((TowerBase.TowerUpgradeStage)subType));
            // TILTA-PATCH-5
            this.towerHeadFlags.get((Object)TowerBase.TowerType.SOUL_ANCHOR).put((TowerBase.TowerUpgradeStage)subType, new SoulAnchorTowerHeadFlags((TowerBase.TowerUpgradeStage)subType));""",
    ),
]

soul_anchor_object_flags = [
    (
        """            this.objectFlags.get((Object)MapTilesLoader.TileSet.CORPSE_RECLAIMER).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.CorpseReclaimerFlags(MapTilesLoader.TileSet.CORPSE_RECLAIMER, (ObjectBase.ObjectSubType)subType));""",
        """            this.objectFlags.get((Object)MapTilesLoader.TileSet.CORPSE_RECLAIMER).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.CorpseReclaimerFlags(MapTilesLoader.TileSet.CORPSE_RECLAIMER, (ObjectBase.ObjectSubType)subType));
            // TILTA-PATCH-5: upgrade stages of our towers and Soul Anchor
            this.objectFlags.get((Object)MapTilesLoader.TileSet.SUPPORT_BEACON_UPGRADE_1).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SupportBeaconFlags(MapTilesLoader.TileSet.SUPPORT_BEACON_UPGRADE_1, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.SUPPORT_BEACON_UPGRADE_2).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SupportBeaconFlags(MapTilesLoader.TileSet.SUPPORT_BEACON_UPGRADE_2, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.CORPSE_RECLAIMER_UPGRADE_1).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.CorpseReclaimerFlags(MapTilesLoader.TileSet.CORPSE_RECLAIMER_UPGRADE_1, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.CORPSE_RECLAIMER_UPGRADE_2).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.CorpseReclaimerFlags(MapTilesLoader.TileSet.CORPSE_RECLAIMER_UPGRADE_2, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.SOUL_ANCHOR).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SoulAnchorFlags(MapTilesLoader.TileSet.SOUL_ANCHOR, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_1).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SoulAnchorFlags(MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_1, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_2).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SoulAnchorFlags(MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_2, (ObjectBase.ObjectSubType)subType));""",
    ),
]

soul_anchor_object_base = [
    (
        """        } else if (t == TowerBase.TowerType.CORPSE_RECLAIMER) { // TILTA-PATCH-2
            this.tower = new rtr.objects.towerhead.TowerCorpseReclaimer(dataMap, this);""",
        """        } else if (t == TowerBase.TowerType.CORPSE_RECLAIMER) { // TILTA-PATCH-2
            this.tower = new rtr.objects.towerhead.TowerCorpseReclaimer(dataMap, this);
        } else if (t == TowerBase.TowerType.SOUL_ANCHOR) { // TILTA-PATCH-5
            this.tower = new rtr.objects.towerhead.TowerSoulAnchor(dataMap, this);""",
    ),
    (
        """        } else if (towerType == TowerBase.TowerType.CORPSE_RECLAIMER) { // TILTA-PATCH-2
            this.tower = new rtr.objects.towerhead.TowerCorpseReclaimer(towerX, towerY, this);""",
        """        } else if (towerType == TowerBase.TowerType.CORPSE_RECLAIMER) { // TILTA-PATCH-2
            this.tower = new rtr.objects.towerhead.TowerCorpseReclaimer(towerX, towerY, this);
        } else if (towerType == TowerBase.TowerType.SOUL_ANCHOR) { // TILTA-PATCH-5
            this.tower = new rtr.objects.towerhead.TowerSoulAnchor(towerX, towerY, this);""",
    ),
]

soul_anchor_right_panel = [
    (
        """    private GUIPanelButton panelSupportBeacon; // TILTA-PATCH""",
        """    private GUIPanelButton panelSupportBeacon; // TILTA-PATCH
    private GUIPanelButton panelSoulAnchor; // TILTA-PATCH-5""",
    ),
    (
        """        this.panelSupportBeacon = new GUIPanelButton("panelSupportBeacon", 1, "supportBeacon", Text.getText("mapEditorPlayRightPanel.button.magic.supportBeacon"), false);
        this.guiButtons.add(this.panelSupportBeacon);""",
        """        this.panelSupportBeacon = new GUIPanelButton("panelSupportBeacon", 1, "supportBeacon", Text.getText("mapEditorPlayRightPanel.button.magic.supportBeacon"), false);
        this.guiButtons.add(this.panelSupportBeacon);

        // TILTA-PATCH-5: Soul Anchor. The menu is built by hand, buttons are not derived
        // from the enum, so it has to be added both here and in render.
        this.panelSoulAnchor = new GUIPanelButton("panelSoulAnchor", 1, "soulAnchor", Text.getText("mapEditorPlayRightPanel.button.magic.soulAnchor"), false);
        this.guiButtons.add(this.panelSoulAnchor);""",
    ),
    (
        """            this.panelCorpseReclaimer.render(this.g, this.mouse, this.x, this.y + 28 + (yShift += this.panelRecombobulatorTower.getHeight()), this.object.objectCount(MapTilesLoader.TileSet.CORPSE_RECLAIMER, true), false, debug);
            yShift += this.panelCorpseReclaimer.getHeight();
            yShift = this.renderBlankPanels(3, this.x, this.y, yShift, this.g);""",
        """            this.panelCorpseReclaimer.render(this.g, this.mouse, this.x, this.y + 28 + (yShift += this.panelRecombobulatorTower.getHeight()), this.object.objectCount(MapTilesLoader.TileSet.CORPSE_RECLAIMER, true), false, debug);
            yShift += this.panelCorpseReclaimer.getHeight();
            // TILTA-PATCH-5
            this.panelSoulAnchor.render(this.g, this.mouse, this.x, this.y + 28 + yShift, this.object.objectCount(MapTilesLoader.TileSet.SOUL_ANCHOR, true), false, debug);
            yShift += this.panelSoulAnchor.getHeight();
            // the anchor takes an empty cell itself: a page has six of them
            yShift = this.renderBlankPanels(2, this.x, this.y, yShift, this.g);""",
    ),
]

soul_anchor_play_state = [
    (
        """        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelSupportBeacon")) {""",
        """        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelSoulAnchor")) { // TILTA-PATCH-5
            this.gui.getGUIData().setPlacementObject(MapTilesLoader.TileSet.SOUL_ANCHOR, ObjectBase.ObjectSubType.CONSTRUCTION, ObjectBase.ObjectSubType.BUILT);
            this.gui.select(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelSoulAnchor");
            return;
        }

        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelSupportBeacon")) {""",
    ),
]

soul_anchor_description = [
    (
        """            } else if (intersectingButton.equals("panelSupportBeacon")) { // TILTA-PATCH-3
                this.setHighlightedObject(MapTilesLoader.TileSet.SUPPORT_BEACON);""",
        """            } else if (intersectingButton.equals("panelSoulAnchor")) { // TILTA-PATCH-5
                this.setHighlightedObject(MapTilesLoader.TileSet.SOUL_ANCHOR);
            } else if (intersectingButton.equals("panelSupportBeacon")) { // TILTA-PATCH-3
                this.setHighlightedObject(MapTilesLoader.TileSet.SUPPORT_BEACON);""",
    ),
]

# The beacon aura damage multiplier was never applied: applyTiltaTowerDamage
# multiplied only by the global knob, so beacon.aura.damage.multiplier
# was a dead key. Now the aura strength is taken from the registry by firingObject.
missile_aura_fix = [
    (
        """            this.tiltaDamageApplied = true;
            float m = Tilta.towerDamageMultiplier();
            if (m == 1.0F) {
                return;
            }""",
        """            this.tiltaDamageApplied = true;
            // TILTA-PATCH-5: the global knob AND the aura of the beacon covering this tower
            float m = Tilta.towerDamageMultiplier() * Tilta.auraDamageFor(this.firingObject.getID());
            if (m == 1.0F) {
                return;
            }""",
    ),
]


# --- DESCRIPTION HEIGHT IN THE HOVER PANEL (TILTA-PATCH-6)
# The panel reserved exactly 81 pixels for the description regardless of text length,
# so the long Soul Anchor description (eight lines) slid under the
# Construction Requirements header, and the text overlapped.
# We compute the real height of the wrapped text and shift the block by it, but not
# less than the old 81, so the layout of vanilla descriptions does not change at all.
# The vanilla 81 is five lines of 15 px plus 6, so the padding is 6 as well: up to five
# lines the block stays at 81, every further line adds 15. Until 2.20.4 the padding was
# 12, and every five-line vanilla description (80 of them) pushed its panel 6 px down.
description_height = [
    (
        # CFR put the +81 right into the argument of the next drawString; the anchor takes it too.
        """        String buildingDescription = Text.wrapString(this.highlightedObjectFlags.getDescription(), Text.FontType.BODY, 1, 230);
        this.font.drawString(this.x + alignX + 20, this.y + alignY, buildingDescription, Text.FontType.BODY, 1);
        this.font.drawString(this.x + alignX + 24, this.y + (alignY += 81), Text.getText("playRightObjectDescriptionPanel.header.constructionRequirements"), Text.FontType.BODY, 2);""",
        """        String buildingDescription = Text.wrapString(this.highlightedObjectFlags.getDescription(), Text.FontType.BODY, 1, 230);
        this.font.drawString(this.x + alignX + 20, this.y + alignY, buildingDescription, Text.FontType.BODY, 1);
        // TILTA-PATCH-6: was alignY += 81 as a constant. wrapString separates lines
        // with ~, so the line count is computed the same way
        // GUIToolTipOverlay does when picking the tooltip frame.
        // 81 = 5 lines * 15 px + 6, hence + 6: up to five lines the height stays the vanilla 81.
        int tiltaDescriptionHeight = 81;
        try {
            int tiltaLines = buildingDescription.split("~").length;
            int tiltaLineHeight = Text.getHeight(buildingDescription, Text.FontType.BODY, 1);
            int tiltaNeeded = tiltaLines * tiltaLineHeight + 6;
            if (tiltaNeeded > tiltaDescriptionHeight) {
                tiltaDescriptionHeight = tiltaNeeded;
            }
        } catch (Throwable tiltaIgnored) {
            // the mod has no right to crash the game over panel layout
        }
        alignY += tiltaDescriptionHeight;
        this.font.drawString(this.x + alignX + 24, this.y + alignY, Text.getText("playRightObjectDescriptionPanel.header.constructionRequirements"), Text.FontType.BODY, 2);""",
    ),
]


# --- MODIFIERS LINE ONLY WHERE RELEVANT (TILTA-PATCH-7)
# Both panels used to always print all three multipliers. But in the same panel Soul Anchor
# says "Fires: None", while the line promised a damage bonus; for the beacon and
# reclaimer none of the three applies: they have their own range and period keys.
# The applicability conditions here are exactly the same as in the patched getters:
#   damage   -> the tower has a missile;
#   range and rate -> targetMobGroups contains MONSTER.
modifier_line_hover = [
    (
        """            // TILTA-PATCH: line of active modifiers, hidden on vanilla values
            String tiltaModifiers = Tilta.modifierLine();""",
        """            // TILTA-PATCH: line of active modifiers, hidden on vanilla values
            // TILTA-PATCH-7: and show only what applies to this tower
            boolean tiltaHitsMobs = highlightedTowerFlags.getTargetMobGroups() != null
                && highlightedTowerFlags.getTargetMobGroups().contains(rtr.mobs.MobBase.MobGroup.MONSTER);
            String tiltaModifiers = Tilta.modifierLine(
                highlightedTowerFlags.getMissileType() != null, tiltaHitsMobs, tiltaHitsMobs);""",
    ),
]

modifier_line_selected = [
    (
        """                    String tiltaMods = Tilta.modifierLine();""",
        """                    // TILTA-PATCH-7: only the multipliers applicable to this tower
                    rtr.objects.towerhead.towerheadflags.TowerHeadFlags tiltaFlags =
                        selectedObject.getTower().getTowerFlags();
                    boolean tiltaHitsMobs = tiltaFlags != null
                        && tiltaFlags.getTargetMobGroups() != null
                        && tiltaFlags.getTargetMobGroups().contains(MobGroup.MONSTER);
                    String tiltaMods = Tilta.modifierLine(
                        tiltaFlags != null && tiltaFlags.getMissileType() != null, tiltaHitsMobs, tiltaHitsMobs);""",
    ),
]


# --- EXACT CONDITION FOR DAMAGE (TILTA-PATCH-8)
# The check "the tower has a missile" turned out too coarse. Verified against the bytecode
# of all missile classes: four families do not set damageTypesMin at all:
# attractbolt, banishbolt, motivationbolt, recombobulatorbolt. So Attract,
# Banish, Recombobulator and Crystal Motivator have a missile but no damage in it, and
# the line would promise them a damage bonus for nothing.
# Plus corrupted towers: they have a missile with damage, but applyTiltaTowerDamage requires
# firingObject.getObjectFlags().getMobGroup() == VILLAGER, i.e. the mod does not buff them.
# The condition is now exactly the same as in the damage patch itself: a player tower AND a missile
# that really has damage entries.
# (Static Tower does not get here for another reason: its missileType is not set
# at all, so the damage multiplier does not apply to it either.)
damage_applies_hover = [
    (
        """            boolean tiltaHitsMobs = highlightedTowerFlags.getTargetMobGroups() != null
                && highlightedTowerFlags.getTargetMobGroups().contains(rtr.mobs.MobBase.MobGroup.MONSTER);
            String tiltaModifiers = Tilta.modifierLine(
                highlightedTowerFlags.getMissileType() != null, tiltaHitsMobs, tiltaHitsMobs);""",
        """            boolean tiltaHitsMobs = highlightedTowerFlags.getTargetMobGroups() != null
                && highlightedTowerFlags.getTargetMobGroups().contains(rtr.mobs.MobBase.MobGroup.MONSTER);
            // TILTA-PATCH-8: damage is multiplied only for player towers and only if
            // the missile really has damage
            boolean tiltaDamageApplies = towerMissle != null
                && this.highlightedObjectFlags.getMobGroup() == rtr.mobs.MobBase.MobGroup.VILLAGER
                && !towerMissle.getDamageTypesMax().isEmpty();
            String tiltaModifiers = Tilta.modifierLine(tiltaDamageApplies, tiltaHitsMobs, tiltaHitsMobs);""",
    ),
]

damage_applies_selected = [
    (
        """                    String tiltaMods = Tilta.modifierLine(
                        tiltaFlags != null && tiltaFlags.getMissileType() != null, tiltaHitsMobs, tiltaHitsMobs);""",
        """                    // TILTA-PATCH-8: see the comment in RightObjectDescriptionPanel.
                    // The missile is fetched again: towerMissle above is declared in another block.
                    MissileBase tiltaMissile = null;
                    if (tiltaFlags != null && tiltaFlags.getMissileType() != null) {
                        tiltaMissile = this.missile.getMissileFactory().getMissileInstance(tiltaFlags.getMissileType());
                    }

                    boolean tiltaDamageApplies = tiltaMissile != null
                        && selectedObjectFlags.getMobGroup() == MobGroup.VILLAGER
                        && !tiltaMissile.getDamageTypesMax().isEmpty();
                    String tiltaMods = Tilta.modifierLine(tiltaDamageApplies, tiltaHitsMobs, tiltaHitsMobs);""",
    ),
]


# --- STATIC TOWER: DAMAGE BYPASSING THE MISSILE (TILTA-PATCH-9)
# Static has no missileType at all: it calls m.takeDamage(randomInt(10, 50), ...)
# directly, so applyTiltaTowerDamage never touched it and the
# tower.damage.multiplier did not apply to it. Range and rate were scaled though,
# i.e. the tower silently dropped half out of the mod.
#
# The numbers 10 and 50 are hardcoded in the game in three places: in the tower itself and in two
# localization strings ("Damage: $GRE1Electric (10-50)"), which are not computed but written
# as text. So we fix both the damage and both panels, otherwise the number in the UI would lie.
STATIC_MIN = "10"
STATIC_MAX = "50"

static_tower_damage = [
    (
        """                m.takeDamage(Utilities.randomInt(10, 50), (float)this.towerCenterX, (float)this.towerCenterY, this.tower, MobBase.DamageType.MAGIC_ELECTRIC, MobBase.DamageCause.TOWER);""",
        """                m.takeDamage(
                    // TILTA-PATCH-9: Static has no missile, so the damage multiplier
                    // is applied right here, together with the beacon aura, as in
                    // MissileBase.applyTiltaTowerDamage. Only for a player tower.
                    this.tower != null
                            && this.tower.getObjectFlags() != null
                            && this.tower.getObjectFlags().getMobGroup() == rtr.mobs.MobBase.MobGroup.VILLAGER
                        ? rtr.tilta.Tilta.scaleUp(
                            Utilities.randomInt(10, 50),
                            rtr.tilta.Tilta.towerDamageMultiplier() * rtr.tilta.Tilta.auraDamageFor(this.tower.getID())
                        )
                        : Utilities.randomInt(10, 50),
                    (float)this.towerCenterX, (float)this.towerCenterY, this.tower, MobBase.DamageType.MAGIC_ELECTRIC, MobBase.DamageCause.TOWER);""",
    ),
    (
        """        if (this.fireRateTick > this.towerFlags.getFireRate() && (mobList = """,
        """        // TILTA-PATCH-9: the beacon aura speeds up Static too. TowerBase puts the extra aura ticks
        // into reloadRateTick (reloaded is always false for Static), which Static does not count, so
        // the speed-up is taken here, as for the reclaimer and anchor. No beacon, same delay.
        if (this.fireRateTick > rtr.tilta.Tilta.auraScaledDelay(this.tower.getID(), this.towerFlags.getFireRate()) && (mobList = """,
    ),
]

static_damage_text_selected = [
    (
        """                        this.font.drawString(this.x + 315, this.y + (row3ListY += 16) + 31, Text.getText("playSelectedObjectPanel.staticTowerDamageOverrideAmount"), Text.FontType.BODY, 1);""",
        """                        row3ListY += 16;
                        // TILTA-PATCH-9: the vanilla string contains "(10-50)" as text,
                        // it cannot be computed. At multiplier 1.0 we leave it as is,
                        // otherwise we draw our own with the real numbers.
                        String tiltaStaticAmount = Text.getText("playSelectedObjectPanel.staticTowerDamageOverrideAmount");
                        if (Tilta.towerDamageMultiplier() != 1.0F) {
                            tiltaStaticAmount = "$GRE1Electric $RED0("
                                + Tilta.displayDamage(Integer.valueOf(""" + STATIC_MIN + """))
                                + "-"
                                + Tilta.displayDamage(Integer.valueOf(""" + STATIC_MAX + """))
                                + ")";
                        }

                        this.font.drawString(this.x + 315, this.y + row3ListY + 31, tiltaStaticAmount, Text.FontType.BODY, 1);""",
    ),
]

static_damage_text_hover = [
    (
        """                this.font.drawString(this.x + alignX + 40, this.y + alignY, Text.getText("playRightObjectDescriptionPanel.staticTowerDamageOverride"), Text.FontType.BODY, 1);""",
        """                // TILTA-PATCH-9: same as in the selected object panel
                String tiltaStaticLine = Text.getText("playRightObjectDescriptionPanel.staticTowerDamageOverride");
                if (Tilta.towerDamageMultiplier() != 1.0F) {
                    tiltaStaticLine = "Damage: $GRE1Electric $RED0("
                        + Tilta.displayDamage(Integer.valueOf(""" + STATIC_MIN + """))
                        + "-"
                        + Tilta.displayDamage(Integer.valueOf(""" + STATIC_MAX + """))
                        + ")";
                }
                this.font.drawString(this.x + alignX + 40, this.y + alignY, tiltaStaticLine, Text.FontType.BODY, 1);""",
    ),
]

# Modifiers line: Static damage is now really multiplied, so we show DMG.
static_modifier_flag = [
    (
        """            boolean tiltaDamageApplies = towerMissle != null
                && this.highlightedObjectFlags.getMobGroup() == rtr.mobs.MobBase.MobGroup.VILLAGER
                && !towerMissle.getDamageTypesMax().isEmpty();""",
        """            boolean tiltaPlayerTower = this.highlightedObjectFlags.getMobGroup() == rtr.mobs.MobBase.MobGroup.VILLAGER;
            boolean tiltaDamageApplies = tiltaPlayerTower
                && (highlightedTowerFlags.getTowerType() == TowerType.STATIC // TILTA-PATCH-9
                   || (towerMissle != null && !towerMissle.getDamageTypesMax().isEmpty()));""",
    ),
    # CFR writes nested types through the outer class (TowerBase.TowerType) and gives no
    # TowerType import, while the marker line above refers to TowerType by short name.
    (
        """import rtr.objects.towerhead.TowerBase;
""",
        """import rtr.objects.towerhead.TowerBase;
import rtr.objects.towerhead.TowerBase.TowerType;
""",
    ),
]

static_modifier_flag_selected = [
    (
        """                    boolean tiltaDamageApplies = tiltaMissile != null
                        && selectedObjectFlags.getMobGroup() == MobGroup.VILLAGER
                        && !tiltaMissile.getDamageTypesMax().isEmpty();""",
        """                    boolean tiltaPlayerTower = selectedObjectFlags.getMobGroup() == MobGroup.VILLAGER;
                    boolean tiltaDamageApplies = tiltaPlayerTower
                        && (tiltaFlags != null && tiltaFlags.getTowerType() == TowerType.STATIC // TILTA-PATCH-9
                            || (tiltaMissile != null && !tiltaMissile.getDamageTypesMax().isEmpty()));""",
    ),
]


# --- AN UNKNOWN TILE MUST NOT CRASH THE GAME (TILTA-PATCH-10)
# getTileLayer returned this.tileLayer.get(tileID) directly: for an unregistered
# GID that is null, unboxing to byte throws NullPointerException and the game dies.
# That is exactly how the mod crashed the game: a building went into a fill phase that does not exist
# in a single-column sprite sheet, the map recorded GID startGID+500, and that was it.
# The root cause is fixed separately (hasFillArt is no longer set on our towers),
# but this function itself must not crash the game over one unknown tile:
# better to return the object layer and leave a line in the log than crash the session.
tile_layer_guard = [
    (
        """    public byte getTileLayer(int tileID) {
        return this.tileLayer.get(tileID);
    }""",
        """    public byte getTileLayer(int tileID) {
        // TILTA-PATCH-10: an unknown tile no longer crashes the game
        Byte layer = this.tileLayer.get(tileID);
        if (layer == null) {
            if (tiltaUnknownTiles.add(Integer.valueOf(tileID))) {
                System.out.println("[tilta] unknown tile id " + tileID + ", using object layer");
            }

            return (byte)11;
        }

        return layer.byteValue();
    }

    /** So the log is not flooded with the same tile every frame. */
    private final java.util.Set<Integer> tiltaUnknownTiles =
       java.util.Collections.newSetFromMap(new java.util.concurrent.ConcurrentHashMap<Integer, Boolean>());""",
    ),
]


# --- THE MISSILE MUST REACH WHERE THE TOWER AIMS (TILTA-PATCH-11)
#
# Symptom: a ballista with an increased range kept shooting at an enemy building
# and dealt it no damage: the bolt physically did not reach it, the ammo went into
# the void. We multiply the aiming radius (TowerHeadFlags.getDistance), while the flight
# physics stayed vanilla.
#
# How flight works: every tick velMod -= friction, after a tick threshold
# (ballista 150, bow 100, shot and villager bow 50) hard braking kicks in,
# the missile dies when velocity + velMod <= 0. Range = v*T - f*T^2/2.
# Measured from the code: a ballista bolt flies 42.5..52.1 tiles (velocity 6.0 + rnd),
# vanilla ballista range is 32/36/40, a margin of only 1.06..1.3x, so
# any range multiplier above ~1.06 already takes the target past the flight limit.
#
# What does NOT work:
#   - multiplying only velocity: it breaks the lead, which is computed in initMissile
#     from velocity and friction before we intervene;
#   - multiplying only friction: for the ballista the limit is set by the tick threshold, not
#     friction. Measured: friction/1.3 gives only x1.07 range, friction/3 gives x1.21.
#   - clamping getDistance by a range estimate: every family has its own braking
#     thresholds, a conservative estimate puts the ballista below vanilla.
#
# What we do: stretch the OWN time of the missile k times and reduce friction by the
# same factor. Then d'(k*t) = v*k*t - (f/k)*(k*t)^2/2 = k*d(t): the same
# vanilla trajectory, stretched in space exactly k times, with the speed at the
# corresponding point of the path unchanged. Range grows exactly k times for ANY
# missile family: for those held by the tick threshold, for those
# stopped by friction, and for homing bolts (there k stretches
# decayRate). So the vanilla margin "flies farther than it aims" is kept
# at any knob value.
#
# A side effect, accepted deliberately: for bolts and darts the threshold
# "decayRateTick > 20", before which the missile does not collide with a tall
# obstacle (it leaves from inside the tower), is also stretched k times.
missile_reach = [
    (
        """    private boolean tiltaDamageApplied = false;

    public void setFiringObject(ObjectBase o) {
        this.firingObject = o;
        this.applyTiltaTowerDamage();
    }""",
        """    private boolean tiltaDamageApplied = false;
    // TILTA-PATCH-11: state of the flight range stretch
    private boolean tiltaRangeApplied = false;
    private float tiltaTickScale = 1.0F;
    private float tiltaTickAcc = -1.0F;

    public void setFiringObject(ObjectBase o) {
        this.firingObject = o;
        this.applyTiltaTowerDamage();
        this.applyTiltaTowerRange();
    }""",
    ),
    (
        """        } catch (Throwable var5) {
            // the mod has no right to crash the game
        }
    }

    public int getMinDamage() {""",
        """        } catch (Throwable var5) {
            // the mod has no right to crash the game
        }
    }

    // TILTA-PATCH-11: flight range follows the aiming radius.
    // Details and the derivation of the formula are in patch.py, block missile_reach.
    private void applyTiltaTowerRange() {
        try {
            if (this.tiltaRangeApplied) {
                return;
            }

            if (!this.isTiltaTowerShot()) {
                return;
            }

            this.tiltaRangeApplied = true;
            // The beacon aura stretches aiming too, and hence the missile flight.
            // Without this a tower under a beacon would aim farther than it can physically hit,
            // and shoot into the void: exactly the bug for which in 2.1.x
            // missileReachMultiplier appeared.
            float k = Tilta.missileReachMultiplier() * Tilta.auraRangeFor(this.firingObject.getID());
            if (k == 1.0F || k <= 0.0F) {
                return;
            }

            this.friction = this.friction / k;
            this.tiltaTickScale = k;
        } catch (Throwable var2) {
            // the mod has no right to crash the game
        }
    }

    // After loading, the friction in the save is already divided (it is saved as is),
    // so it must not be divided again: we only restore the clock rate.
    private void restoreTiltaTickScale() {
        try {
            if (!this.isTiltaTowerShot()) {
                return;
            }

            this.tiltaTickScale = Tilta.missileReachMultiplier();
        } catch (Throwable var2) {
            // the mod has no right to crash the game
        }
    }

    // Only shots of player towers: we do not multiply the range of the corruption, and for archers
    // and villager catapulteers damageCause == COMBAT.
    private boolean isTiltaTowerShot() {
        return this.damageCause == DamageCause.TOWER
            && this.firingObject != null
            && this.firingObject.getObjectFlags() != null
            && this.firingObject.getObjectFlags().getMobGroup() == MobGroup.VILLAGER;
    }

    // Own clock of the missile: with k > 1 it runs k times slower than the real tick,
    // with k < 1 the same factor faster. All braking thresholds and decayRate
    // are compared exactly against decayRateTick, so they are stretched as well.
    private void tiltaAdvanceTick() {
        float scale = this.tiltaTickScale;
        if (scale == 1.0F || scale <= 0.0F) {
            this.decayRateTick++;
            this.tiltaTickAcc = (float)this.decayRateTick;
            return;
        }

        if (this.tiltaTickAcc < 0.0F) {
            this.tiltaTickAcc = (float)this.decayRateTick;
        }

        this.tiltaTickAcc += 1.0F / scale;
        this.decayRateTick = (int)this.tiltaTickAcc;
    }

    public int getMinDamage() {""",
    ),
    (
        """    public void update() throws SlickException {
        ++this.decayRateTick;""",
        """    public void update() throws SlickException {
        this.tiltaAdvanceTick(); // TILTA-PATCH-11: was this.decayRateTick++;""",
    ),
    (
        """        // TILTA-PATCH: missile damage from the save is already multiplied, do not apply it twice
        this.tiltaDamageApplied = true;""",
        """        // TILTA-PATCH: missile damage from the save is already multiplied, do not apply it twice
        this.tiltaDamageApplied = true;
        // TILTA-PATCH-11: friction in the save is already divided, do not divide again
        this.tiltaRangeApplied = true;""",
    ),
    (
        """        if (this.targetObjectID != -1) {
            this.targetObject = this.object.getObjects().get(this.targetObjectID);
        }
        this.updateMissileAngle(false);""",
        """        if (this.targetObjectID != -1) {
            this.targetObject = this.object.getObjects().get(this.targetObjectID);
        }
        // TILTA-PATCH-11: firingObject appeared only now, restore the clock rate
        this.restoreTiltaTickScale();
        this.updateMissileAngle(false);""",
    ),
]


# --- THE FAVOURITE TARGET SURVIVES A TOWER UPGRADE (TILTA-PATCH-12)
#
# Symptom: the chosen target priority "is not saved".
# Diagnosis: the save is not to blame: the key is in the save file (checked on a real
# survival-46.zip: "tiltaFavourite: SKELETON" inside submap tower of two towers).
# The value was lost earlier: the priority lived in TowerBase, and ObjectBase.initBuilt()
# calls createTower(), which makes a NEW TowerBase with the constructor (x, y, obj,
# stage), with the default ANY. initBuilt() runs on:
#   toggleUpgrade -> initConstruction -> updateConstruction -> initReset+initBuilt
#   updateAbandoned (reclaiming an abandoned building)
# So the priority was reset on a tower upgrade, not on load.
#
# The fix: the source of truth moves to ObjectBase. It survives an upgrade
# (toggleUpgrade changes the flags on the same instance, the object is not recreated) and
# goes into the save under its own key. TowerBase keeps the field as a cache, so that the eight
# Tower*.java subclasses keep reading this.tiltaFavourite without edits,
# and syncs it with the object in both constructors and when cycling.
#
# Old saves still load: if the object has no key, the value is picked up from
# submap tower (where it used to be written) and lifted up.
favourite_object_storage = [
    (
        """    protected void createTower() throws SlickException {
        TowerBase.TowerType towerType = this.objectFlags.getTowerType();""",
        """    // TILTA-PATCH-12: the favourite target is stored here, not in TowerBase.
    // TowerBase is recreated in createTower() on every initBuilt (upgrade,
    // reclaim), so the field in it lived only until the first upgrade.
    protected String tiltaFavourite = rtr.tilta.TiltaTargeting.ANY;

    public String getTiltaFavourite() {
        return this.tiltaFavourite == null ? rtr.tilta.TiltaTargeting.ANY : this.tiltaFavourite;
    }

    public void setTiltaFavourite(String favourite) {
        this.tiltaFavourite = favourite == null ? rtr.tilta.TiltaTargeting.ANY : favourite;
    }

    protected void createTower() throws SlickException {
        TowerBase.TowerType towerType = this.objectFlags.getTowerType();""",
    ),
    (
        """        if (this.tower != null) {
            dataMap.put("tower", this.tower.getRegionalSaveData());
        }""",
        """        if (this.tower != null) {
            dataMap.put("tower", this.tower.getRegionalSaveData());
        }
        // TILTA-PATCH-12: object-level favourite target, survives an upgrade
        if (this.tiltaFavourite != null && !rtr.tilta.TiltaTargeting.ANY.equals(this.tiltaFavourite)) {
            dataMap.put("tiltaFavourite", this.tiltaFavourite);
        }""",
    ),
    (
        """        this.inRange = Boolean.parseBoolean(dataMap.getOrDefault((Object)"inRange", false));
        if (dataMap.containsMap("tower")) {""",
        """        this.inRange = Boolean.parseBoolean(dataMap.getOrDefault((Object)"inRange", false));
        // TILTA-PATCH-12: read BEFORE createTower, so the tower picks up the value,
        // and the old key inside submap tower remains as a fallback
        this.tiltaFavourite = dataMap.getOrDefault((Object)"tiltaFavourite", rtr.tilta.TiltaTargeting.ANY);
        if (dataMap.containsMap("tower")) {""",
    ),
]

favourite_tower_sync = [
    (
        """    public TowerBase(int x, int y, ObjectBase towerObject) throws SlickException {
        this.towerX = x;
        this.towerY = y;
        this.towerCenterX = x * 16 + 8;
        this.towerCenterY = y * 16 + 8;
        this.tower = towerObject;
    }""",
        """    public TowerBase(int x, int y, ObjectBase towerObject) throws SlickException {
        this.towerX = x;
        this.towerY = y;
        this.towerCenterX = x * 16 + 8;
        this.towerCenterY = y * 16 + 8;
        this.tower = towerObject;
        // TILTA-PATCH-12: this very constructor calls createTower() on an upgrade,
        // so the priority must be taken from the object instead of starting with ANY
        if (towerObject != null) {
            this.tiltaFavourite = towerObject.getTiltaFavourite();
        }
    }""",
    ),
    (
        """    public TowerBase(YMLDataMap dataMap, ObjectBase towerObject) throws SlickException {
        // TILTA-PATCH: read the favourite target from the save
        this.tiltaFavourite = dataMap.getOrDefault((Object)"tiltaFavourite", rtr.tilta.TiltaTargeting.ANY);""",
        """    public TowerBase(YMLDataMap dataMap, ObjectBase towerObject) throws SlickException {
        // TILTA-PATCH: read the favourite target from the save
        // TILTA-PATCH-12: first the object value, then the old tower key.
        // Old saves wrote the priority only here, into submap tower.
        this.tiltaFavourite = towerObject == null
                ? rtr.tilta.TiltaTargeting.ANY
                : towerObject.getTiltaFavourite();
        if (rtr.tilta.TiltaTargeting.ANY.equals(this.tiltaFavourite)) {
            this.tiltaFavourite = dataMap.getOrDefault((Object)"tiltaFavourite", rtr.tilta.TiltaTargeting.ANY);
            if (towerObject != null) {
                towerObject.setTiltaFavourite(this.tiltaFavourite);
            }
        }""",
    ),
    (
        """    public void cycleTiltaFavourite(boolean back) {
        this.tiltaFavourite = rtr.tilta.TiltaTargeting.cycle(this.getTiltaFavourite(), back);
    }""",
        """    public void cycleTiltaFavourite(boolean back) {
        this.tiltaFavourite = rtr.tilta.TiltaTargeting.cycle(this.getTiltaFavourite(), back);
        // TILTA-PATCH-12: the object is the source of truth, the tower is just a cache
        if (this.tower != null) {
            this.tower.setTiltaFavourite(this.tiltaFavourite);
        }
    }""",
    ),
]


# --- FOURTH TIER: THREE BRANCHES FOR EACH TOWER (TILTA-PATCH-13)
#
# The vanilla scheme, taken from BowTowerFlags: four tiers, the last one forks
# into three. The engine cannot do more than three branches: ObjectFlags has exactly three fields
# nextUpgradeType/2/3, and SelectedObjectPanel has exactly three pre-created
# instances of SelectedObjectUpgradePanel.
#
# The stages come from the vanilla TowerUpgradeStage (FIRE / ICE / LIGHTNING / POISON):
# they already exist there, and TowerHeadFlagFactory registers all stages for all
# tower types, so the enum needs no patch.
tier4_tilesets = [
    (
        """        SOUL_ANCHOR_UPGRADE_2(new rtr.map.tileSets.objects.SoulAnchor(MapTilesLoader.access$0(95, 2), 2));""",
        """        SOUL_ANCHOR_UPGRADE_2(new rtr.map.tileSets.objects.SoulAnchor(MapTilesLoader.access$0(95, 2), 2)),
        // TILTA-PATCH-13: fourth tier, three branches per tower.
        // Each rangePosition gets 20 subpositions, we take 3..5.
        SUPPORT_BEACON_UPGRADE_3_FIRE(new rtr.map.tileSets.objects.SupportBeacon(MapTilesLoader.access$0(93, 3), 3)),
        SUPPORT_BEACON_UPGRADE_3_ICE(new rtr.map.tileSets.objects.SupportBeacon(MapTilesLoader.access$0(93, 4), 4)),
        SUPPORT_BEACON_UPGRADE_3_LIGHTNING(new rtr.map.tileSets.objects.SupportBeacon(MapTilesLoader.access$0(93, 5), 5)),
        CORPSE_RECLAIMER_UPGRADE_3_FIRE(new rtr.map.tileSets.objects.CorpseReclaimer(MapTilesLoader.access$0(94, 3), 3)),
        CORPSE_RECLAIMER_UPGRADE_3_ICE(new rtr.map.tileSets.objects.CorpseReclaimer(MapTilesLoader.access$0(94, 4), 4)),
        CORPSE_RECLAIMER_UPGRADE_3_POISON(new rtr.map.tileSets.objects.CorpseReclaimer(MapTilesLoader.access$0(94, 5), 5)),
        SOUL_ANCHOR_UPGRADE_3_FIRE(new rtr.map.tileSets.objects.SoulAnchor(MapTilesLoader.access$0(95, 3), 3)),
        SOUL_ANCHOR_UPGRADE_3_ICE(new rtr.map.tileSets.objects.SoulAnchor(MapTilesLoader.access$0(95, 4), 4)),
        SOUL_ANCHOR_UPGRADE_3_LIGHTNING(new rtr.map.tileSets.objects.SoulAnchor(MapTilesLoader.access$0(95, 5), 5));""",
    ),
]

tier4_object_flags = [
    (
        """            this.objectFlags.get((Object)MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_2).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SoulAnchorFlags(MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_2, (ObjectBase.ObjectSubType)subType));""",
        """            this.objectFlags.get((Object)MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_2).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SoulAnchorFlags(MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_2, (ObjectBase.ObjectSubType)subType));
            // TILTA-PATCH-13: nine fourth-tier branches
            this.objectFlags.get((Object)MapTilesLoader.TileSet.SUPPORT_BEACON_UPGRADE_3_FIRE).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SupportBeaconFlags(MapTilesLoader.TileSet.SUPPORT_BEACON_UPGRADE_3_FIRE, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.SUPPORT_BEACON_UPGRADE_3_ICE).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SupportBeaconFlags(MapTilesLoader.TileSet.SUPPORT_BEACON_UPGRADE_3_ICE, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.SUPPORT_BEACON_UPGRADE_3_LIGHTNING).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SupportBeaconFlags(MapTilesLoader.TileSet.SUPPORT_BEACON_UPGRADE_3_LIGHTNING, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.CORPSE_RECLAIMER_UPGRADE_3_FIRE).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.CorpseReclaimerFlags(MapTilesLoader.TileSet.CORPSE_RECLAIMER_UPGRADE_3_FIRE, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.CORPSE_RECLAIMER_UPGRADE_3_ICE).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.CorpseReclaimerFlags(MapTilesLoader.TileSet.CORPSE_RECLAIMER_UPGRADE_3_ICE, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.CORPSE_RECLAIMER_UPGRADE_3_POISON).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.CorpseReclaimerFlags(MapTilesLoader.TileSet.CORPSE_RECLAIMER_UPGRADE_3_POISON, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_3_FIRE).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SoulAnchorFlags(MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_3_FIRE, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_3_ICE).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SoulAnchorFlags(MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_3_ICE, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_3_LIGHTNING).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SoulAnchorFlags(MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_3_LIGHTNING, (ObjectBase.ObjectSubType)subType));""",
    ),
]



# --- CHAOS LIMITS ON SOUL ANCHOR (TILTA-PATCH-14)
#
# The player: «thunderstorms keep coming from the Cullis Gates nonstop». Checked in the code
# (ObjectBase.instability()): the gate has instabilityAmountMax = 8000, decay is exactly
# 1 per tick, and the thresholds are:
#
#   >= 30%  sparks, cosmetic
#   >= 50%  LIGHTNING with a 1/150 chance per tick, i.e. once every 2.5 seconds
#   >= 70%  an extra gate lightning 1/750, one or two strikes
#   >= 80%  1/450        >= 90%  1/350 plus another 1/100
#
# Our cap soulAnchor.maxGateInstabilityPercent was at 70, right in the
# thunderstorm band. The anchor kept feeding the gate up to the cap, the gate stayed there and struck
# lightning roughly every 1.9 seconds forever. The rate of the anchor itself has nothing
# to do with it: one level-5 sacrifice is +1880 instability, i.e. 31 seconds
# of decay, and all that time the anchor is idle.
#
# We fix it in two ways. The default goes below 50% (no storms at all), and the player gets
# a button right in the tower panel: four modes from «quiet» to «wreck everything».
# The value is stored in ObjectBase, so it survives an upgrade and goes into the save.
gate_limit_object_storage = [
    (
        """    public void setTiltaFavourite(String favourite) {
        this.tiltaFavourite = favourite == null ? rtr.tilta.TiltaTargeting.ANY : favourite;
    }""",
        """    public void setTiltaFavourite(String favourite) {
        this.tiltaFavourite = favourite == null ? rtr.tilta.TiltaTargeting.ANY : favourite;
    }

    // TILTA-PATCH-14: how much gate instability this tower is allowed.
    // -1 means «as in the config»; otherwise the percentage set by the player with the button.
    protected int tiltaGateLimit = -1;

    // normalizeGateLimit pulls the saved value onto the current ladder
    // of modes: otherwise an old save keeps a percentage from a previous mod version
    // forever, and the update simply changes nothing for this tower.
    public int getTiltaGateLimit() {
        return this.tiltaGateLimit < 0
                ? rtr.tilta.Tilta.soulAnchorMaxGateInstabilityPercent()
                : rtr.tilta.Tilta.normalizeGateLimit(this.tiltaGateLimit);
    }

    public void cycleTiltaGateLimit(boolean back) {
        this.tiltaGateLimit = rtr.tilta.Tilta.cycleGateLimit(this.getTiltaGateLimit(), back);
    }""",
    ),
    (
        """        // TILTA-PATCH-12: object-level favourite target, survives an upgrade
        if (this.tiltaFavourite != null && !rtr.tilta.TiltaTargeting.ANY.equals(this.tiltaFavourite)) {
            dataMap.put("tiltaFavourite", this.tiltaFavourite);
        }""",
        """        // TILTA-PATCH-12: object-level favourite target, survives an upgrade
        if (this.tiltaFavourite != null && !rtr.tilta.TiltaTargeting.ANY.equals(this.tiltaFavourite)) {
            dataMap.put("tiltaFavourite", this.tiltaFavourite);
        }
        // TILTA-PATCH-14: gate instability cap set by the player
        if (this.tiltaGateLimit >= 0) {
            dataMap.put("tiltaGateLimit", this.tiltaGateLimit);
        }""",
    ),
    (
        """        this.tiltaFavourite = dataMap.getOrDefault((Object)"tiltaFavourite", rtr.tilta.TiltaTargeting.ANY);""",
        """        this.tiltaFavourite = dataMap.getOrDefault((Object)"tiltaFavourite", rtr.tilta.TiltaTargeting.ANY);
        this.tiltaGateLimit = Integer.parseInt(dataMap.getOrDefault((Object)"tiltaGateLimit", -1));""",
    ),
]

gate_limit_button = [
    (
        """        this.tiltaTarget = new GUIRoundButton("tiltaTarget", "T", 1);""",
        """        this.tiltaGate = new GUIRoundButton("tiltaGate", "G", 1);
        this.tiltaGate.setToolTip("Gate load",
                "Left click: next mode. Right click: back. How full a gate may get after a sacrifice. Above half it throws lightning. A higher cap gives a bigger burst, not a faster rate.",
                ToolTipPosition.LEFT);
        this.tiltaGate.setTiltaToolTipAbove(true);
        this.guiButtons.add(this.tiltaGate);
        this.tiltaTarget = new GUIRoundButton("tiltaTarget", "T", 1);""",
    ),
    (
        """    private GUIRoundButton tiltaTarget; // TILTA-PATCH""",
        """    private GUIRoundButton tiltaTarget; // TILTA-PATCH
    private GUIRoundButton tiltaGate; // TILTA-PATCH-14""",
    ),
    (
        """        // TILTA-PATCH: the button exists only on towers that shoot at monsters
        if (selectedObject.getTower() != null
                && selectedObject.getTower().getTowerFlags() != null
                && selectedObject.getTower().getTowerFlags().canTargetMob()) {
            // TILTA-PATCH-3: the label itself moved down, to the damage block
            this.tiltaTarget.render(this.g, this.mouse, this.x + 486, this.y + 10, debug);
        }""",
        """        // TILTA-PATCH: the button exists only on towers that shoot at monsters
        if (selectedObject.getTower() != null
                && selectedObject.getTower().getTowerFlags() != null
                && selectedObject.getTower().getTowerFlags().canTargetMob()) {
            // TILTA-PATCH-3: the label itself moved down, to the damage block
            this.tiltaTarget.render(this.g, this.mouse, this.x + 486, this.y + 10, debug);
        }

        // TILTA-PATCH-14: on Soul Anchor the gate cap button goes there instead
        if (selectedObjectFlags.getTowerType() == TowerType.SOUL_ANCHOR) {
            this.tiltaGate.render(this.g, this.mouse, this.x + 486, this.y + 10, debug);
        }""",
    ),
    (
        """                    if (selectedObject.getTower().getTowerFlags() != null && selectedObject.getTower().getTowerFlags().canTargetMob()) {""",
        """                    // TILTA-PATCH-14: mode and actual gate state on Soul Anchor
                    if (selectedObjectFlags.getTowerType() == TowerType.SOUL_ANCHOR) {
                        this.font.drawString(
                            (float)(this.x + 315),
                            (float)(this.y + row3ListY + 31),
                            "$GRE1Gate load: $RED0" + Tilta.gateLimitLabel(selectedObject.getTiltaGateLimit()),
                            FontType.BODY,
                            1
                        );
                        row3ListY += 12;
                        // The second line is not a repeat of the first: there the mode, here the fact.
                        // Throughput in sacrifices per minute does NOT change with
                        // the mode, and this is visible right away: the gate cools 1 per tick at
                        // any cap. It grows only with the number of gates.
                        if (selectedObject.getTower() instanceof rtr.objects.towerhead.TowerSoulAnchor) {
                            String tiltaGateInfo = ((rtr.objects.towerhead.TowerSoulAnchor)selectedObject.getTower()).tiltaGateStatus();
                            if (tiltaGateInfo != null && tiltaGateInfo.length() > 0) {
                                this.font.drawString(
                                    (float)(this.x + 315),
                                    (float)(this.y + row3ListY + 31),
                                    "$GRE1Gate: $RED0" + tiltaGateInfo,
                                    FontType.BODY,
                                    1
                                );
                                row3ListY += 16;
                            }
                        }
                    }

                    if (selectedObject.getTower().getTowerFlags() != null && selectedObject.getTower().getTowerFlags().canTargetMob()) {""",
    ),
]

gate_limit_playstate = [
    (
        """        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_SELECTED_OBJECT_PANEL, "tiltaTarget")) {""",
        """        // TILTA-PATCH-14: click on the gate cap button.
        // The marker in the inserted text is mandatory, and not for decoration: patch_extra
        // considers the file already patched exactly by the presence of the marker. Without it
        // the anchor (the next line) stays in the file after the insertion, so
        // EVERY build inserted the block again. Sixteen of them piled up, a click
        // cycled the mode sixteen times, and the ladder has four values:
        // 16 % 4 = 0, i.e. the button returned exactly where it was, and
        // looked dead.
        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_SELECTED_OBJECT_PANEL, "tiltaGate")) {
            ObjectBase tiltaGateSelected = this.gui.getGUIData().getSelectedObject();
            if (tiltaGateSelected != null) {
                tiltaGateSelected.cycleTiltaGateLimit(rightClick);
                sound.playSound(SoundModule.SoundType.BUTTON_CLICK);
            }
        }
        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_SELECTED_OBJECT_PANEL, "tiltaTarget")) {""",
    ),
]


# ---------------------------------------------------------------- SpawnModule
# Difficulty of the game itself. Until now the mod did not touch it at all: all knobs made
# the player stronger, and after three towers a run became, in the player's words, "pretty
# easy and chill". The request was to take away about five percent of the ease, but not abruptly.
spawn_pressure = [
    (
        '        double modifiedBaseSpawnRate = (double)this.baseSpawnRate + (double)this.baseSpawnRate * (this.corruption.getCorruptionThreatenedPercentBoost() / 100.0);',
        '        double modifiedBaseSpawnRate = (double)this.baseSpawnRate + (double)this.baseSpawnRate * (this.corruption.getCorruptionThreatenedPercentBoost() / 100.0);\n        // TILTA-PATCH-15: global monster pressure multiplier.\n        //\n        // The only point where the mod touches the difficulty of the game itself, and it was\n        // not chosen at random. This is the FINAL spawn rate per day, before it is split by\n        // time of day, so one multiplier evenly and proportionally moves\n        // dusk, night, eclipse and the half rate of the first day.\n        //\n        // Multiplying earlier is not possible. The rate grows as\n        //   base * (1 + corruptionThreatenedPercentBoost/100) * dayModifier\n        // and the boost itself is QUADRATIC in the gap between the daily budget and\n        // the number of corruption tiles: B = (delta/2000)^2 - 1. A five percent addition to\n        // the budget would give about ten percent more spawn, i.e. the promised\n        // "five" would silently turn into a different number.\n        //\n        // Fractions are not lost: monsterSpawnCountsPerTimeOfDay stores a double, and\n        // monsterSpawningUpdate accumulates the remainder in nextSpawnAmountRemainder,\n        // so +5% is exactly +5% monsters, not "plus zero after rounding".\n        modifiedBaseSpawnRate *= (double) Tilta.monsterPressure();',
    ),
]

# ---------------------------------------------------------------- Summoning House (TILTA-PATCH-16)
# The fourth building of the mod and the first that is NOT a tower: it has no tower head, no TowerType
# and not a single line of per-tick logic. All its mechanics live on the side of
# the ghost, in AIWander, because the lure is a choice of wander target, not
# an action of the building.
soul_lantern_tilesets = [
    (
        """        SOUL_ANCHOR_UPGRADE_3_LIGHTNING(new rtr.map.tileSets.objects.SoulAnchor(MapTilesLoader.access$0(95, 5), 5));""",
        """        SOUL_ANCHOR_UPGRADE_3_LIGHTNING(new rtr.map.tileSets.objects.SoulAnchor(MapTilesLoader.access$0(95, 5), 5)),
        // TILTA-PATCH-16: summoning house, three stages, the lure radius grows
        SOUL_LANTERN(new rtr.map.tileSets.objects.SoulLantern(MapTilesLoader.access$0(96, 0), 0)),
        SOUL_LANTERN_UPGRADE_1(new rtr.map.tileSets.objects.SoulLantern(MapTilesLoader.access$0(96, 1), 1)),
        SOUL_LANTERN_UPGRADE_2(new rtr.map.tileSets.objects.SoulLantern(MapTilesLoader.access$0(96, 2), 2));""",
    ),
]

soul_lantern_object_flags = [
    (
        """            this.objectFlags.get((Object)MapTilesLoader.TileSet.CORPSE_RECLAIMER).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.CorpseReclaimerFlags(MapTilesLoader.TileSet.CORPSE_RECLAIMER, (ObjectBase.ObjectSubType)subType));""",
        """            this.objectFlags.get((Object)MapTilesLoader.TileSet.CORPSE_RECLAIMER).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.CorpseReclaimerFlags(MapTilesLoader.TileSet.CORPSE_RECLAIMER, (ObjectBase.ObjectSubType)subType));
            // TILTA-PATCH-16: summoning house
            this.objectFlags.get((Object)MapTilesLoader.TileSet.SOUL_LANTERN).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.village.SoulLanternFlags(MapTilesLoader.TileSet.SOUL_LANTERN, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.SOUL_LANTERN_UPGRADE_1).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.village.SoulLanternFlags(MapTilesLoader.TileSet.SOUL_LANTERN_UPGRADE_1, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.SOUL_LANTERN_UPGRADE_2).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.village.SoulLanternFlags(MapTilesLoader.TileSet.SOUL_LANTERN_UPGRADE_2, (ObjectBase.ObjectSubType)subType));""",
    ),
]

# A new profession. Deliberately at the end of the enum: the ordinals of existing entries do not
# shift, and a villager stores the profession as a string, so old saves load as before.
soul_warden_job = [
    (
        """        WAY_MAKER(new MobJobWayMaker());""",
        """        WAY_MAKER(new MobJobWayMaker()),
        // TILTA-PATCH-16: summoning house keeper. The workforce panel builds all
        // its arrays from MobJobType.values().length, so it picks up the extra
        // profession by itself, without layout edits.
        TILTA_SOUL_WARDEN(new MobJobSoulWarden());""",
    ),
]

# The lure. One more mode in the same weighted draw the vanilla
# ghost uses to choose where to go: canWanderGhost pulls it to its corpse or its
# vessel with weight 10, canWanderAimlessly anywhere with weight 50. Our mode
# is built exactly the same way and stands BEFORE the vanilla ghost mode: the house beats the corpse.
# The lure is computed EXACTLY ONCE per wander decision, before the loop.
#
# The first version put the call inside while (selectingBehavior), and that turned out
# an expensive mistake, found by measurements on the player's save: the Mob section cost 30 ms per
# frame with a max of 610 ms, and the max was almost the same in EVERY
# five-second window, i.e. regular, not random.
#
# The cause: while (selectingBehavior) is a RETRY loop. Every iteration
# rolls a die for each wander mode and, if none fired, goes
# around again. In vanilla an iteration costs a few randomInt. With the lure call inside
# every iteration cost a full pass over all map objects (1395 in the player's
# save).
#
# Worse, the loop exit condition,
#   blockAimlessly && blockObjects && blockMate && blockHome && blockSpawn
# does not contain blockGhost. So a ghost whose other modes are all
# blocked spins in the loop until its 1/10 comes up, and in vanilla this is
# cheap spinning. Our call turned it into thousands of passes over objects.
#
# And it was the empty house tank (edit 2.7.0) that made things worse: when there is no energy,
# findLantern returns null, the lure mode is not chosen, and the loop spins
# EVEN longer, each time with a full scan.
#
# Now the decision is made once before the loop, and the search itself goes over the list of houses
# that ObjectModule collects once per tick, not over all map objects.
# How often souls make a wander decision when a summoning house is on the map.
#
# Without this edit the guaranteed call is useless: the vanilla wanderChance of
# a ghost is 300, i.e. a decision is made roughly once every fourteen
# seconds, and the soul manages to walk back before the player notices. The player
# said exactly that: never once saw the house lure anyone.
#
# The check is deliberately cheap: first the mob group, and only for ghosts
# is the presence of a house asked, and that is an emptiness check of a ready list. Putting
# anything heavy here is not allowed: tryRun is called for EVERY mob every tick.
soul_lantern_wander_chance = [
    (
        """    public boolean tryRun() {
        return this.allowRun() && Utilities.randomInt(this.thisMobFlags.getWanderChance()) == 0;
    }""",
        """    public boolean tryRun() {
        if (!this.allowRun()) {
            return false;
        }
        int chance = this.thisMobFlags.getWanderChance();
        // TILTA-PATCH-16: souls think about wandering more often when there is a summoning house
        if (this.thisMob.getMobGroup() == MobBase.MobGroup.GHOST) {
            chance = rtr.tilta.TiltaLantern.ghostWanderChance(chance);
        }
        return Utilities.randomInt(chance) == 0;
    }""",
    ),
]

soul_lantern_wander = [
    (
        """        byte[][] blockMap = this.map.getMapData().getBlockMap(this.thisMobFlags.getBlockMapGroup());
        while (selectingBehavior) {""",
        """        byte[][] blockMap = this.map.getMapData().getBlockMap(this.thisMobFlags.getBlockMapGroup());
        // TILTA-PATCH-16: the Summoning House lure, EXACTLY ONCE before the retry loop
        OrderedPair tiltaLureTarget = null;
        if (this.thisMob.getMobGroup() == MobBase.MobGroup.GHOST) {
            try {
                // TILTA-PATCH-24: the house center is given by TiltaLantern.lureCenter.
                // There used to be lantern.getFunctionalXOnMap() here: the summoning house has no such
                // point, and the call crashed the game from mob AI. Analysis is in lureCenter.
                OrderedPair tiltaLantern = rtr.tilta.TiltaLantern.lureCenter(
                        this.thisMob.getTileX(), this.thisMob.getTileY());
                if (tiltaLantern != null) {
                    tiltaLureTarget = this.getWanderCoordinates(
                            tiltaLantern.getX(), tiltaLantern.getY(),
                            rtr.tilta.Tilta.lanternGatherDistance());
                }
            } catch (Throwable t) {
                // Mob AI runs dozens of times per frame: crashing here is not allowed,
                // staying silent is not either, hence warnOnce.
                rtr.tilta.Tilta.warnOnce("lantern.wander", t);
                tiltaLureTarget = null;
            }
        }
        if (tiltaLureTarget != null) {
            wanderTo = tiltaLureTarget;
            selectingBehavior = false;
        }
        while (selectingBehavior) {""",
    ),
]


soul_lantern_right_panel = [
    (
        """    private GUIPanelButton panelCorpseReclaimer; // TILTA-PATCH-2""",
        """    private GUIPanelButton panelSoulLantern; // TILTA-PATCH-16
    private GUIPanelButton panelCorpseReclaimer; // TILTA-PATCH-2""",
    ),
    (
        """        // TILTA-PATCH-2: corpse reclaimer build button""",
        """        // TILTA-PATCH-16: summoning house build button
        this.panelSoulLantern = new GUIPanelButton("panelSoulLantern", 1, "soulLantern", Text.getText("mapEditorPlayRightPanel.button.magic.soulLantern"), false);
        this.guiButtons.add(this.panelSoulLantern);
        // TILTA-PATCH-2: corpse reclaimer build button""",
    ),
    (
        """            yShift += this.panelReliquary.getHeight();
            yShift = this.renderBlankPanels(1, this.x, this.y, yShift, this.g);""",
        """            yShift += this.panelReliquary.getHeight();
            // TILTA-PATCH-16: summoning house in the last empty cell of Magic, after the Reliquary
            this.panelSoulLantern.render(this.g, this.mouse, this.x, this.y + 28 + yShift, this.object.objectCount(MapTilesLoader.TileSet.SOUL_LANTERN, true), false, debug);
            yShift += this.panelSoulLantern.getHeight();""",
    ),
]

soul_lantern_play_state = [
    (
        """        // TILTA-PATCH-2: corpse reclaimer placement""",
        """        // TILTA-PATCH-16: summoning house placement
        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelSoulLantern")) {
            this.gui.getGUIData().setPlacementObject(MapTilesLoader.TileSet.SOUL_LANTERN, ObjectBase.ObjectSubType.CONSTRUCTION, ObjectBase.ObjectSubType.BUILT);
            this.gui.select(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelSoulLantern");
            sound.playSound(SoundModule.SoundType.BUTTON_CLICK);
        }
        // TILTA-PATCH-2: corpse reclaimer placement""",
    ),
]


# ---------------------------------------------------------------- AIPray
# A prayer spot belongs to the profession of the building.
#
# Vanilla AIPray collects prayer spots from ALL available buildings and sorts
# them by whose tank is emptier, without looking at the workerJobType of the building at all. In
# vanilla this is harmless: only the occultist prays, and prays exactly in their own two
# buildings. With a second praying profession the keepers went to pray in
# the occultist altars: the altar has prayer spots, and the code has no way to tell them apart.
#
# The edit is symmetric and narrow: it fires only when one of the sides is
# a keeper. Any vanilla villager/building pair passes the check straight through,
# so the occultist behaviour does not change by a single tick.
#
# The second insertion is in pray(): an assignment given BEFORE the mod update must
# drop off by itself instead of sitting out the cycle in someone else's building. switchNode here does not
# loop: findWork on the next step will no longer pick someone else's building.
soul_warden_pray_filter = [
    (
        """        for (ObjectBase objectCheck : objectList) {""",
        """        for (ObjectBase objectCheck : objectList) {
            // TILTA-PATCH-17: a prayer spot belongs to the profession of the building
            if (rtr.tilta.TiltaLantern.prayBlocked(this.thisMob, objectCheck)) continue;""",
    ),
    (
        """        this.thisMob.runWorkDelayTick(1);""",
        """        // TILTA-PATCH-17: an assignment from an old save could be in a foreign building
        if (rtr.tilta.TiltaLantern.prayBlocked(this.thisMob, currentObject)) {
            this.switchNode(resetBranch);
            return;
        }
        this.thisMob.runWorkDelayTick(1);""",
    ),
    # A vanilla NPE that simply was never reached before.
    #
    # Here getBuildingAtLocation(prayingSpot) stands ONE LINE ABOVE the check
    # prayingSpot != null, and getBuildingAtLocation(OrderedPair) immediately does
    # o.getX(). The author clearly knew that searchFor may return null, otherwise would not have written
    # the check, but the order is swapped, and on null this crashes.
    #
    # In vanilla this was never reached, because the occultist always had enough
    # reachable spots in the altars. As soon as the summoning house got a tank and its
    # spots got into the list, the second keeper got a list of spots with no
    # path to them, searchFor returned null and the game crashed three seconds after entering.
    # The spots themselves are fixed in make_sprites.py, but the check still has to be
    # moved: a path can disappear at any moment for any building;
    # it is enough for a mob to get boxed in or for a tile to become threatened.
    (
        """        OrderedPair prayingSpot = this.pathFinder.searchFor(this.thisMob.getTileX(), this.thisMob.getTileY(), idealPrayCoordinates, false, true, this.thisMobFlags.getBlockMapGroup());
        ObjectBase thisBuilding = this.object.getBuildingAtLocation(prayingSpot);""",
        """        OrderedPair prayingSpot = this.pathFinder.searchFor(this.thisMob.getTileX(), this.thisMob.getTileY(), idealPrayCoordinates, false, true, this.thisMobFlags.getBlockMapGroup());
        // TILTA-PATCH-17: null check BEFORE the dereference, not after
        ObjectBase thisBuilding = prayingSpot == null
                ? null
                : this.object.getBuildingAtLocation(prayingSpot);""",
    ),
]


# Aura line in the selected tower panel (TILTA-PATCH-20).
#
# Before this edit a tower under a beacon looked EXACTLY THE SAME in the panel as a tower without
# one: the aura was not shown anywhere at all. The player asked to show two numbers,
# the base one and the boosted one, and this is exactly that gap.
#
# The line goes next to Target, in the same block of tower lines, and appears
# only when the tower is really under an aura: a permanent «x1.0» line would be noise.
#
# The vanilla Firing range line lives in a DIFFERENT panel (RightObjectDescriptionPanel),
# and it must not be touched: that one describes the building TYPE from the build menu and
# knows nothing about the object on the map, so it cannot know about the aura either.


# ------------------------------------------- panel of non-shooting towers (PATCH-23)
# The player: «corpse reclaimer has an empty description when selected».
#
# Our whole block in the panel sat inside
#     if (selectedObject.getTower().getTowerFlags().canTargetMob())
# and the reclaimer, anchor and beacon have canTargetMob = false: they choose targets with their own
# code. So for three of our four towers the panel showed nothing.
#
# Both lines, range/rate and aura, move OUT of this block. The anchor is taken on the
# closing braces of the target block, so the insertion lands after it, not inside.
utility_and_aura_panel = [
    (
        """                        row3ListY += 16;
                    }
                }
""",
        """                        row3ListY += 16;
                    }

                    // TILTA-PATCH-23: range and rate of a tower that does not shoot.
                    // OUTSIDE the canTargetMob block: for the reclaimer, anchor and beacon it is
                    // false, and our whole part of the panel used to vanish for them.
                    String tiltaUtility = rtr.tilta.TiltaTargeting.utilityLine(selectedObject);
                    if (tiltaUtility != null) {
                        this.font.drawString(
                            (float)(this.x + 315),
                            (float)(this.y + row3ListY + 31),
                            tiltaUtility,
                            FontType.BODY,
                            1
                        );
                        row3ListY += 12; // a text line: 12 like the rest, Target keeps 16 for its icon (2.20.7)
                    }

                    // TILTA-PATCH-20: under a beacon we show before -> after.
                    // Also outside canTargetMob: the aura works on non-shooting towers too,
                    // and the beacon pays for them the same.
                    String tiltaAura = rtr.tilta.TiltaTargeting.auraLine(selectedObject);
                    if (tiltaAura != null) {
                        this.font.drawString(
                            (float)(this.x + 315),
                            (float)(this.y + row3ListY + 31),
                            tiltaAura,
                            FontType.BODY,
                            1
                        );
                        row3ListY += 12; // a text line, see the one above (2.20.7)
                    }
                }
""",
    ),
]


# ------------------------------------- extra camera zoom-out step (TILTA-PATCH-28)
#
# Vanilla decreaseWorldScale() does not let the world scale go below the UI scale,
# and that grows with resolution (1 at 1080p, 3 at 4K): on a large screen the
# zoom-out limit shows the same 1280x720. Both zoom-out places in the game, the wheel and
# the key, call TiltaZoom.zoomOut(), where the number of extra steps comes from the config.
# The map editor and world map are untouched: own calls, and the request was the game.
zoom_out_extra = [
    (
        """        if (input.isKeyPressed(SettingsParser.getKeyZoomOut())) {
            ScaleControl.decreaseWorldScale();
        }""",
        """        if (input.isKeyPressed(SettingsParser.getKeyZoomOut())) {
            rtr.tilta.TiltaZoom.zoomOut(); // TILTA-PATCH-28: key, extra steps from the config
        }""",
    ),
    (
        """                    if (change < -50) {
                        ScaleControl.decreaseWorldScale();
                    }""",
        """                    if (change < -50) {
                        rtr.tilta.TiltaZoom.zoomOut(); // TILTA-PATCH-28: mouse wheel
                    }""",
    ),
]

# ------------------------------- hover in the build menu (TILTA-PATCH-27)
# The hover description panel parses the button BY HAND: a chain
# if (intersectingButton.equals("panelX")) setHighlightedObject(TileSet.X).
# The Summoning House (2.4.0) and the camp (2.10.0) were not in it: the button was drawn and
# clickable, but the description and requirements did not show on hover.
build_menu_hover = [
    (
        """            } else if (intersectingButton.equals("panelCorpseReclaimer")) { // TILTA-PATCH-3
                this.setHighlightedObject(MapTilesLoader.TileSet.CORPSE_RECLAIMER);""",
        """            } else if (intersectingButton.equals("panelCorpseReclaimer")) { // TILTA-PATCH-3
                this.setHighlightedObject(MapTilesLoader.TileSet.CORPSE_RECLAIMER);
            } else if (intersectingButton.equals("panelSoulLantern")) { // TILTA-PATCH-27
                // Without this branch hovering a menu button did not find the building, and
                // the panel showed neither description nor requirements. Summoning House had this
                // since 2.4.0: button and click worked, and this chain is a third, separate place.
                this.setHighlightedObject(MapTilesLoader.TileSet.SOUL_LANTERN);
            } else if (intersectingButton.equals("panelRoadCamp")) { // TILTA-PATCH-27
                this.setHighlightedObject(MapTilesLoader.TileSet.ROAD_CAMP);""",
    ),
]

# ----------------------------------- panel line for non-towers (TILTA-PATCH-26)
# Summoning House: «Call: 63%», the call strength from the tank level. Camp: «Roads: +X% r30»,
# written back in 2.10.0 and never called. Both go after the tower block, because
# these buildings have no tower and our lines in that block never reach them.
building_panel_line = [
    (
        """                boolean hasGeneral = false;""",
        """                // TILTA-PATCH-26: line of our NON-tower buildings.
                // It stands after the tower block, in the place shared by all buildings: the summoning
                // house and the camp have no tower, and our lines in the tower block never
                // reach them. The camp line «Roads: +X% r30» was written back in
                // 2.10.0 and never called: the building looked as if
                // it did nothing, exactly as its own comment warned.
                String tiltaBuilding = rtr.tilta.TiltaRoadCamp.panelLine(selectedObject);
                if (tiltaBuilding == null) {
                    tiltaBuilding = rtr.tilta.TiltaLantern.panelLine(selectedObject);
                }
                if (tiltaBuilding != null) {
                    this.font.drawString(
                        (float)(this.x + 315),
                        (float)(this.y + row3ListY + 31),
                        tiltaBuilding,
                        FontType.BODY,
                        1
                    );
                    row3ListY += 16;
                }

                boolean hasGeneral = false;""",
    ),
]

# ---------------------------------------------------------------- road camp
# TILTA-PATCH-21. A building WITHOUT stages: rangePosition 97 (vanilla occupies 0..92,
# our towers 93..95, the summoning house 96).
road_camp_tilesets = [
    (
        """        SOUL_LANTERN_UPGRADE_2(new rtr.map.tileSets.objects.SoulLantern(MapTilesLoader.access$0(96, 2), 2));""",
        """        SOUL_LANTERN_UPGRADE_2(new rtr.map.tileSets.objects.SoulLantern(MapTilesLoader.access$0(96, 2), 2)),
        // TILTA-PATCH-21: road camp, a single stage, the building is consumable
        ROAD_CAMP(new rtr.map.tileSets.objects.RoadCamp(MapTilesLoader.access$0(97, 0), 0));""",
    ),
]

road_camp_object_flags = [
    (
        """            // TILTA-PATCH-16: summoning house""",
        """            // TILTA-PATCH-21: road camp
            this.objectFlags.get((Object)MapTilesLoader.TileSet.ROAD_CAMP).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.village.RoadCampFlags(MapTilesLoader.TileSet.ROAD_CAMP, (ObjectBase.ObjectSubType)subType));
            // TILTA-PATCH-16: summoning house""",
    ),
]

# A list of camps once per tick, like for the summoning houses: TiltaRoadCamp is queried from
# the work time computation, i.e. very often, and a full pass over map objects
# is unacceptable there: the soul lure already got burned on this.
road_camp_module_list = [
    (
        """    public ArrayList<ObjectBase> getTiltaLanterns() {
        return this.tiltaLanterns;
    }""",
        """    public ArrayList<ObjectBase> getTiltaLanterns() {
        return this.tiltaLanterns;
    }

    // TILTA-PATCH-21: finished road camps, collected once per tick
    private final ArrayList<ObjectBase> tiltaRoadCamps = new ArrayList<ObjectBase>();

    public ArrayList<ObjectBase> getTiltaRoadCamps() {
        return this.tiltaRoadCamps;
    }""",
    ),
    (
        """        this.tiltaLanterns.clear();""",
        """        this.tiltaLanterns.clear();
        this.tiltaRoadCamps.clear(); // TILTA-PATCH-21""",
    ),
    (
        """            // TILTA-PATCH-19: list of summoning houses for the soul lure""",
        """            // TILTA-PATCH-21: list of road camps
            if (objectFlags.getBaseType() == MapTilesLoader.TileSet.ROAD_CAMP
                    && objectFlags.getSubType() == ObjectBase.ObjectSubType.BUILT) {
                this.tiltaRoadCamps.add(o);
            }
            // TILTA-PATCH-19: list of summoning houses for the soul lure""",
    ),
]

# The speed-up itself. It is inserted NEXT TO the vanilla buildingRoadSpeedReduction, into the
# same percentReduction variable, so further on the vanilla 90% clamp and the
# vanilla time formula apply. There is no math of our own here at all.
road_camp_speed = [
    (
        """        } else if (t == Assignment.AssignmentType.BUILDING_ROAD) {
            percentReduction += this.object.getBuildingRoadSpeedReduction();""",
        """        } else if (t == Assignment.AssignmentType.BUILDING_ROAD) {
            percentReduction += this.object.getBuildingRoadSpeedReduction();
            // TILTA-PATCH-21: the road camp speeds up the road AROUND ITSELF.
            // We add into the same variable so that the vanilla
            // 90% clamp and the vanilla work time formula apply afterwards.
            percentReduction += rtr.tilta.TiltaRoadCamp.roadSpeedPercent(m, t);""",
    ),
]

# IMPORTANT: with its own list and its own marker, not by appending to road_camp_speed.
# I appended there, and patch_extra skipped the whole list, because the PATCH-21 marker
# was already in the file from the first edit. The edit silently did not apply, the build passed.
# Rule: a new edit to an already patched file = a new list + a new marker.
road_camp_repair_speed = [
    (
        """        } else if (t == Assignment.AssignmentType.REPAIRING_ROAD) {
            percentReduction += this.object.getRepairingRoadSpeedReduction();""",
        """        } else if (t == Assignment.AssignmentType.REPAIRING_ROAD) {
            percentReduction += this.object.getRepairingRoadSpeedReduction();
            // TILTA-PATCH-25: the camp speeds up repair too. AIRepairRoadWork stands
            // HIGHER in the chain than paving, and the repair queue in a developed village never
            // empties (a tile gets into it at durability <= 1000 of 2000), so
            // without this line the camp sped up what is done least often.
            percentReduction += rtr.tilta.TiltaRoadCamp.roadSpeedPercent(m, t);""",
    ),
]

# --------------------------------------- road priority within the camp radius (PATCH-25)
# The player request: «the roads under our beacon, it would be nice to raise their priority somehow».
#
# The priority itself cannot be raised: in this engine it is a chain of work TYPES, hardwired into
# the AI classes themselves through failBranch. But the CHOICE of a tile within a type is a sort by
# distance, and it can be influenced fairly. Three choice points, we cover all three.
road_camp_prefer_lay = [
    (
        """        roadWorkList = OrderedPair.sortPairsDistance(this.thisMob.getTileX(), this.thisMob.getTileY(), roadWorkList);""",
        """        roadWorkList = OrderedPair.sortPairsDistance(this.thisMob.getTileX(), this.thisMob.getTileY(), roadWorkList);
        // TILTA-PATCH-25: tiles within the road camp radius go first. Within each
        // group the «nearest first» order is kept, nothing outside starves:
        // as soon as there is no work inside the radius, the rest are taken.
        // The list is our own (built from the keySet above), the live module list is not touched.
        rtr.tilta.TiltaRoadCamp.preferCamp(roadWorkList);""",
    ),
]

road_camp_prefer_repair = [
    (
        """            OrderedPair.sortPairsDistance(this.thisMob.getTileX(), this.thisMob.getTileY(), damagedRoads);
            OrderedPair nearestRoad = damagedRoads.get(0);""",
        """            OrderedPair.sortPairsDistance(this.thisMob.getTileX(), this.thisMob.getTileY(), damagedRoads);
            // TILTA-PATCH-25: same for repair, otherwise the camp speeds up repair
            // around itself, but the worker goes to patch the other end of the village.
            // sortPairsDistance sorts IN PLACE, get(0) is taken below.
            rtr.tilta.TiltaRoadCamp.preferCamp(damagedRoads);
            OrderedPair nearestRoad = damagedRoads.get(0);""",
    ),
]

road_camp_prefer_delivery = [
    (
        """        EnumMap sortedValidRoads = new EnumMap(ResourceModule.ResourceType.class);
        for (OrderedPair o : validRoads) {
            Object t = this.road.getNextRequiredResource(o.getX(), o.getY());
            if (sortedValidRoads.get(t) == null) {
                sortedValidRoads.put((ResourceModule.ResourceType)((Object)t), new ArrayList());
            }
            ((ArrayList)sortedValidRoads.get(t)).add(o);
        }""",
        """        // TILTA-PATCH-25: types restored. CFR left the EnumMap raw, because of which
        // keySet() returned Object and the file did not compile at all. The logic is the same.
        EnumMap<ResourceModule.ResourceType, ArrayList<OrderedPair>> sortedValidRoads =
                new EnumMap<ResourceModule.ResourceType, ArrayList<OrderedPair>>(ResourceModule.ResourceType.class);
        for (OrderedPair o : validRoads) {
            ResourceModule.ResourceType t = this.road.getNextRequiredResource(o.getX(), o.getY());
            if (sortedValidRoads.get(t) == null) {
                sortedValidRoads.put(t, new ArrayList<OrderedPair>());
            }
            sortedValidRoads.get(t).add(o);
        }""",
    ),
    (
        """            OrderedPair deliveryOut = this.pathFinder.searchFor(this.thisMob.getTileX(), this.thisMob.getTileY(), validRoadsArray, false, true, this.thisMobFlags.getBlockMapGroup());""",
        """            // TILTA-PATCH-25: first look for a target ONLY among tiles within the
            // camp radius. Reordering here is useless: the target is chosen by searchFor over
            // the whole list, not the first element, so the list is narrowed.
            // Falling back to the full list is mandatory: an unreachable tile inside the radius
            // would otherwise block delivery altogether.
            java.util.ArrayList<OrderedPair> tiltaCampRoads = rtr.tilta.TiltaRoadCamp.campOnly(validRoadsArray);
            OrderedPair deliveryOut = null;
            if (!tiltaCampRoads.isEmpty()) {
                deliveryOut = this.pathFinder.searchFor(this.thisMob.getTileX(), this.thisMob.getTileY(), tiltaCampRoads, false, true, this.thisMobFlags.getBlockMapGroup());
            }
            if (deliveryOut == null) {
                deliveryOut = this.pathFinder.searchFor(this.thisMob.getTileX(), this.thisMob.getTileY(), validRoadsArray, false, true, this.thisMobFlags.getBlockMapGroup());
            }""",
    ),
    (
        """            ArrayList validRoadsArray = (ArrayList)sortedValidRoads.get((Object)deliveryType);""",
        """            ArrayList<OrderedPair> validRoadsArray = sortedValidRoads.get(deliveryType);""",
    ),
]

road_camp_right_panel = [
    (
        """    private GUIPanelButton panelSoulLantern; // TILTA-PATCH-16""",
        """    private GUIPanelButton panelRoadCamp; // TILTA-PATCH-21
    private GUIPanelButton panelSoulLantern; // TILTA-PATCH-16""",
    ),
    (
        """        // TILTA-PATCH-16: summoning house build button""",
        """        // TILTA-PATCH-21: road camp build button
        this.panelRoadCamp = new GUIPanelButton("panelRoadCamp", 1, "roadCamp", Text.getText("mapEditorPlayRightPanel.button.magic.roadCamp"), false);
        this.guiButtons.add(this.panelRoadCamp);
        // TILTA-PATCH-16: summoning house build button""",
    ),
    (
        """                this.panelMigrationWayStation.render(this.g, this.mouse, this.x, this.y + 28 + yShift, this.object.objectCount(MapTilesLoader.TileSet.MIGRATION_WAY_STATION), false, debug);
                yShift += this.panelMigrationWayStation.getHeight();
                yShift = this.renderBlankPanels(5, this.x, this.y, yShift, this.g);""",
        """                this.panelMigrationWayStation.render(this.g, this.mouse, this.x, this.y + 28 + yShift, this.object.objectCount(MapTilesLoader.TileSet.MIGRATION_WAY_STATION), false, debug);
                yShift += this.panelMigrationWayStation.getHeight();
                // TILTA-PATCH-21: road camp on Civics, next to the Way Maker Shack (Skirmish: PATCH-48)
                this.panelRoadCamp.render(this.g, this.mouse, this.x, this.y + 28 + yShift, this.object.objectCount(MapTilesLoader.TileSet.ROAD_CAMP, true), false, debug);
                yShift += this.panelRoadCamp.getHeight();
                yShift = this.renderBlankPanels(4, this.x, this.y, yShift, this.g);""",
    ),
]

road_camp_play_state = [
    (
        """        // TILTA-PATCH-16: summoning house placement""",
        """        // TILTA-PATCH-21: road camp placement
        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelRoadCamp")) {
            this.gui.getGUIData().setPlacementObject(MapTilesLoader.TileSet.ROAD_CAMP, ObjectBase.ObjectSubType.CONSTRUCTION, ObjectBase.ObjectSubType.BUILT);
            this.gui.select(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelRoadCamp");
            sound.playSound(SoundModule.SoundType.BUTTON_CLICK);
        }
        // TILTA-PATCH-16: summoning house placement""",
    ),
]

# ---------------------------------------------------------------- radius during construction
# The radius circle for a tower that has no tower object yet (TILTA-PATCH-21).
#
# Overlay draws the radius under the condition o.getTower() != null, and TowerBase is created only
# in initBuilt. So on the FIRST construction nobody has a circle, and the player reported that
# for our towers it does not show «on upgrade», while for vanilla ones it
# does. Reproducing the difference from the code failed: initConstruction does not clear the
# tower, and a surviving tower of the previous stage should draw the circle for us too.
#
# So the edit does not guess but covers BOTH states at once: if there is no tower
# object, the radius is taken directly from the building flags through the same head
# flags factory TowerBase itself uses. It cannot get worse: before the edit nothing was
# drawn in this state, and the difference between our and vanilla towers
# disappears regardless of where exactly it was.
# ------------------------------------------------- radius of our buildings on the map
# The player: «when placing a road camp the coverage radius is not shown».
#
# In this game the radius is drawn in TWO different places, and both look only at
# the tower and the lightning rod:
#
#   DataModule.renderObjectOutline    — ghost of the building under the cursor during placement
#   playstate.Overlay.displayObjectOverlay — the selected and hovered building
#
# So a vanilla tower shows the circle both during placement and when selected, while
# the camp and the summoning house show it nowhere, because they have neither a tower nor a lightning rod.
# I draw it in both places, taking the center and shape from TiltaRange, so that what is drawn
# matches what works, cell for cell.
# ------------------------------------------------- foreman's lodge (TILTA-PATCH-29)
# A 7x7 building without stages: rangePosition 98 (vanilla 0..92, towers 93..95, the summoning
# house 96, the camp 97). Mechanics are in TiltaForeman, the bug analysis is there too.
foreman_tilesets = [
    (
        """        ROAD_CAMP(new rtr.map.tileSets.objects.RoadCamp(MapTilesLoader.access$0(97, 0), 0));""",
        """        ROAD_CAMP(new rtr.map.tileSets.objects.RoadCamp(MapTilesLoader.access$0(97, 0), 0)),
        // TILTA-PATCH-29: foreman lodge, a single stage
        FOREMAN_POST(new rtr.map.tileSets.objects.ForemanPost(MapTilesLoader.access$0(98, 0), 0));""",
    ),
]

foreman_object_flags = [
    (
        """            // TILTA-PATCH-21: road camp""",
        """            // TILTA-PATCH-29: foreman lodge
            this.objectFlags.get((Object)MapTilesLoader.TileSet.FOREMAN_POST).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.village.ForemanPostFlags(MapTilesLoader.TileSet.FOREMAN_POST, (ObjectBase.ObjectSubType)subType));
            // TILTA-PATCH-21: road camp""",
    ),
]

# A list of foreman lodges once per tick, like for the camps: TiltaForeman.active() is called from
# the builder AI for every construction in the priority list, a full pass over map
# objects is unacceptable there. The clock of the rare turnaround check ticks here as well.
foreman_module_list = [
    (
        """    // TILTA-PATCH-21: finished road camps, collected once per tick""",
        """    // TILTA-PATCH-29: finished foreman lodges, collected once per tick
    private final ArrayList<ObjectBase> tiltaForemanPosts = new ArrayList<ObjectBase>();

    public ArrayList<ObjectBase> getTiltaForemanPosts() {
        return this.tiltaForemanPosts;
    }

    // TILTA-PATCH-21: finished road camps, collected once per tick""",
    ),
    (
        """        this.tiltaRoadCamps.clear(); // TILTA-PATCH-21""",
        """        this.tiltaRoadCamps.clear(); // TILTA-PATCH-21
        this.tiltaForemanPosts.clear(); // TILTA-PATCH-29
        rtr.tilta.TiltaForeman.onTick();""",
    ),
    (
        """            // TILTA-PATCH-21: list of road camps""",
        """            // TILTA-PATCH-29: list of foreman lodges, only finished ones
            if (objectFlags.getBaseType() == MapTilesLoader.TileSet.FOREMAN_POST
                    && objectFlags.getSubType() == ObjectBase.ObjectSubType.BUILT) {
                this.tiltaForemanPosts.add(o);
            }
            // TILTA-PATCH-21: list of road camps""",
    ),
]

# The button goes into Civics, next to Way Maker Shack: it is a civic building about
# construction, not defence. Civics has two layouts, and both need editing: in
# a scenario there is one page (one empty cell), in a normal game the second
# page (five empty).
foreman_right_panel = [
    (
        """    private GUIPanelButton panelRoadCamp; // TILTA-PATCH-21""",
        """    private GUIPanelButton panelForemanPost; // TILTA-PATCH-29
    private GUIPanelButton panelRoadCamp; // TILTA-PATCH-21""",
    ),
    (
        """        // TILTA-PATCH-21: road camp build button""",
        """        // TILTA-PATCH-29: foreman lodge build button
        this.panelForemanPost = new GUIPanelButton("panelForemanPost", 1, "foremanPost", Text.getText("mapEditorPlayRightPanel.button.magic.foremanPost"), false);
        this.guiButtons.add(this.panelForemanPost);
        // TILTA-PATCH-21: road camp build button""",
    ),
    (
        """                this.panelWayMakerShack.render(this.g, this.mouse, this.x, this.y + 28 + (yShift += this.panelMarketplace.getHeight()), this.object.objectCount(MapTilesLoader.TileSet.WAY_MAKER_SHACK), false, debug);
                yShift += this.panelWayMakerShack.getHeight();
                yShift = this.renderBlankPanels(1, this.x, this.y, yShift, this.g);""",
        """                this.panelWayMakerShack.render(this.g, this.mouse, this.x, this.y + 28 + (yShift += this.panelMarketplace.getHeight()), this.object.objectCount(MapTilesLoader.TileSet.WAY_MAKER_SHACK), false, debug);
                yShift += this.panelWayMakerShack.getHeight();
                // TILTA-PATCH-29: foreman lodge in the last empty cell of Civics
                this.panelForemanPost.render(this.g, this.mouse, this.x, this.y + 28 + yShift, this.object.objectCount(MapTilesLoader.TileSet.FOREMAN_POST, true), false, debug);
                yShift += this.panelForemanPost.getHeight();""",
    ),
    (
        """                yShift += this.panelMigrationWayStation.getHeight();
                // TILTA-PATCH-21: road camp on Civics, next to the Way Maker Shack (Skirmish: PATCH-48)
                this.panelRoadCamp.render(this.g, this.mouse, this.x, this.y + 28 + yShift, this.object.objectCount(MapTilesLoader.TileSet.ROAD_CAMP, true), false, debug);
                yShift += this.panelRoadCamp.getHeight();
                yShift = this.renderBlankPanels(4, this.x, this.y, yShift, this.g);""",
        """                yShift += this.panelMigrationWayStation.getHeight();
                // TILTA-PATCH-29: foreman lodge on the second Civics page
                this.panelForemanPost.render(this.g, this.mouse, this.x, this.y + 28 + yShift, this.object.objectCount(MapTilesLoader.TileSet.FOREMAN_POST, true), false, debug);
                yShift += this.panelForemanPost.getHeight();
                // TILTA-PATCH-21: road camp on Civics, next to the Way Maker Shack (Skirmish: PATCH-48)
                this.panelRoadCamp.render(this.g, this.mouse, this.x, this.y + 28 + yShift, this.object.objectCount(MapTilesLoader.TileSet.ROAD_CAMP, true), false, debug);
                yShift += this.panelRoadCamp.getHeight();
                yShift = this.renderBlankPanels(3, this.x, this.y, yShift, this.g);""",
    ),
]

foreman_play_state = [
    (
        """        // TILTA-PATCH-21: road camp placement""",
        """        // TILTA-PATCH-29: foreman lodge placement
        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelForemanPost")) {
            this.gui.getGUIData().setPlacementObject(MapTilesLoader.TileSet.FOREMAN_POST, ObjectBase.ObjectSubType.CONSTRUCTION, ObjectBase.ObjectSubType.BUILT);
            this.gui.select(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelForemanPost");
            sound.playSound(SoundModule.SoundType.BUTTON_CLICK);
        }
        // TILTA-PATCH-21: road camp placement""",
    ),
]

foreman_hover = [
    (
        """            } else if (intersectingButton.equals("panelRoadCamp")) { // TILTA-PATCH-27
                this.setHighlightedObject(MapTilesLoader.TileSet.ROAD_CAMP);""",
        """            } else if (intersectingButton.equals("panelRoadCamp")) { // TILTA-PATCH-27
                this.setHighlightedObject(MapTilesLoader.TileSet.ROAD_CAMP);
            } else if (intersectingButton.equals("panelForemanPost")) { // TILTA-PATCH-29
                this.setHighlightedObject(MapTilesLoader.TileSet.FOREMAN_POST);""",
    ),
]

foreman_panel_line = [
    (
        """                    tiltaBuilding = rtr.tilta.TiltaLantern.panelLine(selectedObject);
                }""",
        """                    tiltaBuilding = rtr.tilta.TiltaLantern.panelLine(selectedObject);
                }
                if (tiltaBuilding == null) { // TILTA-PATCH-29: foreman lodge
                    tiltaBuilding = rtr.tilta.TiltaForeman.panelLine(selectedObject);
                }""",
    ),
]

# The builder AI itself. Three insertions, all silent while there is no foreman lodge:
#   1. workerCountTooHigh: count those on the way (vanilla counted only those standing);
#   2. pathfindToBuilding: turn back before arriving if there are not enough hits;
#   3. findWorkNewBuilding: within a priority group the nearest construction goes first.
foreman_build_ai = [
    (
        """    private boolean workerCountTooHigh(ObjectBase o) {""",
        """    private boolean workerCountTooHigh(ObjectBase o) {
        // TILTA-PATCH-29: foreman lodge. The vanilla check below compares with
        // the resources only those ALREADY STANDING at the construction, and lets a crowd through.
        if (rtr.tilta.TiltaForeman.active()) {
            return rtr.tilta.TiltaForeman.tooManyBuilders(this.thisMob, o,
                    this.mob.getMobsByAssignment(Assignment.AssignmentType.BUILDING, false));
        }""",
    ),
    (
        """        if (buildWith == null) {
            this.switchNode(resetBranch);
            return;
        }
        if (this.pathCompleted) {""",
        """        if (buildWith == null) {
            this.switchNode(resetBranch);
            return;
        }
        // TILTA-PATCH-29: not enough hits, turn back now, not at the construction
        if (rtr.tilta.TiltaForeman.shouldTurnBack(this.thisMob, currentObject,
                this.mob.getMobsByAssignment(Assignment.AssignmentType.BUILDING, false))) {
            this.switchNode(resetBranch);
            return;
        }
        if (this.pathCompleted) {""",
    ),
    (
        """        objectList.removeAll(removeList);""",
        """        objectList.removeAll(removeList);
        rtr.tilta.TiltaForeman.nearestWithinGroups(objectList, this.thisMob); // TILTA-PATCH-29""",
    ),
]

# ------------------------------------- urn in the anchor construction (TILTA-PATCH-30)
# Soul Anchor asks for EERIE_VESSEL (an urn with a soul) at every stage, yet no
# vanilla profession can BUILD with this resource: the builder canWorkerBuild is
# wood, planks, stone, blocks, crystal, crystallium, iron. The urn gets delivered
# (organizers deliver any resource), it lies at the construction, but nobody
# can put it in. The player's save of October 5: everything else is built (17/26/13/4/26, exactly
# the price after the EFFICIENT_CONSTRUCTION perk), the urn is there, the construction at 98%
# forever. Builders «ignore» it because AIBuildWork takes a construction only
# if a resource lies on it that THIS PARTICULAR builder can build with.
#
# The same hole in the summoning house: its price has GOLD_INGOT, and no vanilla
# building is built with gold (checked with javap over all 400+ building flags: vanilla
# prices have only wood, planks, stone, blocks, crystal, crystallium, iron,
# god dust and the cube). Found by a new verify check, not by the player.
#
# DELIVERING these resources is not necessarily the builder: the organizer and the worker golem
# carry everything except trash to a construction (their canWorkerDeliverConstruction is all
# types without *_TRASH); they brought the urn to the anchor. Fix the PUTTING IN:
# only AIBuildWork does it, and only with what is in canWorkerBuild.
#
# The one who builds with wood puts it in, i.e. the real builder, not the
# cube golem (that one has canWorkerBuild = TRASHY_CUBE). There are no vanilla buildings
# that ask for an urn or gold, so the edit does not affect vanilla.
vessel_build = [
    (
        """    public boolean canWorkerBuild(ResourceModule.ResourceType type) {
        return this.canWorkWith(this.canWorkerBuild, type);
    }""",
        """    public boolean canWorkerBuild(ResourceModule.ResourceType type) {
        // TILTA-PATCH-30: the urn (anchor) and gold (summoning house) are put in by the builder
        if (type == ResourceModule.ResourceType.EERIE_VESSEL
                || type == ResourceModule.ResourceType.GOLD_INGOT) {
            return this.canWorkWith(this.canWorkerBuild, ResourceModule.ResourceType.WOOD);
        }
        return this.canWorkWith(this.canWorkerBuild, type);
    }""",
    ),
]

# ------------------------------- build priority in the save (TILTA-PATCH-31)
# Vanilla does not save the order of priority groups: after loading it is rebuilt
# from the placement order. We write it under the tiltaPriorityOrder key, and on load
# reorder the groups once. Details are in TiltaPriority.
priority_persist = [
    (
        """        dataMap.put("objectLastID", this.objectLastID);
        dataMap.put("activeBuildings", this.activeBuildings);""",
        """        dataMap.put("objectLastID", this.objectLastID);
        // TILTA-PATCH-31: build priority order, vanilla does not write it
        dataMap.put(rtr.tilta.TiltaPriority.KEY, rtr.tilta.TiltaPriority.encode(this.objectGroupedPriorityList));
        dataMap.put("activeBuildings", this.activeBuildings);""",
    ),
    (
        """        this.maximumMigrationsPerDay = Integer.parseInt(dataMap.getOrDefault((Object)"maximumMigrationsPerDay", "0"));
    }

    @Override
    protected void loadWorldSaveData() throws SlickException {""",
        """        this.maximumMigrationsPerDay = Integer.parseInt(dataMap.getOrDefault((Object)"maximumMigrationsPerDay", "0"));
        // TILTA-PATCH-31: the priority order is applied at the first group assembly
        rtr.tilta.TiltaPriority.remember(dataMap.getOrDefault((Object)rtr.tilta.TiltaPriority.KEY, ""));
    }

    @Override
    protected void loadWorldSaveData() throws SlickException {""",
    ),
    (
        """        this.objectMasterBuildingPriorityList.clear();
        for (ArrayList arrayList : this.objectGroupedPriorityList) {
            this.objectMasterBuildingPriorityList.addAll(arrayList);
        }""",
        """        rtr.tilta.TiltaPriority.applyPending(this.objectGroupedPriorityList); // TILTA-PATCH-31
        this.objectMasterBuildingPriorityList.clear();
        for (ArrayList arrayList : this.objectGroupedPriorityList) {
            this.objectMasterBuildingPriorityList.addAll(arrayList);
        }""",
    ),
]

# --- FOREMAN LODGE FOCUS (TILTA-PATCH-32, 2.17.0)
#
# The «F» button on the foreman lodge picks the build menu tab to build
# first. The player list is not touched: focus reorders only the shared list,
# which ObjectModule rebuilds every tick anyway. Details are in TiltaFocus.
focus_module = [
    (
        """        dataMap.put(rtr.tilta.TiltaPriority.KEY, rtr.tilta.TiltaPriority.encode(this.objectGroupedPriorityList));""",
        """        dataMap.put(rtr.tilta.TiltaPriority.KEY, rtr.tilta.TiltaPriority.encode(this.objectGroupedPriorityList));
        // TILTA-PATCH-32: foreman lodge focus mode
        dataMap.put(rtr.tilta.TiltaFocus.KEY, rtr.tilta.TiltaFocus.encode());""",
    ),
    (
        """        rtr.tilta.TiltaPriority.remember(dataMap.getOrDefault((Object)rtr.tilta.TiltaPriority.KEY, ""));""",
        """        rtr.tilta.TiltaPriority.remember(dataMap.getOrDefault((Object)rtr.tilta.TiltaPriority.KEY, ""));
        rtr.tilta.TiltaFocus.load(dataMap.getOrDefault((Object)rtr.tilta.TiltaFocus.KEY, "")); // TILTA-PATCH-32: focus from the save""",
    ),
    (
        """    protected void loadMapEditor() throws SlickException {
        YMLDataMap dataMap = this.save.getActiveRegionalSave().getAndUnloadModuleSaveData(this.moduleType);""",
        """    protected void loadMapEditor() throws SlickException {
        // TILTA-PATCH-32: a new game goes here, not into loadRegionalSaveData;
        // without a reset the focus of the previous run would carry over into the new one.
        rtr.tilta.TiltaFocus.load(null);
        YMLDataMap dataMap = this.save.getActiveRegionalSave().getAndUnloadModuleSaveData(this.moduleType);""",
    ),
    (
        """        for (ArrayList arrayList : this.objectGroupedPriorityList) {
            this.objectMasterBuildingPriorityList.addAll(arrayList);
        }""",
        """        for (ArrayList arrayList : this.objectGroupedPriorityList) {
            this.objectMasterBuildingPriorityList.addAll(arrayList);
        }
        rtr.tilta.TiltaFocus.apply(this.objectMasterBuildingPriorityList); // TILTA-PATCH-32: focus forward""",
    ),
]

focus_object_base = [
    (
        """                    this.pauseIcon.draw((float)(this.objectX * 16) + mapX + 4.0f, (float)(this.objectY * 16) + mapY + 4.0f);
                }
            }""",
        """                    this.pauseIcon.draw((float)(this.objectX * 16) + mapX + 4.0f, (float)(this.objectY * 16) + mapY + 4.0f);
                }
            }
            // TILTA-PATCH-32: focus badge, the build list does not follow the panel
            if (rtr.tilta.TiltaFocus.showIconOn(this)) {
                org.newdawn.slick.Image tiltaFocusIcon = rtr.tilta.TiltaFocus.icon();
                if (tiltaFocusIcon != null) {
                    int tiltaFocusX = rtr.tilta.TiltaFocus.iconSlot(this.paused, subType == ObjectSubType.DISMANTLE);
                    tiltaFocusIcon.draw((float)(this.objectX * 16 + tiltaFocusX) + mapX, (float)(this.objectY * 16) + mapY + 4.0f);
                }
            }""",
    ),
    (
        """                } else if (Utilities.randomInt(offset) == 0) {
                    this.projectile.newEnergyRing(this.objectX * 16 + offset, this.objectY * 16 + offset, size, ParticleModule.ParticleSet.MAGIC_BLUE);
                }
            }""",
        """                } else if (Utilities.randomInt(offset) == 0) {
                    this.projectile.newEnergyRing(this.objectX * 16 + offset, this.objectY * 16 + offset, size, ParticleModule.ParticleSet.MAGIC_BLUE);
                }
            }
            // TILTA-PATCH-32: ring on the focus badge, half as often as on pause
            if (rtr.tilta.TiltaFocus.showIconOn(this) && Utilities.randomInt(32) == 0) {
                int tiltaFocusX = rtr.tilta.TiltaFocus.iconSlot(this.paused, subType == ObjectSubType.DISMANTLE);
                this.projectile.newEnergyRing(this.objectX * 16 + tiltaFocusX + 12, this.objectY * 16 + 16, 16, ParticleModule.ParticleSet.MAGIC_BLUE);
            }""",
    ),
]

focus_panel = [
    (
        """    private GUIRoundButton tiltaGate; // TILTA-PATCH-14""",
        """    private GUIRoundButton tiltaGate; // TILTA-PATCH-14
    private GUIRoundButton tiltaFocus; // TILTA-PATCH-32: foreman lodge focus""",
    ),
    (
        """        this.guiButtons.add(this.tiltaGate);""",
        """        this.guiButtons.add(this.tiltaGate);
        // TILTA-PATCH-32: foreman lodge focus button
        this.tiltaFocus = new GUIRoundButton("tiltaFocus", "F", 1);
        this.tiltaFocus.setToolTip("Build focus",
                "Left click: next build-menu tab. Right click: back. That tab is built first; your build list is not changed. Completely random: builders pick any site. Default: no focus.",
                ToolTipPosition.LEFT);
        this.tiltaFocus.setTiltaToolTipAbove(true);
        this.guiButtons.add(this.tiltaFocus);""",
    ),
    (
        """        if (selectedObjectFlags.getTowerType() == TowerType.SOUL_ANCHOR) {
            this.tiltaGate.render(this.g, this.mouse, this.x + 486, this.y + 10, debug);
        }""",
        """        if (selectedObjectFlags.getTowerType() == TowerType.SOUL_ANCHOR) {
            this.tiltaGate.render(this.g, this.mouse, this.x + 486, this.y + 10, debug);
        }

        // TILTA-PATCH-32: the foreman lodge gets the build focus button
        if (rtr.tilta.TiltaForeman.isForemanPost(selectedObjectFlags.getBaseType())) {
            this.tiltaFocus.render(this.g, this.mouse, this.x + 486, this.y + 10, debug);
        }""",
    ),
    (
        """                if (tiltaBuilding != null) {
                    this.font.drawString(
                        (float)(this.x + 315),
                        (float)(this.y + row3ListY + 31),
                        tiltaBuilding,
                        FontType.BODY,
                        1
                    );
                    row3ListY += 16;
                }""",
        """                if (tiltaBuilding != null) {
                    this.font.drawString(
                        (float)(this.x + 315),
                        (float)(this.y + row3ListY + 31),
                        tiltaBuilding,
                        FontType.BODY,
                        1
                    );
                    row3ListY += 16;
                }
                String tiltaFocusLine = rtr.tilta.TiltaFocus.panelLine(selectedObject); // TILTA-PATCH-32
                if (tiltaFocusLine != null) {
                    this.font.drawString((float)(this.x + 315), (float)(this.y + row3ListY + 31), tiltaFocusLine, FontType.BODY, 1);
                    row3ListY += 16;
                }""",
    ),
]

focus_play_state = [
    (
        """        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_SELECTED_OBJECT_PANEL, "tiltaGate")) {""",
        """        // TILTA-PATCH-32: foreman lodge focus button, LMB forward, RMB back
        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_SELECTED_OBJECT_PANEL, "tiltaFocus")) {
            ObjectBase tiltaFocusSelected = this.gui.getGUIData().getSelectedObject();
            if (tiltaFocusSelected != null && tiltaFocusSelected.getObjectFlags() != null
                    && rtr.tilta.TiltaForeman.isForemanPost(tiltaFocusSelected.getObjectFlags().getBaseType())) {
                rtr.tilta.TiltaFocus.cycle(rightClick);
                sound.playSound(SoundModule.SoundType.BUTTON_CLICK);
            }
        }
        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_SELECTED_OBJECT_PANEL, "tiltaGate")) {""",
    ),
]

# CFR left the list raw, while the loop below declares the element as ObjectBase;
# javac rejects that. We type the same list, the behaviour does not change.
delivery_cfr_fix = [
    (
        """            ArrayList validConstructionArray = (ArrayList)validConstruction.get((Object)deliveryType);""",
        """            ArrayList<ObjectBase> validConstructionArray = (ArrayList<ObjectBase>)validConstruction.get((Object)deliveryType); // TILTA-CFR-FIX-DCR: type for javac""",
    ),
]

# --- FOCUS FOR CARRIERS (TILTA-PATCH-33, 2.17.2)
#
# A vanilla carrier shuffles the needed resources randomly; focus decided only
# WHERE a resource is carried, but not WHICH one. Resources of the focus construction go first.
focus_delivery = [
    (
        """        Collections.shuffle(canDeliverResources);
        for (ResourceModule.ResourceType deliveryType : canDeliverResources) {""",
        """        Collections.shuffle(canDeliverResources);
        rtr.tilta.TiltaFocus.preferFocusTypes(canDeliverResources, validConstruction); // TILTA-PATCH-33: focus resources first
        for (ResourceModule.ResourceType deliveryType : canDeliverResources) {""",
    ),
]

# --- SAFETY NET FOR THE VANILLA «ATTACK BUILDING» AI (TILTA-PATCH-34, 2.17.3)
#
# The player's crash of October 8: NPE in AICombatBuildings.getBestRangedCoordinates;
# the shooter has a target but no aim point. Details are in TiltaCombat.
combat_aim = [
    (
        """    private void attackBuildingRanged() throws SlickException {
        if (this.thisMob.getAssignment().getPrimaryObject() == null) {
            this.switchNode(resetBranch);
            return;
        }""",
        """    private void attackBuildingRanged() throws SlickException {
        if (this.thisMob.getAssignment().getPrimaryObject() == null) {
            this.switchNode(resetBranch);
            return;
        }
        if (!rtr.tilta.TiltaCombat.ensureRangedAim(this.thisMob)) { // TILTA-PATCH-34: no aim point
            this.switchNode(resetBranch);
            return;
        }""",
    ),
    (
        """    private OrderedPair getBestRangedCoordinates() throws SlickException {""",
        """    private OrderedPair getBestRangedCoordinates() throws SlickException {
        if (!rtr.tilta.TiltaCombat.ensureRangedAim(this.thisMob)) { // TILTA-PATCH-34: crash of October 8
            return null;
        }""",
    ),
]

# --- ICONS INSTEAD OF LETTERS ON OUR ROUND BUTTONS (TILTA-PATCH-35, 2.17.4)
#
# A vanilla GUIRoundButton without a res/GUI/buttonRound/<text>.png image draws
# the text itself: for us those were the letters T, G, F, and the player took them for keys. A new
# constructor takes a pixel icon from TiltaIcons; the image is built on the
# first render (a GL thread is needed), if it fails to build the letter stays.
round_button_icon = [
    (
        """    private boolean hasImage = false;
""",
        """    private boolean hasImage = false;
    private rtr.tilta.TiltaIcons.Icon tiltaIcon; // TILTA-PATCH-35: icon instead of a letter
""",
    ),
    (
        """    public void render(Graphics g, Rectangle mouse, int positionX, int positionY, boolean debug) {
""",
        """    public GUIRoundButton(String bName, String fallbackText, rtr.tilta.TiltaIcons.Icon icon, int type) throws SlickException {
        this(bName, fallbackText, type);
        this.tiltaIcon = icon; // TILTA-PATCH-35: the image is built on the first render
    }

    public void render(Graphics g, Rectangle mouse, int positionX, int positionY, boolean debug) {
        if (this.tiltaIcon != null && !this.hasImage) { // TILTA-PATCH-35: build the icon once
            Image tiltaImage = rtr.tilta.TiltaIcons.image(this.tiltaIcon);
            if (tiltaImage != null) {
                this.buttonImage = tiltaImage;
                this.hasImage = true;
            }
            this.tiltaIcon = null;
        }
""",
    ),
]

round_button_icons_panel = [
    (
        """        this.tiltaGate = new GUIRoundButton("tiltaGate", "G", 1);""",
        """        this.tiltaGate = new GUIRoundButton("tiltaGate", "G", rtr.tilta.TiltaIcons.GAUGE, 1); // TILTA-PATCH-35: flask instead of G""",
    ),
    (
        """        this.tiltaFocus = new GUIRoundButton("tiltaFocus", "F", 1);""",
        """        this.tiltaFocus = new GUIRoundButton("tiltaFocus", "F", rtr.tilta.TiltaIcons.FOCUS, 1); // TILTA-PATCH-35: chevron instead of F""",
    ),
    (
        """        this.tiltaTarget = new GUIRoundButton("tiltaTarget", "T", 1);""",
        """        this.tiltaTarget = new GUIRoundButton("tiltaTarget", "T", rtr.tilta.TiltaIcons.TARGET, 1); // TILTA-PATCH-35: crosshair instead of T""",
    ),
]

# --- TOWER RADIUS CIRCLE UNDER A BEACON (TILTA-PATCH-36, 2.17.4)
#
# The selection circle and the tower coverage map drew the nominal radius, while under
# a beacon the tower looks for a target farther. The radius comes from TiltaTargeting.shownRange,
# the same formula as in target search.
tower_range_shown = [
    (
        """            this.data.renderGenericMap(o.getTower().getX(), o.getTower().getY(), Utilities.createRangeMap(o.getTower().getTowerFlags().getDistance()), new Color(200, 0, 0, 50), g);""",
        """            this.data.renderGenericMap(o.getTower().getX(), o.getTower().getY(), Utilities.createRangeMap(rtr.tilta.TiltaTargeting.shownRange(o)), new Color(200, 0, 0, 50), g); // TILTA-PATCH-36: radius with the beacon aura""",
    ),
]

tower_range_map = [
    (
        """                TowerBase t = o.getTower();
                byte[][] towerRange = Utilities.createRangeMap(t.getTowerFlags().getDistance());
                int x = 0;
                while (x < towerRange.length) {
                    int y10 = 0;
                    while (y10 < towerRange[x].length) {
                        int tY;
                        int tX = t.getX() - t.getTowerFlags().getDistance() + x;
                        if (!Utilities.isOutOfBoundsOfUsableMap(tX, tY = t.getY() - t.getTowerFlags().getDistance() + y10)) {""",
        """                TowerBase t = o.getTower();
                int tiltaRange = rtr.tilta.TiltaTargeting.shownRange(o); // TILTA-PATCH-36: coverage map with the beacon aura
                byte[][] towerRange = Utilities.createRangeMap(tiltaRange);
                int x = 0;
                while (x < towerRange.length) {
                    int y10 = 0;
                    while (y10 < towerRange[x].length) {
                        int tY;
                        int tX = t.getX() - tiltaRange + x;
                        if (!Utilities.isOutOfBoundsOfUsableMap(tX, tY = t.getY() - tiltaRange + y10)) {""",
    ),
]

# --- HARVEST SPELL CRASH (TILTA-PATCH-38, 2.17.6)
#
# The player's log of October 8: NPE in ResourceModule.setResourcesOnGround from
# SpellHarvest.update. The spell picks a cell by the resource VALUE MAP
# (getResourceValues > 0), but harvests by TILES (harvestResource looks for a layer with
# the resource type). If the value got stuck while the tile with the resource is already gone,
# harvestResource returns null, and that gets put on the ground. Workers do not
# crash this way: they pick cells by resource type. Fixed with one check: on an empty
# harvest skip the cell and sync it with the vanilla updateResourceMap (when
# there is no tile with the resource it zeroes the value), so it is not picked again.
harvest_spell_null = [
    (
        """                        ResourceBase resourceSelection = this.resource.harvestResource(o.getX(), o.getY(), 10);
                        ArrayList<OrderedPair> coordinatesInRange = new ArrayList<OrderedPair>();""",
        """                        ResourceBase resourceSelection = this.resource.harvestResource(o.getX(), o.getY(), 10);
                        if (resourceSelection == null) { // TILTA-PATCH-38: stale value, no resource tile
                            this.resource.updateResourceMap(o.getX(), o.getY());
                        } else {
                        ArrayList<OrderedPair> coordinatesInRange = new ArrayList<OrderedPair>();""",
    ),
    (
        """                        this.mob.influenceFaithInArea(drop.getX(), drop.getY(), 4, 1, true);
                        this.sound.playSound(SoundModule.SoundType.GRAB, this.targetX, this.targetY);
                    }""",
        """                        this.mob.influenceFaithInArea(drop.getX(), drop.getY(), 4, 1, true);
                        this.sound.playSound(SoundModule.SoundType.GRAB, this.targetX, this.targetY);
                        } // TILTA-PATCH-38: end of the «resource harvested» branch
                    }""",
    ),
]

road_camp_placement_range = [
    (
        """        if (objectFlags.getLightningRodRange() > 0) {
            this.renderGenericMap(tileX + objectFlags.getLightningRodXOnBuilding(), tileY + objectFlags.getLightningRodYOnBuilding(), Utilities.createRangeMap(objectFlags.getLightningRodRange()), new Color(200, 200, 0, 50), g);
        }""",
        """        if (objectFlags.getLightningRodRange() > 0) {
            this.renderGenericMap(tileX + objectFlags.getLightningRodXOnBuilding(), tileY + objectFlags.getLightningRodYOnBuilding(), Utilities.createRangeMap(objectFlags.getLightningRodRange()), new Color(200, 200, 0, 50), g);
        }
        // TILTA-PATCH-22: radius of our buildings in the placement ghost.
        //
        // The center is the tile under the cursor: vanilla code puts the top left corner at
        // tileX - objectWidth / 2, so the center falls exactly on tileX at
        // any width, and for the built object it is the same tile
        // (objectX + width / 2). Thanks to this the circle does not jump at placement.
        int tiltaRadius = rtr.tilta.TiltaRange.radiusOf(objectType);
        if (tiltaRadius > 0) {
            int[] tiltaRgb = rtr.tilta.TiltaRange.colorOf(objectType);
            this.renderGenericMap(tileX, tileY, Utilities.createRangeMap(tiltaRadius),
                    new Color(tiltaRgb[0], tiltaRgb[1], tiltaRgb[2], 25), g);
        }""",
    ),
]

road_camp_selected_range = [
    (
        """        if (objectFlags.getLightningRodRange() > 0) {
            this.data.renderGenericMap(o.getLightningRodXOnMap(), o.getLightningRodYOnMap(), Utilities.createRangeMap(objectFlags.getLightningRodRange()), new Color(200, 200, 0, 50), g);
        }""",
        """        if (objectFlags.getLightningRodRange() > 0) {
            this.data.renderGenericMap(o.getLightningRodXOnMap(), o.getLightningRodYOnMap(), Utilities.createRangeMap(objectFlags.getLightningRodRange()), new Color(200, 200, 0, 50), g);
        }
        // TILTA-PATCH-22: radius of our buildings for the selected and hovered one.
        // The type is taken from the flags, so the circle is visible both during construction and
        // during an upgrade, not only on a finished building.
        int tiltaRadius = rtr.tilta.TiltaRange.radiusOf(o);
        if (tiltaRadius > 0) {
            int[] tiltaRgb = rtr.tilta.TiltaRange.colorOf(objectFlags.getBaseType());
            this.data.renderGenericMap(rtr.tilta.TiltaRange.centerX(o), rtr.tilta.TiltaRange.centerY(o),
                    Utilities.createRangeMap(tiltaRadius),
                    new Color(tiltaRgb[0], tiltaRgb[1], tiltaRgb[2], 50), g);
        }""",
    ),
]

overlay_range_in_construction = [
    (
        """        if (o.getTower() != null) {
            this.data.renderGenericMap(o.getTower().getX(), o.getTower().getY(), Utilities.createRangeMap(o.getTower().getTowerFlags().getDistance()), new Color(200, 0, 0, 50), g);
        }""",
        """        if (o.getTower() != null) {
            this.data.renderGenericMap(o.getTower().getX(), o.getTower().getY(), Utilities.createRangeMap(o.getTower().getTowerFlags().getDistance()), new Color(200, 0, 0, 50), g);
        } else if (objectFlags.getTowerType() != null) {
            // TILTA-PATCH-21: the tower is not created yet (under construction), the radius is taken
            // from the flags, otherwise a selected tower under construction shows nothing
            rtr.objects.towerhead.towerheadflags.TowerHeadFlags tiltaHead =
                    o.getObjectFlags() == null ? null : rtr.tilta.TiltaTargeting.headFlagsFor(o);
            if (tiltaHead != null && tiltaHead.getDistance() > 0) {
                this.data.renderGenericMap(
                        o.getObjectX() + objectFlags.getTowerXOnBuilding(),
                        o.getObjectY() + objectFlags.getTowerYOnBuilding(),
                        Utilities.createRangeMap(tiltaHead.getDistance()),
                        new Color(200, 0, 0, 50), g);
            }
        }""",
    ),
]

# ---------------------------------------------------------------- tower targets
# A single point for getting tower candidates (TILTA-PATCH-20).
#
# The vanilla expression
#   this.mob.getMobsNearby(this.towerX, this.towerY, this.towerFlags.getDistance(),
#                          this.towerFlags.getTargetMobGroups())
# is repeated 37 times in 18 tower classes, both in findTargetMob and in verifyTargetMob.
# Both player requests (range under a beacon and ignoring carried mobs) touch exactly
# it, so the replacement is single and mechanical, like the profiler.
#
# BOTH kinds of occurrences must be replaced, the search and the check. If the radius is widened
# only in the search, the tower takes a far target and drops it right away on the check:
# the result is jitter instead of shooting.
TOWER_CANDIDATES_OLD = ("this.mob.getMobsNearby(this.towerX, this.towerY, "
                        "this.towerFlags.getDistance(), this.towerFlags.getTargetMobGroups())")
TOWER_CANDIDATES_NEW = ("rtr.tilta.TiltaTargeting.towerCandidates(this.tower, this.mob, "
                        "this.towerX, this.towerY, this.towerFlags) /* TILTA-PATCH-20 */")


def patch_tower_candidates(src_dir):
    mark = "TILTA-PATCH-20"
    total = 0
    files = 0
    for path in sorted((src_dir / "rtr/objects/towerhead").glob("Tower*.java")):
        text = path.read_text(encoding="utf-8")
        n = text.count(TOWER_CANDIDATES_OLD)
        if n == 0:
            continue
        if mark in text:
            print(f"  = {path.name}: {mark} уже есть, пропуск")
            continue
        path.write_text(text.replace(TOWER_CANDIDATES_OLD, TOWER_CANDIDATES_NEW), encoding="utf-8")
        total += n
        files += 1
    if files:
        print(f"  + цели башен: {total} мест в {files} классах ({mark})")
    return total


# ---------------------------------------------------------------- hot spots
# Cache of the village building types.
#
# ObjectBase.renderOverlayMessages is called for EVERY visible building in
# EVERY frame, and inside it walks the WHOLE list of map objects, including every
# wall segment, to collect the set of building types in the village. The type list
# is THE SAME for all buildings in a frame: it does not depend on whom
# it is computed for. The requiredSupportBuildings flag that enables this pass
# is set on 34 flag classes, i.e. on almost all housing and all towers.
#
# On a late save that is 300 visible buildings x 5000 objects x (two virtual
# calls + a linear ArrayList.contains) every frame. We compute it once per tick in
# ObjectModule.update: there is already a pass over objectArrayList with a ready
# isInRange() and getBaseType(), so the cache comes for free.
#
# The filter is reproduced VERBATIM, together with the vanilla typo: the condition
#   thisSubType == ABANDONED && thisSubType == DISMANTLE
# can never be true (a variable cannot equal two different constants
# at once), the author clearly meant ||. It must not be fixed here: that
# would change the tooltip behaviour, and the goal of the edit is only the cost, not the meaning.
# So the cache gets exactly what vanilla gets: the type of each object in range.
village_types_cache = [
    (
        """    public void update(boolean showIcons) throws SlickException {
        this.sortPriorityList();""",
        """    // TILTA-PATCH-19: the set of village building types, computed once
    // per tick instead of once per visible building in every frame.
    // EnumSet, not ArrayList: contains becomes a bit check instead of
    // a linear scan over forty elements.
    private final java.util.EnumSet<MapTilesLoader.TileSet> tiltaVillageTypes =
            java.util.EnumSet.noneOf(MapTilesLoader.TileSet.class);

    public java.util.EnumSet<MapTilesLoader.TileSet> getTiltaVillageTypes() {
        return this.tiltaVillageTypes;
    }

    // TILTA-PATCH-19: finished Summoning Houses, collected once per tick.
    //
    // The soul lure asks «where is the nearest house» from the ghost AI, and it used to
    // answer with a full pass over objectArrayList (1395 objects in the player save)
    // for every question. There are only a few houses on the map, so the list is tiny, and
    // it is collected in the pass update does anyway.
    private final ArrayList<ObjectBase> tiltaLanterns = new ArrayList<ObjectBase>();

    public ArrayList<ObjectBase> getTiltaLanterns() {
        return this.tiltaLanterns;
    }

    public void update(boolean showIcons) throws SlickException {
        this.tiltaVillageTypes.clear();
        this.tiltaLanterns.clear();
        this.sortPriorityList();""",
    ),
    (
        """        for (ObjectBase o : this.objectArrayList) {
            o.update(showIcons);
            ObjectFlags objectFlags = o.getObjectFlags();""",
        """        for (ObjectBase o : this.objectArrayList) {
            o.update(showIcons);
            ObjectFlags objectFlags = o.getObjectFlags();
            // TILTA-PATCH-19: the same filter that was in renderOverlayMessages
            if (o.isInRange()) {
                this.tiltaVillageTypes.add(objectFlags.getBaseType());
            }
            // TILTA-PATCH-19: list of summoning houses for the soul lure.
            //
            // The condition is not «BUILT» but «has a radius», and this is essential. The house must
            // keep calling souls DURING AN UPGRADE: SoulLanternFlags deliberately
            // sets in configConstruction the radius, the staff and the tank of the previous
            // stage, exactly like the vanilla BowTowerFlags. The BUILT check
            // cancelled this, and in the player save a house upgrading to the third
            // stage called no one with ten ghosts on the map.
            //
            // baseRange also cuts off the VERY FIRST construction: there configConstruction
            // does not set the radius at all, because there is nothing to call with yet: the building
            // does not actually exist. So the flags themselves tell whether the house works, and
            // it is enough to ask them here.
            if (objectFlags.getBaseRange() > 0
                    && (objectFlags.getBaseType() == MapTilesLoader.TileSet.SOUL_LANTERN
                        || objectFlags.getBaseType() == MapTilesLoader.TileSet.SOUL_LANTERN_UPGRADE_1
                        || objectFlags.getBaseType() == MapTilesLoader.TileSet.SOUL_LANTERN_UPGRADE_2)
                    && objectFlags.getSubType() != ObjectBase.ObjectSubType.ABANDONED
                    && objectFlags.getSubType() != ObjectBase.ObjectSubType.DISMANTLE) {
                this.tiltaLanterns.add(o);
            }""",
    ),
]

village_types_use = [
    (
        """        ArrayList<MapTilesLoader.TileSet> allTypesInVillage = new ArrayList<MapTilesLoader.TileSet>();
        if (this.objectFlags.getSubType() == ObjectSubType.BUILT && this.objectFlags.getRequiredSupportBuildings().size() > 0) {
            for (ObjectBase o : this.object.getObjectsArrayList()) {
                ObjectSubType thisSubType = o.getObjectFlags().getSubType();
                MapTilesLoader.TileSet thisBaseType = o.getObjectFlags().getBaseType();
                if (!o.isInRange() || thisSubType == ObjectSubType.ABANDONED && thisSubType == ObjectSubType.DISMANTLE || allTypesInVillage.contains((Object)thisBaseType)) continue;
                allTypesInVillage.add(thisBaseType);
            }""",
        """        // TILTA-PATCH-19: the village type list is taken from the module cache. It is the same
        // for all buildings in a frame, yet it cost a full pass over all map objects
        // for every visible building. The vanilla path is kept behind a switch,
        // so the behaviour can be compared one to one.
        java.util.Collection<MapTilesLoader.TileSet> allTypesInVillage =
                rtr.tilta.Tilta.perfOptimizations()
                        ? this.object.getTiltaVillageTypes()
                        : new ArrayList<MapTilesLoader.TileSet>();
        if (this.objectFlags.getSubType() == ObjectSubType.BUILT && this.objectFlags.getRequiredSupportBuildings().size() > 0) {
            if (!rtr.tilta.Tilta.perfOptimizations()) {
                for (ObjectBase o : this.object.getObjectsArrayList()) {
                    ObjectSubType thisSubType = o.getObjectFlags().getSubType();
                    MapTilesLoader.TileSet thisBaseType = o.getObjectFlags().getBaseType();
                    if (!o.isInRange() || thisSubType == ObjectSubType.ABANDONED && thisSubType == ObjectSubType.DISMANTLE || allTypesInVillage.contains((Object)thisBaseType)) continue;
                    allTypesInVillage.add(thisBaseType);
                }
            }""",
    ),
]

# The mob sort comparator was created anew every frame. The object itself
# is cheap, but it keeps the JIT from devirtualizing compare: every frame it is a new
# instance of an anonymous class, and the call site in TimSort stays megamorphic. Plus
# the WHOLE mob array is sorted (thousands on a late save), not only the visible ones.
# Only the allocation is fixed here: selecting the visible ones would require changing the
# render order, and that is no longer «the same semantics».
mob_sort_comparator = [
    (
        """    public void render(Graphics g, boolean paused, boolean hideUnderlay) throws SlickException {
        Collections.sort(this.mobArray, new Comparator<MobBase>(){

            @Override
            public int compare(MobBase m1, MobBase m2) {
                if (m1 == m2) {
                    return 0;
                }
                return (int)m1.getMobY() - (int)m2.getMobY();
            }
        });""",
        """    // TILTA-PATCH-19: the comparator moved into a static field
    private static final Comparator<MobBase> TILTA_BY_Y = new Comparator<MobBase>(){

        @Override
        public int compare(MobBase m1, MobBase m2) {
            if (m1 == m2) {
                return 0;
            }
            return (int)m1.getMobY() - (int)m2.getMobY();
        }
    };

    public void render(Graphics g, boolean paused, boolean hideUnderlay) throws SlickException {
        Collections.sort(this.mobArray, TILTA_BY_Y);""",
    ),
]

# Particle density versus screen resolution.
#
# Vanilla already compensates exactly one case: at worldScale == 1 the
# emitter rate is multiplied by 4, and the check inside is randomInt(rate) == 0, i.e.
# MORE means RARER. The idea is clear: at zoom 1 four times more tiles are visible,
# so there are four times more emitters, and the rate has to be throttled on each.
#
# But the visible area equals Display / worldScale, i.e. it depends on RESOLUTION too,
# while the compensation is tied only to zoom. At 3840x2160 with zoom 2 exactly
# as many tiles are visible as at 1920x1080 with zoom 1, but there is no compensation, and
# four times more particles are born. Each is new Particle + new Animation +
# one or two new Color, plus three sorts of the whole array on the particle thread.
#
# The formula computes directly from the area. The vanilla branch is NOT dropped, instead
# the maximum of the two is taken, and this is not overcaution but a required property:
# a larger rate value means FEWER particles, so the maximum guarantees that
# a performance edit can never add work anywhere. Only remove it.
#
# Without the maximum the formula failed exactly where nobody looked: at
# 1280x720 with zoom 1 the visible area is only 1.8 times the reference, while vanilla
# throttles fourfold, i.e. at 720p the mod WOULD HAVE DRAWN MORE PARTICLES than vanilla. This
# was caught by sim_particles.py, not by eye.
#
# At 1080p it matches vanilla exactly at any zoom: 1920x1080/2 gives
# 960*540 = the reference area -> x1, as in vanilla; 1920x1080/1 gives 2073600 =
# fourfold -> x4, exactly the vanilla *= 4. The difference starts only where vanilla
# did not compute at all: on screens larger than 1080p.
particle_area_norm = [
    (
        """    public void emit() {
        int modifiedRate = this.rate;
        if (ScaleControl.getWorldScale() == 1.0f) {
            modifiedRate *= 4;
        }""",
        """    // TILTA-PATCH-19: world area at 1920x1080 with zoom 2, the density reference
    private static final long TILTA_REFERENCE_AREA = 960L * 540L;

    public void emit() {
        int modifiedRate = this.rate;
        if (ScaleControl.getWorldScale() == 1.0f) {
            modifiedRate *= 4;
        }
        if (rtr.tilta.Tilta.perfNormalizeParticles()) {
            long visible = (long) ScaleControl.getWorldWidth() * (long) ScaleControl.getWorldHeight();
            long scaled = (long) this.rate * visible / TILTA_REFERENCE_AREA;
            if (scaled > (long) Integer.MAX_VALUE) {
                scaled = Integer.MAX_VALUE;
            }
            // maximum, not replacement: more rate = fewer particles, so the edit
            // physically cannot add work at any resolution
            if (scaled > (long) modifiedRate) {
                modifiedRate = (int) scaled;
            }
        }""",
    ),
]


# Breakdown by mob AI type.
#
# The Mob section turned out the most expensive in the frame by REAL measurements on the player's save
# (6.31 ms/frame out of 23.46, max 174 ms), and inside it there are a dozen different AIs. Without
# a breakdown it is unclear what to fix: work search, path search or something else.
#
# The measurement is in MobModule, NOT in MobBase, although the author's point around
# activeNode.execute() is exactly there (and, by the way, runs unconditionally: for
# every mob every tick it does two currentTimeMillis and a five-part string
# concatenation, needed only when 50 ms is exceeded). The reason for refusing is simple:
# MobBase is 4500 lines of decompile, rebuilding it for a measurement is a disproportionate
# risk of silently changing mob behaviour, and right after a crash that just happened
# such a trade is unacceptable. MobModule is already rebuilt for the comparator edit,
# so the insertion costs nothing here.
#
# The whole m.update() time is counted, not only execute(), i.e. the measurement is slightly
# wider than the author's. For answering «which AI eats the time» this is enough,
# and the node name is taken BEFORE update(), because the node may switch inside.
mob_ai_profile = [
    (
        """            MobBase m = this.mobArray.get(i);
            m.update();""",
        """            MobBase m = this.mobArray.get(i);
            // TILTA-PATCH-19: breakdown by AI type, only with profiling enabled
            long tiltaAiStart = 0L;
            rtr.mobs.ai.AIBase.AIName tiltaAiName = null;
            if (rtr.tilta.TiltaProf.enabled() && m.getActiveNode() != null) {
                tiltaAiName = m.getActiveNode().getAIName();
                tiltaAiStart = rtr.tilta.TiltaProf.nanos();
            }
            m.update();
            if (tiltaAiName != null) {
                rtr.tilta.TiltaProf.addAi(tiltaAiName.ordinal(), tiltaAiName.name(), tiltaAiStart);
            }""",
    ),
]

# Rendering of the selected work: the assignment list is a linear search.
#
# By real measurements this is THE most expensive render section (1.63 ms out of 4.06 ms for
# the whole render). The cause: for every visible tile assignedList.contains is done, and
# the list holds two coordinates for every mob with an assignment. With 1167 mobs
# and several thousand visible tiles that is millions of comparisons per frame.
#
# OrderedPair is a real flyweight: getOrderedPair returns an element of a
# 256x256 table created once, and equals/hashCode are not overridden. So
# reference comparison is correct, and the default hashCode is fine for HashSet, and
# contains becomes O(1) instead of O(n). The set is reused via a field so as
# not to allocate it every frame. Values may be null
# (getSecondaryCoordinates), HashSet allows that.
work_selection_set = [
    (
        """    public void render(Graphics g) throws SlickException {""",
        """    // TILTA-PATCH-19: a set instead of a list and reuse instead of allocation
    private final java.util.HashSet<OrderedPair> tiltaAssigned = new java.util.HashSet<OrderedPair>();

    public void render(Graphics g) throws SlickException {""",
    ),
    (
        """        ArrayList<OrderedPair> assignedList = new ArrayList<OrderedPair>();
        for (MobBase m : mobArray) {
            if (m.getAssignment() == null) continue;
            assignedList.add(m.getAssignment().getPrimaryCoordinates());
            assignedList.add(m.getAssignment().getSecondaryCoordinates());
        }""",
        """        java.util.Collection<OrderedPair> assignedList;
        if (rtr.tilta.Tilta.perfOptimizations()) {
            this.tiltaAssigned.clear();
            assignedList = this.tiltaAssigned;
        } else {
            assignedList = new ArrayList<OrderedPair>();
        }
        for (MobBase m : mobArray) {
            if (m.getAssignment() == null) continue;
            assignedList.add(m.getAssignment().getPrimaryCoordinates());
            assignedList.add(m.getAssignment().getSecondaryCoordinates());
        }""",
    ),
]


def patch_particle_wait(path):
    """
    Handshake of the main thread with the particle thread.

    Six places wait for a flag in a loop with Thread.sleep(2). The sleep granularity is 2 ms with
    a 16 ms frame, and there are up to four such waits per frame in each direction: even when
    the work is already done, a wait costs up to 2 ms, and in the worst case sleeping takes
    almost half a frame. At 3K the particle thread is late more often (four times more
    particles, and it sorts the whole array three times), so we end up there precisely
    on a large screen.

    We change it to LockSupport.parkNanos(250 us) — the same loop, the same semantics,
    eight times finer granularity. The whole try/catch is replaced, not just the
    sleep: parkNanos does not throw InterruptedException, and a leftover catch would not
    compile («exception is never thrown»).

    The flags are made volatile at the same time. In vanilla they are plain, and the loop's correctness
    rests only on Thread.sleep being a safepoint so the JIT does not
    hoist the read out of the loop. parkNanos is a blocking call too, so the behaviour
    would not change, but there is no reason to rely on that: volatile makes the wait
    correct by the specification and costs four atomic reads per frame.
    """
    mark = "TILTA-PATCH-19"
    text = path.read_text(encoding="utf-8")
    if mark in text:
        print(f"  = {path.name}: {mark} уже есть, пропуск")
        return
    old = """            try {
                Thread.sleep(2L);
            }
            catch (InterruptedException e) {
                e.printStackTrace();
            }"""
    new = ("            // TILTA-PATCH-19: granularity 0.25 ms instead of 2 ms\n"
           "            java.util.concurrent.locks.LockSupport.parkNanos(250000L);")
    n = text.count(old)
    if n != 6:
        sys.exit(f"ОШИБКА: в {path} ожидалось 6 ожиданий на Thread.sleep, найдено {n}")
    text = text.replace(old, new)
    for flag in ("particleThreadRunning", "particlesTopRendering",
                 "particlesBottomRendering", "particlesGUIRendering"):
        decl = f"    private boolean {flag} = false;"
        if decl not in text:
            sys.exit(f"ОШИБКА: в {path} не найдено объявление {flag}")
        text = text.replace(decl, f"    private volatile boolean {flag} = false;", 1)
    path.write_text(text, encoding="utf-8")
    print(f"  + {path.name}: {n} ожиданий и 4 флага ({mark})")


# ---------------------------------------------------------------- profiler
# The measurements in PlayState were placed by the game author HIMSELF, around every module in render()
# and update(), i.e. exactly where they are needed. They cannot be used for three
# reasons: they are enabled by a local variable profiling = false, they measure in
# MILLISECONDS (a frame at 60 fps is 16 ms for forty modules, almost all honestly
# show 0) and they print every measurement to the console (2400 lines per second,
# after which the output itself becomes the main slowdown).
#
# So the patch adds not a single new measurement point and moves not a single
# call: it mechanically swaps the body of the measurement. This is essential: any placement of
# our own would mean we measure something other than what actually runs.
#
#   boolean profiling = false        ->  boolean profiling = TiltaProf.enabled()
#   Utilities.startTimer()           ->  TiltaProf.start()
#   Utilities.endTimer("Name: ", cap) ->  TiltaProf.stop("Name", <is this render?>)
#
# Section names in vanilla are not unique ("Map: " occurs twice in render, and
# "Missile: " three times), so duplicates get the suffix #2, #3, otherwise two
# different sections would add up in one slot and the culprit would again be invisible.
def _profiler_transform(text):
    import re as _re

    split = text.index("    public void update(GameContainer gc")
    head, tail = text[:split], text[split:]
    seen = {}

    def swap(chunk, is_render):
        def end(m):
            raw = m.group(1).strip()
            while raw.endswith(":"):
                raw = raw[:-1].strip()
            n = seen.get(raw, 0) + 1
            seen[raw] = n
            label = raw if n == 1 else "%s#%d" % (raw, n)
            return 'rtr.tilta.TiltaProf.stop("%s", %s);' % (
                label, "true" if is_render else "false")

        chunk = _re.sub(r'Utilities\.endTimer\("([^"]*)",\s*profilingCap\);', end, chunk)
        chunk = chunk.replace("Utilities.startTimer();", "rtr.tilta.TiltaProf.start();")
        chunk = chunk.replace(
            "boolean profiling = false;",
            "boolean profiling = rtr.tilta.TiltaProf.enabled(); // TILTA-PATCH-18")
        return chunk

    return swap(head, True) + swap(tail, False)


def patch_profiler(path):
    mark = "TILTA-PATCH-18"
    text = path.read_text(encoding="utf-8")
    if mark in text:
        print(f"  = {path.name}: {mark} уже есть, пропуск")
        return
    out = _profiler_transform(text)
    # ALL measurements must be covered. If vanilla ever moves
    # even one call, better to fail the build than silently lose a section and then
    # hunt for the cause of "the sum does not add up in the frame".
    for leftover in ("Utilities.startTimer();", "Utilities.endTimer("):
        if leftover in out:
            sys.exit(f"ОШИБКА: в {path} остался ванильный замер {leftover!r}")
    if mark not in out:
        sys.exit(f"ОШИБКА: в {path} нет маркера {mark!r} после вставки")
    if out.count("TiltaProf.stop(") < 40:
        sys.exit(f"ОШИБКА: в {path} перекрыто всего {out.count('TiltaProf.stop(')} замеров, "
                 "ожидалось больше сорока — якорь ванили изменился")
    # Frame mark: one line at the start of render, before everything else.
    anchor = """        if (this.loadingRequired) {
            this.renderLoadScreen();
            return;
        }"""
    if anchor not in out:
        sys.exit(f"ОШИБКА: не найдено начало render() в {path}")
    out = out.replace(anchor, anchor + """
        // TILTA-PATCH-18: the full frame time is measured here, not as a sum of sections,
        // otherwise GPU wait and swap would not get into the measurement at all
        rtr.tilta.TiltaProf.frame();""", 1)
    path.write_text(out, encoding="utf-8")
    print(f"  + {path.name}: профилировщик подключён "
          f"({out.count('TiltaProf.stop(')} участков)")


# --- MONSTER PRESSURE ON CORRUPTION MONSTERS (TILTA-PATCH-39/40, 2.18.0)
# Pressure (PATCH-15) was only on the scheduled SpawnModule wave. The corruption spawns
# monsters in three more places: the defenders of a corrupted building under attack
# (ObjectBase.takeDamage), drones (the population cap in spawnDronesUpdate) and
# the monster of a retreating corruption (corruptionRetract). Events (blood rain,
# meteors, slime splitting) stay vanilla at the player's request.
corruption_building_pressure = [
    (
        """            int monsterAmount = height * width / 3;
            if (monsterAmount < 1) {
                monsterAmount = 1;
            }
""",
        """            int monsterAmount = height * width / 3;
            if (monsterAmount < 1) {
                monsterAmount = 1;
            }
            // TILTA-PATCH-39: monster pressure on the defenders of a corrupted building too
            monsterAmount = rtr.tilta.Tilta.pressureCount(monsterAmount);
""",
    ),
]
corruption_module_pressure = [
    (
        """            int totalDrones = corruptedBuildings.size() / 4 + this.corruptedTilesArray.size() / 2048 + 3;
""",
        """            int totalDrones = corruptedBuildings.size() / 4 + this.corruptedTilesArray.size() / 2048 + 3;
            totalDrones = rtr.tilta.Tilta.pressureCap(totalDrones); // TILTA-PATCH-40: pressure on the drone cap
""",
    ),
    (
        """            MobBase.MobType mobType = this.spawn.getValidMonsterSpawnTypes().get(Utilities.randomInt(this.spawn.getValidMonsterSpawnTypes().size()));
            this.mob.newMob(o.getX(), o.getY(), mobType, true);
""",
        """            // TILTA-PATCH-40: pressure on retreating corruption monsters too, each its own type
            int tiltaCount = rtr.tilta.Tilta.pressureCount(1);
            for (int tiltaIndex = 0; tiltaIndex < tiltaCount; ++tiltaIndex) {
                MobBase.MobType mobType = this.spawn.getValidMonsterSpawnTypes().get(Utilities.randomInt(this.spawn.getValidMonsterSpawnTypes().size()));
                this.mob.newMob(o.getX(), o.getY(), mobType, true);
            }
""",
    ),
]


# --- WATER CATAPULT MISSILES (TILTA-PATCH-41, 2.19.0)
# MissileModule and MissileFactory were moved into src by a fresh CFR 0.152 and checked against
# vanilla by a javap multiset: the only differences are in ECJ enum synthetics.
# New MissileType values go strictly at the end of the enum. Extending it is safe (checked
# with javap over the whole Core.jar): the game has no switch over MissileType, no arrays by its
# ordinal, EnumMap grows by itself, and the save writes and reads the constant NAME
# (MissileBase/MissileModule.loadMissile compare toString()). The only
# ordinal use is iterating types in the debug panel, which takes values().length.
# A prototype is mandatory for every type: getNewInstance without a prototype fails with an NPE.
catapult_missile_module = [
    (
        """        this.missileImages.put(MissileType.SPECIAL_MAIN_MENU, this.missileBaseSpriteSheet.getSprite(1, 2));
""",
        """        this.missileImages.put(MissileType.SPECIAL_MAIN_MENU, this.missileBaseSpriteSheet.getSprite(1, 2));
        // TILTA-PATCH-41: catapult balls are stone ball cells. Water tint comes from the missile render:
        // getSprite returns a shared Image; tinting it would recolor the stone ball and any shadow.
        this.missileImages.put(MissileType.WATER_CATAPULT_SHOT, this.missileBaseSpriteSheet.getSprite(0, 3));
        this.missileImages.put(MissileType.HEAVY_WATER_CATAPULT_SHOT, this.missileBaseSpriteSheet.getSprite(0, 3));
        this.missileImages.put(MissileType.REINFORCED_WATER_CATAPULT_SHOT, this.missileBaseSpriteSheet.getSprite(0, 3));
        this.missileImages.put(MissileType.ICE_CATAPULT_SHOT, this.missileBaseSpriteSheet.getSprite(3, 3));
""",
    ),
    (
        """        SPECIAL_MAIN_MENU(Text.getText("missileName.specialMainMenu"));
""",
        """        SPECIAL_MAIN_MENU(Text.getText("missileName.specialMainMenu")),
        // TILTA-PATCH-41: catapult missiles only at the end, vanilla ordinals do not shift.
        // TiltaText: without a line in text.yml Text.getText would return the key itself.
        WATER_CATAPULT_SHOT(rtr.tilta.TiltaText.get("missileName.waterCatapultShot")),
        HEAVY_WATER_CATAPULT_SHOT(rtr.tilta.TiltaText.get("missileName.heavyWaterCatapultShot")),
        REINFORCED_WATER_CATAPULT_SHOT(rtr.tilta.TiltaText.get("missileName.reinforcedWaterCatapultShot")),
        ICE_CATAPULT_SHOT(rtr.tilta.TiltaText.get("missileName.iceCatapultShot"));
""",
    ),
]

catapult_missile_factory = [
    (
        """        m = new MissileSpecialMainMenu();
        m.initMissile(0, 0);
        this.missileInstances.put(MissileModule.MissileType.SPECIAL_MAIN_MENU, m);
""",
        """        m = new MissileSpecialMainMenu();
        m.initMissile(0, 0);
        this.missileInstances.put(MissileModule.MissileType.SPECIAL_MAIN_MENU, m);
        // TILTA-PATCH-41: a prototype per stage: panels and vanilla target priority read its damage
        m = new rtr.missiles.catapult.MissileWaterCatapultShot();
        m.initMissile(0, 0);
        this.missileInstances.put(MissileModule.MissileType.WATER_CATAPULT_SHOT, m);
        m = new rtr.missiles.catapult.MissileHeavyWaterCatapultShot();
        m.initMissile(0, 0);
        this.missileInstances.put(MissileModule.MissileType.HEAVY_WATER_CATAPULT_SHOT, m);
        m = new rtr.missiles.catapult.MissileReinforcedWaterCatapultShot();
        m.initMissile(0, 0);
        this.missileInstances.put(MissileModule.MissileType.REINFORCED_WATER_CATAPULT_SHOT, m);
        m = new rtr.missiles.catapult.MissileIceCatapultShot();
        m.initMissile(0, 0);
        this.missileInstances.put(MissileModule.MissileType.ICE_CATAPULT_SHOT, m);
""",
    ),
]

# MissileBase is a CFR file (indent 4): it is edited, like the earlier PATCH-5/11,
# by anchors of the already patched src.
catapult_missile_base = [
    (
        """            // TILTA-PATCH-5: the global knob AND the aura of the beacon covering this tower
            float m = Tilta.towerDamageMultiplier() * Tilta.auraDamageFor(this.firingObject.getID());
""",
        """            // TILTA-PATCH-5: the global knob AND the aura of the beacon covering this tower
            // TILTA-PATCH-41: and the missile type multiplier (catapult), one scaleUp, no double rounding
            float m = Tilta.towerDamageMultiplier() * Tilta.auraDamageFor(this.firingObject.getID()) * this.tiltaShotDamageMultiplier();
""",
    ),
    (
        """    // TILTA-PATCH-11: flight range follows the aiming radius.
""",
        """    // TILTA-PATCH-41: own missile type damage multiplier over the common one; 1 for vanilla.
    // Public: the panels take it from the prototype to show the same damage.
    public float tiltaShotDamageMultiplier() {
        return 1.0F;
    }

    // TILTA-PATCH-11: flight range follows the aiming radius.
""",
    ),
]


# --- CATAPULT STATUSES ON MONSTERS (TILTA-PATCH-42, 2.19.0)
# «Icing» only for the four classes without allowThermal: the vanilla cold from
# ICE damage is unavailable to them. The method is protected, called from MobBase.moveMob; first
# the vanilla computation, then the multiplier and the vanilla lower bound 0.15.
# «Soaked» for the fire elemental: the regen counter zeroed before super does not reach
# healthRegenRate while the status holds. The anchor is the PATCH-37 insertion, so
# the call goes after patch_monster_health.
CATAPULT_STATUS_MARK = "TILTA-PATCH-42"
CHILLED_MONSTERS = ("FireElemental", "Specter", "SpecterChild", "Drone")
MONSTER_HP_ANCHOR = """        this.hitPointsMax = rtr.tilta.TiltaMonsters.hitPointsMax(this, this.hitPointsMax); // TILTA-PATCH-37: health multiplier
    }
"""
CHILLED_VELOCITY = """
    @Override
    protected void calculatedCurrentVelocity() {
        super.calculatedCurrentVelocity();
        this.currentVelocity = rtr.tilta.TiltaStatus.chilledVelocity(this, this.currentVelocity); // TILTA-PATCH-42: icing
    }
"""
soaked_fire_elemental = [
    (
        """            if (Utilities.randomInt(5) == 0 && this.weather.isRaining()) {
""",
        """            if (Utilities.randomInt(5) == 0 && (this.weather.isRaining() || rtr.tilta.TiltaStatus.isSoaked(this))) { // TILTA-PATCH-42: steam for the soaked one too
""",
    ),
    (
        MONSTER_HP_ANCHOR,
        MONSTER_HP_ANCHOR + CHILLED_VELOCITY + """
    @Override
    protected void updateStatistics() throws SlickException {
        if (rtr.tilta.TiltaStatus.isSoaked(this)) {
            this.healthRegenRateTick = 0; // TILTA-PATCH-42: a soaked elemental does not heal
        }
        super.updateStatistics();
    }
""",
    ),
]


def patch_catapult_statuses(src_dir: pathlib.Path):
    for name in CHILLED_MONSTERS:
        edits = soaked_fire_elemental if name == "FireElemental" else [
            (MONSTER_HP_ANCHOR, MONSTER_HP_ANCHOR + CHILLED_VELOCITY)]
        patch_extra(src_dir / f"rtr/mobs/monsters/{name}.java", edits, CATAPULT_STATUS_MARK)


# --- WATER CATAPULT: REGISTRATION AND MENU (TILTA-PATCH-43, 2.19.0)
# Four stages on rangePosition 99 (free since 2.16.0), a single path, like
# Static: BASE -> UPGRADE_1 -> UPGRADE_2 -> ICE. The head is its own sheet
# res/towers/waterCatapult.png (for ICE waterCatapultIce.png): TowerSpriteLoader is not
# touched, the tower sets the sheet itself in both constructors (TiltaHeadSheet, fallback is
# the sling head). The button goes into the only empty cell of the second towers page,
# right after the sling; the page becomes full.
catapult_tilesets = [
    (
        """        FOREMAN_POST(new rtr.map.tileSets.objects.ForemanPost(MapTilesLoader.access$0(98, 0), 0));""",
        """        FOREMAN_POST(new rtr.map.tileSets.objects.ForemanPost(MapTilesLoader.access$0(98, 0), 0)),
        // TILTA-PATCH-43: water catapult, rangePosition 99, the fourth stage is ice
        WATER_CATAPULT(new rtr.map.tileSets.objects.WaterCatapult(MapTilesLoader.access$0(99, 0), 0)),
        WATER_CATAPULT_UPGRADE_1(new rtr.map.tileSets.objects.WaterCatapult(MapTilesLoader.access$0(99, 1), 1)),
        WATER_CATAPULT_UPGRADE_2(new rtr.map.tileSets.objects.WaterCatapult(MapTilesLoader.access$0(99, 2), 2)),
        WATER_CATAPULT_UPGRADE_3_ICE(new rtr.map.tileSets.objects.WaterCatapult(MapTilesLoader.access$0(99, 3), 3));""",
    ),
]

catapult_tower_type = [
    (
        """        SOUL_ANCHOR, // TILTA-PATCH-5: throws the enemy into Cullis Gate""",
        """        SOUL_ANCHOR, // TILTA-PATCH-5: throws the enemy into Cullis Gate
        WATER_CATAPULT, // TILTA-PATCH-43: water catapult, sets its head itself (TiltaHeadSheet)""",
    ),
]

catapult_head_flags = [
    (
        """            this.towerHeadFlags.get((Object)TowerBase.TowerType.SOUL_ANCHOR).put((TowerBase.TowerUpgradeStage)subType, new SoulAnchorTowerHeadFlags((TowerBase.TowerUpgradeStage)subType));""",
        """            this.towerHeadFlags.get((Object)TowerBase.TowerType.SOUL_ANCHOR).put((TowerBase.TowerUpgradeStage)subType, new SoulAnchorTowerHeadFlags((TowerBase.TowerUpgradeStage)subType));
            // TILTA-PATCH-43: water catapult
            this.towerHeadFlags.get((Object)TowerBase.TowerType.WATER_CATAPULT).put((TowerBase.TowerUpgradeStage)subType, new WaterCatapultTowerHeadFlags((TowerBase.TowerUpgradeStage)subType));""",
    ),
]

catapult_object_flags = [
    (
        """            this.objectFlags.get((Object)MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_3_LIGHTNING).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SoulAnchorFlags(MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_3_LIGHTNING, (ObjectBase.ObjectSubType)subType));""",
        """            this.objectFlags.get((Object)MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_3_LIGHTNING).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.SoulAnchorFlags(MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_3_LIGHTNING, (ObjectBase.ObjectSubType)subType));
            // TILTA-PATCH-43: water catapult, four stages
            this.objectFlags.get((Object)MapTilesLoader.TileSet.WATER_CATAPULT).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.WaterCatapultFlags(MapTilesLoader.TileSet.WATER_CATAPULT, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.WATER_CATAPULT_UPGRADE_1).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.WaterCatapultFlags(MapTilesLoader.TileSet.WATER_CATAPULT_UPGRADE_1, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.WATER_CATAPULT_UPGRADE_2).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.WaterCatapultFlags(MapTilesLoader.TileSet.WATER_CATAPULT_UPGRADE_2, (ObjectBase.ObjectSubType)subType));
            this.objectFlags.get((Object)MapTilesLoader.TileSet.WATER_CATAPULT_UPGRADE_3_ICE).put((ObjectBase.ObjectSubType)subType, new rtr.objects.objectflags.towers.WaterCatapultFlags(MapTilesLoader.TileSet.WATER_CATAPULT_UPGRADE_3_ICE, (ObjectBase.ObjectSubType)subType));""",
    ),
]

# Two switches: loading from a save and a new tower.
catapult_object_base = [
    (
        """        } else if (t == TowerBase.TowerType.SOUL_ANCHOR) { // TILTA-PATCH-5
            this.tower = new rtr.objects.towerhead.TowerSoulAnchor(dataMap, this);""",
        """        } else if (t == TowerBase.TowerType.SOUL_ANCHOR) { // TILTA-PATCH-5
            this.tower = new rtr.objects.towerhead.TowerSoulAnchor(dataMap, this);
        } else if (t == TowerBase.TowerType.WATER_CATAPULT) { // TILTA-PATCH-43
            this.tower = new rtr.objects.towerhead.TowerWaterCatapult(dataMap, this);""",
    ),
    (
        """        } else if (towerType == TowerBase.TowerType.SOUL_ANCHOR) { // TILTA-PATCH-5
            this.tower = new rtr.objects.towerhead.TowerSoulAnchor(towerX, towerY, this);""",
        """        } else if (towerType == TowerBase.TowerType.SOUL_ANCHOR) { // TILTA-PATCH-5
            this.tower = new rtr.objects.towerhead.TowerSoulAnchor(towerX, towerY, this);
        } else if (towerType == TowerBase.TowerType.WATER_CATAPULT) { // TILTA-PATCH-43
            this.tower = new rtr.objects.towerhead.TowerWaterCatapult(towerX, towerY, this);""",
    ),
]

catapult_right_panel = [
    (
        """    private GUIPanelButton panelSoulAnchor; // TILTA-PATCH-5""",
        """    private GUIPanelButton panelSoulAnchor; // TILTA-PATCH-5
    private GUIPanelButton panelWaterCatapult; // TILTA-PATCH-43""",
    ),
    (
        """        this.panelSlingTower = new GUIPanelButton("panelSlingTower", 1, "slingTower", Text.getText("mapEditorPlayRightPanel.button.towers.slingTower"), false);
        this.guiButtons.add(this.panelSlingTower);""",
        """        this.panelSlingTower = new GUIPanelButton("panelSlingTower", 1, "slingTower", Text.getText("mapEditorPlayRightPanel.button.towers.slingTower"), false);
        this.guiButtons.add(this.panelSlingTower);
        // TILTA-PATCH-43: water catapult build button
        this.panelWaterCatapult = new GUIPanelButton("panelWaterCatapult", 1, "waterCatapult", Text.getText("mapEditorPlayRightPanel.button.magic.waterCatapult"), false);
        this.guiButtons.add(this.panelWaterCatapult);""",
    ),
    (
        """            this.panelSprayTower.render(this.g, this.mouse, this.x, this.y + 28 + (yShift += this.panelSlingTower.getHeight()), this.object.objectCount(MapTilesLoader.TileSet.SPRAY_TOWER, true), false, debug);""",
        """            // TILTA-PATCH-43: catapult next to the sling, the rest shifted one cell down
            this.panelWaterCatapult.render(this.g, this.mouse, this.x, this.y + 28 + (yShift += this.panelSlingTower.getHeight()), this.object.objectCount(MapTilesLoader.TileSet.WATER_CATAPULT, true), false, debug);
            this.panelSprayTower.render(this.g, this.mouse, this.x, this.y + 28 + (yShift += this.panelWaterCatapult.getHeight()), this.object.objectCount(MapTilesLoader.TileSet.SPRAY_TOWER, true), false, debug);""",
    ),
    (
        """            yShift += this.panelSupportBeacon.getHeight();
            yShift = this.renderBlankPanels(1, this.x, this.y, yShift, this.g);""",
        """            yShift += this.panelSupportBeacon.getHeight(); // TILTA-PATCH-43: the catapult took the last empty cell""",
    ),
]

catapult_play_state = [
    (
        """        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelSlingTower")) {
            this.gui.getGUIData().setPlacementObject(MapTilesLoader.TileSet.SLING_TOWER, ObjectBase.ObjectSubType.CONSTRUCTION, ObjectBase.ObjectSubType.BUILT);
            this.gui.select(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelSlingTower");
            sound.playSound(SoundModule.SoundType.BUTTON_CLICK);
        }
""",
        """        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelSlingTower")) {
            this.gui.getGUIData().setPlacementObject(MapTilesLoader.TileSet.SLING_TOWER, ObjectBase.ObjectSubType.CONSTRUCTION, ObjectBase.ObjectSubType.BUILT);
            this.gui.select(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelSlingTower");
            sound.playSound(SoundModule.SoundType.BUTTON_CLICK);
        }
        // TILTA-PATCH-43: water catapult placement
        if (this.gui.intersects(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelWaterCatapult")) {
            this.gui.getGUIData().setPlacementObject(MapTilesLoader.TileSet.WATER_CATAPULT, ObjectBase.ObjectSubType.CONSTRUCTION, ObjectBase.ObjectSubType.BUILT);
            this.gui.select(GUIControllerBase.GUIPanel.PLAY_STATE_RIGHT_PANEL, "panelWaterCatapult");
            sound.playSound(SoundModule.SoundType.BUTTON_CLICK);
        }
""",
    ),
]

# Hover: RightObjectDescriptionPanel, anchors by the CFR output (indent 4), like
# the earlier PATCH-27/29.
catapult_hover = [
    (
        """            } else if (intersectingButton.equals("panelSlingTower")) {
                this.setHighlightedObject(MapTilesLoader.TileSet.SLING_TOWER);""",
        """            } else if (intersectingButton.equals("panelSlingTower")) {
                this.setHighlightedObject(MapTilesLoader.TileSet.SLING_TOWER);
            } else if (intersectingButton.equals("panelWaterCatapult")) { // TILTA-PATCH-43
                this.setHighlightedObject(MapTilesLoader.TileSet.WATER_CATAPULT);""",
    ),
]


# --- WATER CATAPULT: PANELS (TILTA-PATCH-44, 2.19.0)
# Damage in both panels uses the missile type multiplier of the prototype
# (MissileBase.tiltaShotDamageMultiplier): for the catapult it is catapult.damage, for
# vanilla missiles 1.0, and for them the numbers do not change by a single unit: the same
# scaleUp with the same product. The DMG line is the same product. Plus the
# catapult line in the selected building panel: water in shots, ice, rain.
# Both files are Fernflower (indent 3), anchors by the patched src, like PATCH-29.
catapult_damage_hover = [
    (
        """                    Text.setVariableText("damageMinimum", Tilta.displayDamage(towerMissle.getDamageTypesMin().get(d)));
                    Text.setVariableText("damageMaximum", Tilta.displayDamage(towerMissle.getDamageTypesMax().get(d)));""",
        """                    // TILTA-PATCH-44: and the missile type multiplier (catapult.damage)
                    Text.setVariableText("damageMinimum", Tilta.displayDamage(towerMissle.getDamageTypesMin().get(d), towerMissle.tiltaShotDamageMultiplier()));
                    Text.setVariableText("damageMaximum", Tilta.displayDamage(towerMissle.getDamageTypesMax().get(d), towerMissle.tiltaShotDamageMultiplier()));""",
    ),
    (
        """                        Text.setVariableText("damageMinimum", Tilta.displayDamage(towerSubMissile.getDamageTypesMin().get(d)));
                        Text.setVariableText("damageMaximum", Tilta.displayDamage(towerSubMissile.getDamageTypesMax().get(d)));""",
        """                        Text.setVariableText("damageMinimum", Tilta.displayDamage(towerSubMissile.getDamageTypesMin().get(d), towerSubMissile.tiltaShotDamageMultiplier()));
                        Text.setVariableText("damageMaximum", Tilta.displayDamage(towerSubMissile.getDamageTypesMax().get(d), towerSubMissile.tiltaShotDamageMultiplier()));""",
    ),
    (
        """            String tiltaModifiers = Tilta.modifierLine(tiltaDamageApplies, tiltaHitsMobs, tiltaHitsMobs);""",
        """            String tiltaModifiers = Tilta.modifierLine(tiltaDamageApplies, tiltaHitsMobs, tiltaHitsMobs,
                towerMissle == null ? 1.0F : towerMissle.tiltaShotDamageMultiplier()); // TILTA-PATCH-44""",
    ),
]

catapult_damage_selected = [
    (
        """                                + Tilta.displayDamage(towerMissle.getDamageTypesMin().get(d)) // TILTA-PATCH
                                + "-"
                                + Tilta.displayDamage(towerMissle.getDamageTypesMax().get(d))""",
        """                                + Tilta.displayDamage(towerMissle.getDamageTypesMin().get(d), towerMissle.tiltaShotDamageMultiplier()) // TILTA-PATCH-44: with the missile type multiplier
                                + "-"
                                + Tilta.displayDamage(towerMissle.getDamageTypesMax().get(d), towerMissle.tiltaShotDamageMultiplier())""",
    ),
    (
        """                                    + Tilta.displayDamage(towerSubMissile.getDamageTypesMin().get(d)) // TILTA-PATCH
                                    + "-"
                                    + Tilta.displayDamage(towerSubMissile.getDamageTypesMax().get(d))""",
        """                                    + Tilta.displayDamage(towerSubMissile.getDamageTypesMin().get(d), towerSubMissile.tiltaShotDamageMultiplier()) // TILTA-PATCH
                                    + "-"
                                    + Tilta.displayDamage(towerSubMissile.getDamageTypesMax().get(d), towerSubMissile.tiltaShotDamageMultiplier())""",
    ),
    (
        """                    String tiltaMods = Tilta.modifierLine(tiltaDamageApplies, tiltaHitsMobs, tiltaHitsMobs);""",
        """                    String tiltaMods = Tilta.modifierLine(tiltaDamageApplies, tiltaHitsMobs, tiltaHitsMobs,
                        tiltaMissile == null ? 1.0F : tiltaMissile.tiltaShotDamageMultiplier());""",
    ),
    (
        """                    // TILTA-PATCH-14: mode and actual gate state on Soul Anchor""",
        """                    // TILTA-PATCH-44: water in shots, ice and rain of the water catapult
                    if (selectedObject.getTower() instanceof rtr.objects.towerhead.TowerWaterCatapult) {
                        String tiltaCatapult = ((rtr.objects.towerhead.TowerWaterCatapult)selectedObject.getTower()).tiltaPanelLine();
                        if (tiltaCatapult != null) {
                            this.font.drawString((float)(this.x + 315), (float)(this.y + row3ListY + 31), tiltaCatapult, FontType.BODY, 1);
                            row3ListY += 12; // like the multipliers line: at ICE the panel is nearly full
                        }
                    }

                    // TILTA-PATCH-14: mode and actual gate state on Soul Anchor""",
    ),
    # The water carrier hiring widget would lie on top of the catapult lines in the right column;
    # water carriers are hired in the shared professions panel. Only for the catapult: the outpost
    # U2 (bow + rangers) is also a tower with workers, its widget is as in vanilla.
    (
        """                } else if (objectJobType != MobJobBase.MobJobType.NONE) {
                    this.desiredWorkerDecrease.render(this.g, this.mouse, this.x + 420, this.y + 33, debug);
                    this.desiredWorkerIncrease.render(this.g, this.mouse, this.x + 440, this.y + 33, debug);""",
        """                } else if (objectJobType != MobJobBase.MobJobType.NONE && selectedObject.getTower() instanceof rtr.objects.towerhead.TowerWaterCatapult) { // TILTA-PATCH-44: for the catapult this column is taken by its block
                } else if (objectJobType != MobJobBase.MobJobType.NONE) {
                    this.desiredWorkerDecrease.render(this.g, this.mouse, this.x + 420, this.y + 33, debug);
                    this.desiredWorkerIncrease.render(this.g, this.mouse, this.x + 440, this.y + 33, debug);""",
    ),
]

# --- CATAPULT BUCKETS UNDER LOCK (TILTA-PATCH-45, 2.19.1)
# The player: buckets delivered to the catapult must not be carried away again. The source both for
# redistribution to farms and the purifier (AIRedistributeResources, the water carrier and
# the organizer take only full buckets, isFullResourceAvailable) and for couriers
# (AIUtilities.createLowestPriorityStorageListHashMap) is decided by isResourceAvailable.
# The lock is the first line of both: other paths (demolition, charging the tower by bucket trips)
# are not affected by it; a tower being demolished and a ruin give their buckets away.
catapult_bucket_lock = [
    (
        """    public boolean isResourceAvailable(ResourceModule.ResourceType resourceType) {
""",
        """    public boolean isResourceAvailable(ResourceModule.ResourceType resourceType) {
        // TILTA-PATCH-45: catapult buckets are not carried away (redistribution to farms, couriers)
        if (rtr.objects.objectflags.towers.WaterCatapultFlags.keepsBuckets(this.objectFlags, resourceType, this.beDismantled)) {
            return false;
        }
""",
    ),
    (
        """    public boolean isFullResourceAvailable(ResourceModule.ResourceType resourceType) {
""",
        """    public boolean isFullResourceAvailable(ResourceModule.ResourceType resourceType) {
        // TILTA-PATCH-45: the water carrier and the organizer do not carry away full catapult buckets either
        if (rtr.objects.objectflags.towers.WaterCatapultFlags.keepsBuckets(this.objectFlags, resourceType, this.beDismantled)) {
            return false;
        }
""",
    ),
]

# --- TARGET BUTTON ONLY WHERE IT WORKS (TILTA-PATCH-46, 2.19.2)
# The player: the recombobulator has a target choice, while it works on its own golems.
# The gate was canTargetMob, which is true for everyone who targets mobs: the recombobulator (GOLEM),
# Static and Banish (cannot do a favourite target), corrupted towers (hostile). Now the button,
# the Target line and the click go by TiltaTargeting.hasFavourite: exactly the towers with pickFavourite.
favourite_gate_panel = [
    (
        """        if (selectedObject.getTower() != null
                && selectedObject.getTower().getTowerFlags() != null
                && selectedObject.getTower().getTowerFlags().canTargetMob()) {
            // TILTA-PATCH-3: the label itself moved down, to the damage block
""",
        """        if (rtr.tilta.TiltaTargeting.hasFavourite(selectedObject.getTower())) { // TILTA-PATCH-46: not canTargetMob, the recombobulator targets its own golems
            // TILTA-PATCH-3: the label itself moved down, to the damage block
""",
    ),
    (
        """                    if (selectedObject.getTower().getTowerFlags() != null && selectedObject.getTower().getTowerFlags().canTargetMob()) {
""",
        """                    if (rtr.tilta.TiltaTargeting.hasFavourite(selectedObject.getTower())) { // TILTA-PATCH-46: the Target line in the same place as the button
""",
    ),
]
favourite_gate_click = [
    (
        """            if (tiltaSelected != null && tiltaSelected.getTower() != null) {
                tiltaSelected.getTower().cycleTiltaFavourite(rightClick);
""",
        """            if (tiltaSelected != null && rtr.tilta.TiltaTargeting.hasFavourite(tiltaSelected.getTower())) { // TILTA-PATCH-46: the click in the same place as the button
                tiltaSelected.getTower().cycleTiltaFavourite(rightClick);
""",
    ),
]

# --- MOD BUILDING TOGGLES (TILTA-PATCH-47, 2.20.0)
# Keys <building>.enabled in tilta.properties, decided by rtr.tilta.TiltaBuildMenu.
# A disabled building is absent from the build menu: an empty cell instead of the button, and
# the page layout does not shift (buttons do not jump on toggling). The button is not
# drawn at all: its click box is removed every frame by hideButtonsAndMasks, and put back
# only by render, so there is neither a click nor a hover description. The config
# is reread on the fly, so the click and the hover check the toggle themselves too
# (the click box from the previous frame is still there), and a placement started before disabling is cancelled
# by the very first click on the map, like cancelTasks. Existing buildings keep working, saves
# load. verify.py checks all the points.
def _build_toggle_render(context, indent, button, tile, y):
    """The render line of a mod build button in RightPanel -> through the toggle."""
    old = (f"{context}{indent}this.{button}.render(this.g, this.mouse, this.x, {y}, "
           f"this.object.objectCount(MapTilesLoader.TileSet.{tile}, true), false, debug);")
    new = (f"{context}{indent}this.tiltaBuildButton(this.{button}, MapTilesLoader.TileSet.{tile}, "
           f"this.x, {y}, debug); // TILTA-PATCH-47")
    return old, new


build_toggle_right_panel = [
    (
        """    private int renderBlankPanels(int i, int x, int y, int yShift, Graphics g) {
""",
        """    // TILTA-PATCH-47: a mod building disabled in tilta.properties is an empty cell instead of a button.
    // The button is not drawn: its click box is removed every frame by hideButtonsAndMasks, and put back
    // only by render, so there is neither a click nor a hover description.
    private void tiltaBuildButton(GUIPanelButton button, MapTilesLoader.TileSet type, int x, int y, boolean debug) {
        if (rtr.tilta.TiltaBuildMenu.allows(type)) {
            button.render(this.g, this.mouse, x, y, this.object.objectCount(type, true), false, debug);
        } else {
            this.renderBlankPanels(1, x, y - 28, 0, this.g);
        }
    }

    private int renderBlankPanels(int i, int x, int y, int yShift, Graphics g) {
""",
    ),
    # the foreman lodge is drawn in both Civics layouts by the same line: anchor on the comment above
    _build_toggle_render("                // TILTA-PATCH-29: foreman lodge in the last empty cell of Civics\n",
                         "                ", "panelForemanPost", "FOREMAN_POST", "this.y + 28 + yShift"),
    _build_toggle_render("                // TILTA-PATCH-29: foreman lodge on the second Civics page\n",
                         "                ", "panelForemanPost", "FOREMAN_POST", "this.y + 28 + yShift"),
    _build_toggle_render("", "            ", "panelWaterCatapult", "WATER_CATAPULT",
                         "this.y + 28 + (yShift += this.panelSlingTower.getHeight())"),
    _build_toggle_render("", "            ", "panelSupportBeacon", "SUPPORT_BEACON",
                         "this.y + 28 + (yShift += this.panelStaticTower.getHeight())"),
    _build_toggle_render("", "            ", "panelCorpseReclaimer", "CORPSE_RECLAIMER",
                         "this.y + 28 + (yShift += this.panelRecombobulatorTower.getHeight())"),
    _build_toggle_render("", "            ", "panelSoulAnchor", "SOUL_ANCHOR", "this.y + 28 + yShift"),
    _build_toggle_render("", "            ", "panelSoulLantern", "SOUL_LANTERN", "this.y + 28 + yShift"),
    # the camp is on the second Civics page of both layouts: anchor on the line above
    _build_toggle_render("                // TILTA-PATCH-21: road camp on Civics, next to the Way Maker Shack (Skirmish: PATCH-48)\n",
                         "                ", "panelRoadCamp", "ROAD_CAMP", "this.y + 28 + yShift"),
    _build_toggle_render("                this.backPage = GUIEnums.GUIPanelPage.RIGHT_CATEGORY_BUILD_1;\n",
                         "                ", "panelRoadCamp", "ROAD_CAMP", "this.y + 28 + yShift"),
]

build_toggle_play_state = [
    (
        """    private void controlsMousePressedRightPanel(boolean rightClick) throws SlickException {
""",
        """    private void controlsMousePressedRightPanel(boolean rightClick) throws SlickException {
        // TILTA-PATCH-47: the build button spot of a mod building disabled in tilta.properties places nothing.
        // It is not drawn then, but the config is reread live: the click box from the last frame remains.
        if (rtr.tilta.TiltaBuildMenu.hidden(this.gui.getRightPanel().getIntersects())) {
            return;
        }
""",
    ),
    (
        """        if (this.gui.getGUIData().getInterfaceMode() == GUIEnums.InterfaceMode.OBJECT) {
            if (this.gui.getGUIData().getPlacementObjectType() == MapTilesLoader.TileSet.CASTLE_1) {
""",
        """        // TILTA-PATCH-47: placement of a building disabled live is cancelled by the first click, like cancelTasks
        if (this.gui.getGUIData().getInterfaceMode() == GUIEnums.InterfaceMode.OBJECT
                && !rtr.tilta.TiltaBuildMenu.allows(this.gui.getGUIData().getPlacementObjectType())) {
            this.cancelTasks();
        }
        if (this.gui.getGUIData().getInterfaceMode() == GUIEnums.InterfaceMode.OBJECT) {
            if (this.gui.getGUIData().getPlacementObjectType() == MapTilesLoader.TileSet.CASTLE_1) {
""",
    ),
]

# Hover: anchors by the CFR output (indent 4), like PATCH-43.
build_toggle_hover = [
    # CFR built the vanilla chain as if (there is a button) { if/else if ... } else { reset }.
    # The toggle check goes before the chain: the reset without a button is the first branch,
    # as it was in vanilla, the toggle is the second, and the chain itself moves into an else block
    # (javac gives the same bytecode for else { if ... } as for else if). A second edit
    # removes the outer else with the reset, which became redundant.
    (
        """        if (intersectingButton != null && intersectsMask) {
            if (intersectingButton.equals("panelAncillary")) {
""",
        """        if (intersectingButton == null || !intersectsMask) {
            this.resetHighlightedObject();
        } else if (rtr.tilta.TiltaBuildMenu.hidden(intersectingButton)) { // TILTA-PATCH-47: a disabled mod building, without a description
            this.resetHighlightedObject();
        } else {
            if (intersectingButton.equals("panelAncillary")) {
""",
    ),
    (
        """            }
        } else {
            this.resetHighlightedObject();
        }
    }

    public ObjectFlags getHighlightedObject() {""",
        """            }
        }
    }

    public ObjectFlags getHighlightedObject() {""",
    ),
]

# --- ONE DAMAGE BLOCK FOR A SECOND MISSILE (TILTA-PATCH-49, 2.20.7 catapult, 2.20.8 every tower)
# A tower with a second missile got two headed blocks, Charged and Uncharged Damage, with a gap
# after each. Our lines (multipliers, water/ice/rain, Target, the beacon aura) sit under them and
# ran off the fixed-height panel: Ice Catapult in 2.20.6, Ice Ballista in 2.20.7. Now the second
# missile is an "Uncharged" line right under the first block: minus a heading and a gap, 28 px.
# The water catapult is ours and reads Damage, Ice and Water, as the player asked. Applied after
# every other edit: the anchors are the final text of this block.
catapult_damage_block = [
    (
        """                        if (towerSubMissile != null) {
                            this.font.drawString(this.x + 315, this.y + row3ListY + 31, Text.getText("playSelectedObjectPanel.chargedDamage"), Text.FontType.BODY, 2);
""",
        """                        // TILTA-PATCH-49: one damage block for every tower with a second missile. Two headed
                        // blocks with a gap after each did not fit above our own lines (Ice Catapult, Ice
                        // Ballista): the second missile is an "Uncharged" line under the first. The water
                        // catapult is ours and reads Damage, Ice and Water (2.20.7).
                        boolean tiltaCatapult = selectedObject.getTower() instanceof rtr.objects.towerhead.TowerWaterCatapult;
                        if (towerSubMissile != null && !tiltaCatapult) {
                            this.font.drawString(this.x + 315, this.y + row3ListY + 31, Text.getText("playSelectedObjectPanel.chargedDamage"), Text.FontType.BODY, 2);
""",
    ),
    (
        """                        row3ListY += 12;
                        if (towerSubMissile != null) {
                            this.font.drawString(this.x + 315, this.y + row3ListY + 31, Text.getText("playSelectedObjectPanel.unchargedDamage"), Text.FontType.BODY, 2);
                            row3ListY += 16;
""",
        """                        if (towerSubMissile == null) {
                            row3ListY += 12;
                        }
                        if (towerSubMissile != null) {
""",
    ),
    (
        """                            for (MobBase.DamageType d : towerSubMissile.getDamageTypesMax().keySet()) {
                                this.font.drawString(this.x + 315, this.y + row3ListY + 31, "$GRE1"
""",
        """                            for (MobBase.DamageType d : towerSubMissile.getDamageTypesMax().keySet()) {
                                this.font.drawString(this.x + 315, this.y + row3ListY + 31, (tiltaCatapult ? "$GRE1" : "$GRE1Uncharged ")
""",
    ),
]

# --- TILTA MULTIPLIERS LINE LAST, ONLY IF IT FITS (TILTA-PATCH-50, 2.20.8)
# The "Tilta: DMG x.. RNG x.. SPD x.." line is the same on every tower, and the damage numbers
# above it already include the multipliers. It moves to the end of our lines and is drawn only
# while it still ends above the panel frame (TiltaPanel.lastLineTop), so no combination of
# damage blocks, Target and the beacon line runs off the panel again.
multipliers_line_last = [
    (
        """                    if (tiltaMods != null) {
                        this.font.drawString((float)(this.x + 315), (float)(this.y + row3ListY + 31), tiltaMods, FontType.BODY, 1);
                        row3ListY += 12;
                    }
""",
        """                    // TILTA-PATCH-50: the multipliers line is drawn last, after the beacon line below
""",
    ),
    (
        """                        row3ListY += 12; // a text line, see the one above (2.20.7)
                    }
""",
        """                        row3ListY += 12; // a text line, see the one above (2.20.7)
                    }

                    // The multipliers line goes last, and only while it still fits above the panel frame:
                    // it is the same on every tower and the numbers above already include it.
                    if (tiltaMods != null && row3ListY <= rtr.tilta.TiltaPanel.lastLineTop(this.panel.getHeight())) {
                        this.font.drawString((float)(this.x + 315), (float)(this.y + row3ListY + 31), tiltaMods, FontType.BODY, 1);
                        row3ListY += 12;
                    }
""",
    ),
]

# --- SUMMONING HOUSE AND ROAD CAMP IN THEIR TABS (TILTA-PATCH-48, 2.20.3)
# Both landed on Defense > Miscellaneous only because it had a free cell. The house now
# goes to Magic (PATCH-16), the camp to Civics next to the Way Maker Shack and the foreman
# lodge (PATCH-21). In Skirmish the first Civics page has no Courier Station and holds six
# buildings with the lodge, so the camp opens a second page there, built like the
# non-Skirmish one. Before PATCH-47: its toggle line rewrites the camp drawn here.
civics_skirmish_second_page = [
    (
        """                this.lastPage = null;
                this.nextPage = null;
                this.backPage = GUIEnums.GUIPanelPage.RIGHT_CATEGORY_BUILD_1;
                this.panelAncillary.render(""",
        """                this.lastPage = null;
                this.nextPage = GUIEnums.GUIPanelPage.RIGHT_CIVICS_2; // TILTA-PATCH-48: the road camp is on the second page
                this.backPage = GUIEnums.GUIPanelPage.RIGHT_CATEGORY_BUILD_1;
                this.panelAncillary.render(""",
    ),
    (
        """                yShift += this.panelForemanPost.getHeight();
            }
        } else {""",
        """                yShift += this.panelForemanPost.getHeight();
            }
            // TILTA-PATCH-48: the second Skirmish Civics page, only for the road camp
            if (this.panelCurrentPage == GUIEnums.GUIPanelPage.RIGHT_CIVICS_2) {
                this.lastPage = GUIEnums.GUIPanelPage.RIGHT_CIVICS_1;
                this.nextPage = null;
                this.backPage = GUIEnums.GUIPanelPage.RIGHT_CATEGORY_BUILD_1;
                this.panelRoadCamp.render(this.g, this.mouse, this.x, this.y + 28 + yShift, this.object.objectCount(MapTilesLoader.TileSet.ROAD_CAMP, true), false, debug);
                yShift += this.panelRoadCamp.getHeight();
                yShift = this.renderBlankPanels(5, this.x, this.y, yShift, this.g);
            }
        } else {""",
    ),
]

if __name__ == "__main__":
    print("Патчи Tilta:")
    thf = SRC / "rtr/objects/towerhead/towerheadflags/TowerHeadFlags.java"
    mb = SRC / "rtr/missiles/MissileBase.java"
    if MARK not in mb.read_text(encoding="utf-8"):
        add_field(mb)
    patch(thf, tower_head_flags, need_import="import rtr.tilta.Tilta;")
    patch(mb, missile_base, need_import="import rtr.tilta.Tilta;")
    patch(
        SRC / "rtr/gui/states/shared/RightObjectDescriptionPanel.java",
        right_object_description_panel,
        need_import="import rtr.tilta.Tilta;",
    )
    patch(
        SRC / "rtr/gui/states/playstate/SelectedObjectPanel.java",
        selected_object_panel,
        need_import="import rtr.tilta.Tilta;",
    )

    # --- new tower
    tb = SRC / "rtr/objects/towerhead/TowerBase.java"
    patch(SRC / "rtr/map/MapTilesLoader.java", map_tiles_loader)
    patch(tb, tower_base_enum + tower_base_aura, need_import="import rtr.tilta.Tilta;")
    add_aura_field(tb)
    patch(SRC / "rtr/objects/towerhead/towerheadflags/TowerHeadFlagFactory.java", tower_head_flag_factory)
    patch(SRC / "rtr/objects/objectflags/ObjectFlagFactory.java", object_flag_factory)
    patch(SRC / "rtr/objects/ObjectBase.java", object_base_tower)

    # --- target priority
    add_targeting_members(tb)
    patch_extra(tb, tower_base_targeting, "TILTA-PATCH: favourite target of this tower")
    for name in SHOOTING_TOWERS:
        f = SRC / f"rtr/objects/towerhead/{name}.java"
        if not f.exists():
            sys.exit(f"ОШИБКА: нет {f} — положи декомпилят в src/")
        patch_extra(f, [(TARGETING_ANCHOR, TARGETING_INSERT)], "TILTA-PATCH: priority by the selected mob type")
    patch_extra(SRC / "rtr/gui/states/playstate/SelectedObjectPanel.java",
                selected_object_panel_targeting, "TILTA-PATCH: favourite target cycling")
    patch_extra(SRC / "rtr/states/PlayState.java",
                play_state_targeting, "TILTA-PATCH: favourite target cycling")
    patch_extra(SRC / "rtr/gui/states/playstate/RightPanel.java",
                right_panel_beacon, "TILTA-PATCH: beacon build button")
    patch_extra(SRC / "rtr/states/PlayState.java",
                play_state_beacon, "TILTA-PATCH: beacon placement")

    # --- second tower
    M2 = "TILTA-PATCH-2"
    patch_extra(SRC / "rtr/map/MapTilesLoader.java", map_tiles_loader_reclaimer, M2)
    patch_extra(tb, tower_base_enum_reclaimer, M2)
    patch_extra(SRC / "rtr/objects/towerhead/towerheadflags/TowerHeadFlagFactory.java", tower_head_flag_factory_reclaimer, M2)
    patch_extra(SRC / "rtr/objects/objectflags/ObjectFlagFactory.java", object_flag_factory_reclaimer, M2)
    patch_extra(SRC / "rtr/objects/ObjectBase.java", object_base_reclaimer, M2)
    patch_extra(SRC / "rtr/gui/states/playstate/RightPanel.java", right_panel_reclaimer, M2)
    patch_extra(SRC / "rtr/states/PlayState.java", play_state_reclaimer, M2)

    # --- fixes from screenshots
    M3 = "TILTA-PATCH-3"
    patch_extra(SRC / "rtr/gui/states/playstate/SelectedObjectPanel.java", selected_object_panel_fix, M3)
    patch_extra(SRC / "rtr/gui/states/shared/RightObjectDescriptionPanel.java", right_object_description_fix, M3)

    # --- tooltip above the cursor and placing the icon on the line
    M4 = "TILTA-PATCH-4"
    patch_extra(SRC / "rtr/gui/buttons/GUIToolTipOverlay.java", tooltip_overlay, M4,
                need_import="import rtr.font.Text.FontType;")
    patch_extra(SRC / "rtr/gui/buttons/GUIButton.java", gui_button_tooltip, M4)
    patch_extra(SRC / "rtr/gui/states/playstate/SelectedObjectPanel.java", selected_object_panel_fix2, M4)

    # --- third tower and upgrade stages for the first two
    M5 = "TILTA-PATCH-5"
    patch_extra(SRC / "rtr/map/MapTilesLoader.java", soul_anchor_tilesets, M5)
    patch_extra(tb, soul_anchor_tower_type, M5)
    patch_extra(SRC / "rtr/objects/towerhead/towerheadflags/TowerHeadFlagFactory.java", soul_anchor_head_flags, M5)
    patch_extra(SRC / "rtr/objects/objectflags/ObjectFlagFactory.java", soul_anchor_object_flags, M5)
    patch_extra(SRC / "rtr/objects/ObjectBase.java", soul_anchor_object_base, M5)
    patch_extra(SRC / "rtr/gui/states/playstate/RightPanel.java", soul_anchor_right_panel, M5)
    patch_extra(SRC / "rtr/states/PlayState.java", soul_anchor_play_state, M5)
    patch_extra(SRC / "rtr/gui/states/shared/RightObjectDescriptionPanel.java", soul_anchor_description, M5)
    patch_extra(mb, missile_aura_fix, M5)

    # --- description height in the hover panel
    patch_extra(SRC / "rtr/gui/states/shared/RightObjectDescriptionPanel.java",
                description_height, "TILTA-PATCH-6")

    # --- modifiers line only where they apply
    M7 = "TILTA-PATCH-7"
    patch_extra(SRC / "rtr/gui/states/shared/RightObjectDescriptionPanel.java", modifier_line_hover, M7)
    patch_extra(SRC / "rtr/gui/states/playstate/SelectedObjectPanel.java", modifier_line_selected, M7)

    # --- damage is shown only where it is really multiplied
    M8 = "TILTA-PATCH-8"
    patch_extra(SRC / "rtr/gui/states/shared/RightObjectDescriptionPanel.java", damage_applies_hover, M8)
    patch_extra(SRC / "rtr/gui/states/playstate/SelectedObjectPanel.java", damage_applies_selected, M8)

    # --- Static Tower: damage bypassing the missile
    M9 = "TILTA-PATCH-9"
    patch_extra(SRC / "rtr/objects/towerhead/TowerStatic.java", static_tower_damage, M9)
    patch_extra(SRC / "rtr/gui/states/playstate/SelectedObjectPanel.java",
                static_damage_text_selected + static_modifier_flag_selected, M9)
    patch_extra(SRC / "rtr/gui/states/shared/RightObjectDescriptionPanel.java",
                static_damage_text_hover + static_modifier_flag, M9)

    # --- safety net: an unknown tile does not crash the game
    patch_extra(SRC / "rtr/map/MapTilesLoader.java", tile_layer_guard, "TILTA-PATCH-10")

    # --- missile flight range follows the tower radius
    patch_extra(mb, missile_reach, "TILTA-PATCH-11")

    # --- the favourite target survives a tower upgrade
    M12 = "TILTA-PATCH-12"
    patch_extra(SRC / "rtr/objects/ObjectBase.java", favourite_object_storage, M12)
    patch_extra(tb, favourite_tower_sync, M12)

    # --- chaos limits: the gate instability cap right in the tower panel
    M14 = "TILTA-PATCH-14"
    patch_extra(SRC / "rtr/objects/ObjectBase.java", gate_limit_object_storage, M14)
    patch_extra(SRC / "rtr/gui/states/playstate/SelectedObjectPanel.java", gate_limit_button, M14)
    patch_extra(SRC / "rtr/states/PlayState.java", gate_limit_playstate, M14)

    # --- hot spot edits
    #
    # Also BEFORE the summoning house and the camp (2.14.3): the tiltaLanterns house list in
    # ObjectModule is created exactly by PATCH-19, and the camp insertion (PATCH-21) is anchored
    # on its getter. At the end of main this block broke the build from a fresh decompile.
    M19 = "TILTA-PATCH-19"
    patch_extra(SRC / "rtr/objects/ObjectModule.java", village_types_cache, M19)
    patch_extra(SRC / "rtr/objects/ObjectBase.java", village_types_use, M19)
    patch_extra(SRC / "rtr/mobs/MobModule.java", mob_sort_comparator + mob_ai_profile, M19)
    patch_extra(SRC / "rtr/particles/ParticleEmitter.java", particle_area_norm, M19)
    patch_particle_wait(SRC / "rtr/particles/ParticleModule.java")
    # --- from real measurements on the player's save: the most expensive update section and
    #     the most expensive render section
    patch_extra(SRC / "rtr/map/WorkSelectionModule.java", work_selection_set, M19)

    # --- fourth tier: three branches for each of our towers
    #
    # ORDER MATTERS (2.14.3). This block used to be at the very end of main, while the summoning
    # house (PATCH-16) and camp (PATCH-21) insertions in MapTilesLoader and ObjectFlagFactory
    # are anchored on lines that exactly this block adds (SOUL_ANCHOR_UPGRADE_3_*).
    # On already patched src this is invisible: the markers are there, everything is skipped. But on
    # a fresh decompile the patcher failed with «anchor not found» on PATCH-16, i.e.
    # the from-scratch build was broken by the call order, not by the decompiler.
    M13 = "TILTA-PATCH-13"
    patch_extra(SRC / "rtr/map/MapTilesLoader.java", tier4_tilesets, M13)
    patch_extra(SRC / "rtr/objects/objectflags/ObjectFlagFactory.java", tier4_object_flags, M13)

    # --- summoning house: the soul lure, the fourth building of the mod
    M16 = "TILTA-PATCH-16"
    patch_extra(SRC / "rtr/map/MapTilesLoader.java", soul_lantern_tilesets, M16)
    patch_extra(SRC / "rtr/objects/objectflags/ObjectFlagFactory.java", soul_lantern_object_flags, M16)
    patch_extra(SRC / "rtr/mobs/jobs/MobJobBase.java", soul_warden_job, M16)
    patch_extra(SRC / "rtr/mobs/ai/AIWander.java", soul_lantern_wander + soul_lantern_wander_chance, M16)
    patch_extra(SRC / "rtr/gui/states/playstate/RightPanel.java", soul_lantern_right_panel, M16)
    patch_extra(SRC / "rtr/states/PlayState.java", soul_lantern_play_state, M16)

    # --- keepers pray ONLY at their own buildings, occultists ONLY at theirs
    patch_extra(SRC / "rtr/mobs/ai/AIPray.java", soul_warden_pray_filter, "TILTA-PATCH-17")

    # --- tower targets: range under a beacon and ignoring carried mobs
    M21 = "TILTA-PATCH-21"
    patch_extra(SRC / "rtr/gui/states/playstate/Overlay.java", overlay_range_in_construction, M21)
    patch_data_module_values(SRC / "rtr/DataModule.java")
    patch_cfr_void_fixes(SRC)
    patch_extra(SRC / "rtr/DataModule.java", road_camp_placement_range, "TILTA-PATCH-22")
    patch_extra(SRC / "rtr/gui/states/playstate/Overlay.java", road_camp_selected_range,
                "TILTA-PATCH-22")
    patch_extra(SRC / "rtr/map/MapTilesLoader.java", road_camp_tilesets, M21)
    patch_extra(SRC / "rtr/objects/objectflags/ObjectFlagFactory.java", road_camp_object_flags, M21)
    patch_extra(SRC / "rtr/objects/ObjectModule.java", road_camp_module_list, M21)
    patch_extra(SRC / "rtr/mobs/jobs/MobJobModule.java", road_camp_speed, M21)
    patch_extra(SRC / "rtr/mobs/jobs/MobJobModule.java", road_camp_repair_speed,
                "TILTA-PATCH-25")
    patch_extra(SRC / "rtr/mobs/ai/AIRoadWork.java", road_camp_prefer_lay, "TILTA-PATCH-25")
    patch_extra(SRC / "rtr/mobs/ai/AIRepairRoadWork.java", road_camp_prefer_repair, "TILTA-PATCH-25")
    patch_extra(SRC / "rtr/mobs/ai/AIDeliverRoadConstructionResource.java",
                road_camp_prefer_delivery, "TILTA-PATCH-25")
    patch_extra(SRC / "rtr/gui/states/playstate/RightPanel.java", road_camp_right_panel, M21)
    patch_extra(SRC / "rtr/states/PlayState.java", road_camp_play_state, M21)
    _tower_sites = patch_tower_candidates(SRC)
    patch_extra(SRC / "rtr/gui/states/playstate/SelectedObjectPanel.java",
                utility_and_aura_panel, "TILTA-PATCH-23")
    patch_extra(SRC / "rtr/gui/states/playstate/SelectedObjectPanel.java",
                building_panel_line, "TILTA-PATCH-26")
    patch_extra(SRC / "rtr/gui/states/shared/RightObjectDescriptionPanel.java",
                build_menu_hover, "TILTA-PATCH-27")
    # --- foreman lodge: after the camp, because it is anchored on its insertions
    M29 = "TILTA-PATCH-29"
    patch_extra(SRC / "rtr/map/MapTilesLoader.java", foreman_tilesets, M29)
    patch_extra(SRC / "rtr/objects/objectflags/ObjectFlagFactory.java", foreman_object_flags, M29)
    patch_extra(SRC / "rtr/objects/ObjectModule.java", foreman_module_list, M29)
    patch_extra(SRC / "rtr/gui/states/playstate/RightPanel.java", foreman_right_panel, M29)
    patch_extra(SRC / "rtr/states/PlayState.java", foreman_play_state, M29)
    patch_extra(SRC / "rtr/gui/states/shared/RightObjectDescriptionPanel.java", foreman_hover, M29)
    patch_extra(SRC / "rtr/gui/states/playstate/SelectedObjectPanel.java", foreman_panel_line, M29)
    patch_extra(SRC / "rtr/mobs/ai/AIBuildWork.java", foreman_build_ai, M29)
    patch_extra(SRC / "rtr/mobs/jobs/MobJobBase.java", vessel_build, "TILTA-PATCH-30")
    patch_extra(SRC / "rtr/objects/ObjectModule.java", priority_persist, "TILTA-PATCH-31")
    M32 = "TILTA-PATCH-32"
    patch_extra(SRC / "rtr/objects/ObjectModule.java", focus_module, M32)
    patch_extra(SRC / "rtr/objects/ObjectBase.java", focus_object_base, M32)
    patch_extra(SRC / "rtr/gui/states/playstate/SelectedObjectPanel.java", focus_panel, M32)
    patch_extra(SRC / "rtr/states/PlayState.java", focus_play_state, M32)
    patch_extra(SRC / "rtr/mobs/ai/AIDeliverConstructionResource.java", delivery_cfr_fix, "TILTA-CFR-FIX-DCR")
    patch_extra(SRC / "rtr/mobs/ai/AIDeliverConstructionResource.java", focus_delivery, "TILTA-PATCH-33")
    patch_extra(SRC / "rtr/mobs/ai/AICombatBuildings.java", combat_aim, "TILTA-PATCH-34")
    patch_extra(SRC / "rtr/gui/buttons/GUIRoundButton.java", round_button_icon, "TILTA-PATCH-35")
    patch_extra(SRC / "rtr/gui/states/playstate/SelectedObjectPanel.java", round_button_icons_panel, "TILTA-PATCH-35")
    patch_extra(SRC / "rtr/gui/states/playstate/Overlay.java", tower_range_shown, "TILTA-PATCH-36")
    patch_extra(SRC / "rtr/DataModule.java", tower_range_map, "TILTA-PATCH-36")
    patch_monster_health(SRC)
    patch_extra(SRC / "rtr/influence/SpellHarvest.java", harvest_spell_null, "TILTA-PATCH-38")
    patch_extra(SRC / "rtr/objects/ObjectBase.java", corruption_building_pressure, "TILTA-PATCH-39")
    patch_extra(SRC / "rtr/spawning/CorruptionModule.java", corruption_module_pressure, "TILTA-PATCH-40")
    # --- water catapult: missiles and statuses (2.19.0)
    patch_extra(SRC / "rtr/missiles/MissileModule.java", catapult_missile_module, "TILTA-PATCH-41")
    patch_extra(SRC / "rtr/missiles/MissileFactory.java", catapult_missile_factory, "TILTA-PATCH-41")
    patch_extra(mb, catapult_missile_base, "TILTA-PATCH-41")
    patch_catapult_statuses(SRC)
    M43 = "TILTA-PATCH-43"
    patch_extra(SRC / "rtr/map/MapTilesLoader.java", catapult_tilesets, M43)
    patch_extra(tb, catapult_tower_type, M43)
    patch_extra(SRC / "rtr/objects/towerhead/towerheadflags/TowerHeadFlagFactory.java", catapult_head_flags, M43)
    patch_extra(SRC / "rtr/objects/objectflags/ObjectFlagFactory.java", catapult_object_flags, M43)
    patch_extra(SRC / "rtr/objects/ObjectBase.java", catapult_object_base, M43)
    patch_extra(SRC / "rtr/gui/states/playstate/RightPanel.java", catapult_right_panel, M43)
    patch_extra(SRC / "rtr/states/PlayState.java", catapult_play_state, M43)
    patch_extra(SRC / "rtr/gui/states/shared/RightObjectDescriptionPanel.java", catapult_hover, M43)
    M44 = "TILTA-PATCH-44"
    patch_extra(SRC / "rtr/gui/states/shared/RightObjectDescriptionPanel.java", catapult_damage_hover, M44)
    patch_extra(SRC / "rtr/gui/states/playstate/SelectedObjectPanel.java", catapult_damage_selected, M44)
    patch_extra(SRC / "rtr/objects/ObjectBase.java", catapult_bucket_lock, "TILTA-PATCH-45")
    patch_extra(SRC / "rtr/gui/states/playstate/SelectedObjectPanel.java", favourite_gate_panel, "TILTA-PATCH-46")
    patch_extra(SRC / "rtr/states/PlayState.java", favourite_gate_click, "TILTA-PATCH-46")
    patch_extra(SRC / "rtr/states/PlayState.java", zoom_out_extra, "TILTA-PATCH-28")

    # --- frame profiler on top of the author's measurement points
    patch_profiler(SRC / "rtr/states/PlayState.java")


    # --- monster pressure: the only edit to the difficulty of the game itself
    patch_extra(SRC / "rtr/spawning/SpawnModule.java", spawn_pressure, "TILTA-PATCH-15",
                need_import="import rtr.tilta.Tilta;")

    # --- summoning house to Magic, road camp to Civics: the Skirmish second Civics page (2.20.3)
    patch_extra(SRC / "rtr/gui/states/playstate/RightPanel.java", civics_skirmish_second_page,
                "TILTA-PATCH-48")

    # --- mod building toggles: menu, click, hover, placement (2.20.0).
    #     Last: the anchors are lines that PATCH-2..48 have already inserted by this point.
    M47 = "TILTA-PATCH-47"
    patch_extra(SRC / "rtr/gui/states/playstate/RightPanel.java", build_toggle_right_panel, M47)
    patch_extra(SRC / "rtr/states/PlayState.java", build_toggle_play_state, M47)
    patch_extra(SRC / "rtr/gui/states/shared/RightObjectDescriptionPanel.java", build_toggle_hover, M47)

    # --- one damage block for a second missile (2.20.7, 2.20.8): anchors are this block's final text
    patch_extra(SRC / "rtr/gui/states/playstate/SelectedObjectPanel.java", catapult_damage_block,
                "TILTA-PATCH-49")
    # --- the multipliers line last and only if it fits (2.20.8): anchors are PATCH-23 and PATCH-3 text
    patch_extra(SRC / "rtr/gui/states/playstate/SelectedObjectPanel.java", multipliers_line_last,
                "TILTA-PATCH-50")

    print("Готово.")
