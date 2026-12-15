import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStream;

import rtr.tilta.Tilta;

/**
 * Self-test of the Tilta config. The game is not needed: Tilta does not depend on any rtr.* class.
 *
 * Two phases in DIFFERENT JVMs, because Tilta caches the found file in a static field,
 * and mixing "no file" with "file exists" inside one process would be unfair.
 *   phase=fresh — empty directory: the template must be created in cwd
 *   phase=live  — file in place: hot reload, range clamping, the on/off switch
 *   phase=math  — pure scaling arithmetic
 * Run with cwd = a temporary directory.
 */
public class TiltaSelfTest {

    private static int failed = 0;
    private static int passed = 0;

    /** Must be > RELOAD_INTERVAL_MS in Tilta. */
    private static final long WAIT = 1200L;

    public static void main(String[] args) throws Exception {
        String phase = args.length > 0 ? args[0] : "math";
        System.out.println("--- phase " + phase + " (cwd=" + new File(".").getAbsolutePath() + ")");

        if ("fresh".equals(phase)) {
            fresh();
        } else if ("template".equals(phase)) {
            template();
        } else if ("live".equals(phase)) {
            live();
        } else {
            math();
        }

        checkAuraRange();
        checkRangeShape();
        checkAuraOnUtilityTowers();
        checkRoadCampPriority();
        checkLanternCurve();
        checkToll();
        checkZoom();
        checkForeman();
        checkPriority();
        checkFocus();
        checkIcons();
        checkCatapult();
        checkCatapultWater();
        checkCatapultBucketLock();
        checkFavouriteTowers();
        checkCatapultRain();
        checkCatapultZones();
        checkCatapultAim();
        checkCatapultPanel();
        checkHeadSheet();
        checkBuildMenuNames();
        System.out.println("passed=" + passed + " failed=" + failed);
        if (failed > 0) {
            System.exit(1);
        }
    }

    /**
     * Empty directory: the mod must create the template exactly in cwd and immediately start
     * running on its values: resolveFile() returns the file it has just created,
     * so the very first getter call already reads the written recommendations.
     */
    private static void fresh() {
        File cfg = new File("tilta.properties");
        check("на старте файла нет", !cfg.exists());
        // The only knob that makes the game harder. The check sits
        // here so that it can't be accidentally reset to 1.0, losing the whole
        // difficulty change without noticing.
        eq("давление монстров по умолчанию", 1.5f, Tilta.monsterPressure());
        // 2.17.5: monster health; since 2.20.0 the default is 1.5, from the player's set of defaults
        eq("здоровье монстров по умолчанию", 1.5f, Tilta.monsterHealth());
        eq("x1.5: 30 -> 45", 45, rtr.tilta.TiltaMonsters.scale(30, 1.5f));
        eq("x1.0: ровно ваниль", 30, rtr.tilta.TiltaMonsters.scale(30, 1.0f));
        eq("не ниже 1", 1, rtr.tilta.TiltaMonsters.scale(1, 0.5f));
        eq("мёртвый (0) остаётся 0", 0, rtr.tilta.TiltaMonsters.scale(0, 2.0f));
        eq("damage по умолчанию", 1.15f, Tilta.towerDamageMultiplier());
        eq("range по умолчанию", 1.15f, Tilta.towerRangeMultiplier());
        eq("attackSpeed по умолчанию", 1.1f, Tilta.towerAttackSpeedMultiplier());
        eq("beacon radius по умолчанию", 9, Tilta.auraRadius());
        eq("период платы за ауру", 900, Tilta.auraEnergyPeriodTicks());
        // bounds for the gate: the default must be BELOW the 50% storm threshold,
        // otherwise the gate lives in a storm around the clock
        check("дефолтный потолок гейта ниже грозового порога",
                Tilta.soulAnchorMaxGateInstabilityPercent() < 50);
        eq("перебор режимов вперёд", 60, Tilta.cycleGateLimit(49, false));
        eq("перебор режимов дальше", 75, Tilta.cycleGateLimit(60, false));
        eq("перебор по кругу", 49, Tilta.cycleGateLimit(90, false));
        eq("перебор назад", 90, Tilta.cycleGateLimit(49, true));
        check("тихий режим подписан как тихий", Tilta.gateLimitLabel(49).contains("calm"));
        check("громкий режим честно предупреждает", Tilta.gateLimitLabel(90).contains("ruinous"));
        // A save from an older version stores the old percentage. Without pulling it up to
        // the current ladder, the update changes nothing for an already built tower.
        eq("старый 45 из сейва подтянулся к лестнице", 49, Tilta.normalizeGateLimit(45));
        eq("значение с лестницы не двигается", 75, Tilta.normalizeGateLimit(75));
        eq("мусор из сейва прижимается к ближайшему", 90, Tilta.normalizeGateLimit(100));
        // The cap must be the PEAK, not the level before feeding: one sacrifice
        // adds up to 2000 of 8000, i.e. a quarter of the gauge at once, and the check
        // "current level below the cap" let a gate at 70% through with a 45% cap.
        eq("худший бросок нестабильности мобa 1 ур.", 501, worstInstability(1));
        eq("худший бросок мобa 5 ур. упирается в потолок формулы", 2000, worstInstability(5));
        check("в тихом режиме пик не достаёт до грозового порога",
                8000 * Tilta.soulAnchorMaxGateInstabilityPercent() / 100 < 8000 / 2);
        // The barrow pays in faith, not items: the old branch handed out a full
        // urn (baseValue 5000) and was a money printer. The scale is taken from vanilla:
        // almost all of its faith events are exactly +1 within radius 4-6, and a typical
        // god XP portion is 0.01; since 2.20.0 the rite gives two such portions (the player's
        // set). The check catches a rollback to "generous" numbers.
        eq("вера за обряд — ванильная единица", 1, Tilta.barrowFaithPerRite());
        check("радиус обряда в ванильных рамках",
                Tilta.barrowFaithRadius() >= 4 && Tilta.barrowFaithRadius() <= 6);
        check("god XP за обряд не больше двух типовых ванильных порций",
                Tilta.barrowGodXp() <= 0.02f + 1e-6f);
        check("обряд не чаще раза в 10 секунд", Tilta.barrowRiteTicks() >= 600);
        eq("reclaimer radius по умолчанию", 18, Tilta.reclaimerRadius());
        // 2.19.0: water catapult. 501 = elemental regen (500) plus the ">" comparison.
        eq("урон катапульты по умолчанию — ваниль", 1.0f, Tilta.catapultDamageMultiplier());
        eq("промок по умолчанию 501 тик", 501, Tilta.catapultSoakTicks());
        eq("обледенение по умолчанию x0.75", 0.75f, Tilta.catapultChillMultiplier());
        eq("обледенение по умолчанию 600 тиков", 600, Tilta.catapultChillTicks());
        // 2.20.0: building toggles. All are in the menu except the Soul Lantern: it is in beta.
        check("маяк по умолчанию в меню", Tilta.beaconEnabled());
        check("утилизатор по умолчанию в меню", Tilta.reclaimerEnabled());
        check("якорь по умолчанию в меню", Tilta.soulAnchorEnabled());
        check("катапульта по умолчанию в меню", Tilta.catapultEnabled());
        check("дом созыва по умолчанию НЕ в меню (бета)", !Tilta.soulLanternEnabled());
        check("лагерь по умолчанию в меню", Tilta.roadCampEnabled());
        check("прорабская по умолчанию в меню", Tilta.foremanPostEnabled());
        // 804 = 4 bucket moves x 201 ticks of the well's rain collection; 12 is the essence rate from the spec
        eq("дождь по умолчанию: выстрел за 804 тика", 804, Tilta.catapultRainTicksPerShot());
        eq("лёд по умолчанию: 12 эссенции за выстрел", 12, Tilta.catapultEssencePerShot());
        eq("дальность катапульты по умолчанию: 15 клеток", 15, Tilta.catapultRange());
        check("шаблон создан в cwd, а не рядом с классами", cfg.isFile());
        check("шаблон непустой", cfg.length() > 100L);
    }

    /**
     * The template the mod creates itself must read back into exactly the
     * values written into it. Otherwise the template and the parser drift apart
     * silently: one thing in the file, another in the game.
     *
     * A separate phase (its own JVM): this needs a "create -> read" cycle, while
     * the fresh phase checks the state BEFORE the file is read.
     */
    private static void template() throws Exception {
        File cfg = new File("tilta.properties");
        Tilta.towerDamageMultiplier();             // creates the template
        check("шаблон создан", cfg.isFile());

        String body = read(cfg);
        // The template must be pure ASCII: Properties.load reads the stream as
        // ISO-8859-1, and the game log runs in a POSIX locale.
        int nonAscii = 0;
        for (int i = 0; i < body.length(); i++) {
            if (body.charAt(i) > 127) {
                nonAscii++;
            }
        }
        eq("в шаблоне только ASCII", 0, nonAscii);
        // ALL keys, not just the four "tower tuning" ones: the template the mod
        // creates itself must show the player every knob, otherwise there is
        // simply no way to learn about it.
        String[] keys = {
            "enabled", "difficulty.monsterPressure",
            "tower.damage.multiplier", "tower.range.multiplier",
            "tower.attackSpeed.multiplier", "beacon.aura.damage.multiplier",
            "beacon.aura.attackSpeed.multiplier", "beacon.aura.radius",
            "beacon.aura.energyPerTower", "reclaimer.radius",
            "reclaimer.periodTicksMin", "reclaimer.periodTicksMax",
            "beacon.aura.radiusPerUpgrade", "beacon.aura.damage.multiplierPerUpgrade",
            "beacon.aura.attackSpeed.multiplierPerUpgrade",
            "reclaimer.radiusPerUpgrade", "reclaimer.periodTicksPerUpgrade",
            "soulAnchor.radius", "soulAnchor.periodTicks",
            "soulAnchor.periodTicksPerUpgrade", "soulAnchor.maxGateInstabilityPercent",
            "soulAnchor.essencePerSoul",
            "catapult.damage.multiplier", "catapult.range", "catapult.soak.ticks",
            "catapult.chill.multiplier", "catapult.chill.ticks",
            "catapult.rain.ticksPerShot", "catapult.essencePerShot",
            "beacon.enabled", "reclaimer.enabled", "soulAnchor.enabled", "catapult.enabled",
            "soulLantern.enabled", "roadCamp.enabled", "foremanPost.enabled",
        };
        for (String k : keys) {
            check("в шаблоне есть " + k, body.contains("\n" + k + "=") || body.startsWith(k + "="));
        }

        // Touch the file so that Tilta rereads the template it has already created.
        Thread.sleep(WAIT);
        write(cfg, body);
        Thread.sleep(WAIT);

        eq("damage из шаблона", 1.15f, Tilta.towerDamageMultiplier());
        eq("range из шаблона", 1.15f, Tilta.towerRangeMultiplier());
        eq("attackSpeed из шаблона", 1.1f, Tilta.towerAttackSpeedMultiplier());
        eq("aura damage из шаблона", 1.25f, Tilta.auraDamageMultiplier());
        eq("aura speed из шаблона", 1.2f, Tilta.auraAttackSpeedMultiplier());
        eq("aura radius из шаблона", 9, Tilta.auraRadius());
        eq("aura energy из шаблона", 2, Tilta.auraEnergyPerTower());
        eq("reclaimer radius из шаблона", 18, Tilta.reclaimerRadius());
        eq("catapult damage из шаблона", 1.0f, Tilta.catapultDamageMultiplier());
        eq("catapult soak из шаблона", 501, Tilta.catapultSoakTicks());
        eq("catapult chill из шаблона", 0.75f, Tilta.catapultChillMultiplier());
        eq("catapult chill ticks из шаблона", 600, Tilta.catapultChillTicks());
        eq("catapult rain из шаблона", 804, Tilta.catapultRainTicksPerShot());
        eq("catapult essence из шаблона", 12, Tilta.catapultEssencePerShot());
        eq("catapult range из шаблона", 15, Tilta.catapultRange());
        // building toggles are read from the template exactly as written
        check("маяк из шаблона в меню", Tilta.beaconEnabled());
        check("утилизатор из шаблона в меню", Tilta.reclaimerEnabled());
        check("якорь из шаблона в меню", Tilta.soulAnchorEnabled());
        check("катапульта из шаблона в меню", Tilta.catapultEnabled());
        check("дом созыва из шаблона НЕ в меню", !Tilta.soulLanternEnabled());
        check("лагерь из шаблона в меню", Tilta.roadCampEnabled());
        check("прорабская из шаблона в меню", Tilta.foremanPostEnabled());

        // --- upgrade stages: stage value = base plus step times the stage number
        eq("aura radius стадия 1", 11, Tilta.auraRadius(1));
        eq("aura radius стадия 2", 13, Tilta.auraRadius(2));
        eq("aura damage стадия 2", 1.55f, Tilta.auraDamageMultiplier(2));
        eq("aura speed стадия 1", 1.35f, Tilta.auraAttackSpeedMultiplier(1));
        eq("aura range стадия 2", 1.29f, Tilta.auraRangeMultiplier(2));
        eq("reclaimer radius стадия 2", 24, Tilta.reclaimerRadius(2));
        // TILTA-PATCH-13: the fourth tier added stage 3; above it we clamp
        eq("радиус ауры на четвёртом тире", 15, Tilta.auraRadius(3));
        eq("выше четвёртого тира значения не растут", 15, Tilta.auraRadius(7));
        // branches: the specialised parameter gets a bonus, the others fall back to the base
        eq("Горн: урон = стадия 3 + фокус", 1.7f + 0.15f,
                Tilta.auraDamageMultiplier(3, Tilta.BRANCH_FIRE));
        eq("Горн: темп остался как на стадии 3", 1.65f,
                Tilta.auraAttackSpeedMultiplier(3, Tilta.BRANCH_FIRE));
        eq("Метроном: темп = стадия 3 + фокус", 1.65f + 0.15f,
                Tilta.auraAttackSpeedMultiplier(3, Tilta.BRANCH_ICE));
        eq("Метроном: урон остался как на стадии 3", 1.7f,
                Tilta.auraDamageMultiplier(3, Tilta.BRANCH_ICE));
        // a branch must not dominate: compare the product damage * rate,
        // which is what the DPS of a covered tower is proportional to
        float furnace = Tilta.auraDamageMultiplier(3, Tilta.BRANCH_FIRE)
                * Tilta.auraAttackSpeedMultiplier(3, Tilta.BRANCH_FIRE);
        float metronome = Tilta.auraDamageMultiplier(3, Tilta.BRANCH_ICE)
                * Tilta.auraAttackSpeedMultiplier(3, Tilta.BRANCH_ICE);
        float conduit = Tilta.auraDamageMultiplier(3, Tilta.BRANCH_THIRD)
                * Tilta.auraAttackSpeedMultiplier(3, Tilta.BRANCH_THIRD);
        check("Горн и Метроном равны по DPS в пределах 5%",
                Math.abs(furnace - metronome) / furnace < 0.05f);
        check("Проводник отстаёт по DPS, но не больше чем на 15%",
                conduit < furnace && (furnace - conduit) / furnace < 0.15f);
        // Ossuary: an extra radius step on top of the third stage
        eq("Оссуарий шире прочих веток", Tilta.reclaimerRadius(3) + 3,
                Tilta.reclaimerRadius(3, Tilta.BRANCH_ICE));
        eq("Костёр держит радиус третьей стадии", Tilta.reclaimerRadius(3),
                Tilta.reclaimerRadius(3, Tilta.BRANCH_FIRE));
        eq("Проводник: оба как на стадии 3", 1.7f,
                Tilta.auraDamageMultiplier(3, Tilta.BRANCH_THIRD));
        eq("отрицательная стадия = базовая", 9, Tilta.auraRadius(-3));

        // Soul Anchor (2.20.0): 600 / 520 / 440 ticks, i.e. 10 / 8.7 / 7.3 seconds
        eq("anchor радиус", 16, Tilta.soulAnchorRadius());
        eq("anchor период базовый", 600, Tilta.soulAnchorPeriodTicks(0));
        eq("anchor период стадия 1", 520, Tilta.soulAnchorPeriodTicks(1));
        eq("anchor период стадия 2", 440, Tilta.soulAnchorPeriodTicks(2));
        eq("порог нестабильности гейта", 49, Tilta.soulAnchorMaxGateInstabilityPercent());

        // the aura registry stores the strength of the specific beacon, not the global setting
        eq("без ауры множителя нет", 1.0f, Tilta.auraDamageFor(4242));
        Tilta.markBuffed(4242, 1.45f, 1.4f, 1.15f);
        eq("аура запомнила силу стадии 2", 1.45f, Tilta.auraDamageFor(4242));
        check("под аурой", Tilta.isBuffed(4242));
        check("другой объект не под аурой", !Tilta.isBuffed(4243));
        // 2.17.4: the circle of a tower under a beacon = target search radius (the player: "a bullet
        // tower next to a beacon has a smaller circle than the real one")
        eq("радиус под аурой x1.15: 13 -> 15", 15, rtr.tilta.TiltaTargeting.auraTowerRange(4242, 13));
        eq("без ауры радиус паспортный", 13, rtr.tilta.TiltaTargeting.auraTowerRange(4243, 13));

        // Regression test for a real bug: the mark's lifetime was a float, and an epoch
        // of about 1.785e12 has a float step of ~131 seconds, so a TTL
        // of three seconds vanished in rounding and the aura expired instantly.
        // We check that the mark is alive not only right away but also a second later.
        Tilta.markBuffed(777, 1.5f, 1.4f, 1.2f);
        check("метка жива сразу", Tilta.isBuffed(777));
        Thread.sleep(1000L);
        check("метка жива через секунду", Tilta.isBuffed(777));
        eq("сила не потерялась", 1.5f, Tilta.auraDamageFor(777));
        Tilta.AuraCarry carry = new Tilta.AuraCarry();
        int extra = 0;
        for (int i = 0; i < 100; i++) {
            extra += Tilta.auraExtraTicks(carry, 777);
        }
        check("аура x1.4: за 100 тиков ~40 лишних, без квантования", extra >= 39 && extra <= 40);
    }

    /** The file already exists: check rereading on the fly. */
    private static void live() throws Exception {
        File cfg = new File("tilta.properties");

        write(cfg, "enabled=true\ntower.damage.multiplier=2.5\ntower.range.multiplier=1.5\ntower.attackSpeed.multiplier=3\n");
        eq("damage прочитан", 2.5f, Tilta.towerDamageMultiplier());
        eq("range прочитан", 1.5f, Tilta.towerRangeMultiplier());
        eq("attackSpeed прочитан", 3.0f, Tilta.towerAttackSpeedMultiplier());

        write(cfg, "tower.damage.multiplier=4.0\n");
        eq("файл до истечения интервала не перечитан", 2.5f, Tilta.towerDamageMultiplier());
        Thread.sleep(WAIT);
        eq("после интервала подхвачено новое значение", 4.0f, Tilta.towerDamageMultiplier());
        eq("отсутствующий ключ вернулся к 1.0", 1.0f, Tilta.towerRangeMultiplier());

        write(cfg, "tower.damage.multiplier=abyrvalg\ntower.range.multiplier=\ntower.attackSpeed.multiplier=NaN\n");
        Thread.sleep(WAIT);
        eq("нечисло -> 1.0", 1.0f, Tilta.towerDamageMultiplier());
        eq("пустое -> 1.0", 1.0f, Tilta.towerRangeMultiplier());
        eq("NaN -> 1.0", 1.0f, Tilta.towerAttackSpeedMultiplier());

        write(cfg, "tower.damage.multiplier=0.0001\ntower.range.multiplier=99999\ntower.attackSpeed.multiplier=-5\n");
        Thread.sleep(WAIT);
        eq("ниже минимума зажат", 0.05f, Tilta.towerDamageMultiplier());
        eq("выше максимума зажат", 100.0f, Tilta.towerRangeMultiplier());
        eq("отрицательный зажат", 0.05f, Tilta.towerAttackSpeedMultiplier());

        write(cfg, "enabled=false\ntower.damage.multiplier=10\ntower.range.multiplier=10\ntower.attackSpeed.multiplier=10\n");
        Thread.sleep(WAIT);
        eq("enabled=false -> damage 1.0", 1.0f, Tilta.towerDamageMultiplier());
        eq("enabled=false -> range 1.0", 1.0f, Tilta.towerRangeMultiplier());
        eq("enabled=false -> speed 1.0", 1.0f, Tilta.towerAttackSpeedMultiplier());

        write(cfg, "    not a properties file at all  ");
        Thread.sleep(WAIT);
        eq("битый файл -> 1.0", 1.0f, Tilta.towerDamageMultiplier());

        // --- UI: the modifier line and damage for the panels
        check("на ванильных значениях строки модификаторов нет", Tilta.modifierLine() == null);
        eq("displayDamage без модификатора не трогает", 12, Tilta.displayDamage(Integer.valueOf(12)));
        eq("displayDamage терпит null", 0, Tilta.displayDamage(null));

        write(cfg, "tower.damage.multiplier=2.5\ntower.range.multiplier=1.5\ntower.attackSpeed.multiplier=2\n");
        Thread.sleep(WAIT);
        eq("displayDamage множит", 25, Tilta.displayDamage(Integer.valueOf(10)));
        eq("displayDamage округляет, минимум 1", 3, Tilta.displayDamage(Integer.valueOf(1)));
        String line = Tilta.modifierLine();
        System.out.println("       modifierLine = " + line);
        check("строка модификаторов появилась", line != null);
        check("в строке есть DMG x2.5", line != null && line.contains("DMG x2.5"));
        check("в строке есть RNG x1.5", line != null && line.contains("RNG x1.5"));
        // The main trap: String.format in ru_RU would give "2,0" instead of "2"
        check("целый множитель без дробной части: SPD x2", line != null && line.contains("SPD x2") && !line.contains("SPD x2."));
        check("нет запятой как разделителя", line != null && !line.contains(","));
        check("есть цветовые коды рендерера", line != null && line.startsWith("$GRE1"));

        // The line must show ONLY what applies to the tower. Soul Anchor has no
        // projectile, and nothing applies at all to the beacon and the reclaimer.
        String noDmg = Tilta.modifierLine(false, true, true);
        System.out.println("       без урона = " + noDmg);
        check("без снаряда урон не показывается", noDmg != null && !noDmg.contains("DMG"));
        check("радиус при этом на месте", noDmg != null && noDmg.contains("RNG x1.5"));
        check("темп при этом на месте", noDmg != null && noDmg.contains("SPD x2"));
        check("если не действует ничего — строки нет", Tilta.modifierLine(false, false, false) == null);

        write(cfg, "tower.damage.multiplier=1.0\ntower.range.multiplier=0.05\ntower.attackSpeed.multiplier=1.0\n");
        Thread.sleep(WAIT);
        line = Tilta.modifierLine();
        System.out.println("       modifierLine = " + line);
        check("показан только изменённый множитель", line != null && line.contains("RNG x0.05") && !line.contains("DMG"));

        // --- 2.19.0: water catapult: clamps, toggle, damage for the panel
        write(cfg, "catapult.damage.multiplier=1.3\ncatapult.soak.ticks=-3\n"
                + "catapult.chill.multiplier=5\ncatapult.chill.ticks=999999\n");
        Thread.sleep(WAIT);
        eq("catapult damage прочитан", 1.3f, Tilta.catapultDamageMultiplier());
        eq("soak.ticks ниже нуля -> 0, статус выключен", 0, Tilta.catapultSoakTicks());
        eq("chill.multiplier выше 1 -> 1.0: обледенение не ускоряет", 1.0f, Tilta.catapultChillMultiplier());
        eq("chill.ticks зажат весенней ночью", 36000, Tilta.catapultChillTicks());
        eq("урон катапульты в панели — одним scaleUp: 20 x1.3 -> 26", 26,
                Tilta.displayDamage(Integer.valueOf(20), Tilta.catapultDamageMultiplier()));
        String catapultLine = Tilta.modifierLine(true, false, false, Tilta.catapultDamageMultiplier());
        check("строка модификаторов катапульты показывает её множитель урона",
                catapultLine != null && catapultLine.contains("DMG x1.3"));
        check("у прочих башен строка без него", Tilta.modifierLine(true, false, false) == null);
        write(cfg, "enabled=false\ncatapult.damage.multiplier=2\ncatapult.chill.multiplier=abc\ncatapult.soak.ticks=600\n");
        Thread.sleep(WAIT);
        eq("enabled=false -> урон катапульты 1.0", 1.0f, Tilta.catapultDamageMultiplier());
        eq("мусор в chill.multiplier -> рекомендуемые 0.75", 0.75f, Tilta.catapultChillMultiplier());
        eq("статусы — механика постройки, выключатель множителей их не трогает", 600, Tilta.catapultSoakTicks());
        write(cfg, "catapult.chill.multiplier=0.01\n");
        Thread.sleep(WAIT);
        eq("chill.multiplier ниже 0.1 зажат", 0.1f, Tilta.catapultChillMultiplier());

        // catapult rain and essence: clamps and junk values
        write(cfg, "catapult.rain.ticksPerShot=5\ncatapult.essencePerShot=-3\n");
        Thread.sleep(WAIT);
        eq("rain.ticksPerShot ниже 100 зажат", 100, Tilta.catapultRainTicksPerShot());
        eq("essencePerShot ниже нуля -> 0, лёд бесплатный", 0, Tilta.catapultEssencePerShot());
        write(cfg, "catapult.rain.ticksPerShot=999999\ncatapult.essencePerShot=9999\n");
        Thread.sleep(WAIT);
        eq("rain.ticksPerShot выше 10000 зажат", 10000, Tilta.catapultRainTicksPerShot());
        eq("essencePerShot не дороже бака 250", 250, Tilta.catapultEssencePerShot());
        write(cfg, "enabled=false\ncatapult.rain.ticksPerShot=abc\ncatapult.essencePerShot=30\n");
        Thread.sleep(WAIT);
        eq("мусор в rain.ticksPerShot -> рекомендуемые 804", 804, Tilta.catapultRainTicksPerShot());
        eq("essencePerShot — механика постройки, выключатель её не трогает", 30, Tilta.catapultEssencePerShot());

        // catapult range: below the dead zone the catapult could never fire, so the floor is DEAD_ZONE + 1
        write(cfg, "catapult.range=2\n");
        Thread.sleep(WAIT);
        eq("range ниже мёртвой зоны зажат до 4", 4, Tilta.catapultRange());
        write(cfg, "catapult.range=999\n");
        Thread.sleep(WAIT);
        eq("range выше 64 зажат", 64, Tilta.catapultRange());
        write(cfg, "catapult.range=abc\n");
        Thread.sleep(WAIT);
        eq("мусор в range -> 15", 15, Tilta.catapultRange());
        write(cfg, "enabled=false\ncatapult.range=20\n");
        Thread.sleep(WAIT);
        eq("range — база постройки, выключатель тюнинга её не трогает", 20, Tilta.catapultRange());

        // 2.20.0: building toggles are reread on the fly and decide the menu via TiltaBuildMenu
        write(cfg, "beacon.enabled=false\nsoulLantern.enabled=true\nroadCamp.enabled=off\n");
        Thread.sleep(WAIT);
        check("beacon.enabled=false подхвачен на ходу", !Tilta.beaconEnabled());
        check("soulLantern.enabled=true включает бету", Tilta.soulLanternEnabled());
        check("roadCamp.enabled=off — тоже выключено", !Tilta.roadCampEnabled());
        check("ключа нет — умолчание: якорь в меню", Tilta.soulAnchorEnabled());
        check("меню: маяка нет", !rtr.tilta.TiltaBuildMenu.allows("SUPPORT_BEACON"));
        check("меню: дом созыва есть", rtr.tilta.TiltaBuildMenu.allows("SOUL_LANTERN"));
        check("меню: ванильную башню выключатели не трогают", rtr.tilta.TiltaBuildMenu.allows("BOW_TOWER"));
        check("меню: апгрейд стоящего маяка не трогают",
                rtr.tilta.TiltaBuildMenu.allows("SUPPORT_BEACON_UPGRADE_1"));
        check("кнопка маяка скрыта от клика и наведения", rtr.tilta.TiltaBuildMenu.hidden("panelSupportBeacon"));
        check("кнопка якоря не скрыта", !rtr.tilta.TiltaBuildMenu.hidden("panelSoulAnchor"));
        check("ванильная кнопка не скрыта", !rtr.tilta.TiltaBuildMenu.hidden("panelBowTower"));
        check("мышь ни над чем (null) — не скрыто и не падает", !rtr.tilta.TiltaBuildMenu.hidden(null));
        write(cfg, "enabled=false\nbeacon.enabled=maybe\nsoulLantern.enabled=\n");
        Thread.sleep(WAIT);
        check("мусор в beacon.enabled -> умолчание: в меню", Tilta.beaconEnabled());
        check("пустой soulLantern.enabled -> умолчание: не в меню", !Tilta.soulLanternEnabled());
        check("общий enabled=false постройки из меню не убирает",
                Tilta.catapultEnabled() && Tilta.foremanPostEnabled() && Tilta.reclaimerEnabled());

        check("удаление файла не роняет мод", deleteAndRead(cfg));
    }

    private static boolean deleteAndRead(File cfg) throws Exception {
        cfg.delete();
        Thread.sleep(WAIT);
        Tilta.towerDamageMultiplier();
        Tilta.towerRangeMultiplier();
        Tilta.towerAttackSpeedMultiplier();
        return true;
    }

    /** Arithmetic on the real vanilla Bow Tower numbers: distance 16, fireRate 75, reloadRate 75. */
    /** Copy of the vanilla formula from ObjectBase.sacrificeToCullisGate, worst roll. */
    private static int worstInstability(int level) {
        long worst = (long) level * 501L;
        return worst > 2000L ? 2000 : (int) worst;
    }

    private static void math() {
        eq("scaleUp x1 не трогает", 12, Tilta.scaleUp(12, 1.0f));
        eq("scaleUp round", 18, Tilta.scaleUp(12, 1.5f));
        eq("scaleUp минимум 1", 1, Tilta.scaleUp(1, 0.05f));
        eq("scaleUp не переполняется", Integer.MAX_VALUE, Tilta.scaleUp(Integer.MAX_VALUE, 100.0f));

        eq("scaleDelay x1 не трогает", 75, Tilta.scaleDelay(75, 1.0f));
        eq("scaleDelay x2 вдвое быстрее", 38, Tilta.scaleDelay(75, 2.0f)); // ceil(37.5)
        eq("scaleDelay x0.5 вдвое медленнее", 150, Tilta.scaleDelay(75, 0.5f));
        eq("scaleDelay никогда не 0", 1, Tilta.scaleDelay(1, 100.0f));
        eq("scaleDelay bow x3", 25, Tilta.scaleDelay(75, 3.0f));

        // TILTA-PATCH-39/40: pressure on corruption monsters, the fractional part is rolled
        eq("pressureCount x1 не трогает", 5, Tilta.pressureCount(5, 1.0, 0.99));
        eq("pressureCount x1.8 из пяти ровно девять", 9, Tilta.pressureCount(5, 1.8, 0.99));
        eq("pressureCount дробь выпала", 2, Tilta.pressureCount(1, 1.8, 0.79));
        eq("pressureCount дробь не выпала", 1, Tilta.pressureCount(1, 1.8, 0.81));
        eq("pressureCount ноль остаётся нулём", 0, Tilta.pressureCount(0, 2.0, 0.0));
        java.util.Random pressureRandom = new java.util.Random(42L);
        long pressureSum = 0L;
        for (int index = 0; index < 100000; index++) {
            pressureSum += Tilta.pressureCount(3, 1.3, pressureRandom.nextDouble());
        }
        check("pressureCount в среднем ровно base x давление (3 x 1.3 = 3.9)",
                Math.abs(pressureSum / 100000.0 - 3.9) < 0.02);
        eq("bow радиус x1.5: 16 -> 24", 24, Tilta.scaleUp(16, 1.5f));
        eq("bow полный цикл x2: 150 -> 76", 76, Tilta.scaleDelay(75, 2.0f) + Tilta.scaleDelay(75, 2.0f));
    }

    private static String read(File f) throws Exception {
        java.io.InputStream in = new java.io.FileInputStream(f);
        try {
            java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
            byte[] buf = new byte[4096];
            int n;
            while ((n = in.read(buf)) > 0) {
                bo.write(buf, 0, n);
            }
            // The same ISO-8859-1 that Properties.load uses to read the stream in Java 8.
            return new String(bo.toByteArray(), "ISO-8859-1");
        } finally {
            in.close();
        }
    }

    private static void write(File f, String body) throws Exception {
        OutputStream out = new FileOutputStream(f);
        out.write(body.getBytes("ISO-8859-1"));
        out.close();
        f.setLastModified(System.currentTimeMillis());
    }

    private static void eq(String what, float expected, float actual) {
        if (Math.abs(expected - actual) < 0.0001f) {
            ok(what);
        } else {
            bad(what + ": expected " + expected + ", got " + actual);
        }
    }

    private static void eq(String what, int expected, int actual) {
        if (expected == actual) {
            ok(what);
        } else {
            bad(what + ": expected " + expected + ", got " + actual);
        }
    }

    private static void checkAuraRange() {
        // Range under the aura must be SEPARATE from the global multiplier:
        // the global one is always on all of the player's towers, the aura one only while
        // a working beacon covers the tower, and it goes away together with the mark in the registry.
        Tilta.markBuffed(9001, 1.25f, 1.2f, 1.15f);
        check("аура даёт дальность отдельным множителем",
                Math.abs(Tilta.auraRangeFor(9001) - 1.15f) < 0.001f);
        check("башня без ауры имеет дальность x1",
                Math.abs(Tilta.auraRangeFor(9002) - 1.0f) < 0.001f);
        check("скорость под аурой читается отдельно",
                Math.abs(Tilta.auraSpeedFor(9001) - 1.2f) < 0.001f);
        check("дальность ауры растёт со стадией маяка",
                Tilta.auraRangeMultiplier(2) > Tilta.auraRangeMultiplier(0));
        // The branch leaves range alone on purpose: otherwise two branches out of three
        // would be useless for positioning towers.
        check("ветка маяка не меняет дальность",
                Math.abs(Tilta.auraRangeMultiplier(2, 1) - Tilta.auraRangeMultiplier(2)) < 0.001f);
    }

    /**
     * The drawn circle must match the working zone TILE FOR TILE.
     *
     * The game draws the radius via Utilities.createRangeMap(d) and DataModule.
     * renderGenericMap: a tile at offset (ox, oy) from the center is filled
     * if the array has a one at index (d + ox, d + oy). The mechanics, however,
     * asks TiltaRange.inside(ox, oy, d). Here the two answers are compared
     * exhaustively: otherwise a building would work where nothing is highlighted, or
     * the other way round, and that is impossible to catch by eye.
     *
     * Previously both the camp and the lure computed max(|dx|,|dy|), i.e. the zone was a
     * SQUARE, and drawing a circle would have been a plain lie. The test blocks a return
     * to any other metric.
     */
    private static void checkRangeShape() {
        int mismatch = 0;
        int inside = 0;
        int firstBadR = -1, firstBadX = 0, firstBadY = 0;
        for (int r = 1; r <= 40; r++) {
            byte[][] map = rtr.utilities.Utilities.createRangeMap(r);
            for (int ox = -r - 2; ox <= r + 2; ox++) {
                for (int oy = -r - 2; oy <= r + 2; oy++) {
                    boolean mech = rtr.tilta.TiltaRange.inside(ox, oy, r);
                    int ix = r + ox, iy = r + oy;
                    boolean drawn = ix >= 0 && iy >= 0 && ix < map.length && iy < map[0].length
                            && map[ix][iy] > 0;
                    if (mech) {
                        inside++;
                    }
                    if (mech != drawn) {
                        mismatch++;
                        if (firstBadR < 0) {
                            firstBadR = r;
                            firstBadX = ox;
                            firstBadY = oy;
                        }
                    }
                }
            }
        }
        check("нарисованный круг совпадает с рабочей зоной на радиусах 1..40"
                + (mismatch > 0 ? " (расхождений " + mismatch + ", первое r=" + firstBadR
                        + " смещение " + firstBadX + "," + firstBadY + ")" : ""),
                mismatch == 0);
        check("зона непустая (клеток внутри " + inside + ")", inside > 1000);

        // The metric is Euclidean, not chessboard: the diagonal corner MUST fall outside.
        check("диагональный угол вне круга (шахматная метрика не вернулась)",
                !rtr.tilta.TiltaRange.inside(30, 30, 30));
        check("прямо по оси на радиус-1 внутри",
                rtr.tilta.TiltaRange.inside(29, 0, 30));
        check("ровно на радиус по оси уже вне (строгое сравнение)",
                !rtr.tilta.TiltaRange.inside(30, 0, 30));
        check("центр внутри", rtr.tilta.TiltaRange.inside(0, 0, 1));
        check("нулевой радиус ничего не накрывает",
                !rtr.tilta.TiltaRange.inside(0, 0, 0));
        // distance() and inside() must agree: the lure builds a smooth falloff on
        // distance() and if the metrics diverge, the full-strength zone
        // will stop matching the drawn circle.
        check("distance согласован с inside",
                rtr.tilta.TiltaRange.distance(29, 0) == 29
                        && rtr.tilta.TiltaRange.distance(30, 30) == 42);
    }

    /**
     * The beacon aura must reach towers that have THEIR OWN cycle counter.
     *
     * The Corpse Reclaimer and Soul Anchor don't use fireRateTick/reloadRateTick,
     * so auraExtraTicks in TowerBase.update() never reached them: the beacon put
     * them on its target list, TOOK essence for them and gave nothing. This checks
     * the two functions through which the bonus now reaches them.
     */
    private static void checkAuraOnUtilityTowers() {
        final int ID = 9101, CLEAN = 9102;
        Tilta.markBuffed(ID, 1.25f, 1.5f, 2.0f);

        check("без ауры пауза не меняется",
                Tilta.auraScaledDelay(CLEAN, 100) == 100);
        check("без ауры радиус не меняется",
                Tilta.auraScaledRadius(CLEAN, 10) == 10);
        // x1.5 speed means a pause of 100 -> 67 (rounded up, like scaleDelay)
        check("аура сокращает паузу (100 -> " + Tilta.auraScaledDelay(ID, 100) + ")",
                Tilta.auraScaledDelay(ID, 100) == 67);
        check("аура расширяет радиус (10 -> " + Tilta.auraScaledRadius(ID, 10) + ")",
                Tilta.auraScaledRadius(ID, 10) == 20);
        check("пауза никогда не падает до нуля",
                Tilta.auraScaledDelay(ID, 1) >= 1);
        check("радиус никогда не падает до нуля",
                Tilta.auraScaledRadius(ID, 1) >= 1);

        // The reclaimer's average pause, for the head flags and the panel. A random one
        // can't be used: flags are built once per type and stage and cached.
        int avg0 = Tilta.reclaimerPeriodTicksAverage(0, Tilta.BRANCH_NONE);
        int avg2 = Tilta.reclaimerPeriodTicksAverage(2, Tilta.BRANCH_NONE);
        check("средняя пауза утилизатора детерминирована",
                avg0 == Tilta.reclaimerPeriodTicksAverage(0, Tilta.BRANCH_NONE));
        check("апгрейд сокращает среднюю паузу (" + avg0 + " -> " + avg2 + ")", avg2 < avg0);
        check("Оссуарий быстрее базовой ветки",
                Tilta.reclaimerPeriodTicksAverage(2, Tilta.BRANCH_ICE) < avg2);
        check("средняя пауза лежит внутри случайного интервала",
                avg0 >= 1 && avg0 <= Tilta.reclaimerPeriodTicks(0) + 60);
    }

    /**
     * Tile order for the Road Camp.
     *
     * The AI chain priority can't be reordered, so the camp works by
     * CHOOSING a tile within the job type. This checks that the reordering is stable:
     * covered tiles go first, and the "nearest first" order within a group is preserved.
     * Without a running game covers() is always false (there is no object module), so
     * this tests the pure reordering mechanics on a stub predicate.
     */
    private static void checkRoadCampPriority() {
        // A list with no camps on the map must stay AS IT WAS: otherwise the camp
        // would silently break vanilla's "nearest first" order for everyone, always.
        java.util.ArrayList<rtr.utilities.OrderedPair> list =
                new java.util.ArrayList<rtr.utilities.OrderedPair>();
        for (int i = 0; i < 5; i++) {
            list.add(rtr.utilities.OrderedPair.getOrderedPair(i, i));
        }
        java.util.ArrayList<rtr.utilities.OrderedPair> before =
                new java.util.ArrayList<rtr.utilities.OrderedPair>(list);
        rtr.tilta.TiltaRoadCamp.preferCamp(list);
        check("без лагерей порядок тайлов не меняется", list.equals(before));

        check("пустой список не роняет перестановку",
                runQuiet(new java.util.ArrayList<rtr.utilities.OrderedPair>()));
        check("null не роняет перестановку", runQuiet(null));

        java.util.ArrayList<rtr.utilities.OrderedPair> only =
                rtr.tilta.TiltaRoadCamp.campOnly(list);
        check("без лагерей сужение даёт пустой список, а не весь",
                only != null && only.isEmpty());

        // The discount applies ONLY to road jobs, both of them, and nothing else.
        check("укладка дороги признана дорожной работой",
                Tilta.roadCampSpeedPercent() > 0.0);
        check("сборка не тронула тип задания на постройку",
                rtr.tilta.TiltaRoadCamp.roadSpeedPercent(null,
                        rtr.utilities.Assignment.AssignmentType.BUILDING) == 0.0);
        check("и на сбор урожая тоже",
                rtr.tilta.TiltaRoadCamp.roadSpeedPercent(null,
                        rtr.utilities.Assignment.AssignmentType.HARVESTING) == 0.0);
    }

    /**
     * Call strength of the Soul Lantern by tank level. (TILTA-PATCH-26)
     *
     * There used to be two penalties: a global warden counter (one warden on
     * the map lifted the penalty from all lanterns) and a "tank empty" threshold (energy < 2 with a tank of
     * 200 — a hundred calls at full strength, then a fourfold drop). They multiplied up to
     * x16. Now there is a single smooth penalty. Expectations are computed from the current config,
     * because the tests run in phases with different tilta.properties.
     */
    private static void checkLanternCurve() {
        double weak = Tilta.lanternUnstaffedPenalty();
        double full = Tilta.lanternFullStrengthPercent() / 100.0;
        final int MAX = 200;

        check("полный бак — полная сила", Tilta.lanternTankPenalty(MAX, MAX) == 1.0);
        int atThreshold = (int) Math.ceil(MAX * full);
        check("на пороге — уже полная сила",
                Tilta.lanternTankPenalty(atThreshold, MAX) == 1.0);
        check("пустой бак — низ кривой (x" + weak + ")",
                Math.abs(Tilta.lanternTankPenalty(0, MAX) - weak) < 1e-9);
        // midway between zero and the threshold = midway between x1 and the floor
        int mid = (int) Math.round(MAX * full / 2.0);
        double expectMid = 1.0 + (weak - 1.0) * (full - (double) mid / MAX) / full;
        check("середина ниже порога — середина кривой",
                Math.abs(Tilta.lanternTankPenalty(mid, MAX) - expectMid) < 1e-9);

        // monotonicity: more energy is never weaker
        boolean mono = true;
        double prev = Double.MAX_VALUE;
        for (int e = 0; e <= MAX; e++) {
            double pen = Tilta.lanternTankPenalty(e, MAX);
            if (pen > prev + 1e-12 || pen < 1.0 || pen > weak + 1e-9) {
                mono = false;
                break;
            }
            prev = pen;
        }
        check("кривая монотонна и не выходит за [1, x" + weak + "]", mono);

        // no more cliff: adjacent energy units change the strength by a small fraction
        double worstStep = 0.0;
        for (int e = 1; e <= MAX; e++) {
            double step = Math.abs(Tilta.lanternTankPenalty(e, MAX) - Tilta.lanternTankPenalty(e - 1, MAX));
            if (step > worstStep) {
                worstStep = step;
            }
        }
        check("обрыва нет: шаг за одну единицу энергии " + String.format("%.3f", worstStep),
                worstStep < (weak - 1.0) / 10.0 || weak == 1.0);

        check("бак без ёмкости — низ кривой, а не деление на ноль",
                Tilta.lanternTankPenalty(0, 0) == weak);
        check("отрицательная энергия — как пустой бак",
                Math.abs(Tilta.lanternTankPenalty(-5, MAX) - weak) < 1e-9);
        check("энергия выше ёмкости — полная сила",
                Tilta.lanternTankPenalty(MAX + 50, MAX) == 1.0);
    }

    /**
     * Toll (2.14.3): a percentage of the gate's vanilla payout, not a fixed 12.
     * Vanilla payout per monster (experienceMultiplier = 50 for all vanilla ones):
     * level 1 -> 8, level 5 -> 40, level 10 -> 80.
     */
    private static void checkToll() {
        eq("мыт 50% с монстра 1-го уровня (8)", 4,
                rtr.objects.towerhead.TowerSoulAnchor.tollEssence(8, 50));
        eq("мыт 50% с монстра 5-го уровня (40)", 20,
                rtr.objects.towerhead.TowerSoulAnchor.tollEssence(40, 50));
        eq("мыт 50% с монстра 10-го уровня (80)", 40,
                rtr.objects.towerhead.TowerSoulAnchor.tollEssence(80, 50));
        eq("мыт растёт с добычей, а не стоит на 12", 80,
                rtr.objects.towerhead.TowerSoulAnchor.tollEssence(160, 50));
        eq("мыт 0% — ноль", 0, rtr.objects.towerhead.TowerSoulAnchor.tollEssence(80, 0));
        eq("пустая добыча — ноль", 0, rtr.objects.towerhead.TowerSoulAnchor.tollEssence(0, 50));
        eq("мыт 100% — ровно столько же, сколько дал гейт", 40,
                rtr.objects.towerhead.TowerSoulAnchor.tollEssence(40, 100));
        eq("округление к ближайшему: 25% от 10 = 2.5 -> 3", 3,
                rtr.objects.towerhead.TowerSoulAnchor.tollEssence(10, 25));
    }

    /**
     * Camera zoom-out (2.15.0). Vanilla: step down while target > interfaceScale.
     * Mod: while target > interfaceScale - extra, and never below 1.
     */
    private static void checkZoom() {
        // vanilla with extra = 0, at all three resolutions
        eq("1080p, extra 0: 2 -> 1", 1.0f, rtr.tilta.TiltaZoom.nextTarget(2f, 1f, 0));
        eq("1080p, extra 0: 1 стоит", 1.0f, rtr.tilta.TiltaZoom.nextTarget(1f, 1f, 0));
        eq("4K, extra 0: 3 стоит (ванильный предел)", 3.0f, rtr.tilta.TiltaZoom.nextTarget(3f, 3f, 0));
        eq("4K, extra 0: 4 -> 3", 3.0f, rtr.tilta.TiltaZoom.nextTarget(4f, 3f, 0));
        // the extra step
        eq("4K, extra 1: 3 -> 2", 2.0f, rtr.tilta.TiltaZoom.nextTarget(3f, 3f, 1));
        eq("4K, extra 1: 2 стоит", 2.0f, rtr.tilta.TiltaZoom.nextTarget(2f, 3f, 1));
        eq("1440p, extra 1: 2 -> 1", 1.0f, rtr.tilta.TiltaZoom.nextTarget(2f, 2f, 1));
        // the floor is 1: at 1080p the extra step gives nothing, no division by zero
        eq("1080p, extra 1: 1 стоит, ниже 1 нельзя", 1.0f, rtr.tilta.TiltaZoom.nextTarget(1f, 1f, 1));
        eq("4K, extra 3: 2 -> 1, но не 0", 1.0f, rtr.tilta.TiltaZoom.nextTarget(2f, 3f, 3));
        eq("4K, extra 3: 1 стоит", 1.0f, rtr.tilta.TiltaZoom.nextTarget(1f, 3f, 3));
        // fractional forced interface scale (settings: forceInterfaceScale)
        eq("интерфейс 2.5, extra 0: 3 -> 2 (как ваниль)", 2.0f, rtr.tilta.TiltaZoom.nextTarget(3f, 2.5f, 0));
        eq("интерфейс 2.5, extra 0: 2 стоит", 2.0f, rtr.tilta.TiltaZoom.nextTarget(2f, 2.5f, 0));
        eq("интерфейс 2.5, extra 1: 2 -> 1", 1.0f, rtr.tilta.TiltaZoom.nextTarget(2f, 2.5f, 1));
        eq("отрицательный extra — как 0", 3.0f, rtr.tilta.TiltaZoom.nextTarget(3f, 3f, -2));
        // the field in the REAL ScaleControl from the jar: name and type, else the mod silently reverts to vanilla
        check("ScaleControl.setWorldScale найден и это float",
                rtr.tilta.TiltaZoom.targetField() != null);
    }

    /**
     * Foreman Post (2.16.0). The player's scenario: two resources left at a site, ten
     * builders free: two should go, not seven.
     */
    private static void checkForeman() {
        eq("2 ресурса, работы ещё 30, потолок 7 -> мест 2", 2,
                rtr.tilta.TiltaForeman.slots(2, 30, 7));
        eq("10 ресурсов, осталось 3 удара -> мест 3", 3,
                rtr.tilta.TiltaForeman.slots(10, 3, 7));
        eq("20 ресурсов, потолок 7 -> мест 7", 7,
                rtr.tilta.TiltaForeman.slots(20, 50, 7));
        eq("ресурсов нет -> мест 0", 0, rtr.tilta.TiltaForeman.slots(0, 30, 7));
        // ten idle builders in a row try one site needing two hits, all standing nearby
        long[] e10 = new long[10];
        long[] h10 = new long[10];
        int[] i10 = new int[10];
        for (int k = 0; k < 10; k++) {
            e10[k] = 0;
            h10[k] = 240;
            i10[k] = k;
        }
        int[] g10 = rtr.tilta.TiltaForeman.allocate(e10, h10, i10, 2);
        int busy = 0;
        for (int k = 0; k < 10; k++) {
            busy += g10[k] > 0 ? 1 : 0;
        }
        eq("из десяти рядом стоящих на стройку в 2 удара работают двое", 2, busy);
        // Save 66: Elemental Bolt, 5 planks; one stands at the site, two run ~1100+ ticks
        int[] g66 = rtr.tilta.TiltaForeman.allocate(
                new long[] {0, 1100, 1250}, new long[] {240, 240, 240}, new int[] {1, 2, 3}, 5);
        eq("сейв 66: стоящий вбивает все 5 досок раньше, чем добегут", 5, g66[0]);
        eq("сейв 66: бегущий с 50 тайлов не нужен", 0, g66[1]);
        eq("сейв 66: бегущий с 54 тайлов не нужен", 0, g66[2]);
        // Save 64: a wall, 3 crystallium, three run from 118/158/218 tiles
        int[] g64 = rtr.tilta.TiltaForeman.allocate(
                new long[] {4500, 6000, 8300}, new long[] {240, 240, 240}, new int[] {1, 2, 3}, 3);
        eq("сейв 64: ближний вбивает все три кристаллиума", 3, g64[0]);
        eq("сейв 64: двое дальних не идут", 0, g64[1] + g64[2]);
        // a big site: it is worth the far one walking if there is work for a long time
        int[] gBig = rtr.tilta.TiltaForeman.allocate(
                new long[] {0, 1000}, new long[] {240, 240}, new int[] {1, 2}, 20);
        check("20 ударов: дальний (1000 тиков) успевает и берёт часть", gBig[1] > 0);
        eq("20 ударов: сумма раздана полностью", 20, gBig[0] + gBig[1]);
        // equals don't push each other out unfairly: a tie goes by number, stably
        int[] gTie = rtr.tilta.TiltaForeman.allocate(
                new long[] {0, 0}, new long[] {240, 240}, new int[] {7, 3}, 1);
        eq("ничья на один удар: достаётся меньшему номеру", 1, gTie[1]);
    }

    /** Priority order from the save (2.16.1): saved ones first, new ones after. */
    private static void checkPriority() {
        java.util.List<String> cur = java.util.Arrays.asList(
                "HOUSING", "STONE_WALL", "SOUL_ANCHOR", "BOW_TOWER", "FOREMAN_POST");
        int[] o = rtr.tilta.TiltaPriority.reorder(cur, "SOUL_ANCHOR,BOW_TOWER,HOUSING,STONE_WALL");
        eq("якорь, поставленный игроком в топ, снова первый", 2, o[0]);
        eq("дальше — в сохранённом порядке", 3, o[1]);
        eq("постройка, которой не было при сохранении, — в конец", 4, o[4]);
        int[] same = rtr.tilta.TiltaPriority.reorder(cur, "");
        check("пустая строка (ваниль) — порядок не меняется",
                same[0] == 0 && same[1] == 1 && same[2] == 2 && same[3] == 3 && same[4] == 4);
        int[] gone = rtr.tilta.TiltaPriority.reorder(cur, "CULLIS_GATE,BOW_TOWER");
        eq("тип из сейва, которого больше нет, не ломает порядок", 3, gone[0]);
        eq("все группы на месте", 5, gone.length);
    }

    /** Foreman Post focus (2.17.0): categories, reordering, save, icon. */
    private static void checkFocus() {
        rtr.tilta.TiltaFocus.Mode D = rtr.tilta.TiltaFocus.Mode.DEFENSE;
        check("башня — Defense", rtr.tilta.TiltaFocus.categoryOf("BOW_TOWER") == D);
        check("ветка апгрейда башни — тоже Defense",
                rtr.tilta.TiltaFocus.categoryOf("BOW_TOWER_UPGRADE_3_FIRE") == D);
        check("апгрейд дома — Housing", rtr.tilta.TiltaFocus.categoryOf("HOUSING_UPGRADE_2_QUALITY")
                == rtr.tilta.TiltaFocus.Mode.HOUSING);
        check("контур стены — Gates & Walls", rtr.tilta.TiltaFocus.categoryOf("STONE_WALL_OUTLINE")
                == rtr.tilta.TiltaFocus.Mode.WALLS);
        check("ворота — Gates & Walls", rtr.tilta.TiltaFocus.categoryOf("STONE_WALL_GATE_WE")
                == rtr.tilta.TiltaFocus.Mode.WALLS);
        check("лесопилка — Industry", rtr.tilta.TiltaFocus.categoryOf("LUMBER_MILL_UPGRADE_1")
                == rtr.tilta.TiltaFocus.Mode.INDUSTRY);
        check("склад ни в одной категории", rtr.tilta.TiltaFocus.categoryOf("WOOD_STORAGE")
                == rtr.tilta.TiltaFocus.Mode.DEFAULT);
        check("наш якорь — Defense, как в меню", rtr.tilta.TiltaFocus.categoryOf("SOUL_ANCHOR") == D);
        check("прорабская — Civics", rtr.tilta.TiltaFocus.categoryOf("FOREMAN_POST")
                == rtr.tilta.TiltaFocus.Mode.CIVICS);

        int[] p = rtr.tilta.TiltaFocus.partition(new boolean[] {false, true, false, true, false});
        check("фокус вперёд, порядок внутри сохранён", p[0] == 1 && p[1] == 3);
        check("остальные — в своём порядке", p[2] == 0 && p[3] == 2 && p[4] == 4);

        rtr.tilta.TiltaFocus.load("MAGIC");
        check("режим из сейва", rtr.tilta.TiltaFocus.mode() == rtr.tilta.TiltaFocus.Mode.MAGIC);
        check("и обратно в сейв", "MAGIC".equals(rtr.tilta.TiltaFocus.encode()));
        rtr.tilta.TiltaFocus.load("");
        check("сейв без ключа — Default", rtr.tilta.TiltaFocus.mode() == rtr.tilta.TiltaFocus.Mode.DEFAULT);
        rtr.tilta.TiltaFocus.load("NO_SUCH_MODE");
        check("мусор в сейве — Default", rtr.tilta.TiltaFocus.mode() == rtr.tilta.TiltaFocus.Mode.DEFAULT);
        rtr.tilta.TiltaFocus.load("RANDOM");
        check("Completely random из сейва", rtr.tilta.TiltaFocus.mode() == rtr.tilta.TiltaFocus.Mode.RANDOM);
        check("подпись режима — Completely random", "Completely random".equals(rtr.tilta.TiltaFocus.Mode.RANDOM.label));
        rtr.tilta.TiltaFocus.load("INDUSTRY");
        rtr.tilta.TiltaFocus.cycle(false);
        check("после Industry — Completely random", rtr.tilta.TiltaFocus.mode() == rtr.tilta.TiltaFocus.Mode.RANDOM);
        check("Completely random не вкладка: башня в него не попадает",
                rtr.tilta.TiltaFocus.categoryOf("BOW_TOWER") != rtr.tilta.TiltaFocus.Mode.RANDOM);
        rtr.tilta.TiltaFocus.load(null);
        int n = rtr.tilta.TiltaFocus.Mode.values().length;
        for (int i = 0; i < n; i++) {
            rtr.tilta.TiltaFocus.cycle(false);
        }
        check("ЛКМ по кругу возвращает Default", rtr.tilta.TiltaFocus.mode() == rtr.tilta.TiltaFocus.Mode.DEFAULT);
        rtr.tilta.TiltaFocus.cycle(true);
        check("ПКМ с Default — последний режим",
                rtr.tilta.TiltaFocus.mode() == rtr.tilta.TiltaFocus.Mode.values()[n - 1]);
        rtr.tilta.TiltaFocus.load(null);

        eq("значок без паузы — слот паузы", 4, rtr.tilta.TiltaFocus.iconSlot(false, false));
        eq("на паузе — следующий слот", 36, rtr.tilta.TiltaFocus.iconSlot(true, false));
        eq("пауза и снос — третий слот", 68, rtr.tilta.TiltaFocus.iconSlot(true, true));
        // objectPanel.png is 159 px high: 12 px of frame, a 15 px line, the column starts at +31
        eq("панель выбранного здания: верх последней строки не ниже 101", 101, rtr.tilta.TiltaPanel.lastLineTop(159));
        boolean square = rtr.tilta.TiltaFocus.ICON.length == 24;
        boolean colored = true;
        for (String row : rtr.tilta.TiltaFocus.ICON) {
            square &= row.length() == 24;
            for (int i = 0; i < row.length(); i++) {
                char c = row.charAt(i);
                colored &= c == '.' || rtr.tilta.TiltaFocus.color(c) != null;
            }
        }
        check("значок 24x24, как ванильные pause.png и dismantle.png", square);
        check("у каждого пикселя значка есть цвет в палитре", colored);
    }

    /** Round button icons (2.17.4): a 20x20 field like vanilla buttonRound, all colors in the palette. */
    private static void checkIcons() {
        rtr.tilta.TiltaIcons.Icon[] all = {rtr.tilta.TiltaIcons.TARGET, rtr.tilta.TiltaIcons.GAUGE,
                rtr.tilta.TiltaIcons.FOCUS};
        String[] names = {"прицел", "колба", "шеврон"};
        for (int k = 0; k < all.length; k++) {
            boolean size = all[k].rows.length == 20;
            boolean colored = true;
            int drawn = 0;
            for (String row : all[k].rows) {
                size &= row.length() == 20;
                for (int i = 0; i < row.length(); i++) {
                    char c = row.charAt(i);
                    if (c != '.') {
                        drawn++;
                        colored &= rtr.tilta.TiltaIcons.color(all[k], c) != null;
                    }
                }
            }
            check("значок «" + names[k] + "» 20x20, как ванильные кнопки", size);
            check("значок «" + names[k] + "»: у каждого пикселя есть цвет", colored);
            check("значок «" + names[k] + "» не пустой", drawn > 20);
        }
    }

    private static boolean runQuiet(java.util.ArrayList<rtr.utilities.OrderedPair> l) {
        try {
            rtr.tilta.TiltaRoadCamp.preferCamp(l);
            return true;
        } catch (Throwable t) {
            return false;
        }
    }

    /**
     * Water catapult (2.19.0): status registries, icing, flight arc,
     * splash zones, damage under the mod's multipliers and the clock the timers run on.
     */
    private static void checkCatapult() {
        rtr.tilta.TiltaStatus.Timers timers = new rtr.tilta.TiltaStatus.Timers();
        timers.refresh(1, 100L, 501L);
        check("промок держится до последнего тика срока", timers.active(1, 600L, 501L));
        check("промок кончается ровно через 501 тик", !timers.active(1, 601L, 501L));
        eq("истёкшая запись снята при чтении", 0, timers.size());
        timers.refresh(2, 100L, 501L);
        timers.refresh(2, 400L, 501L);
        check("повторное попадание продлило срок", timers.active(2, 900L, 501L));
        check("без стака: срок 400 + 501, а не 100 + 501 + 501", !timers.active(2, 901L, 501L));
        timers.refresh(3, 1000L, 2001L);
        timers.refresh(4, 1000L, 2001L);
        timers.refresh(5, 1000L, 10L);
        int removed = timers.sweep(1500L, 2001L, new java.util.function.IntPredicate() {
            @Override
            public boolean test(int id) {
                return id != 4;
            }
        });
        eq("чистка сняла истёкшего и исчезнувшего моба", 2, removed);
        check("живой моб в реестре остался", timers.size() == 1 && timers.active(3, 1500L, 2001L));
        timers.refresh(6, 50000L, 501L);
        check("время назад (загрузка сейва): запись другой партии не действует", !timers.active(6, 1000L, 501L));
        timers.refresh(7, 100L, 0L);
        check("0 тиков в конфиге: статус выключен", !timers.active(7, 100L, 0L));

        eq("обледенение x0.9", 0.9f, rtr.tilta.TiltaStatus.chilledVelocity(1.0f, 0.9f));
        eq("обледенение не ниже ванильных 0.15", 0.15f, rtr.tilta.TiltaStatus.chilledVelocity(0.16f, 0.9f));
        eq("на ванильном пределе остаётся предел", 0.15f, rtr.tilta.TiltaStatus.chilledVelocity(0.15f, 0.9f));

        eq("дуга: ноль на вылете", 0.0f, rtr.tilta.TiltaCatapult.arcHeight(160.0f, 0.0f, 160.0f));
        eq("дуга: ноль в точке падения", 0.0f, rtr.tilta.TiltaCatapult.arcHeight(160.0f, 160.0f, 0.0f));
        eq("дуга: пик d0/4 на середине", 40.0f, rtr.tilta.TiltaCatapult.arcHeight(160.0f, 80.0f, 80.0f));
        float peak = 0.0f;
        for (int travelled = 0; travelled <= 160; travelled++) {
            peak = Math.max(peak, rtr.tilta.TiltaCatapult.arcHeight(160.0f, travelled, 160 - travelled));
        }
        check("дуга нигде не выше d0/4", peak <= 40.0f + 0.0001f);
        eq("d0 = 0: без деления на ноль", 0.0f, rtr.tilta.TiltaCatapult.arcHeight(0.0f, 0.0f, 0.0f));
        check("d0 = 0, путь есть: высота ноль, не NaN", rtr.tilta.TiltaCatapult.arcHeight(0.0f, 3.0f, 3.0f) == 0.0f);
        float fled = rtr.tilta.TiltaCatapult.arcHeight(160.0f, 100.0f, 300.0f);
        check("цель убежала дальше d0: шар не уходит под землю", fled >= 0.0f && fled <= 40.0f);

        int core = 0;
        int ring = 0;
        for (int dx = -4; dx <= 4; dx++) {
            for (int dy = -4; dy <= 4; dy++) {
                if (rtr.tilta.TiltaCatapult.withinSplash(dx, dy, rtr.tilta.TiltaCatapult.CORE_DISTANCE)) {
                    core++;
                }
                if (rtr.tilta.TiltaCatapult.inIceRing(dx, dy)) {
                    ring++;
                }
            }
        }
        eq("ядро по метрике getMobsNearby — 9 тайлов (3x3)", 9, core);
        eq("кольцо льда — 16 тайлов (5x5 без 3x3)", 16, ring);
        check("угол 5x5 — в кольце, (3,0) — уже нет",
                rtr.tilta.TiltaCatapult.inIceRing(2, 2) && !rtr.tilta.TiltaCatapult.inIceRing(3, 0));

        int[][] ranges = {
            {rtr.tilta.TiltaCatapult.WATER_MIN, rtr.tilta.TiltaCatapult.WATER_MAX},
            {rtr.tilta.TiltaCatapult.HEAVY_MIN, rtr.tilta.TiltaCatapult.HEAVY_MAX},
            {rtr.tilta.TiltaCatapult.REINFORCED_MIN, rtr.tilta.TiltaCatapult.REINFORCED_MAX},
            {rtr.tilta.TiltaCatapult.ICE_MIN, rtr.tilta.TiltaCatapult.ICE_MAX},
        };
        // per-stage numbers from the spec table: the rest would let a typo in a constant through
        int[][] table = {{17, 25}, {20, 30}, {22, 33}, {33, 50}};
        for (int stage = 0; stage < table.length; stage++) {
            eq("урон стадии " + stage + " по ТЗ, min", table[stage][0], ranges[stage][0]);
            eq("урон стадии " + stage + " по ТЗ, max", table[stage][1], ranges[stage][1]);
        }
        // vanilla, the player's knob, the recommended knob, the knob under a U2 beacon
        float[] multipliers = {1.0f, 1.1f, 1.6f, 1.1f * 1.45f};
        boolean ordered = true;
        for (int[] range : ranges) {
            for (float m : multipliers) {
                ordered &= Tilta.scaleUp(range[0], m) < Tilta.scaleUp(range[1], m);
            }
        }
        check("урон катапульты: min < max после scaleUp при x1.0 / 1.1 / 1.6 / 1.1*1.45", ordered);
        eq("ядро льда под маяком U2: 33 -> 53", 53, Tilta.scaleUp(rtr.tilta.TiltaCatapult.ICE_MIN, 1.1f * 1.45f));

        // Phases from dawn (dawn, morning, noon, evening, dusk, night) by
        // season from TimeModule.TimeOfDay. The old clock jumped at every phase change.
        int[][] seasons = {
            {10000, 20000, 36000, 20000, 10000, 36000},
            {10000, 20000, 42000, 20000, 10000, 30000},
            {10000, 20000, 36000, 20000, 10000, 36000},
            {10000, 20000, 32000, 20000, 10000, 40000},
        };
        boolean steady = true;
        for (int[] phases : seasons) {
            for (int phase = 0; phase < phases.length; phase++) {
                long last = Tilta.gameClock(30, 132000L, Tilta.ticksSinceDawn(phases, phase, phases[phase] - 1));
                long next = phase + 1 < phases.length
                        ? Tilta.gameClock(30, 132000L, Tilta.ticksSinceDawn(phases, phase + 1, 0))
                        : Tilta.gameClock(31, 132000L, Tilta.ticksSinceDawn(phases, 0, 0));
                steady &= next == last + 1L;
            }
        }
        check("часы ауры и статусов: ровно +1 тик на смене фазы и суток во всех сезонах", steady);
    }

    /**
     * Loading the catapult from dirty water (2.19.0): in whole bucket moves,
     * MOVES_PER_SHOT per shot. consumeStores would eat the whole bucket, and a partial
     * bucket would become a full barrel.
     */
    private static void checkCatapultWater() {
        final int barrel = 10;
        eq("полное ведро, 40 ходов -> 10 выстрелов", 10, rtr.tilta.TiltaCatapult.shotsFromWater(40, barrel));
        eq("7 ходов -> 1 выстрел, 3 хода ждут следующего ведра", 1, rtr.tilta.TiltaCatapult.shotsFromWater(7, barrel));
        eq("3 хода -> ни одного выстрела", 0, rtr.tilta.TiltaCatapult.shotsFromWater(3, barrel));
        eq("10 вёдер -> ствол, не больше", barrel, rtr.tilta.TiltaCatapult.shotsFromWater(400, barrel));
        eq("отрицательный запас -> 0", 0, rtr.tilta.TiltaCatapult.shotsFromWater(-8, barrel));
        eq("ствола нет -> 0", 0, rtr.tilta.TiltaCatapult.shotsFromWater(40, 0));
        eq("ход ведра на выстрел — 4", 4, rtr.tilta.TiltaCatapult.usesForShots(1));
        eq("ноль выстрелов — ноль ходов", 0, rtr.tilta.TiltaCatapult.usesForShots(0));
        boolean thrifty = true;
        boolean complete = true;
        for (int uses = 0; uses <= 500; uses++) {
            int shots = rtr.tilta.TiltaCatapult.shotsFromWater(uses, barrel);
            int spent = rtr.tilta.TiltaCatapult.usesForShots(shots);
            thrifty &= spent <= 4 * shots && spent <= uses && shots <= barrel;
            complete &= shots == barrel || uses - spent < rtr.tilta.TiltaCatapult.MOVES_PER_SHOT;
        }
        check("расход не больше 4n и не больше запаса, на 0..500 ходах", thrifty);
        check("заряжено всё, что можно: остаток меньше выстрела, если ствол не полон", complete);
    }

    /** Target choice only for towers with pickFavourite (2.19.2): not recombobulator, Static, Banish, corrupted. */
    private static void checkFavouriteTowers() {
        int count = 0;
        for (rtr.objects.towerhead.TowerBase.TowerType type : rtr.objects.towerhead.TowerBase.TowerType.values()) {
            if (rtr.tilta.TiltaTargeting.usesFavourite(type)) {
                count++;
            }
        }
        eq("башен с выбором цели — девять", 9, count);
        check("рекомбобулятор без выбора цели: целит своих големов",
                !rtr.tilta.TiltaTargeting.usesFavourite(rtr.objects.towerhead.TowerBase.TowerType.RECOMBOBULATOR));
        check("Static без выбора цели", !rtr.tilta.TiltaTargeting.usesFavourite(rtr.objects.towerhead.TowerBase.TowerType.STATIC));
        check("Banish без выбора цели", !rtr.tilta.TiltaTargeting.usesFavourite(rtr.objects.towerhead.TowerBase.TowerType.BANISH));
        check("порченый лук без выбора цели",
                !rtr.tilta.TiltaTargeting.usesFavourite(rtr.objects.towerhead.TowerBase.TowerType.CORRUPTED_FIRE_BOW));
        check("лук с выбором цели", rtr.tilta.TiltaTargeting.usesFavourite(rtr.objects.towerhead.TowerBase.TowerType.BOW));
        check("водная катапульта с выбором цели",
                rtr.tilta.TiltaTargeting.usesFavourite(rtr.objects.towerhead.TowerBase.TowerType.WATER_CATAPULT));
        check("башни нет — выбора цели нет", !rtr.tilta.TiltaTargeting.hasFavourite(null));
    }

    /** Catapult buckets are locked (2.19.1): not carried off unless the tower is demolished and not a ruin. */
    private static void checkCatapultBucketLock() {
        check("готовая башня вёдра держит", rtr.tilta.TiltaCatapult.keepsBuckets(false, false));
        check("сносимая башня вёдра отдаёт", !rtr.tilta.TiltaCatapult.keepsBuckets(true, false));
        check("руина вёдра отдаёт", !rtr.tilta.TiltaCatapult.keepsBuckets(false, true));
        check("сносимая руина вёдра отдаёт", !rtr.tilta.TiltaCatapult.keepsBuckets(true, true));
    }

    /**
     * Rain self-loading (2.19.0): not on BASE, only for a finished tower, one shot per
     * ticksPerShot ticks of rain, not above the barrel. It runs the same
     * TiltaCatapult.RainCharge, which lives in the tower.
     */
    private static void checkCatapultRain() {
        final int perShot = 804;
        final int barrel = 10;
        eq("BASE в дождь не заряжается", 0, shotsFromRain(0, true, perShot * 5, 0, barrel, perShot));
        eq("U1 во время стройки апгрейда не заряжается", 0, shotsFromRain(1, false, perShot * 5, 0, barrel, perShot));
        for (int stage = 1; stage <= 3; stage++) {
            eq("стадия " + stage + ": 5 x 804 тика дождя -> 5 выстрелов", 5,
                    shotsFromRain(stage, true, perShot * 5, 0, barrel, perShot));
        }
        eq("кап: из 8 до 10, дальше дождь пропадает", 2, shotsFromRain(2, true, perShot * 5, 8, barrel, perShot));
        eq("полный ствол дождь не переполняет", 0, shotsFromRain(3, true, perShot * 5, barrel, barrel, perShot));

        rtr.tilta.TiltaCatapult.RainCharge charge = new rtr.tilta.TiltaCatapult.RainCharge();
        eq("803 тика дождя — ещё не выстрел", 0, shotsFromRain(charge, 1, true, perShot - 1, perShot));
        eq("804-й тик — выстрел", 1, charge.tick(1, true, true, 0, barrel, perShot));
        eq("после выстрела счётчик с нуля", 0, charge.ticks());
        shotsFromRain(charge, 1, true, 400, perShot);
        for (int tick = 0; tick < 1000; tick++) {
            charge.tick(1, true, false, 0, barrel, perShot);
        }
        eq("вне дождя счётчик стоит, недобранное доживает", 400, charge.ticks());
        eq("ещё 403 тика дождя — не выстрел", 0, shotsFromRain(charge, 1, true, 403, perShot));
        eq("404-й — выстрел: всего 804 тика дождя", 1, charge.tick(1, true, true, 0, barrel, perShot));
    }

    /** Rain shots over rainTicks ticks with a fresh counter; the barrel refills as in the tower. */
    private static int shotsFromRain(int stage, boolean built, int rainTicks, int ammo, int barrel, int perShot) {
        rtr.tilta.TiltaCatapult.RainCharge charge = new rtr.tilta.TiltaCatapult.RainCharge();
        int total = 0;
        for (int tick = 0; tick < rainTicks; tick++) {
            int shots = charge.tick(stage, built, true, ammo, barrel, perShot);
            ammo += shots;
            total += shots;
        }
        return total;
    }

    /** The same on its own counter, with an empty barrel. */
    private static int shotsFromRain(rtr.tilta.TiltaCatapult.RainCharge charge, int stage, boolean built,
                                     int rainTicks, int perShot) {
        int total = 0;
        for (int tick = 0; tick < rainTicks; tick++) {
            total += charge.tick(stage, built, true, 0, 10, perShot);
        }
        return total;
    }

    /**
     * The dead zone, core and ring (2.19.0) must match the game's metric:
     * Utilities.createRangeMap computes the same (int) sqrt(dx^2 + dy^2) < d as
     * MobModule.getMobsNearby, which the projectile uses to find who it hit.
     */
    private static void checkCatapultZones() {
        int dead = 0;
        boolean agrees = true;
        int[] distances = {rtr.tilta.TiltaCatapult.CORE_DISTANCE, rtr.tilta.TiltaCatapult.RING_DISTANCE,
            rtr.tilta.TiltaCatapult.DEAD_ZONE};
        for (int distance : distances) {
            byte[][] map = rtr.utilities.Utilities.createRangeMap(distance);
            for (int dx = -6; dx <= 6; dx++) {
                for (int dy = -6; dy <= 6; dy++) {
                    agrees &= rtr.tilta.TiltaCatapult.withinSplash(dx, dy, distance) == inRangeMap(map, distance, dx, dy);
                }
            }
        }
        byte[][] deadMap = rtr.utilities.Utilities.createRangeMap(rtr.tilta.TiltaCatapult.DEAD_ZONE);
        for (int dx = -6; dx <= 6; dx++) {
            for (int dy = -6; dy <= 6; dy++) {
                boolean ours = rtr.tilta.TiltaCatapult.inDeadZone(dx, dy);
                agrees &= ours == inRangeMap(deadMap, rtr.tilta.TiltaCatapult.DEAD_ZONE, dx, dy);
                dead += ours ? 1 : 0;
            }
        }
        check("ядро, кольцо и мёртвая зона — та же метрика, что у игры", agrees);
        eq("мёртвая зона — 25 тайлов вокруг центра башни", 25, dead);
        check("в мёртвой зоне угол (2,2), а (3,0) уже нет",
                rtr.tilta.TiltaCatapult.inDeadZone(2, 2) && !rtr.tilta.TiltaCatapult.inDeadZone(3, 0));
        eq("мёртвая зона 3 тайла", 3, rtr.tilta.TiltaCatapult.DEAD_ZONE);
    }

    private static boolean inRangeMap(byte[][] map, int distance, int dx, int dy) {
        int x = distance + dx;
        int y = distance + dy;
        return x >= 0 && y >= 0 && x < map.length && y < map[0].length && map[x][y] > 0;
    }

    /**
     * Aiming "into the thick" (2.19.0): whoever has more crowd monsters in the 3x3 core; on a
     * tie, the one nearest the tower, then earlier in the list. The crowd is wider than
     * the candidates: the splash also hits those the aiming filtered out.
     */
    private static void checkCatapultAim() {
        int[] candidateX = {110, 106, 95, 90};
        int[] candidateY = {100, 106, 112, 90};
        // crowd: the candidates themselves, two neighbors each at 1 and 2, three non-candidates around 3
        // and one past the edge of its core (92,90)
        int[] crowdX = {110, 106, 95, 90, 107, 106, 96, 94, 91, 90, 89, 92};
        int[] crowdY = {100, 106, 112, 90, 106, 107, 112, 113, 90, 91, 89, 90};
        int pick = rtr.tilta.TiltaCatapult.densestTarget(candidateX, candidateY, crowdX, crowdY, 100, 100);
        eq("в гущу: четверо в ядре у кандидата 3 (трое из них не кандидаты)", 3, pick);
        boolean steady = true;
        java.util.Random random = new java.util.Random(7L);
        for (int round = 0; round < 20; round++) {
            int[] order = shuffled(crowdX.length, random);
            int[] shuffledX = new int[crowdX.length];
            int[] shuffledY = new int[crowdY.length];
            for (int index = 0; index < order.length; index++) {
                shuffledX[index] = crowdX[order[index]];
                shuffledY[index] = crowdY[order[index]];
            }
            steady &= rtr.tilta.TiltaCatapult.densestTarget(candidateX, candidateY, shuffledX, shuffledY, 100, 100) == pick;
        }
        check("детерминизм: порядок толпы выбор не меняет (20 перестановок)", steady);
        int[] trioX = {110, 106, 95};
        int[] trioY = {100, 106, 112};
        int[] withoutThreeX = {110, 106, 95, 107, 106, 96, 94};
        int[] withoutThreeY = {100, 106, 112, 106, 107, 112, 113};
        eq("равная гуща -> ближний к башне", 1,
                rtr.tilta.TiltaCatapult.densestTarget(trioX, trioY, withoutThreeX, withoutThreeY, 100, 100));
        // neighbors one tile away are not in the 3x3 core: three around 0 at distance 2, two right next to 1
        eq("гуща — только ядро 3x3, соседи через тайл не в счёт", 1, rtr.tilta.TiltaCatapult.densestTarget(
                new int[] {120, 130}, new int[] {100, 100},
                new int[] {120, 122, 118, 120, 130, 131, 129}, new int[] {100, 100, 100, 102, 100, 100, 101}, 100, 100));
        eq("равны и гуща, и расстояние -> раньше в списке", 0, rtr.tilta.TiltaCatapult.densestTarget(
                new int[] {100, 110}, new int[] {110, 100}, new int[] {100, 110}, new int[] {110, 100}, 100, 100));
        eq("кандидатов нет -> -1", -1,
                rtr.tilta.TiltaCatapult.densestTarget(new int[0], new int[0], crowdX, crowdY, 100, 100));
    }

    private static int[] shuffled(int size, java.util.Random random) {
        int[] order = new int[size];
        for (int index = 0; index < size; index++) {
            order[index] = index;
        }
        for (int index = size - 1; index > 0; index--) {
            int other = random.nextInt(index + 1);
            int keep = order[index];
            order[index] = order[other];
            order[other] = keep;
        }
        return order;
    }

    /** Head stage and panel line of the water catapult (2.19.0). */
    private static void checkCatapultPanel() {
        eq("BASE -> стадия 0", 0, catapultStage(rtr.objects.towerhead.TowerBase.TowerUpgradeStage.BASE));
        eq("UPGRADE_1 -> 1", 1, catapultStage(rtr.objects.towerhead.TowerBase.TowerUpgradeStage.UPGRADE_1));
        eq("UPGRADE_2 -> 2", 2, catapultStage(rtr.objects.towerhead.TowerBase.TowerUpgradeStage.UPGRADE_2));
        eq("ICE -> 3", 3, catapultStage(rtr.objects.towerhead.TowerBase.TowerUpgradeStage.ICE));
        eq("null (сейв без стадии) -> BASE", 0, catapultStage(null));
        boolean others = true;
        for (rtr.objects.towerhead.TowerBase.TowerUpgradeStage stage : new rtr.objects.towerhead.TowerBase.TowerUpgradeStage[] {
            rtr.objects.towerhead.TowerBase.TowerUpgradeStage.UPGRADE_3,
            rtr.objects.towerhead.TowerBase.TowerUpgradeStage.FIRE,
            rtr.objects.towerhead.TowerBase.TowerUpgradeStage.POISON,
            rtr.objects.towerhead.TowerBase.TowerUpgradeStage.LIGHTNING}) {
            others &= catapultStage(stage) == 3;
        }
        check("UPGRADE_3 и ветки FIRE / POISON / LIGHTNING -> значения ICE", others);
        check("дождь с UPGRADE_1, не с BASE", rtr.tilta.TiltaCatapult.RAIN_FROM_STAGE == 1);

        String water = rtr.tilta.TiltaCatapult.panelLine(25, false, -1, false, 804);
        System.out.println("       панель BASE = " + water);
        check("BASE: только вода, без льда и дождя", "$GRE1Water: $RED025 shots".equals(water));
        String ice = rtr.tilta.TiltaCatapult.panelLine(7, true, 20, true, 804);
        System.out.println("       панель ICE = " + ice);
        check("ICE: вода, лёд в выстрелах и дождь",
                "$GRE1Water: $RED07 shots  $GRE1Ice: $RED020  $GRE1Rain: $RED0+1/804t".equals(ice));
        check("лёд при essencePerShot=0 — free",
                rtr.tilta.TiltaCatapult.panelLine(0, true, -1, true, 804).contains("Ice: $RED0free"));
    }

    private static int catapultStage(rtr.objects.towerhead.TowerBase.TowerUpgradeStage stage) {
        return rtr.objects.towerhead.towerheadflags.WaterCatapultTowerHeadFlags.stageIndex(stage);
    }

    /**
     * Water catapult head (2.19.0): sheet size and sheet choice by stage with
     * fallbacks ice -> normal -> sling. Loading is replaced by a predicate (the real one
     * touches GL); the choice is the same TiltaHeadSheet.choose as in the game.
     */
    private static void checkHeadSheet() {
        check("лист головы 256x128 годится", rtr.tilta.TiltaHeadSheet.validSize(256, 128));
        int[][] wrong = {{255, 128}, {256, 127}, {128, 256}, {512, 256}, {256, 96}, {0, 0}};
        boolean rejected = true;
        for (int[] size : wrong) {
            rejected &= !rtr.tilta.TiltaHeadSheet.validSize(size[0], size[1]);
        }
        check("любой другой размер — откат: TowerSprite режет ровно 8x4 кадра по 32", rejected);

        String water = rtr.tilta.TiltaHeadSheet.SHEET;
        String ice = rtr.tilta.TiltaHeadSheet.ICE_SHEET;
        check("листы головы — рядом с towers.png",
                "res/towers/waterCatapult.png".equals(water) && "res/towers/waterCatapultIce.png".equals(ice)
                        && "res/towers/towers.png".equals(rtr.tilta.TiltaHeadSheet.TOWERS));
        java.util.Set<String> both = new java.util.HashSet<String>(java.util.Arrays.asList(water, ice));
        java.util.Set<String> onlyWater = java.util.Collections.singleton(water);
        java.util.Set<String> onlyIce = java.util.Collections.singleton(ice);
        java.util.Set<String> none = java.util.Collections.<String>emptySet();
        int iceStage = catapultStage(rtr.objects.towerhead.TowerBase.TowerUpgradeStage.ICE);
        check("ICE: ледяной лист", ice.equals(chooseHead(iceStage, both, null)));
        check("ICE без ледяного листа -> обычный лист", water.equals(chooseHead(iceStage, onlyWater, null)));
        check("ICE без обоих листов -> голова пращи", chooseHead(iceStage, none, null) == null);
        boolean waterStages = true;
        boolean neverIce = true;
        for (rtr.objects.towerhead.TowerBase.TowerUpgradeStage stage : new rtr.objects.towerhead.TowerBase.TowerUpgradeStage[] {
            rtr.objects.towerhead.TowerBase.TowerUpgradeStage.BASE,
            rtr.objects.towerhead.TowerBase.TowerUpgradeStage.UPGRADE_1,
            rtr.objects.towerhead.TowerBase.TowerUpgradeStage.UPGRADE_2}) {
            waterStages &= water.equals(chooseHead(catapultStage(stage), both, null));
            neverIce &= chooseHead(catapultStage(stage), onlyIce, null) == null;
        }
        check("BASE / U1 / U2: обычный лист", waterStages);
        check("BASE / U1 / U2 ледяной не берут: без обычного — праща", neverIce);
        check("ветки UPGRADE_3 / FIRE / POISON / LIGHTNING — как ICE", ice.equals(chooseHead(
                catapultStage(rtr.objects.towerhead.TowerBase.TowerUpgradeStage.FIRE), both, null)));

        java.util.List<String> asked = new java.util.ArrayList<String>();
        chooseHead(iceStage, both, asked);
        check("ICE с ледяным листом обычный не грузит", java.util.Collections.singletonList(ice).equals(asked));
        asked.clear();
        chooseHead(iceStage, onlyWater, asked);
        check("откат ICE: сначала лёд, потом обычный", java.util.Arrays.asList(ice, water).equals(asked));
        asked.clear();
        chooseHead(catapultStage(rtr.objects.towerhead.TowerBase.TowerUpgradeStage.BASE), both, asked);
        check("BASE ледяной лист не грузит", java.util.Collections.singletonList(water).equals(asked));
    }

    /** TiltaHeadSheet.choose with stubbed loading: sheets from usable are valid, request order goes to asked. */
    private static String chooseHead(int stage, final java.util.Set<String> usable, final java.util.List<String> asked) {
        return rtr.tilta.TiltaHeadSheet.choose(stage, new java.util.function.Predicate<String>() {
            @Override
            public boolean test(String path) {
                if (asked != null) {
                    asked.add(path);
                }
                return usable.contains(path);
            }
        });
    }

    /**
     * Building toggles (2.20.0): the RightPanel menu button leads to the same tileset
     * it places, otherwise click and hover would check another building's toggle.
     */
    private static void checkBuildMenuNames() {
        String[][] buttons = {
            {"panelSupportBeacon", "SUPPORT_BEACON"},
            {"panelCorpseReclaimer", "CORPSE_RECLAIMER"},
            {"panelSoulAnchor", "SOUL_ANCHOR"},
            {"panelWaterCatapult", "WATER_CATAPULT"},
            {"panelSoulLantern", "SOUL_LANTERN"},
            {"panelRoadCamp", "ROAD_CAMP"},
            {"panelForemanPost", "FOREMAN_POST"},
        };
        for (String[] button : buttons) {
            check("кнопка " + button[0] + " — тайлсет " + button[1],
                    button[1].equals(rtr.tilta.TiltaBuildMenu.tileSetOf(button[0])));
        }
        check("ванильная кнопка — не постройка мода", rtr.tilta.TiltaBuildMenu.tileSetOf("panelBowTower") == null);
        check("тип null (ничего не ставим) разрешён", rtr.tilta.TiltaBuildMenu.allows((String) null));
    }

    private static void check(String what, boolean cond) {
        if (cond) {
            ok(what);
        } else {
            bad(what);
        }
    }

    private static void ok(String what) {
        passed++;
        System.out.println("  ok   " + what);
    }

    private static void bad(String what) {
        failed++;
        System.out.println("  FAIL " + what);
    }
}
