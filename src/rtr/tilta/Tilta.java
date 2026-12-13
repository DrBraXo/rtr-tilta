package rtr.tilta;

import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.FileOutputStream;
import java.net.URL;
import java.util.Properties;

/**
 * External config of the Tilta mod for Rise to Ruins (Update 2d).
 *
 * Contract:
 *  - reads tilta.properties from the game's working folder (next to Core.jar);
 *  - hot reload: the file is re-read when its mtime changes, but no more often than RELOAD_INTERVAL_MS;
 *  - any error falls back to defaults, exceptions are NEVER let out
 *    (the getters are called from the game loop, a thrown exception would crash the game);
 *  - multipliers are clamped to [MIN_MULTIPLIER, MAX_MULTIPLIER].
 *
 * Target platform: Java 8 (the game's JRE 1.8.0_202), hence no NIO streams and no var.
 */
public final class Tilta {

    private static final String FILE_NAME = "tilta.properties";
    private static final String LOG_PREFIX = "[tilta] ";

    /** How often the file system may be touched, ms. */
    private static final long RELOAD_INTERVAL_MS = 1000L;

    private static final float MIN_MULTIPLIER = 0.05f;
    private static final float MAX_MULTIPLIER = 100.0f;

    private static final String KEY_ENABLED = "enabled";
    private static final String KEY_PRESSURE = "difficulty.monsterPressure";
    private static final String KEY_MONSTER_HEALTH = "difficulty.monsterHealth"; // 2.17.5
    private static final String KEY_DAMAGE = "tower.damage.multiplier";
    private static final String KEY_RANGE = "tower.range.multiplier";
    private static final String KEY_SPEED = "tower.attackSpeed.multiplier";
    private static final String KEY_AURA_DAMAGE = "beacon.aura.damage.multiplier";
    private static final String KEY_AURA_SPEED = "beacon.aura.attackSpeed.multiplier";
    private static final String KEY_AURA_RADIUS = "beacon.aura.radius";
    private static final String KEY_AURA_RANGE = "beacon.aura.firingRange.multiplier";
    private static final String KEY_AURA_RANGE_STEP = "beacon.aura.firingRange.multiplierPerUpgrade";
    private static final String KEY_AURA_IGNORE_GRABBED = "beacon.aura.ignoreGrabbedMobs";
    private static final String KEY_AURA_ENERGY = "beacon.aura.energyPerTower";
    private static final String KEY_AURA_ENERGY_PERIOD = "beacon.aura.energyPeriodTicks";
    private static final String KEY_RECLAIMER_RADIUS = "reclaimer.radius";
    private static final String KEY_RECLAIMER_MIN = "reclaimer.periodTicksMin";
    private static final String KEY_RECLAIMER_MAX = "reclaimer.periodTicksMax";
    // upgrade stages: stage value = base +/- step * stage number
    private static final String KEY_AURA_RADIUS_STEP = "beacon.aura.radiusPerUpgrade";
    private static final String KEY_AURA_DAMAGE_STEP = "beacon.aura.damage.multiplierPerUpgrade";
    private static final String KEY_AURA_SPEED_STEP = "beacon.aura.attackSpeed.multiplierPerUpgrade";
    private static final String KEY_RECLAIMER_RADIUS_STEP = "reclaimer.radiusPerUpgrade";
    private static final String KEY_RECLAIMER_PERIOD_STEP = "reclaimer.periodTicksPerUpgrade";
    private static final String KEY_ANCHOR_RADIUS = "soulAnchor.radius";
    private static final String KEY_ANCHOR_PERIOD = "soulAnchor.periodTicks";
    private static final String KEY_ANCHOR_PERIOD_STEP = "soulAnchor.periodTicksPerUpgrade";
    private static final String KEY_ANCHOR_GATE_LIMIT = "soulAnchor.maxGateInstabilityPercent";
    private static final String KEY_ANCHOR_ESSENCE = "soulAnchor.essencePerSoul";
    // --- Summoning house: lures wandering souls
    private static final String KEY_LANTERN_RADIUS = "soulLantern.villageRange";
    private static final String KEY_LANTERN_RADIUS_STEP = "soulLantern.villageRangePerUpgrade";
    private static final String KEY_LANTERN_LURE_RADIUS = "soulLantern.lureRadius";
    private static final String KEY_LANTERN_LURE_RADIUS_STEP = "soulLantern.lureRadiusPerUpgrade";
    private static final String KEY_LANTERN_WORKERS = "soulLantern.workers";
    private static final String KEY_LANTERN_WORKERS_STEP = "soulLantern.workersPerUpgrade";
    private static final String KEY_LANTERN_WEIGHT = "soulLantern.lureWeight";
    private static final String KEY_LANTERN_GATHER = "soulLantern.gatherDistance";
    private static final String KEY_LANTERN_ENERGY = "soulLantern.energyMax";
    private static final String KEY_LANTERN_ENERGY_STEP = "soulLantern.energyMaxPerUpgrade";
    private static final String KEY_LANTERN_LURE_COST = "soulLantern.lureEnergyCost";
    // --- Road camp: speeds up road building around itself
    private static final String KEY_ROADCAMP_PERCENT = "roadCamp.roadSpeedPercent";
    private static final String KEY_ROADCAMP_RADIUS = "roadCamp.radius";
    private static final String KEY_LANTERN_GHOST_WANDER = "soulLantern.ghostWanderChance";
    private static final String KEY_LANTERN_WEAK = "soulLantern.unstaffedPenalty";
    private static final String KEY_LANTERN_FULL = "soulLantern.fullStrengthPercent";
    // --- Performance: measurements and hot-spot fixes
    // --- Camera: how many zoom-out steps to add beyond the vanilla limit (2.15.0)
    private static final String KEY_ZOOM_EXTRA = "camera.extraZoomOutSteps";
    // --- Foreman's office: cap on builders at one construction site (2.16.0)
    private static final String KEY_FOREMAN_CAP = "foremanPost.maxBuildersPerSite";
    private static final String KEY_PERF_PROFILE = "perf.profile";
    private static final String KEY_PERF_REPORT = "perf.reportSeconds";
    private static final String KEY_PERF_OPTIMIZE = "perf.optimizations";
    private static final String KEY_PERF_PARTICLE_NORM = "perf.normalizeParticlesByArea";
    // --- tier four: three specialisation branches for every tower
    private static final String KEY_BRANCH_FOCUS = "branch.focusBonus";
    private static final String KEY_CONDUIT_ENERGY = "beacon.branch.conduit.essencePerTower";
    private static final String KEY_PYRE_DAMAGE = "reclaimer.branch.pyre.damage";
    private static final String KEY_PYRE_RADIUS = "reclaimer.branch.pyre.radius";
    private static final String KEY_BARROW_XP = "reclaimer.branch.barrow.godXpPerRite";
    private static final String KEY_BARROW_RITE = "reclaimer.branch.barrow.riteTicks";
    private static final String KEY_BARROW_FAITH = "reclaimer.branch.barrow.faithPerRite";
    private static final String KEY_BARROW_RADIUS = "reclaimer.branch.barrow.faithRadius";
    private static final String KEY_MAW_SECOND = "soulAnchor.branch.maw.secondVictimPercent";
    private static final String KEY_SANCTUARY_HP = "soulAnchor.branch.sanctuary.hitPointsPercent";
    private static final String KEY_TOLL_ESSENCE = "soulAnchor.branch.toll.essenceBonusPercent";
    private static final String KEY_TOLL_INSTABILITY = "soulAnchor.branch.toll.instabilityPercent";
    // --- Water catapult (2.19.0)
    private static final String KEY_CATAPULT_DAMAGE = "catapult.damage.multiplier";
    private static final String KEY_CATAPULT_RANGE = "catapult.range";
    private static final String KEY_CATAPULT_SOAK_TICKS = "catapult.soak.ticks";
    private static final String KEY_CATAPULT_CHILL_MULTIPLIER = "catapult.chill.multiplier";
    private static final String KEY_CATAPULT_CHILL_TICKS = "catapult.chill.ticks";
    private static final String KEY_CATAPULT_RAIN_TICKS = "catapult.rain.ticksPerShot";
    private static final String KEY_CATAPULT_ESSENCE = "catapult.essencePerShot";
    // --- Toggles for the mod's buildings in the build menu (2.20.0, TILTA-PATCH-47).
    // Prefixes as for the other building settings. They only decide placing new ones.
    private static final String KEY_BEACON_ENABLED = "beacon.enabled";
    private static final String KEY_RECLAIMER_ENABLED = "reclaimer.enabled";
    private static final String KEY_ANCHOR_ENABLED = "soulAnchor.enabled";
    private static final String KEY_CATAPULT_ENABLED = "catapult.enabled";
    private static final String KEY_LANTERN_ENABLED = "soulLantern.enabled";
    private static final String KEY_ROADCAMP_ENABLED = "roadCamp.enabled";
    private static final String KEY_FOREMAN_ENABLED = "foremanPost.enabled";

    // --- Recommended values: they are written into the config template if there is no file.
    // This is NOT the same as the fallback on garbage in a value: there multipliers always
    // return to 1.0, i.e. to vanilla, otherwise a typo in the file would silently
    // turn into a buff. The radii of the new towers have no vanilla counterpart,
    // so for them the recommended value is the default value.
    // The only number in the mod that makes the game HARDER rather than the player stronger.
    //
    // The multiplier is linear and sits on the final daily spawn rate
    // (TILTA-PATCH-15 in SpawnModule): 1.5 = one and a half times more monsters per day.
    // It started at 1.05, "take off some five percent of easiness, and not abruptly", and then
    // the player went iteratively. Until 2.20.0 balance was kept by pressure rather than by cutting
    // tower buffs (1.6): the player likes the mod's mechanics. In 2.20.0 he set
    // a new set himself: pressure and monster health at 1.5 each, towers more modest:
    // 1.15 / 1.15 / 1.1.
    private static final float DEF_PRESSURE = 1.5f;
    // 2.17.5: monster health multiplier. Until 2.20.0 the default was vanilla
    // (the player asked for a knob, not a new difficulty); 1.5 comes from his 2.20.0 set.
    private static final float DEF_MONSTER_HEALTH = 1.5f;
    // Recommended tower multipliers (2.20.0). Garbage or a missing key gives 1.0, see load().
    private static final float DEF_DAMAGE = 1.15f;
    private static final float DEF_RANGE = 1.15f;
    private static final float DEF_SPEED = 1.1f;
    private static final float DEF_AURA_DAMAGE = 1.25f;
    private static final float DEF_AURA_SPEED = 1.2f;
    private static final int DEF_AURA_RADIUS = 9;
    // Firing range under a beacon. More modest than damage (1.25) and speed (1.2)
    // on purpose: range in this game is worth more than both, because it decides HOW MANY
    // towers reach the corridor at all, not how hard a single one hits.
    private static final float DEF_AURA_RANGE = 1.15f;
    private static final float DEF_AURA_RANGE_STEP = 0.07f;
    // A tower under a beacon is not distracted by mobs the player carries with a spell.
    private static final boolean DEF_AURA_IGNORE_GRABBED = true;
    private static final int DEF_AURA_ENERGY = 2;
    // The fee is charged once every 900 ticks, not every 60-tick aura cycle.
    //
    // A game day is 132000 ticks (TimeModule, the sum of six phases). With a fee
    // every 60 ticks one covered tower cost 2 * 2200 = 4400 essence per
    // day. The number was checked on the player's real save: two beacons covered 5 and 4
    // towers, i.e. demanded 39600 per day, with nine occultists whose
    // ceiling is 9 * 2567 = 23100 per day even without a single pause in prayer. So
    // the aura asked for 171% of the village's maximum possible income; in the save
    // both beacons had 2 and 6 essence out of 250 in the tank, and the whole network hung in
    // low power.
    //
    // 900 ticks give 293 per day per covered tower: the same two beacons cost 2640,
    // about 11% of the ceiling. Noticeable, grows linearly with the width of the field, but does not
    // sink the economy. Want it pricier: lower the period, it is a direct proportion.
    private static final int DEF_AURA_ENERGY_PERIOD = 900;
    private static final int DEF_RECLAIMER_RADIUS = 18;
    private static final int DEF_RECLAIMER_MIN = 60;
    private static final int DEF_RECLAIMER_MAX = 120;
    private static final int DEF_AURA_RADIUS_STEP = 2;
    private static final float DEF_AURA_DAMAGE_STEP = 0.15f;
    private static final float DEF_AURA_SPEED_STEP = 0.15f;
    private static final int DEF_RECLAIMER_RADIUS_STEP = 3;
    private static final int DEF_RECLAIMER_PERIOD_STEP = 15;
    // Radius 16 (2.20.0; before that 32, like the ballista at its base stage). Period
    // 600 ticks = 10 s, step 80 ticks: 600 / 520 / 440, i.e. 10 / 8.7 / 7.3 s.
    private static final int DEF_ANCHOR_RADIUS = 16;
    private static final int DEF_ANCHOR_PERIOD = 600;
    private static final int DEF_ANCHOR_PERIOD_STEP = 80;
    // The price of one soul from the tower's own tank.
    //
    // Derived from the vanilla yield, not assigned. A sacrifice gives
    //   (level * experienceMultiplier + experience) / 25 * 4
    // essence, and experienceMultiplier is 50 for ALL monsters. In the player's save
    // that is a level 4-5 drone with about 27 experience, i.e. 36-44 essence per soul.
    // Until 2.20.0 the price was 25: typical prey at a profit, small fry at a loss (a level 2 mob
    // gives 16). At 50 (the player's 2.20.0 set) even typical prey is slightly at a loss,
    // monsters from level 6 pay off (52 and up), and elites are very profitable (a level 12
    // specter gives 104). The point of the fee is unchanged: the tower stops being a free
    // "monster -> essence" converter and becomes a choice of whom to drag into the gate.
    private static final int DEF_ANCHOR_ESSENCE = 50;
    // Summoning house. TWO different radii, and they used to be one; that was a bug.
    //
    // baseRange in vanilla is NOT a building parameter but the VILLAGE radius: RangeBuilder
    // spreads the RANGE_AND_DESIRABILITY map over it, and that map drives isInRange()
    // of every building, i.e. whether it works at all, plus the desirability of the spot,
    // corruption resistance and the threat map.
    //
    // While the lure was computed from baseRange, the house at the third stage declared a radius
    // of 56: the level of an almost fully upgraded castle (32..60), four times that of the
    // reliquary (12) and three times that of housing (16). One mid-tier building quietly
    // worked as a second castle, and on top of that spread its
    // negative desirability -3 over all 56 tiles.
    //
    // Now the village range is honest, on par with the reliquary: 8 / 10 / 12.
    private static final int DEF_LANTERN_RADIUS = 8;
    private static final int DEF_LANTERN_RADIUS_STEP = 2;
    // And the full-strength call zone is a separate number that affects nothing in vanilla.
    private static final int DEF_LANTERN_LURE_RADIUS = 24;
    private static final int DEF_LANTERN_LURE_RADIUS_STEP = 16;
    // Staff: 2 / 3 / 4 keepers. Vanilla scale: the reliquary gives 2 -> 4
    // occultists, Essence Altar 4.
    private static final int DEF_LANTERN_WORKERS = 2;
    private static final int DEF_LANTERN_WORKERS_STEP = 1;
    // Weight of the wander mode. The check in AIWander is randomInt(weight) == 0, i.e.
    // LESS means MORE OFTEN. Vanilla reference points from the ghost flags: the pull towards its own
    // corpse wanderGhostWeight = 10, wandering anywhere 50. We set 6 so the house
    // beats the corpse but does not cancel vanilla behaviour altogether.
    // 1, not 6. The meaning changed: it is now a MULTIPLIER on distance, not
    // a standalone chance. At 1 inside the radius the weight is 1, i.e.
    // randomInt(1) == 0 is ALWAYS true: a soul within the radius goes to the house for sure.
    //
    // The old six together with vanilla wanderChance = 300 gave a call roughly
    // once every minute and a half per soul, after which the soul left again right away.
    // In all that time the player NEVER saw the house lure anyone, and he was right:
    // the mechanic formally worked but had no observable effect.
    private static final int DEF_LANTERN_WEIGHT = 1;
    // How widely a soul spreads around the house after reaching it. 4 tiles:
    // resurrect hits a radius of 2, so the cluster stays within a couple of casts.
    private static final int DEF_LANTERN_GATHER = 4;
    // The house's tank and the price of one call.
    //
    // This is NOT panel decoration but a fix for a real breakage. AIPray selects
    // buildings for prayer with the condition
    //   energy >= energyMax + energyInRoute
    // and thereby IMMEDIATELY discards everything whose energyMax is zero: 0 >= 0
    // is always true. While the house had no tank it was invisible to prayer
    // forever, and the keepers honestly went to pray where there is a tank: at
    // the occultists' altars. That is what the player saw: the house empty, the keepers at the altars.
    //
    // Just giving it a tank is not enough: once full, the house would again become
    // invisible by the same condition, and the keepers would again go to the altars. So
    // the energy must be spent, and the soul call itself spends it. As a bonus the tank
    // gains a meaning: an empty house calls no one, a full one calls at full strength.
    //
    // The 200/300/400 ladder is taken from Essence Altar: the same order of magnitude for a prayer
    // building that the player has already seen. A prayer cycle (3600 ticks) gives 25..45,
    // 35 on average, so two keepers bring about 70 per 3600 ticks. At
    // a price of 2 that is ~35 calls over the same span, i.e. with full staff the tank is almost
    // never empty, and without staff the lure fades by itself.
    private static final int DEF_LANTERN_ENERGY = 200;
    private static final int DEF_LANTERN_ENERGY_STEP = 100;
    private static final int DEF_LANTERN_LURE_COST = 2;
    // 50 percent is EXACTLY twice as fast: the game computes work time as
    // speedBase - speedBase * (percent / 100), the cap of 90 is in the game itself.
    // Reference point: the only vanilla building with this mechanic, Way Maker
    // Shack, gives 10 percent (15 at the top upgrade).
    private static final int DEF_ROADCAMP_PERCENT = 50;
    private static final int DEF_ROADCAMP_RADIUS = 30;
    // How often a soul decides to wander at all when there is a house on the
    // map. The ghost's vanilla value is 300, i.e. roughly once every 14 seconds;
    // with it even a guaranteed call is barely visible. 60 gives a decision roughly
    // every three seconds, and souls noticeably start gathering at the house.
    private static final int DEF_LANTERN_GHOST_WANDER = 60;
    // How many times weaker the house calls without keepers or with an empty tank.
    // A MULTIPLIER precisely, not a ban: any hard refusal means the mechanic
    // silently does not work and the player can't understand why. That already happened twice.
    private static final int DEF_LANTERN_WEAK = 4;
    private static final int DEF_LANTERN_FULL = 50;
    // The profiler is OFF by default: it writes a report to the console and CSV, and
    // that is extra work per frame for everyone whose performance is fine.
    private static final boolean DEF_PERF_PROFILE = false;
    private static final int DEF_PERF_REPORT = 5;
    private static final int DEF_ZOOM_EXTRA = 1;
    // Vanilla lets people onto a site while no more than six are assigned, i.e. up to
    // seven people (workerCount > 6). Until 2.20.0 the cap was vanilla, in 2.20.0
    // the player lowered it to five.
    private static final int DEF_FOREMAN_CAP = 5;
    // Hot-spot fixes are ON by default and do not change semantics.
    private static final boolean DEF_PERF_OPTIMIZE = true;
    // Particle normalisation by screen area, however, DOES change visibility (at 4K
    // there will be as many particles as at 1080p, not four times as many),
    // so it has its own key: the player's taste, not a pure optimisation.
    private static final boolean DEF_PERF_PARTICLE_NORM = true;
    // 45 is BELOW the 50% storm threshold: no lightning at all.
    // It used to be 70, right inside the storm band; the gate struck lightning every 1.9 seconds
    // around the clock, because the anchor kept topping it up to the very ceiling.
    // 49, not 45: the storm starts exactly at 50%, so the "no lightning" guarantee
    // is the same, and the working window is a fifth larger. Details at GATE_LIMITS.
    private static final int DEF_ANCHOR_GATE_LIMIT = 49;
    // A branch takes nothing away: all three keep the third-stage values, and the
    // specialisation goes on top. The vanilla fork works the same way: the nodes
    // are equal in price and stats, only the addition differs.
    private static final float DEF_BRANCH_FOCUS = 0.15f;
    private static final int DEF_CONDUIT_ENERGY = 8;
    private static final int DEF_PYRE_DAMAGE = 15;
    private static final int DEF_PYRE_RADIUS = 2;
    // Barrow. The numbers are taken from vanilla, not invented: the vast majority of
    // vanilla faith events are exactly +1 within a radius of 4-6
    // (MobModule.influenceFaithInArea, 20+ places), and the typical portion of god XP is
    // 0.01, it appears in the code 52 times; 1.0 and 5.0 are rare big
    // events such as constructing a building. Since 2.20.0 the rite gives two such portions
    // (the player's set): once every 600 ticks, 6 times a minute: 0.12 god XP per minute.
    private static final float DEF_BARROW_XP = 0.02f;
    private static final int DEF_BARROW_RITE = 600;
    private static final int DEF_BARROW_FAITH = 1;
    private static final int DEF_BARROW_RADIUS = 6;
    private static final int DEF_MAW_SECOND = 50;
    private static final int DEF_SANCTUARY_HP = 30;
    private static final int DEF_TOLL_ESSENCE = 50;
    private static final int DEF_TOLL_INSTABILITY = 50;
    // Water catapult. Its damage is already counted in the effective budget of the 2.19.0 spec,
    // so its own multiplier defaults to vanilla: a balance knob.
    private static final float DEF_CATAPULT_DAMAGE = 1.0f;
    // 501 = the elemental's healthRegenRate (500) plus the ">" comparison: any catapult
    // cycle is shorter, and under fire the elemental does not heal at all.
    private static final int DEF_CATAPULT_SOAK_TICKS = 501;
    // Until 2.20.0: x0.9 for 2001 ticks, exactly the vanilla chill of thermal mobs, for those
    // immune to cold. Since 2.20.0 (the player's set) stronger and shorter: x0.75 for 600 ticks.
    private static final float DEF_CATAPULT_CHILL_MULTIPLIER = 0.75f;
    private static final int DEF_CATAPULT_CHILL_TICKS = 600;
    /** Cap on the catapult status durations: a spring night. */
    private static final int MAX_CATAPULT_STATUS_TICKS = 36000;
    /** Below 0.1 icing hits the vanilla speed floor of 0.15 anyway. */
    private static final float MIN_CATAPULT_CHILL_MULTIPLIER = 0.1f;
    // 804 = 4 bucket trips per shot x 201 ticks per trip: the well's rain catch
    // (rainCatchRate 200 plus the ">" comparison in ObjectBase.catchRain).
    private static final int DEF_CATAPULT_RAIN_TICKS = 804;
    private static final int MIN_CATAPULT_RAIN_TICKS = 100;
    private static final int MAX_CATAPULT_RAIN_TICKS = 10000;
    // 12 is the average of the two essence rates of the vanilla ICE stages (2.19.0 spec, section 3).
    private static final int DEF_CATAPULT_ESSENCE = 12;
    /** Tank of the ice stage: a shot can never cost more. */
    private static final int MAX_CATAPULT_ESSENCE = 250;
    // 15 tiles since 2.20.5 (14 from 2.19.0). A base value: tower.range.multiplier and the beacon
    // aura apply on top of it (WaterCatapultTowerHeadFlags.getDistance, TiltaTargeting).
    private static final int DEF_CATAPULT_RANGE = 15;
    /** Inside TiltaCatapult.DEAD_ZONE the catapult never fires, so a smaller range would silence it. */
    private static final int MIN_CATAPULT_RANGE = TiltaCatapult.DEAD_ZONE + 1;
    /** The same ceiling as the other radius settings. */
    private static final int MAX_CATAPULT_RANGE = 64;
    // Building toggles: all in the menu except the summoning house, which is in beta and untested
    // in a real game (2.20.0).
    private static final boolean DEF_BEACON_ENABLED = true;
    private static final boolean DEF_RECLAIMER_ENABLED = true;
    private static final boolean DEF_ANCHOR_ENABLED = true;
    private static final boolean DEF_CATAPULT_ENABLED = true;
    private static final boolean DEF_LANTERN_ENABLED = false;
    private static final boolean DEF_ROADCAMP_ENABLED = true;
    private static final boolean DEF_FOREMAN_ENABLED = true;

    /** Tier four branches. Match TowerUpgradeStage FIRE/ICE/third in meaning. */
    public static final int BRANCH_NONE = 0;
    public static final int BRANCH_FIRE = 1;
    public static final int BRANCH_ICE = 2;
    public static final int BRANCH_THIRD = 3;

    // Read from the game loop, written from reload -> volatile.
    private static volatile boolean enabled = true;
    private static volatile float pressure = DEF_PRESSURE;
    private static volatile float monsterHealth = DEF_MONSTER_HEALTH;
    private static volatile float towerDamage = 1.0f;
    private static volatile float towerRange = 1.0f;
    private static volatile float towerAttackSpeed = 1.0f;

    private static final Object LOCK = new Object();

    /** Not volatile on purpose: a race only causes an extra mtime check. */
    private static long nextCheckAt = 0L;
    private static long lastModified = -1L;
    private static File resolvedFile = null;
    private static boolean resolveAttempted = false;

    private Tilta() {
    }

    public static float towerDamageMultiplier() {
        refreshIfNeeded();
        return enabled ? towerDamage : 1.0f;
    }

    public static float towerRangeMultiplier() {
        refreshIfNeeded();
        return enabled ? towerRange : 1.0f;
    }

    public static float towerAttackSpeedMultiplier() {
        refreshIfNeeded();
        return enabled ? towerAttackSpeed : 1.0f;
    }

    /**
     * Multiplier of the missile's FLIGHT range. It is exactly the same multiplier as the
     * targeting radius (TowerHeadFlags.getDistance), and that is essential:
     * while they match, the vanilla margin "the missile flies farther than the tower
     * aims" holds at any knob value. If they diverge, the tower
     * will again shoot at a target the missile can't reach and waste
     * ammunition.
     *
     * The beacon aura is deliberately not included here: it multiplies damage and fire rate, and
     * does not touch the targeting radius (TowerHeadFlags is one object for all towers
     * of a type and stage, a particular tower simply has no radius of its own).
     * If the aura ever gets a radius, it must be added BOTH here AND in getDistance,
     * in one change, otherwise the margin will diverge again.
     */
    public static float missileReachMultiplier() {
        return towerRangeMultiplier();
    }

    // ------------------------------------------------------------------ stage of mod towers

    /**
     * Stage of a mod tower: the building's stage, not the recorded tower head.
     *
     * Vanilla ObjectBase.createTower() passes the stage to the constructor of every
     * vanilla tower, but our three did not get it and took BASE; the same BASE went
     * into the save. Upgrades and tier four branches of the beacon, the reclaimer and the anchor
     * did nothing, although the panel showed the stage numbers.
     */
    public static rtr.objects.towerhead.TowerBase.TowerUpgradeStage buildingStage(rtr.objects.ObjectBase building) {
        try {
            rtr.objects.towerhead.TowerBase.TowerUpgradeStage stage =
                    building == null || building.getObjectFlags() == null
                            ? null : building.getObjectFlags().getTowerUpgradeStage();
            return stage == null ? rtr.objects.towerhead.TowerBase.TowerUpgradeStage.BASE : stage;
        } catch (Throwable t) {
            warnOnce("tower.buildingStage", t);
            return rtr.objects.towerhead.TowerBase.TowerUpgradeStage.BASE;
        }
    }

    // ------------------------------------------------------------------ scaling

    /**
     * For "the more, the stronger" values: radius, damage.
     * Rounded to nearest, but not below 1 and without int overflow.
     */
    public static int scaleUp(int base, float multiplier) {
        if (multiplier == 1.0f) {
            return base;
        }
        long r = Math.round((double) base * (double) multiplier);
        if (r < 1L) {
            r = 1L;
        }
        if (r > (long) Integer.MAX_VALUE) {
            r = (long) Integer.MAX_VALUE;
        }
        return (int) r;
    }

    /**
     * For "the less, the faster" values: delay between shots, reload.
     * A multiplier of 2.0 means "twice as fast", i.e. the delay is divided.
     * Rounded up so as never to get 0 ticks.
     */
    public static int scaleDelay(int base, float multiplier) {
        if (multiplier == 1.0f) {
            return base;
        }
        double m = multiplier < MIN_MULTIPLIER ? MIN_MULTIPLIER : multiplier;
        long r = (long) Math.ceil((double) base / m);
        if (r < 1L) {
            r = 1L;
        }
        if (r > (long) Integer.MAX_VALUE) {
            r = (long) Integer.MAX_VALUE;
        }
        return (int) r;
    }

    /**
     * Reload of a shooting tower under the global attack speed knob.
     *
     * The WHOLE cycle is shrunk, not each delay separately. A vanilla tower's cycle is
     * reload + fire + 1 ticks (both thresholds are compared with ">"), and this extra tick
     * is not part of the delays. While reload and fire were divided separately with rounding
     * up, Spray (2/3) at x1.6 got x1.2: six ticks became five.
     *
     * Without a shot (fire == 0) it is a tower with its own cycle counter, its cycle equals
     * the pause, and plain scaleDelay suits it: the same one it uses to compute its pace.
     */
    public static int scaleCycleReload(int reload, int fire, float multiplier) {
        if (multiplier == 1.0f || reload < 0 || fire < 0) {
            return reload;
        }
        if (fire == 0) {
            return scaleDelay(reload, multiplier);
        }
        long total = scaledCycleBudget(reload, fire, multiplier);
        return (int) Math.round((double) reload * (double) total / (double) (reload + fire));
    }

    /** Pair to scaleCycleReload: the remainder of the shrunk cycle goes to the fire delay. */
    public static int scaleCycleFire(int reload, int fire, float multiplier) {
        if (multiplier == 1.0f || reload < 0 || fire <= 0) {
            return fire;
        }
        return (int) (scaledCycleBudget(reload, fire, multiplier) - scaleCycleReload(reload, fire, multiplier));
    }

    /** reload + fire after shrinking: (reload + fire + 1) / m cycle ticks minus the service tick. */
    private static long scaledCycleBudget(int reload, int fire, float multiplier) {
        double m = multiplier < MIN_MULTIPLIER ? MIN_MULTIPLIER : multiplier;
        long budget = Math.round(((double) reload + (double) fire + 1.0) / m) - 1L;
        if (budget < 0L) {
            budget = 0L;
        }
        return budget > (long) Integer.MAX_VALUE ? (long) Integer.MAX_VALUE : budget;
    }

    // ------------------------------------------------------------------ beacon aura

    /**
     * Registry of towers under a Support Beacon aura: objectID -> expiry moment, ms.
     *
     * Why a registry rather than a field on the tower: TowerHeadFlags is ONE object per
     * (type, stage) pair, shared by all towers of that type. Marking a particular
     * tower through the flags is impossible, the whole type would get buffed at once.
     *
     * The beacon rewrites the expiry on each of its cycles. If the beacon is demolished or
     * runs out of essence, the entries simply expire by themselves.
     */
    private static final java.util.concurrent.ConcurrentHashMap<Integer, AuraEntry> AURA =
            new java.util.concurrent.ConcurrentHashMap<Integer, AuraEntry>();

    /**
     * Registry entry: expiry and aura strength. The strength is stored AS APPLIED rather than
     * recomputed on read, because beacons have upgrade stages:
     * a tower could be covered by a beacon of any stage, while the missile and TowerBase.update()
     * know nothing about the beacon.
     *
     * The expiry MUST be a long. In the first version it lived in a shared float array, and that
     * was a silent breakage: System.currentTimeMillis() is now around 1.785e12, a float has
     * 24 mantissa bits, i.e. the grid step at such numbers is about 131 seconds. Adding
     * a TTL of three seconds simply vanished in rounding, and when it rounded down
     * the entry went stale in the same millisecond and the beacon aura did not work at all.
     */
    private static final class AuraEntry {
        final long until;
        final float damage;
        final float speed;
        final float range;

        AuraEntry(long until, float damage, float speed, float range) {
            this.until = until;
            this.damage = damage;
            this.speed = speed;
            this.range = range;
        }
    }

    /**
     * How long a mark lives, in game ticks: three beacon scan cycles.
     *
     * The expiry used to be in milliseconds (3 s), while the beacon refreshes the mark once every 60
     * GAME ticks. Ticks in the game run per frame: at 14 FPS from the player's save, 60 ticks
     * stretch to 4.3 s, and for about a third of the time towers stood without the aura while the fee
     * was charged in full.
     */
    private static final long AURA_TTL_TICKS = 180L;

    /** Outside a game (self-test, menu) there are no ticks: wall clock, 60 ticks per second. */
    private static final long WALL_NANOS_PER_TICK = 16666667L;

    /**
     * Game time in ticks: advances with update(), stops on pause and speeds up
     * with the game. Within a game it never decreases; the expiries of the aura and
     * of the catapult statuses (TiltaStatus) rely on that.
     *
     * 2.19.0: getTimeOfDayTick() is the tick within the day PHASE, and getDayDuration() is
     * the length of the current phase, not of the day. The old formula day * getDayDuration() + tick
     * jumped by hundreds of thousands of ticks either way at every phase change (day 30,
     * dawn -> morning: +290 thousand), and the aura marks dropped six times a day.
     * Now a day is a constant step, and the phases elapsed since dawn are added to the phase tick:
     * the game changes the day at dawn (TimeModule.runTimeChange).
     */
    static long gameTick() {
        try {
            rtr.TimeModule time = (rtr.TimeModule) rtr.states.StateBase.getModule(rtr.ModuleBase.ModuleType.TIME);
            if (time != null) {
                long phaseStart = DawnOffsets.TICKS[time.getSeason().ordinal()][time.getTimeOfDay().ordinal()];
                return gameClock(time.getDay(), time.getFullDayLength(), phaseStart + time.getTimeOfDayTick());
            }
        } catch (Throwable t) {
            warnOnce("aura.gameTick", t);
        }
        return System.nanoTime() / WALL_NANOS_PER_TICK;
    }

    /**
     * Ticks from dawn to the start of a phase, [season][phase] by ordinal. The clock is called by every
     * auraEntry (every tower under a beacon every tick), and the phase lengths are constant:
     * the table is built once, no arrays per call. The game's enums are loaded from the game, under try.
     */
    private static final class DawnOffsets {
        static final long[][] TICKS = build();

        private static long[][] build() {
            rtr.TimeModule.TimeOfDay[] phases = rtr.TimeModule.TimeOfDay.values();
            rtr.TimeModule.Season[] seasons = rtr.TimeModule.Season.values();
            int dawn = rtr.TimeModule.TimeOfDay.DAWN.ordinal();
            long[][] ticks = new long[seasons.length][phases.length];
            for (rtr.TimeModule.Season season : seasons) {
                int[] fromDawn = new int[phases.length];
                for (int k = 0; k < phases.length; k++) {
                    fromDawn[k] = phases[(dawn + k) % phases.length].getDuration(season);
                }
                for (rtr.TimeModule.TimeOfDay phase : phases) {
                    ticks[season.ordinal()][phase.ordinal()] =
                            ticksSinceDawn(fromDawn, Math.floorMod(phase.ordinal() - dawn, phases.length), 0);
                }
            }
            return ticks;
        }
    }

    /** Ticks since dawn: lengths of the elapsed phases (in order from dawn) plus the current tick. */
    public static long ticksSinceDawn(int[] phaseDurationsFromDawn, int phaseFromDawn, int tickInPhase) {
        long ticks = tickInPhase;
        for (int k = 0; k < phaseFromDawn && k < phaseDurationsFromDawn.length; k++) {
            ticks += phaseDurationsFromDawn[k];
        }
        return ticks;
    }

    /**
     * A day is a constant step daySpan. The sum of the phases is the same in all four seasons,
     * 132000 (TimeModule.TimeOfDay), so the clock does not jump at a season change
     * either.
     */
    public static long gameClock(int day, long daySpan, long ticksSinceDawn) {
        return (long) day * daySpan + ticksSinceDawn;
    }

    /**
     * The fractional part of extra aura ticks, per tower, accumulated between ticks.
     * Without it the speed-up was quantised: a whole extra tick once every ceil(1 / (m - 1)).
     */
    public static final class AuraCarry {
        float value;
    }

    private static volatile float auraDamage = DEF_AURA_DAMAGE;
    private static volatile float auraAttackSpeed = DEF_AURA_SPEED;
    private static volatile int auraRadius = DEF_AURA_RADIUS;
    private static volatile float auraRange = DEF_AURA_RANGE;
    private static volatile float auraRangeStep = DEF_AURA_RANGE_STEP;
    private static volatile boolean auraIgnoreGrabbed = DEF_AURA_IGNORE_GRABBED;
    private static volatile int auraEnergyPerTower = DEF_AURA_ENERGY;
    private static volatile int auraEnergyPeriod = DEF_AURA_ENERGY_PERIOD;

    // Corpse Reclaimer. The game runs at setTargetFrameRate(60), so
    // 60 ticks = 1 second, 120 = 2 seconds.
    private static volatile int reclaimerRadius = DEF_RECLAIMER_RADIUS;
    private static volatile int reclaimerMin = DEF_RECLAIMER_MIN;
    private static volatile int reclaimerMax = DEF_RECLAIMER_MAX;

    private static volatile int auraRadiusStep = DEF_AURA_RADIUS_STEP;
    private static volatile float auraDamageStep = DEF_AURA_DAMAGE_STEP;
    private static volatile float auraSpeedStep = DEF_AURA_SPEED_STEP;
    private static volatile int reclaimerRadiusStep = DEF_RECLAIMER_RADIUS_STEP;
    private static volatile int reclaimerPeriodStep = DEF_RECLAIMER_PERIOD_STEP;

    // Soul Anchor
    private static volatile int anchorRadius = DEF_ANCHOR_RADIUS;
    private static volatile int anchorPeriod = DEF_ANCHOR_PERIOD;
    private static volatile int anchorPeriodStep = DEF_ANCHOR_PERIOD_STEP;
    private static volatile int anchorGateLimit = DEF_ANCHOR_GATE_LIMIT;
    private static volatile int anchorEssence = DEF_ANCHOR_ESSENCE;
    private static volatile int lanternRadius = DEF_LANTERN_RADIUS;
    private static volatile int lanternRadiusStep = DEF_LANTERN_RADIUS_STEP;
    private static volatile int lanternLureRadius = DEF_LANTERN_LURE_RADIUS;
    private static volatile int lanternLureRadiusStep = DEF_LANTERN_LURE_RADIUS_STEP;
    private static volatile int lanternWorkers = DEF_LANTERN_WORKERS;
    private static volatile int lanternWorkersStep = DEF_LANTERN_WORKERS_STEP;
    private static volatile int lanternWeight = DEF_LANTERN_WEIGHT;
    private static volatile int lanternGather = DEF_LANTERN_GATHER;
    private static volatile int lanternEnergy = DEF_LANTERN_ENERGY;
    private static volatile int lanternEnergyStep = DEF_LANTERN_ENERGY_STEP;
    private static volatile int lanternLureCost = DEF_LANTERN_LURE_COST;
    private static volatile int roadCampPercent = DEF_ROADCAMP_PERCENT;
    private static volatile int roadCampRadius = DEF_ROADCAMP_RADIUS;
    private static volatile int lanternGhostWander = DEF_LANTERN_GHOST_WANDER;
    private static volatile int lanternWeak = DEF_LANTERN_WEAK;
    private static volatile int lanternFull = DEF_LANTERN_FULL;
    private static volatile boolean perfProfile = DEF_PERF_PROFILE;
    private static volatile int perfReport = DEF_PERF_REPORT;
    private static volatile int zoomExtra = DEF_ZOOM_EXTRA;
    private static volatile int foremanCap = DEF_FOREMAN_CAP;
    private static volatile boolean perfOptimize = DEF_PERF_OPTIMIZE;
    private static volatile boolean perfParticleNorm = DEF_PERF_PARTICLE_NORM;

    // tier four
    private static volatile float branchFocus = DEF_BRANCH_FOCUS;
    private static volatile int conduitEnergy = DEF_CONDUIT_ENERGY;
    private static volatile int pyreDamage = DEF_PYRE_DAMAGE;
    private static volatile int pyreRadius = DEF_PYRE_RADIUS;
    private static volatile float barrowXp = DEF_BARROW_XP;
    private static volatile int barrowRite = DEF_BARROW_RITE;
    private static volatile int barrowFaith = DEF_BARROW_FAITH;
    private static volatile int barrowRadius = DEF_BARROW_RADIUS;
    private static volatile int mawSecond = DEF_MAW_SECOND;
    private static volatile int sanctuaryHp = DEF_SANCTUARY_HP;
    private static volatile int tollEssence = DEF_TOLL_ESSENCE;
    private static volatile int tollInstability = DEF_TOLL_INSTABILITY;

    // water catapult
    private static volatile float catapultDamage = DEF_CATAPULT_DAMAGE;
    private static volatile int catapultSoakTicks = DEF_CATAPULT_SOAK_TICKS;
    private static volatile float catapultChillMultiplier = DEF_CATAPULT_CHILL_MULTIPLIER;
    private static volatile int catapultChillTicks = DEF_CATAPULT_CHILL_TICKS;
    private static volatile int catapultRainTicks = DEF_CATAPULT_RAIN_TICKS;
    private static volatile int catapultEssence = DEF_CATAPULT_ESSENCE;
    private static volatile int catapultRange = DEF_CATAPULT_RANGE;

    // building toggles in the build menu
    private static volatile boolean buildBeacon = DEF_BEACON_ENABLED;
    private static volatile boolean buildReclaimer = DEF_RECLAIMER_ENABLED;
    private static volatile boolean buildAnchor = DEF_ANCHOR_ENABLED;
    private static volatile boolean buildCatapult = DEF_CATAPULT_ENABLED;
    private static volatile boolean buildLantern = DEF_LANTERN_ENABLED;
    private static volatile boolean buildRoadCamp = DEF_ROADCAMP_ENABLED;
    private static volatile boolean buildForeman = DEF_FOREMAN_ENABLED;

    /** Mark a tower as covered by a beacon aura of the given strength. */
    public static void markBuffed(int objectId, float damageMultiplier, float speedMultiplier,
                                  float rangeMultiplier) {
        AURA.put(Integer.valueOf(objectId), new AuraEntry(
                gameTick() + AURA_TTL_TICKS, damageMultiplier, speedMultiplier, rangeMultiplier));
    }

    /** Compatibility: marking with a base-stage aura. */
    public static void markBuffed(int objectId) {
        markBuffed(objectId, auraDamageMultiplier(0), auraAttackSpeedMultiplier(0), auraRangeMultiplier(0));
    }

    private static AuraEntry auraEntry(int objectId) {
        AuraEntry e = AURA.get(Integer.valueOf(objectId));
        if (e == null) {
            return null;
        }
        long now = gameTick();
        // An expiry beyond the TTL is a mark from another game: after loading, time jumps
        // back, and building ids in the new game are the same numbers.
        if (e.until < now || e.until - now > AURA_TTL_TICKS) {
            AURA.remove(Integer.valueOf(objectId));
            return null;
        }
        return e;
    }

    public static boolean isBuffed(int objectId) {
        return auraEntry(objectId) != null;
    }

    /**
     * Damage multiplier for a particular tower: 1.0 if it is not under an aura.
     * Called from MissileBase by firingObject: the missile itself knows nothing about the beacon.
     */
    public static float auraDamageFor(int objectId) {
        refreshIfNeeded();
        if (!enabled) {
            return 1.0f;
        }
        AuraEntry e = auraEntry(objectId);
        return e == null ? 1.0f : e.damage;
    }

    /** Stage: 0 is base, 1 and 2 are upgrades, 3 is any tier four branch. */
    private static int stage(int upgradeStage) {
        if (upgradeStage < 0) {
            return 0;
        }
        return upgradeStage > 3 ? 3 : upgradeStage;
    }

    public static float auraDamageMultiplier(int upgradeStage) {
        refreshIfNeeded();
        if (!enabled) {
            return 1.0f;
        }
        return clampMultiplier(auraDamage + auraDamageStep * (float) stage(upgradeStage));
    }

    public static float auraAttackSpeedMultiplier(int upgradeStage) {
        refreshIfNeeded();
        if (!enabled) {
            return 1.0f;
        }
        return clampMultiplier(auraAttackSpeed + auraSpeedStep * (float) stage(upgradeStage));
    }

    /**
     * Firing range multiplier under a beacon aura.
     *
     * Separate from towerRangeMultiplier: that one applies to ALL of the player's towers always,
     * while this one applies only while a working beacon covers the tower, and is removed together
     * with the mark in the registry.
     */
    public static float auraRangeMultiplier(int upgradeStage) {
        refreshIfNeeded();
        if (!enabled) {
            return 1.0f;
        }
        return clampMultiplier(auraRange + auraRangeStep * (float) stage(upgradeStage));
    }

    /** Range multiplier for a particular tower: 1.0 if it is not under an aura. */
    public static float auraRangeFor(int objectId) {
        refreshIfNeeded();
        if (!enabled) {
            return 1.0f;
        }
        AuraEntry e = auraEntry(objectId);
        return e == null ? 1.0f : e.range;
    }

    /** Whether towers under a beacon ignore mobs the player carries with a spell. */
    public static boolean auraIgnoresGrabbed() {
        refreshIfNeeded();
        return enabled && auraIgnoreGrabbed;
    }

    public static float auraDamageMultiplier() {
        return auraDamageMultiplier(0);
    }

    public static float auraAttackSpeedMultiplier() {
        return auraAttackSpeedMultiplier(0);
    }

    public static int auraRadius(int upgradeStage) {
        refreshIfNeeded();
        int r = auraRadius + auraRadiusStep * stage(upgradeStage);
        return r < 1 ? 1 : r;
    }

    public static int auraRadius() {
        return auraRadius(0);
    }

    public static int auraEnergyPerTower() {
        refreshIfNeeded();
        return auraEnergyPerTower;
    }

    /**
     * How many ticks between the beacon's aura payments.
     *
     * A separate key rather than the scan period: the aura is refreshed often (otherwise
     * a tower that left the radius would keep the bonus too long), but paying
     * that often is not acceptable. Spending per day = energyPerTower * 132000 / this period
     * for each covered tower.
     */
    public static int auraEnergyPeriodTicks() {
        refreshIfNeeded();
        return auraEnergyPeriod;
    }

    public static int reclaimerRadius(int upgradeStage) {
        refreshIfNeeded();
        int r = reclaimerRadius + reclaimerRadiusStep * stage(upgradeStage);
        return r < 1 ? 1 : r;
    }

    public static int reclaimerRadius() {
        return reclaimerRadius(0);
    }

    /** The ossuary (BRANCH_ICE) gets an extra radius step: that is its specialisation. */
    public static int reclaimerRadius(int upgradeStage, int branch) {
        refreshIfNeeded();
        int extra = branch == BRANCH_ICE ? reclaimerRadiusStep : 0;
        int r = reclaimerRadius + reclaimerRadiusStep * stage(upgradeStage) + extra;
        return r < 1 ? 1 : r;
    }

    /** Ossuary: an extra step of pause reduction. */
    public static int reclaimerPeriodTicks(int upgradeStage, int branch) {
        if (branch != BRANCH_ICE) {
            return reclaimerPeriodTicks(upgradeStage);
        }
        refreshIfNeeded();
        int p = reclaimerPeriodTicks(upgradeStage) - reclaimerPeriodStep;
        return p < 1 ? 1 : p;
    }

    /**
     * Pause until the next pop, in ticks: random within the given interval,
     * so that several towers don't pop in sync.
     * Utilities.randomInt is deliberately not used here: Tilta must not
     * depend on any rtr.* class, otherwise it can't be tested without the game.
     */
    public static int reclaimerPeriodTicks(int upgradeStage) {
        refreshIfNeeded();
        int cut = reclaimerPeriodStep * stage(upgradeStage);
        int lo = reclaimerMin - cut;
        int hi = reclaimerMax - cut;
        if (lo < 1) {
            lo = 1;
        }
        if (hi < lo) {
            hi = lo;
        }
        if (hi == lo) {
            return lo;
        }
        return lo + (int) (System.nanoTime() % (long) (hi - lo + 1));
    }

    public static int reclaimerPeriodTicks() {
        return reclaimerPeriodTicks(0);
    }

    /**
     * Average reclaimer pause, for DISPLAY (TILTA-PATCH-23).
     *
     * reclaimerPeriodTicks rolls a die on every call so that several towers don't
     * pop in sync. A die is no good for the panel and the head flags:
     * head flags are built once per type and stage and cached, so
     * a random number there would freeze forever and show something untrue. Here it is
     * the middle of the interval.
     */
    public static int reclaimerPeriodTicksAverage(int upgradeStage, int branch) {
        refreshIfNeeded();
        int cut = reclaimerPeriodStep * stage(upgradeStage);
        if (branch == BRANCH_ICE) {
            cut += reclaimerPeriodStep;
        }
        int lo = reclaimerMin - cut;
        int hi = reclaimerMax - cut;
        if (lo < 1) {
            lo = 1;
        }
        if (hi < lo) {
            hi = lo;
        }
        return (lo + hi) / 2;
    }

    // ------------------------------------------------------------------ Soul Anchor

    public static int soulAnchorRadius() {
        refreshIfNeeded();
        return anchorRadius < 1 ? 1 : anchorRadius;
    }

    /** Period between sacrifices, default 600 / 520 / 440 ticks, i.e. 10 / 8.7 / 7.3 seconds. */
    public static int soulAnchorPeriodTicks(int upgradeStage) {
        refreshIfNeeded();
        int p = anchorPeriod - anchorPeriodStep * stage(upgradeStage);
        return p < 1 ? 1 : p;
    }

    /**
     * Above this instability percentage the gate must not be fed.
     * The vanilla gate starts acting up at about 70% and risks blowing up
     * closer to 95%, so the automation must not push it to the limit.
     */
    public static int soulAnchorMaxGateInstabilityPercent() {
        refreshIfNeeded();
        return anchorGateLimit;
    }

    /**
     * The VILLAGE radius the house adds, at stage 0..2.
     *
     * This is vanilla baseRange with all its consequences: it drives
     * isInRange() of buildings, desirability, corruption resistance and the threat map. It
     * has nothing to do with the lure: that one has lanternLureRadius.
     */
    public static int lanternRadius(int stage) {
        refreshIfNeeded();
        return lanternRadius + lanternRadiusStep * clampStage(stage, 2);
    }

    /** Full-strength call zone at stage 0..2. Outside it the chance falls as 1/(dist/radius). */
    public static int lanternLureRadius(int stage) {
        refreshIfNeeded();
        return lanternLureRadius + lanternLureRadiusStep * clampStage(stage, 2);
    }

    /** How many keepers the house provides at stage 0..2. */
    public static int lanternWorkers(int stage) {
        refreshIfNeeded();
        return lanternWorkers + lanternWorkersStep * clampStage(stage, 2);
    }

    /**
     * Weight of the wander-to-house mode. The check is randomInt(weight) == 0, i.e.
     * less means more often. Zero would mean division by zero in randomInt, so
     * the minimum is clamped to one already at parse time.
     */
    public static int lanternLureWeight() {
        refreshIfNeeded();
        return lanternWeight;
    }

    /** Radius of the cluster a soul arrives into near the house. */
    public static int lanternGatherDistance() {
        refreshIfNeeded();
        return lanternGather;
    }

    /**
     * The house's tank at stage 0..2.
     *
     * Must be greater than zero, otherwise AIPray does not see the building at all: its
     * selection condition is energy >= energyMax + energyInRoute, and with a zero tank it
     * always holds. So the minimum when parsing the config is clamped to one, not
     * zero: "a house without a tank" is not a setting, it is a broken building.
     */
    public static int lanternEnergyMax(int stage) {
        refreshIfNeeded();
        return lanternEnergy + lanternEnergyStep * clampStage(stage, 2);
    }

    /**
     * By how many percent the road camp speeds up road building nearby.
     *
     * The game computes work time as speedBase - speedBase * (percent / 100),
     * so 50 is exactly twice as fast, and 90 is the game's own cap.
     */
    public static double roadCampSpeedPercent() {
        refreshIfNeeded();
        return enabled ? (double) roadCampPercent : 0.0;
    }

    /** Camp radius in tiles. NOT vanilla baseRange: that one means the village radius. */
    public static int roadCampRadius() {
        refreshIfNeeded();
        return roadCampRadius;
    }

    /** How often a soul decides to wander when there is a summoning house on the map. */
    public static int lanternGhostWanderChance() {
        refreshIfNeeded();
        return lanternGhostWander;
    }

    /** How many times weaker the house calls with an EMPTY tank (bottom of the curve). */
    public static int lanternUnstaffedPenalty() {
        refreshIfNeeded();
        return lanternWeak;
    }

    /** From which tank level (in percent) the house calls at full strength. */
    public static int lanternFullStrengthPercent() {
        refreshIfNeeded();
        return lanternFull;
    }

    /**
     * Call penalty from the tank level: 1.0 = full strength, unstaffedPenalty = empty tank.
     * (TILTA-PATCH-26)
     *
     * WHY THE TANK, AND NOT "THIS HOUSE'S KEEPERS"
     *
     * There used to be two penalties here, and both lied:
     *
     *   1. "the village has no keeper at all", via getCurrentWorkers, i.e. the
     *      GLOBAL job counter. One keeper anywhere on the map
     *      lifted the penalty from all summoning houses, empty ones included;
     *   2. "the tank is empty", threshold energy < cost, i.e. < 2 with a 200 tank: a hundred calls at
     *      full strength, then a jump to four times weaker, with no warning at all.
     *
     * And they multiplied: no keepers AND an empty tank gave x16.
     *
     * Keepers can't be tied to a particular house: vanilla has no such link.
     * workersProvided just adds slots to the job's shared pool
     * (MobJobModule: maximumWorkers[jobType] += workersProvided), and occupants
     * are RESIDENTS (filled by AIFindHome and AIFindBetterHome). Vanilla itself, when
     * a work building is selected, highlights ALL mobs of that job on the map.
     *
     * The tank, on the other hand, is tied to the house by construction: only keepers fill it, and
     * only by praying right here. The tank level is exactly "how well this house
     * is served". Hence one penalty, and a smooth one:
     *
     *   level >= fullStrengthPercent  ->  1.0
     *   level  = 0                    ->  unstaffedPenalty
     *   in between                    ->  linear
     *
     * No dependencies on rtr.*, so it can be tested without the game.
     */
    public static double lanternTankPenalty(int energy, int energyMax) {
        refreshIfNeeded();
        double weak = lanternWeak < 1 ? 1.0 : (double) lanternWeak;
        if (energyMax <= 0) {
            return weak;
        }
        double fill = (double) energy / (double) energyMax;
        if (fill < 0.0) {
            fill = 0.0;
        }
        double full = (double) lanternFull / 100.0;
        if (full <= 0.0) {
            return 1.0;
        }
        if (fill >= full) {
            return 1.0;
        }
        return 1.0 + (weak - 1.0) * (full - fill) / full;
    }

    /** How much energy the house spends per successful call. */
    public static int lanternLureEnergyCost() {
        refreshIfNeeded();
        return lanternLureCost;
    }

    /**
     * Whether the frame profiler is enabled.
     *
     * Read on EVERY section of every frame, so there is no refreshIfNeeded here:
     * a timed config re-read would sit right on the hot path. The value
     * is refreshed by any other getter, and enough of them are called per frame.
     */
    public static boolean perfProfile() {
        return perfProfile;
    }

    /** How many seconds between profiler reports. */
    public static int perfReportSeconds() {
        return perfReport;
    }

    /** Whether the hot-spot fixes are enabled. A kill switch in case something is wrong. */
    public static boolean perfOptimizations() {
        refreshIfNeeded();
        return perfOptimize;
    }

    /**
     * Whether to normalise emitter rate by the visible area.
     *
     * Vanilla compensates exactly one case: at worldScale == 1 the rate is divided
     * by four. The compensation is tied to ZOOM, while the number of visible emitters grows
     * with RESOLUTION: the area equals Display / worldScale. So at 4K with
     * the same zoom four times as many tiles are visible and four times as many
     * particles are born as at 1080p, with no compensation whatsoever.
     */
    public static boolean perfNormalizeParticles() {
        refreshIfNeeded();
        return perfParticleNorm;
    }

    /** The folder holding the config: the profiler writes its CSV there too. */
    public static File configDirectory() {
        File f = resolveFile();
        if (f != null) {
            File dir = f.getAbsoluteFile().getParentFile();
            if (dir != null) {
                return dir;
            }
        }
        return new File(".");
    }

    private static int clampStage(int stage, int max) {
        if (stage < 0) {
            return 0;
        }
        return stage > max ? max : stage;
    }

    /** How much essence the tower pays from its tank per soul. */
    /**
     * Monster pressure multiplier: how many times more of them spawn per day.
     *
     * The enabled switch deliberately does NOT touch it: enabled means "give me back
     * vanilla towers", while getting back vanilla difficulty is a separate wish:
     * set 1.0. Otherwise one checkbox would silently change two different things.
     */
    public static float monsterPressure() {
        refreshIfNeeded();
        return pressure;
    }

    /**
     * How many monsters to release instead of base under pressure (TILTA-PATCH-39/40):
     * defenders of a corrupted building under attack and monsters of retreating corruption.
     * The fractional part is rolled, so on average it comes out to exactly base * pressure.
     */
    public static int pressureCount(int base) {
        try {
            return pressureCount(base, monsterPressure(),
                    java.util.concurrent.ThreadLocalRandom.current().nextDouble());
        } catch (Throwable t) {
            warnOnce("pressure.count", t);
            return base;
        }
    }

    /** pressureCount arithmetic; roll is uniform in [0, 1). */
    public static int pressureCount(int base, double pressure, double roll) {
        if (base <= 0 || pressure == 1.0) {
            return base;
        }
        double scaled = (double) base * pressure;
        long whole = (long) Math.floor(scaled);
        if (roll < scaled - (double) whole) {
            whole++;
        }
        return whole > (long) Integer.MAX_VALUE ? Integer.MAX_VALUE : (int) whole;
    }

    /**
     * Cap on the corruption drone count under pressure (TILTA-PATCH-40). Vanilla
     * creates drones one by one while fewer than the cap are alive, so pressure
     * is applied to the cap rather than to the spawn itself.
     */
    public static int pressureCap(int base) {
        try {
            if (base <= 0) {
                return base;
            }
            long cap = Math.round((double) base * (double) monsterPressure());
            return cap > (long) Integer.MAX_VALUE ? Integer.MAX_VALUE : (int) cap;
        } catch (Throwable t) {
            warnOnce("pressure.cap", t);
            return base;
        }
    }

    /**
     * Monster health multiplier (2.17.5). Hooks into the vanilla recalculation of
     * max HP (TILTA-PATCH-37, TiltaMonsters), so it survives level-ups.
     * The enabled switch does not touch it, for the same reason as pressure.
     */
    public static float monsterHealth() {
        refreshIfNeeded();
        return monsterHealth;
    }

    public static int soulAnchorEssencePerSoul() {
        refreshIfNeeded();
        return anchorEssence;
    }

    // ------------------------------------------------------------- limits for the gate
    //
    // The thresholds are taken from ObjectBase.instability(). Cullis Gate has a scale of 8000, decay
    // is exactly 1 per tick:
    //   >= 30%  sparks, cosmetic
    //   >= 50%  LIGHTNING with a 1/150 chance per tick, i.e. once every 2.5 seconds
    //   >= 70%  extra gate lightning 1/750, one or two strikes at a time
    //   >= 80%  1/450
    //   >= 90%  1/350 plus another 1/100
    //
    // Hence the modes: 45 is BELOW the storm threshold, so "quiet" is
    // really quiet, not "less often".

    // The mode ladder rests on the game's own arithmetic, not on round numbers.
    //
    // The storm starts exactly at 50%: ObjectBase.instability() strikes lightning at
    // instabilityAmount >= instabilityAmountMax * 0.5 with a 1/150 chance per tick.
    // So "no lightning at all" means at most 49% PEAK, and 49 is not coquetry here:
    // a sacrifice of level 4 and above costs exactly 2000 instability on a scale of 8000,
    // i.e. a QUARTER of the scale in one throw. The tower reserves that quarter
    // in advance, so with a cap of 45 the gate had to stay below 20%, and with 49,
    // below 24%. Four points of cap are a fifth of the working window, and
    // the old 45 gave them away for nothing: the guarantee is exactly the same.
    private static final int[] GATE_LIMITS = {49, 60, 75, 90};

    /**
     * The nearest value from the current ladder.
     *
     * Needed for saves: the tower stores the percentage the player chose, and after
     * the ladder changed 45 -> 49 a saved game would have kept the old 45. The player
     * would install the new version and see exactly the same quiet that the whole
     * fix was for. The value only comes from the button, so snapping it to
     * the ladder is safe: there can be no foreign numbers there.
     */
    public static int normalizeGateLimit(int limit) {
        int best = GATE_LIMITS[0];
        int bestDiff = Integer.MAX_VALUE;
        for (int i = 0; i < GATE_LIMITS.length; i++) {
            int diff = GATE_LIMITS[i] - limit;
            if (diff < 0) {
                diff = -diff;
            }
            if (diff < bestDiff) {
                bestDiff = diff;
                best = GATE_LIMITS[i];
            }
        }
        return best;
    }

    /** The next value, wrapping around. back = true for a right click. */
    public static int cycleGateLimit(int current, boolean back) {
        int best = 0;
        for (int i = 0; i < GATE_LIMITS.length; i++) {
            if (GATE_LIMITS[i] == current) {
                best = i;
                break;
            }
            if (GATE_LIMITS[i] <= current) {
                best = i;
            }
        }
        int next = back ? (best - 1 + GATE_LIMITS.length) % GATE_LIMITS.length
                        : (best + 1) % GATE_LIMITS.length;
        return GATE_LIMITS[next];
    }

    /**
     * Mode label: not a bare percentage, but what the player actually gets.
     * Nobody is going to compute "45% of 8000 against a 1/150 per tick threshold" in their head.
     */
    public static String gateLimitLabel(int limit) {
        // The player does not read three percentages in one line, he trips over them.
        // The previous label was "49% - calm, no lightning (gate under 24%)": two
        // numbers, both about the cap, and neither about what is happening now.
        //
        // Now the split is simple and robust: HERE is the setting (mode name,
        // the cap itself and its consequence), and the live numbers are in the second line
        // of the panel, at tiltaGateStatus. The "minus a quarter of the scale per sacrifice" arithmetic
        // moved to the button tooltip, where there is room for it.
        String name;
        if (limit < 50) {
            name = "calm - no lightning at all";
        } else if (limit < 70) {
            name = "storm - a bolt every 2.5s";
        } else if (limit < 90) {
            name = "reckless - a bolt every 2s";
        } else {
            name = "ruinous - a bolt every second";
        }
        return "cap " + limit + "%, " + name;
    }

    // ------------------------------------------------------------------ tier four
    //
    // The vanilla third-tier fork (FIRE / POISON / ICE) is equal in price and
    // stats, differing in exactly one field, missileType, i.e. a branch takes nothing
    // away, it only adds. We keep the same rule: all three branches
    // keep the third-stage values, and the specialisation goes ON TOP.
    //
    // The first version rolled the non-core parameter back to base, and that turned out
    // to be not only confusing but simply broken: for the beacon the branch "both parameters as
    // at stage 3" came out strictly stronger than the two specialised ones. We compute in
    // product (DPS is proportional to damage * rate): 1.55*1.50 = 2.33 versus
    // 1.70*1.20 = 2.04 and 1.25*1.65 = 2.06. Now 1.70*1.50 = 2.55,
    // 1.55*1.65 = 2.56 and 1.55*1.50 = 2.33 plus essence overflow: a 9% spread,
    // and the lagging branch has something to offer.

    /**
     * Beacon aura damage multiplier for a branch. BRANCH_FIRE is the Forge, the whole bonus goes to damage;
     * BRANCH_ICE is the Metronome, damage returns to base; BRANCH_THIRD is the Conductor,
     * both parameters as at the third stage, but the beacon passes essence on.
     */
    public static float auraDamageMultiplier(int upgradeStage, int branch) {
        if (branch == BRANCH_FIRE) {
            return clampMultiplier(auraDamageMultiplier(upgradeStage) + branchFocusBonus());
        }
        return auraDamageMultiplier(upgradeStage);
    }

    /**
     * The Forge branch boosts damage, the Metronome boosts speed. Neither boosts
     * range: it is the beacon's common bonus, and making it a branch choice as well
     * would mean that two branches out of three are useless for positioning.
     */
    public static float auraRangeMultiplier(int upgradeStage, int branch) {
        return auraRangeMultiplier(upgradeStage);
    }

    public static float auraAttackSpeedMultiplier(int upgradeStage, int branch) {
        if (branch == BRANCH_ICE) {
            return clampMultiplier(auraAttackSpeedMultiplier(upgradeStage) + branchFocusBonus());
        }
        return auraAttackSpeedMultiplier(upgradeStage);
    }

    public static float branchFocusBonus() {
        refreshIfNeeded();
        return enabled ? branchFocus : 0.0f;
    }

    /** Conductor: how much energy per cycle to move into a tower running dry. */
    public static int conduitEnergyPerTower() {
        refreshIfNeeded();
        return conduitEnergy;
    }

    /** Pyre: damage to monsters around a burned corpse and the radius in tiles. */
    public static int pyreDamage() {
        refreshIfNeeded();
        return pyreDamage;
    }

    public static int pyreRadius() {
        refreshIfNeeded();
        return pyreRadius;
    }

    // ------------------------------------------------------------------ Barrow
    //
    // The reclaimer's POISON branch: a rite is read over the laid to rest, and that raises
    // the faith of the villagers around. In vanilla faith feeds the influence cap
    // (InfluenceModule.calculateInfluenceMax: an adult villager gives 10 to 40 depending
    // on how full his faith is), i.e. ultimately
    // spells. It also affects prayers and the birth rate.
    //
    // Why this is NOT a machine, unlike the earlier urn branch: each villager's faith
    // hits its own cap and stops there, no items
    // appear, and bad events take faith away. It is counter-pressure, not
    // accumulation.

    /** Barrow: god XP per rite. The typical vanilla portion is 0.01. */
    public static float barrowGodXp() {
        refreshIfNeeded();
        return barrowXp;
    }

    /** Barrow: pause between rites in ticks. */
    public static int barrowRiteTicks() {
        refreshIfNeeded();
        return barrowRite;
    }

    /** Barrow: how much faith a rite gives. Vanilla events give exactly 1. */
    public static int barrowFaithPerRite() {
        refreshIfNeeded();
        return barrowFaith;
    }

    /** Barrow: rite radius in tiles. Vanilla events work within 4-6. */
    public static int barrowFaithRadius() {
        refreshIfNeeded();
        return barrowRadius;
    }

    /** Maw: chance in percent to take a second sacrifice in the same cycle. */
    public static int mawSecondVictimPercent() {
        refreshIfNeeded();
        return mawSecond;
    }

    /**
     * How many camera zoom-out steps to allow beyond the vanilla limit (0..3).
     * The vanilla limit is the UI scale, see TiltaZoom.
     */
    public static int zoomExtraOutSteps() {
        refreshIfNeeded();
        return zoomExtra;
    }

    /** Foreman's office: cap on builders at one construction site (vanilla: 7). */
    public static int foremanMaxBuildersPerSite() {
        refreshIfNeeded();
        return foremanCap;
    }

    /** Refuge: an ally's health threshold in percent below which it is pulled out. */
    public static int sanctuaryHitPointsPercent() {
        refreshIfNeeded();
        return sanctuaryHp;
    }

    /** Toll: bonus essence per sacrifice, in percent of the gate's VANILLA payout for it. */
    public static int tollEssenceBonusPercent() {
        refreshIfNeeded();
        return tollEssence;
    }

    /** Toll: what share of the instability goes to the gate, in percent of the usual. */
    public static int tollInstabilityPercent() {
        refreshIfNeeded();
        return tollInstability;
    }

    /**
     * How many extra ticks to give the counter of a tower under an aura for this tick.
     * Called from TowerBase.update() every tick. Each tick accrues m - 1 steps,
     * the fractional part accumulates in carry, so the average pace equals the multiplier.
     *
     * Where to put the extra ticks is decided by TowerBase: only into the counter of the running
     * phase. Previously a whole tick once every ceil(1 / (m - 1)) went into both counters at once,
     * and the multiplier wandered from tower to tower: Spray at x1.2 did not speed up at all,
     * the bow at x2 sped up threefold.
     */
    public static int auraExtraTicks(AuraCarry carry, int objectId) {
        refreshIfNeeded();
        float bonus = 0.0f;
        if (enabled) {
            AuraEntry e = auraEntry(objectId);
            if (e != null && e.speed > 1.0f) {
                bonus = e.speed - 1.0f;
            }
        }
        if (bonus <= 0.0f) {
            carry.value = 0.0f;
            return 0;
        }
        carry.value += bonus;
        int extra = (int) carry.value;
        carry.value -= (float) extra;
        return extra;
    }

    /**
     * Pause with the beacon aura applied, for towers with THEIR OWN cycle counter (TILTA-PATCH-23).
     *
     * The aura speed-up for shooting towers is applied in TowerBase.update(): there
     * the fireRateTick and reloadRateTick counters get extra ticks
     * (auraExtraTicks). The corpse reclaimer and Soul Anchor don't use these counters
     * (each has its own cycleTick with its own threshold), so the extra
     * ticks went nowhere.
     *
     * The result was this: the beacon PUT them on its target list and CHARGED essence for them
     * (targets.size() * auraEnergyPerTower()), while they got neither damage (no
     * missile), nor radius (they don't search through towerCandidates), nor speed. The player
     * paid for a bonus that did not exist.
     *
     * There is no double counting: auraExtraTicks still touches fireRateTick and
     * reloadRateTick, while these towers read their cycle threshold from here.
     */
    public static int auraScaledDelay(int objectId, int baseTicks) {
        try {
            return scaleDelay(baseTicks, auraSpeedFor(objectId));
        } catch (Throwable t) {
            warnOnce("aura.scaledDelay", t);
            return baseTicks;
        }
    }

    /** Radius with the beacon aura applied, for towers that search for targets with their own code. */
    public static int auraScaledRadius(int objectId, int baseRadius) {
        try {
            return scaleUp(baseRadius, auraRangeFor(objectId));
        } catch (Throwable t) {
            warnOnce("aura.scaledRadius", t);
            return baseRadius;
        }
    }

    // ------------------------------------------------------------------ UI

    /**
     * Damage for display in the UI panels.
     *
     * Panels get the missile through MissileFactory.getMissileInstance(): that is a TEMPLATE,
     * not a flying instance, and setFiringObject has never been called on it,
     * so the combat multiplier is not applied to it. Here we multiply on the fly
     * so that the player sees the real numbers. The template is not mutated:
     * getNewInstance() creates a missile via Class.forName().newInstance(),
     * i.e. only the class is taken from the template.
     */
    public static int displayDamage(Integer base) {
        if (base == null) {
            return 0;
        }
        return scaleUp(base.intValue(), towerDamageMultiplier());
    }

    /**
     * Missile damage with its own type multiplier (catapult: catapultDamageMultiplier),
     * in a single scaleUp, as in MissileBase.applyTiltaTowerDamage, otherwise the panel and
     * the missile would differ by one rounding unit.
     */
    public static int displayDamage(Integer base, float shotMultiplier) {
        if (base == null) {
            return 0;
        }
        return scaleUp(base.intValue(), towerDamageMultiplier() * shotMultiplier);
    }

    // ------------------------------------------------------------------ water catapult

    /** Damage multiplier for catapult missiles only, on top of tower.damage.multiplier and beacon aura. */
    public static float catapultDamageMultiplier() {
        refreshIfNeeded();
        return enabled ? catapultDamage : 1.0f;
    }

    /** How many ticks a soaked elemental does not heal. 0 disables the status. */
    public static int catapultSoakTicks() {
        refreshIfNeeded();
        return catapultSoakTicks;
    }

    /** Speed fraction of an iced mob, 0.1 .. 1.0. */
    public static float catapultChillMultiplier() {
        refreshIfNeeded();
        return catapultChillMultiplier;
    }

    /** How many ticks icing lasts. 0 disables the status. */
    public static int catapultChillTicks() {
        refreshIfNeeded();
        return catapultChillTicks;
    }

    /**
     * How many rain ticks per self-loading shot (from Upgrade 1), 100 .. 10000.
     * A building mechanic, like the statuses: the multiplier switch does not touch it.
     */
    public static int catapultRainTicksPerShot() {
        refreshIfNeeded();
        return catapultRainTicks;
    }

    /** Essence per ice shot, 0 .. 250 (the ice stage tank). 0 makes ice free. */
    public static int catapultEssencePerShot() {
        refreshIfNeeded();
        return catapultEssence;
    }

    /**
     * Base firing range of the catapult in tiles, MIN_CATAPULT_RANGE .. 64, before
     * tower.range.multiplier and the beacon aura. A building parameter: the tuning switch does not
     * touch it. WaterCatapultTowerHeadFlags.getDistance reads it on every call, so a change applies
     * without a restart.
     */
    public static int catapultRange() {
        refreshIfNeeded();
        return catapultRange;
    }

    // ------------------------------------------------------------------ building toggles (2.20.0)
    //
    // Whether a NEW building of this type may be placed: the menu, click, hover and placement
    // are decided by TiltaBuildMenu (TILTA-PATCH-47). Existing buildings work at any
    // value, saves load. The general enabled switch is not part of this: it is about
    // tower multipliers, not buildings.

    public static boolean beaconEnabled() {
        refreshIfNeeded();
        return buildBeacon;
    }

    public static boolean reclaimerEnabled() {
        refreshIfNeeded();
        return buildReclaimer;
    }

    public static boolean soulAnchorEnabled() {
        refreshIfNeeded();
        return buildAnchor;
    }

    public static boolean catapultEnabled() {
        refreshIfNeeded();
        return buildCatapult;
    }

    /** The summoning house is in beta: off by default. */
    public static boolean soulLanternEnabled() {
        refreshIfNeeded();
        return buildLantern;
    }

    public static boolean roadCampEnabled() {
        refreshIfNeeded();
        return buildRoadCamp;
    }

    public static boolean foremanPostEnabled() {
        refreshIfNeeded();
        return buildForeman;
    }

    /**
     * Line of active modifiers for the tower description panel, or null
     * if everything is at vanilla values (then no extra line is drawn).
     *
     * The $GRE1/$RED0 colour codes are the game's font renderer format.
     * ASCII only: the game font is a pixel font and may lack Cyrillic.
     */
    /**
     * Modifier line for a PARTICULAR tower: we show only what actually
     * affects it, otherwise the panel lies. Soul Anchor's panel says
     * "Fires: None", while the line would promise a damage bonus; on the beacon and the reclaimer
     * nothing applies at all, they have their own radius and period keys.
     *
     * The decision is made by the calling code: Tilta has no right to depend on any
     * rtr.* class, otherwise it can't be tested without the game. The conditions there are exactly
     * the same as in the patched getters:
     *   damage -> the tower has a missile (getMissileType() != null);
     *   range and speed -> targetMobGroups contains MONSTER.
     */
    public static String modifierLine(boolean damageApplies, boolean rangeApplies, boolean speedApplies) {
        return modifierLine(damageApplies, rangeApplies, speedApplies, 1.0f);
    }

    /**
     * The same with the missile type's own damage multiplier (MissileBase.tiltaShotDamageMultiplier
     * of the prototype): for the catapult DMG is tower.damage x catapult.damage.
     */
    public static String modifierLine(boolean damageApplies, boolean rangeApplies, boolean speedApplies,
                                      float shotDamageMultiplier) {
        float d = damageApplies ? towerDamageMultiplier() * shotDamageMultiplier : 1.0f;
        float r = rangeApplies ? towerRangeMultiplier() : 1.0f;
        float s = speedApplies ? towerAttackSpeedMultiplier() : 1.0f;
        if (d == 1.0f && r == 1.0f && s == 1.0f) {
            return null;
        }
        StringBuilder sb = new StringBuilder("$GRE1Tilta:$RED0");
        if (d != 1.0f) {
            sb.append(" DMG x").append(fmt(d));
        }
        if (r != 1.0f) {
            sb.append(" RNG x").append(fmt(r));
        }
        if (s != 1.0f) {
            sb.append(" SPD x").append(fmt(s));
        }
        return sb.toString();
    }

    /** Speed multiplier for a particular tower: 1.0 if it is not under an aura. */
    public static float auraSpeedFor(int objectId) {
        refreshIfNeeded();
        if (!enabled) {
            return 1.0f;
        }
        AuraEntry e = auraEntry(objectId);
        return e == null ? 1.0f : e.speed;
    }

    /** Multiplier for display in the panel: the same format as in the modifier line. */
    public static String displayMultiplier(float m) {
        return "x" + fmt(m);
    }

    /** Compatibility: the line for a tower affected by everything. */
    public static String modifierLine() {
        return modifierLine(true, true, true);
    }

    /**
     * Multiplier format without String.format: that one respects the locale and in ru_RU
     * would produce "1,5" instead of "1.5".
     */
    private static String fmt(float v) {
        int rounded = Math.round(v * 100.0f);
        if (rounded % 100 == 0) {
            return Integer.toString(rounded / 100);
        }
        if (rounded % 10 == 0) {
            return (rounded / 100) + "." + (rounded / 10 % 10);
        }
        return (rounded / 100) + "." + pad2(rounded % 100);
    }

    /**
     * Multiplier step per upgrade stage. Differs from parseMultiplier in that
     * zero is allowed (stages don't change the stat) and there is no 0.05 lower bound.
     */
    private static float parseStep(String raw, float fallback, String key) {
        if (raw == null) {
            return fallback;
        }
        try {
            float v = Float.parseFloat(raw.trim());
            if (Float.isNaN(v) || Float.isInfinite(v) || v < 0.0f) {
                System.out.println(LOG_PREFIX + "bad value: " + key + "=" + raw.trim() + ", using " + fmt(fallback));
                return fallback;
            }
            return v > MAX_MULTIPLIER ? MAX_MULTIPLIER : v;
        } catch (Throwable t) {
            System.out.println(LOG_PREFIX + "not a number: " + key + "=" + raw.trim() + ", using " + fmt(fallback));
            return fallback;
        }
    }

    private static int parseInt(String raw, int fallback, int min, int max, String key) {
        if (raw == null) {
            return fallback;
        }
        int v;
        try {
            v = Integer.parseInt(raw.trim());
        } catch (Throwable t) {
            System.out.println(LOG_PREFIX + "not an integer: " + key + "=" + raw + ", using " + fallback);
            return fallback;
        }
        if (v < min) {
            System.out.println(LOG_PREFIX + key + "=" + v + " clamped to " + min);
            return min;
        }
        if (v > max) {
            System.out.println(LOG_PREFIX + key + "=" + v + " clamped to " + max);
            return max;
        }
        return v;
    }

    private static String pad2(int v) {
        return v < 10 ? "0" + v : Integer.toString(v);
    }

    // ------------------------------------------------------------------ internals

    private static void refreshIfNeeded() {
        try {
            long now = System.currentTimeMillis();
            if (now < nextCheckAt) {
                return;
            }
            synchronized (LOCK) {
                if (now < nextCheckAt) {
                    return;
                }
                nextCheckAt = now + RELOAD_INTERVAL_MS;
                // Before the file lookup: the check must run without tilta.properties too.
                TiltaIntegrity.startOnce();

                File f = resolveFile();
                if (f == null || !f.isFile()) {
                    return;
                }
                long mtime = f.lastModified();
                if (mtime == lastModified) {
                    return;
                }
                lastModified = mtime;
                load(f);
            }
        } catch (Throwable ignored) {
            // Silently. The mod has no right to crash the game.
        }
    }

    private static void load(File f) {
        Properties p = new Properties();
        InputStream in = null;
        try {
            in = new FileInputStream(f);
            p.load(in);
        } catch (Throwable t) {
            System.out.println(LOG_PREFIX + "cannot read " + f + ": " + t);
            return;
        } finally {
            closeQuietly(in);
        }

        enabled = parseBoolean(p.getProperty(KEY_ENABLED), true);
        // clamp 0.5..3.0, not the common MIN/MAX: a difficulty multiplier of a hundred
        // is not "experimental balance" but an instant end of the game
        // parseStep, not parseMultiplier: the difficulty multiplier has no vanilla
        // counterpart to silently fall back to, so garbage in the value
        // returns our default, not 1.0. Its own narrow clamp: a hundred here is not
        // "experimental balance" but an instant end of the game.
        pressure = clampRange(parseStep(p.getProperty(KEY_PRESSURE), DEF_PRESSURE, KEY_PRESSURE), 0.5f, 3.0f);
        monsterHealth = clampRange(parseStep(p.getProperty(KEY_MONSTER_HEALTH), DEF_MONSTER_HEALTH, KEY_MONSTER_HEALTH), 0.5f, 5.0f);
        towerDamage = parseMultiplier(p.getProperty(KEY_DAMAGE), 1.0f, KEY_DAMAGE);
        towerRange = parseMultiplier(p.getProperty(KEY_RANGE), 1.0f, KEY_RANGE);
        towerAttackSpeed = parseMultiplier(p.getProperty(KEY_SPEED), 1.0f, KEY_SPEED);

        auraDamage = parseMultiplier(p.getProperty(KEY_AURA_DAMAGE), DEF_AURA_DAMAGE, KEY_AURA_DAMAGE);
        auraAttackSpeed = parseMultiplier(p.getProperty(KEY_AURA_SPEED), DEF_AURA_SPEED, KEY_AURA_SPEED);
        auraRadius = parseInt(p.getProperty(KEY_AURA_RADIUS), DEF_AURA_RADIUS, 1, 64, KEY_AURA_RADIUS);
        auraRange = parseMultiplier(p.getProperty(KEY_AURA_RANGE), DEF_AURA_RANGE, KEY_AURA_RANGE);
        auraRangeStep = parseStep(p.getProperty(KEY_AURA_RANGE_STEP), DEF_AURA_RANGE_STEP, KEY_AURA_RANGE_STEP);
        auraIgnoreGrabbed = parseBoolean(p.getProperty(KEY_AURA_IGNORE_GRABBED), DEF_AURA_IGNORE_GRABBED);
        auraEnergyPerTower = parseInt(p.getProperty(KEY_AURA_ENERGY), DEF_AURA_ENERGY, 0, 250, KEY_AURA_ENERGY);
        auraEnergyPeriod = parseInt(p.getProperty(KEY_AURA_ENERGY_PERIOD), DEF_AURA_ENERGY_PERIOD, 60, 60000, KEY_AURA_ENERGY_PERIOD);
        reclaimerRadius = parseInt(p.getProperty(KEY_RECLAIMER_RADIUS), DEF_RECLAIMER_RADIUS, 1, 64, KEY_RECLAIMER_RADIUS);
        reclaimerMin = parseInt(p.getProperty(KEY_RECLAIMER_MIN), DEF_RECLAIMER_MIN, 1, 6000, KEY_RECLAIMER_MIN);
        reclaimerMax = parseInt(p.getProperty(KEY_RECLAIMER_MAX), DEF_RECLAIMER_MAX, 1, 6000, KEY_RECLAIMER_MAX);

        auraRadiusStep = parseInt(p.getProperty(KEY_AURA_RADIUS_STEP), DEF_AURA_RADIUS_STEP, 0, 32, KEY_AURA_RADIUS_STEP);
        auraDamageStep = parseStep(p.getProperty(KEY_AURA_DAMAGE_STEP), DEF_AURA_DAMAGE_STEP, KEY_AURA_DAMAGE_STEP);
        auraSpeedStep = parseStep(p.getProperty(KEY_AURA_SPEED_STEP), DEF_AURA_SPEED_STEP, KEY_AURA_SPEED_STEP);
        reclaimerRadiusStep = parseInt(p.getProperty(KEY_RECLAIMER_RADIUS_STEP), DEF_RECLAIMER_RADIUS_STEP, 0, 32, KEY_RECLAIMER_RADIUS_STEP);
        reclaimerPeriodStep = parseInt(p.getProperty(KEY_RECLAIMER_PERIOD_STEP), DEF_RECLAIMER_PERIOD_STEP, 0, 3000, KEY_RECLAIMER_PERIOD_STEP);

        anchorRadius = parseInt(p.getProperty(KEY_ANCHOR_RADIUS), DEF_ANCHOR_RADIUS, 1, 64, KEY_ANCHOR_RADIUS);
        anchorPeriod = parseInt(p.getProperty(KEY_ANCHOR_PERIOD), DEF_ANCHOR_PERIOD, 1, 60000, KEY_ANCHOR_PERIOD);
        anchorPeriodStep = parseInt(p.getProperty(KEY_ANCHOR_PERIOD_STEP), DEF_ANCHOR_PERIOD_STEP, 0, 30000, KEY_ANCHOR_PERIOD_STEP);
        anchorGateLimit = parseInt(p.getProperty(KEY_ANCHOR_GATE_LIMIT), DEF_ANCHOR_GATE_LIMIT, 0, 100, KEY_ANCHOR_GATE_LIMIT);
        anchorEssence = parseInt(p.getProperty(KEY_ANCHOR_ESSENCE), DEF_ANCHOR_ESSENCE, 0, 400, KEY_ANCHOR_ESSENCE);
        lanternRadius = parseInt(p.getProperty(KEY_LANTERN_RADIUS), DEF_LANTERN_RADIUS, 1, 128, KEY_LANTERN_RADIUS);
        lanternRadiusStep = parseInt(p.getProperty(KEY_LANTERN_RADIUS_STEP), DEF_LANTERN_RADIUS_STEP, 0, 64, KEY_LANTERN_RADIUS_STEP);
        lanternLureRadius = parseInt(p.getProperty(KEY_LANTERN_LURE_RADIUS), DEF_LANTERN_LURE_RADIUS, 1, 256, KEY_LANTERN_LURE_RADIUS);
        lanternLureRadiusStep = parseInt(p.getProperty(KEY_LANTERN_LURE_RADIUS_STEP), DEF_LANTERN_LURE_RADIUS_STEP, 0, 128, KEY_LANTERN_LURE_RADIUS_STEP);
        lanternWorkers = parseInt(p.getProperty(KEY_LANTERN_WORKERS), DEF_LANTERN_WORKERS, 0, 32, KEY_LANTERN_WORKERS);
        lanternWorkersStep = parseInt(p.getProperty(KEY_LANTERN_WORKERS_STEP), DEF_LANTERN_WORKERS_STEP, 0, 16, KEY_LANTERN_WORKERS_STEP);
        // minimum 1: randomInt(0) is a division by zero inside the game
        lanternWeight = parseInt(p.getProperty(KEY_LANTERN_WEIGHT), DEF_LANTERN_WEIGHT, 1, 1000, KEY_LANTERN_WEIGHT);
        lanternGather = parseInt(p.getProperty(KEY_LANTERN_GATHER), DEF_LANTERN_GATHER, 1, 32, KEY_LANTERN_GATHER);
        // minimum 1, not 0: with a zero tank AIPray will never pick the house,
        // because its selection condition is energy >= energyMax + energyInRoute
        lanternEnergy = parseInt(p.getProperty(KEY_LANTERN_ENERGY), DEF_LANTERN_ENERGY, 1, 10000, KEY_LANTERN_ENERGY);
        lanternEnergyStep = parseInt(p.getProperty(KEY_LANTERN_ENERGY_STEP), DEF_LANTERN_ENERGY_STEP, 0, 5000, KEY_LANTERN_ENERGY_STEP);
        lanternLureCost = parseInt(p.getProperty(KEY_LANTERN_LURE_COST), DEF_LANTERN_LURE_COST, 0, 1000, KEY_LANTERN_LURE_COST);
        // the cap of 90 is not our choice but the game's own clamp in getCalculatedWorkTime
        roadCampPercent = parseInt(p.getProperty(KEY_ROADCAMP_PERCENT), DEF_ROADCAMP_PERCENT, 0, 90, KEY_ROADCAMP_PERCENT);
        roadCampRadius = parseInt(p.getProperty(KEY_ROADCAMP_RADIUS), DEF_ROADCAMP_RADIUS, 1, 256, KEY_ROADCAMP_RADIUS);
        lanternGhostWander = parseInt(p.getProperty(KEY_LANTERN_GHOST_WANDER), DEF_LANTERN_GHOST_WANDER, 1, 10000, KEY_LANTERN_GHOST_WANDER);
        lanternWeak = parseInt(p.getProperty(KEY_LANTERN_WEAK), DEF_LANTERN_WEAK, 1, 100, KEY_LANTERN_WEAK);
        lanternFull = parseInt(p.getProperty(KEY_LANTERN_FULL), DEF_LANTERN_FULL, 1, 100, KEY_LANTERN_FULL);

        perfProfile = parseBoolean(p.getProperty(KEY_PERF_PROFILE), DEF_PERF_PROFILE);
        perfReport = parseInt(p.getProperty(KEY_PERF_REPORT), DEF_PERF_REPORT, 1, 3600, KEY_PERF_REPORT);
        zoomExtra = parseInt(p.getProperty(KEY_ZOOM_EXTRA), DEF_ZOOM_EXTRA, 0, 3, KEY_ZOOM_EXTRA);
        foremanCap = parseInt(p.getProperty(KEY_FOREMAN_CAP), DEF_FOREMAN_CAP, 1, 30, KEY_FOREMAN_CAP);
        perfOptimize = parseBoolean(p.getProperty(KEY_PERF_OPTIMIZE), DEF_PERF_OPTIMIZE);
        perfParticleNorm = parseBoolean(p.getProperty(KEY_PERF_PARTICLE_NORM), DEF_PERF_PARTICLE_NORM);

        branchFocus = parseStep(p.getProperty(KEY_BRANCH_FOCUS), DEF_BRANCH_FOCUS, KEY_BRANCH_FOCUS);
        conduitEnergy = parseInt(p.getProperty(KEY_CONDUIT_ENERGY), DEF_CONDUIT_ENERGY, 0, 250, KEY_CONDUIT_ENERGY);
        pyreDamage = parseInt(p.getProperty(KEY_PYRE_DAMAGE), DEF_PYRE_DAMAGE, 0, 10000, KEY_PYRE_DAMAGE);
        pyreRadius = parseInt(p.getProperty(KEY_PYRE_RADIUS), DEF_PYRE_RADIUS, 0, 16, KEY_PYRE_RADIUS);
        barrowXp = parseStep(p.getProperty(KEY_BARROW_XP), DEF_BARROW_XP, KEY_BARROW_XP);
        barrowRite = parseInt(p.getProperty(KEY_BARROW_RITE), DEF_BARROW_RITE, 1, 600000, KEY_BARROW_RITE);
        barrowFaith = parseInt(p.getProperty(KEY_BARROW_FAITH), DEF_BARROW_FAITH, 0, 100, KEY_BARROW_FAITH);
        barrowRadius = parseInt(p.getProperty(KEY_BARROW_RADIUS), DEF_BARROW_RADIUS, 1, 64, KEY_BARROW_RADIUS);
        mawSecond = parseInt(p.getProperty(KEY_MAW_SECOND), DEF_MAW_SECOND, 0, 100, KEY_MAW_SECOND);
        sanctuaryHp = parseInt(p.getProperty(KEY_SANCTUARY_HP), DEF_SANCTUARY_HP, 1, 100, KEY_SANCTUARY_HP);
        tollEssence = parseInt(p.getProperty(KEY_TOLL_ESSENCE), DEF_TOLL_ESSENCE, 0, 1000, KEY_TOLL_ESSENCE);
        tollInstability = parseInt(p.getProperty(KEY_TOLL_INSTABILITY), DEF_TOLL_INSTABILITY, 0, 100, KEY_TOLL_INSTABILITY);

        catapultDamage = parseMultiplier(p.getProperty(KEY_CATAPULT_DAMAGE), DEF_CATAPULT_DAMAGE, KEY_CATAPULT_DAMAGE);
        catapultSoakTicks = parseInt(p.getProperty(KEY_CATAPULT_SOAK_TICKS), DEF_CATAPULT_SOAK_TICKS,
                0, MAX_CATAPULT_STATUS_TICKS, KEY_CATAPULT_SOAK_TICKS);
        // above one "icing" would speed things up; 1.0 disables it
        catapultChillMultiplier = clampRange(parseStep(p.getProperty(KEY_CATAPULT_CHILL_MULTIPLIER),
                DEF_CATAPULT_CHILL_MULTIPLIER, KEY_CATAPULT_CHILL_MULTIPLIER), MIN_CATAPULT_CHILL_MULTIPLIER, 1.0f);
        catapultChillTicks = parseInt(p.getProperty(KEY_CATAPULT_CHILL_TICKS), DEF_CATAPULT_CHILL_TICKS,
                0, MAX_CATAPULT_STATUS_TICKS, KEY_CATAPULT_CHILL_TICKS);
        catapultRainTicks = parseInt(p.getProperty(KEY_CATAPULT_RAIN_TICKS), DEF_CATAPULT_RAIN_TICKS,
                MIN_CATAPULT_RAIN_TICKS, MAX_CATAPULT_RAIN_TICKS, KEY_CATAPULT_RAIN_TICKS);
        catapultEssence = parseInt(p.getProperty(KEY_CATAPULT_ESSENCE), DEF_CATAPULT_ESSENCE,
                0, MAX_CATAPULT_ESSENCE, KEY_CATAPULT_ESSENCE);
        catapultRange = parseInt(p.getProperty(KEY_CATAPULT_RANGE), DEF_CATAPULT_RANGE,
                MIN_CATAPULT_RANGE, MAX_CATAPULT_RANGE, KEY_CATAPULT_RANGE);

        // building toggles: only the menu and placing new ones, existing ones keep working
        buildBeacon = parseBoolean(p.getProperty(KEY_BEACON_ENABLED), DEF_BEACON_ENABLED);
        buildReclaimer = parseBoolean(p.getProperty(KEY_RECLAIMER_ENABLED), DEF_RECLAIMER_ENABLED);
        buildAnchor = parseBoolean(p.getProperty(KEY_ANCHOR_ENABLED), DEF_ANCHOR_ENABLED);
        buildCatapult = parseBoolean(p.getProperty(KEY_CATAPULT_ENABLED), DEF_CATAPULT_ENABLED);
        buildLantern = parseBoolean(p.getProperty(KEY_LANTERN_ENABLED), DEF_LANTERN_ENABLED);
        buildRoadCamp = parseBoolean(p.getProperty(KEY_ROADCAMP_ENABLED), DEF_ROADCAMP_ENABLED);
        buildForeman = parseBoolean(p.getProperty(KEY_FOREMAN_ENABLED), DEF_FOREMAN_ENABLED);
        String buildOff = (buildBeacon ? "" : " beacon") + (buildReclaimer ? "" : " reclaimer")
                + (buildAnchor ? "" : " soulAnchor") + (buildCatapult ? "" : " catapult")
                + (buildLantern ? "" : " soulLantern") + (buildRoadCamp ? "" : " roadCamp")
                + (buildForeman ? "" : " foremanPost");

        System.out.println(LOG_PREFIX + "config loaded: enabled=" + enabled
                + " pressure=x" + pressure + " monsterHealth=x" + monsterHealth
                + " damage=x" + towerDamage
                + " range=x" + towerRange
                + " attackSpeed=x" + towerAttackSpeed
                + " | beacon: damage=x" + auraDamage
                + " speed=x" + auraAttackSpeed
                + " radius=" + auraRadius
                + " energyPerTower=" + auraEnergyPerTower
                + " | stages: beaconR+" + auraRadiusStep + " beaconDmg+" + fmt(auraDamageStep)
                + " beaconSpd+" + fmt(auraSpeedStep) + " reclaimerR+" + reclaimerRadiusStep
                + " reclaimerT-" + reclaimerPeriodStep
                + " | anchor: radius=" + anchorRadius + " period=" + anchorPeriod
                + "-" + anchorPeriodStep + "/stage gateLimit=" + anchorGateLimit + "%"
                + " | reclaimer: radius=" + reclaimerRadius
                + " period=" + reclaimerMin + ".." + reclaimerMax + "t"
                + " | catapult: damage=x" + fmt(catapultDamage) + " range=" + catapultRange
                + " soak=" + catapultSoakTicks
                + "t chill=x" + fmt(catapultChillMultiplier) + "/" + catapultChillTicks + "t"
                + " rain=" + catapultRainTicks + "t/shot ice=" + catapultEssence + " essence/shot"
                + " | not in build menu:" + (buildOff.isEmpty() ? " none" : buildOff)
                + " (" + f.getAbsolutePath() + ")");
    }

    private static boolean parseBoolean(String raw, boolean fallback) {
        if (raw == null) {
            return fallback;
        }
        String s = raw.trim().toLowerCase();
        if ("true".equals(s) || "1".equals(s) || "yes".equals(s) || "on".equals(s)) {
            return true;
        }
        if ("false".equals(s) || "0".equals(s) || "no".equals(s) || "off".equals(s)) {
            return false;
        }
        return fallback;
    }

    /** Clamp of an already computed multiplier: stages add up, the cap is shared. */
    /** Clamp to its own bounds: for difficulty they are narrower than the common MIN/MAX. */
    private static float clampRange(float v, float min, float max) {
        if (v < min) {
            return min;
        }
        return v > max ? max : v;
    }

    private static float clampMultiplier(float v) {
        if (v < MIN_MULTIPLIER) {
            return MIN_MULTIPLIER;
        }
        return v > MAX_MULTIPLIER ? MAX_MULTIPLIER : v;
    }

    private static float parseMultiplier(String raw, float fallback, String key) {
        if (raw == null) {
            return fallback;
        }
        float v;
        try {
            v = Float.parseFloat(raw.trim());
        } catch (Throwable t) {
            System.out.println(LOG_PREFIX + "not a number: " + key + "=" + raw + ", using " + fallback);
            return fallback;
        }
        if (v != v || Float.isInfinite(v)) { // NaN / Inf
            System.out.println(LOG_PREFIX + "bad value: " + key + "=" + raw + ", using " + fallback);
            return fallback;
        }
        if (v < MIN_MULTIPLIER) {
            System.out.println(LOG_PREFIX + key + "=" + v + " clamped to " + MIN_MULTIPLIER);
            return MIN_MULTIPLIER;
        }
        if (v > MAX_MULTIPLIER) {
            System.out.println(LOG_PREFIX + key + "=" + v + " clamped to " + MAX_MULTIPLIER);
            return MAX_MULTIPLIER;
        }
        return v;
    }

    /**
     * Lookup order:
     *  1) ./tilta.properties: RtR.command does cd into the game folder, so cwd = game folder;
     *  2) next to Core.jar: a safety net if the game was started from another cwd.
     * If there is no file, we create a template. Creation priority is cwd: that is where
     * the player will look for it. nearCodeSource only if cwd is not writable.
     */
    private static File resolveFile() {
        if (resolvedFile != null && resolvedFile.isFile()) {
            return resolvedFile;
        }

        File cwdFile = new File(FILE_NAME);
        if (cwdFile.isFile()) {
            resolvedFile = cwdFile;
            return resolvedFile;
        }

        File nearJar = nearCodeSource();
        if (nearJar != null && nearJar.isFile()) {
            resolvedFile = nearJar;
            return resolvedFile;
        }

        if (!resolveAttempted) {
            resolveAttempted = true;
            if (writeTemplate(cwdFile)) {
                System.out.println(LOG_PREFIX + "config template created: " + cwdFile.getAbsolutePath());
                resolvedFile = cwdFile;
                return resolvedFile;
            }
            if (nearJar != null && writeTemplate(nearJar)) {
                System.out.println(LOG_PREFIX + "config template created: " + nearJar.getAbsolutePath());
                resolvedFile = nearJar;
                return resolvedFile;
            }
            System.out.println(LOG_PREFIX + FILE_NAME + " not found and not writable, running vanilla values");
        }
        return null;
    }

    private static File nearCodeSource() {
        try {
            URL loc = Tilta.class.getProtectionDomain().getCodeSource().getLocation();
            if (loc == null) {
                return null;
            }
            File jar = new File(loc.toURI());
            File dir = jar.isDirectory() ? jar : jar.getParentFile();
            if (dir == null) {
                return null;
            }
            return new File(dir, FILE_NAME);
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static boolean writeTemplate(File target) {
        OutputStream out = null;
        try {
            out = new FileOutputStream(target);
            // ASCII only: Properties.load(InputStream) in Java 8 reads the stream as
            // ISO-8859-1, and the game's output goes in the POSIX locale. Cyrillic here = garbage.
            StringBuilder sb = new StringBuilder();
            sb.append("# Tilta - tower tuning for Rise to Ruins (Update 2d)\n");
            sb.append("# Hot reload: edit and save, no game restart needed.\n");
            sb.append("# Multiplier range: ").append(MIN_MULTIPLIER)
              .append(" .. ").append(MAX_MULTIPLIER).append("\n");
            sb.append("\n");
            sb.append("# Master switch. false = pure vanilla behaviour.\n");
            sb.append(KEY_ENABLED).append("=true\n");
            sb.append("\n");
            sb.append("# Every new building has its own switch, <building>.enabled, at the top of\n");
            sb.append("# its section. false takes it out of the build menu (a blank slot instead of\n");
            sb.append("# its button), so no new one can be placed. Buildings already standing keep\n");
            sb.append("# working and saves load as usual.\n");
            sb.append("\n");
            sb.append("# --- Difficulty: the only number here that makes the GAME harder ---\n");
            sb.append("# Multiplier on the daily monster spawn rate. 1.0 = vanilla pressure,\n");
            sb.append("# 1.5 = half as many monsters again per day. It sits on the final daily\n");
            sb.append("# rate, before it is split across dusk, night and eclipse, so it moves\n");
            sb.append("# all of them by exactly the same share. Everything else in this file\n");
            sb.append("# makes the PLAYER stronger; this is the one dial going the other way.\n");
            sb.append("# Do not confuse it with the enabled switch: enabled=false hands the\n");
            sb.append("# towers back to vanilla, this hands back the DIFFICULTY.\n");
            sb.append("# Since 2.18.0 it also scales monsters born from corruption: defenders of\n");
            sb.append("# corrupted buildings under attack, corruption drones and monsters left\n");
            sb.append("# behind by receding corruption. Events (blood rain, meteors, slime\n");
            sb.append("# splits) stay vanilla.\n");
            sb.append("# Range 0.5 .. 3.0.\n");
            sb.append(KEY_PRESSURE).append("=").append(fmt(DEF_PRESSURE)).append("\n");
            sb.append("\n");
            sb.append("# Monster health multiplier: max HP of every monster (spawned, from\n");
            sb.append("# corruption, graveyards, splits) is multiplied by this. It is applied\n");
            sb.append("# inside the game's own max-HP recalculation, so it survives level-ups.\n");
            sb.append("# 1.0 = vanilla. New monsters get it right away; ones already on the map\n");
            sb.append("# pick it up on their next level-up. Range 0.5 .. 5.0.\n");
            sb.append(KEY_MONSTER_HEALTH).append("=").append(fmt(DEF_MONSTER_HEALTH)).append("\n");
            sb.append("\n");
            sb.append("# Damage of missiles fired by player towers.\n");
            sb.append(KEY_DAMAGE).append("=").append(fmt(DEF_DAMAGE)).append("\n");
            sb.append("\n");
            sb.append("# Tower firing range, in tiles. Rounded, never below 1.\n");
            sb.append("# Missile flight range scales with this too, so a tower never\n");
            sb.append("# targets something its projectile cannot physically reach.\n");
            sb.append(KEY_RANGE).append("=").append(fmt(DEF_RANGE)).append("\n");
            sb.append("\n");
            sb.append("# Attack speed. 2.0 = fires twice as often AND reloads twice as fast.\n");
            sb.append(KEY_SPEED).append("=").append(fmt(DEF_SPEED)).append("\n");
            sb.append("\n");
            // The template used to write only four keys out of eleven, and whoever
            // let the mod create the file itself simply did not see the new towers' settings.
            sb.append("# --- Support Beacon: aura bonus for player towers in radius ---\n");
            sb.append("# false = no new beacons can be built; standing ones keep working.\n");
            sb.append(KEY_BEACON_ENABLED).append("=").append(DEF_BEACON_ENABLED).append("\n");
            sb.append(KEY_AURA_DAMAGE).append("=").append(fmt(DEF_AURA_DAMAGE)).append("\n");
            sb.append(KEY_AURA_SPEED).append("=").append(fmt(DEF_AURA_SPEED)).append("\n");
            sb.append("# Radius in tiles.\n");
            sb.append(KEY_AURA_RADIUS).append("=").append(DEF_AURA_RADIUS).append("\n");
            sb.append("# Essence drained per covered tower, once per energyPeriodTicks.\n");
            sb.append("# An in-game day is 132000 ticks, so the default 2 per 900 ticks costs\n");
            sb.append("# 293 essence per covered tower per day. 0 = free aura.\n");
            sb.append(KEY_AURA_ENERGY).append("=").append(DEF_AURA_ENERGY).append("\n");
            sb.append(KEY_AURA_ENERGY_PERIOD).append("=").append(DEF_AURA_ENERGY_PERIOD).append("\n");
            sb.append("\n");
            sb.append("# Per-upgrade step: stage 1 adds it once, stage 2 twice.\n");
            sb.append(KEY_AURA_RADIUS_STEP).append("=").append(DEF_AURA_RADIUS_STEP).append("\n");
            sb.append(KEY_AURA_DAMAGE_STEP).append("=").append(fmt(DEF_AURA_DAMAGE_STEP)).append("\n");
            sb.append(KEY_AURA_SPEED_STEP).append("=").append(fmt(DEF_AURA_SPEED_STEP)).append("\n");
            sb.append("\n");
            sb.append("# --- Corpse Reclaimer: pops one corpse per cycle in radius ---\n");
            sb.append("# false = no new reclaimers can be built; standing ones keep working.\n");
            sb.append(KEY_RECLAIMER_ENABLED).append("=").append(DEF_RECLAIMER_ENABLED).append("\n");
            sb.append(KEY_RECLAIMER_RADIUS).append("=").append(DEF_RECLAIMER_RADIUS).append("\n");
            sb.append("# Cycle length in ticks, randomised in this range. 60 ticks = 1 second.\n");
            sb.append(KEY_RECLAIMER_MIN).append("=").append(DEF_RECLAIMER_MIN).append("\n");
            sb.append(KEY_RECLAIMER_MAX).append("=").append(DEF_RECLAIMER_MAX).append("\n");
            sb.append("# Per upgrade: radius grows by this, cycle shortens by this many ticks.\n");
            sb.append(KEY_RECLAIMER_RADIUS_STEP).append("=").append(DEF_RECLAIMER_RADIUS_STEP).append("\n");
            sb.append(KEY_RECLAIMER_PERIOD_STEP).append("=").append(DEF_RECLAIMER_PERIOD_STEP).append("\n");
            sb.append("\n");
            sb.append("# --- Soul Anchor: drops a random enemy into the nearest Cullis Gate ---\n");
            sb.append("# false = no new anchors can be built; standing ones keep working.\n");
            sb.append(KEY_ANCHOR_ENABLED).append("=").append(DEF_ANCHOR_ENABLED).append("\n");
            sb.append("# Radius in tiles. Both the enemy and the gate must be inside it.\n");
            sb.append(KEY_ANCHOR_RADIUS).append("=").append(DEF_ANCHOR_RADIUS).append("\n");
            sb.append("# Ticks between sacrifices. 600 = 10 seconds; each upgrade cuts the step below.\n");
            sb.append(KEY_ANCHOR_PERIOD).append("=").append(DEF_ANCHOR_PERIOD).append("\n");
            sb.append(KEY_ANCHOR_PERIOD_STEP).append("=").append(DEF_ANCHOR_PERIOD_STEP).append("\n");
            sb.append("# The PEAK instability a gate may reach after a sacrifice, in percent.\n");
            sb.append("# A monster of level 4 or above costs a flat 2000 of a gate's 8000, so\n");
            sb.append("# a cap of C needs the gate to be sitting below C - 25 to accept it.\n");
            sb.append("# Lightning starts at exactly 50, which is why the quiet mode is 49.\n");
            sb.append(KEY_ANCHOR_GATE_LIMIT).append("=").append(DEF_ANCHOR_GATE_LIMIT).append("\n");
            sb.append("# Essence the anchor pays out of its own tank for every soul it takes.\n");
            sb.append("# A sacrifice yields (level * 50 + experience) / 25 * 4, which is 36 to 44\n");
            sb.append("# for a common level 4-5 monster, so at 50 such prey is a small loss, level 6\n");
            sb.append("# and up (52+) pays and elites are a bargain. It is also the only cost that\n");
            sb.append("# grows with throughput, and throughput grows with the NUMBER OF GATES.\n");
            sb.append(KEY_ANCHOR_ESSENCE).append("=").append(DEF_ANCHOR_ESSENCE).append("\n");
            sb.append("\n");
            sb.append("# --- Soul Lantern: lures wandering ghosts so you can resurrect them ---\n");
            sb.append("# BETA, not tested in a real game yet: off by default. true puts it in the\n");
            sb.append("# build menu; lanterns already standing work either way.\n");
            sb.append(KEY_LANTERN_ENABLED).append("=").append(DEF_LANTERN_ENABLED).append("\n");
            sb.append("# VILLAGE range the building adds: 8 / 10 / 12 by stage. This is the\n");
            sb.append("# vanilla baseRange, and it is NOT about the lure: the game floods a\n");
            sb.append("# range-and-desirability map from it, and that map decides which of your\n");
            sb.append("# buildings count as part of the village at all, plus desirability,\n");
            sb.append("# corruption resistance and the threat map. Vanilla reference: Essence\n");
            sb.append("# Altar 6, Reliquary 12, Housing 16, Ancillary 20-28, Castle 32-60.\n");
            sb.append(KEY_LANTERN_RADIUS).append("=").append(DEF_LANTERN_RADIUS).append("\n");
            sb.append(KEY_LANTERN_RADIUS_STEP).append("=").append(DEF_LANTERN_RADIUS_STEP).append("\n");
            sb.append("# Zone of FULL-STRENGTH call: 24 / 40 / 56 tiles by stage. Inside it a\n");
            sb.append("# soul is called every time it decides to wander; outside, the chance\n");
            sb.append("# falls off as 1 / ceil(distance / radius), so the whole map is reachable,\n");
            sb.append("# just slower. This number affects nothing but the lure.\n");
            sb.append(KEY_LANTERN_LURE_RADIUS).append("=").append(DEF_LANTERN_LURE_RADIUS).append("\n");
            sb.append(KEY_LANTERN_LURE_RADIUS_STEP).append("=").append(DEF_LANTERN_LURE_RADIUS_STEP).append("\n");
            sb.append("# Soul wardens the building employs: 2 / 3 / 4 by stage. An empty\n");
            sb.append("# building lures nobody - the rite needs someone to hold it.\n");
            sb.append(KEY_LANTERN_WORKERS).append("=").append(DEF_LANTERN_WORKERS).append("\n");
            sb.append(KEY_LANTERN_WORKERS_STEP).append("=").append(DEF_LANTERN_WORKERS_STEP).append("\n");
            sb.append("# Weight of the wander-to-lantern mode. The game rolls randomInt(weight)\n");
            sb.append("# == 0, so SMALLER means MORE often. Vanilla ghost weights for reference:\n");
            sb.append("# 10 to drift toward its own corpse, 50 to wander aimlessly.\n");
            sb.append(KEY_LANTERN_WEIGHT).append("=").append(DEF_LANTERN_WEIGHT).append("\n");
            sb.append("# How wide the ghosts spread around the building once they arrive.\n");
            sb.append("# The resurrect spell has a radius of 2 tiles, so keep this small.\n");
            sb.append(KEY_LANTERN_GATHER).append("=").append(DEF_LANTERN_GATHER).append("\n");
            sb.append("# Energy tank by stage: 200 / 300 / 400. Wardens fill it by holding the\n");
            sb.append("# rite, and every soul the lantern calls spends some. This is what makes\n");
            sb.append("# the staff matter: an unstaffed lantern runs dry and goes quiet.\n");
            sb.append("# It must stay above zero. The game only offers a building to a praying\n");
            sb.append("# worker while energy < energyMax, so a tank of 0 is never offered at all\n");
            sb.append("# and the wardens walk off to the occultists' altars instead.\n");
            sb.append(KEY_LANTERN_ENERGY).append("=").append(DEF_LANTERN_ENERGY).append("\n");
            sb.append(KEY_LANTERN_ENERGY_STEP).append("=").append(DEF_LANTERN_ENERGY_STEP).append("\n");
            sb.append("# Energy one successful call costs. A rite cycle yields 25-45, so two\n");
            sb.append("# wardens sustain roughly 35 calls per cycle at the default of 2.\n");
            sb.append("# Set to 0 to make the lure free and the tank purely decorative.\n");
            sb.append(KEY_LANTERN_LURE_COST).append("=").append(DEF_LANTERN_LURE_COST).append("\n");
            sb.append("\n");
            sb.append("# --- Road Camp: a throwaway building that speeds up road laying ---\n");
            sb.append("# false = no new road camps can be built; standing ones keep working.\n");
            sb.append(KEY_ROADCAMP_ENABLED).append("=").append(DEF_ROADCAMP_ENABLED).append("\n");
            sb.append("# Percent taken off road-building work time for way makers near the camp.\n");
            sb.append("# The game computes work time as speedBase - speedBase * (percent / 100),\n");
            sb.append("# so 50 is exactly twice as fast, and 90 is the engine's own ceiling.\n");
            sb.append("# Vanilla reference: the Way Maker Shack, the only vanilla building with\n");
            sb.append("# this mechanic, gives 10 percent (15 at its top upgrade).\n");
            sb.append(KEY_ROADCAMP_PERCENT).append("=").append(DEF_ROADCAMP_PERCENT).append("\n");
            sb.append("# Radius in tiles, measured from the worker laying the road. This is NOT\n");
            sb.append("# the vanilla baseRange - that one is the VILLAGE radius and would make the\n");
            sb.append("# camp extend your village, which is not what it is for.\n");
            sb.append("# Camps do not stack: the best one wins, so two camps never reach 100%.\n");
            sb.append(KEY_ROADCAMP_RADIUS).append("=").append(DEF_ROADCAMP_RADIUS).append("\n");
            sb.append("# How often a soul decides to wander while a lantern exists. Vanilla is\n");
            sb.append("# 300 for ghosts, about once every fourteen seconds, which is why the\n");
            sb.append("# lure used to be invisible: even a guaranteed call almost never fired.\n");
            sb.append("# 60 is about once every three seconds and souls visibly gather.\n");
            sb.append(KEY_LANTERN_GHOST_WANDER).append("=").append(DEF_LANTERN_GHOST_WANDER).append("\n");
            sb.append("# How much weaker an unstaffed or empty lantern calls. A MULTIPLIER, not\n");
            sb.append("# a veto: a hard stop means the mechanic silently does nothing and you\n");
            sb.append("# cannot tell why.\n");
            sb.append(KEY_LANTERN_WEAK).append("=").append(DEF_LANTERN_WEAK).append("\n");
            sb.append("# Tank level (percent) at and above which the lantern calls at full strength.\n");
            sb.append("# Below it the call weakens smoothly down to unstaffedPenalty at an empty tank.\n");
            sb.append(KEY_LANTERN_FULL).append("=").append(DEF_LANTERN_FULL).append("\n");
            sb.append("\n");
            sb.append("# --- Performance: measuring and fixing the hot spots ---\n");
            sb.append("# Camera: extra zoom-out steps beyond the vanilla limit. Vanilla stops\n");
            sb.append("# zooming out at the interface scale (1 at 1080p, 2 at 1440p, 3 at 4K),\n");
            sb.append("# so a big screen never shows more of the map than 1280x720. 0 = vanilla.\n");
            sb.append(KEY_ZOOM_EXTRA).append("=").append(DEF_ZOOM_EXTRA).append("\n");
            sb.append("# Foreman's Post: false = no new posts can be built; standing ones keep working.\n");
            sb.append(KEY_FOREMAN_ENABLED).append("=").append(DEF_FOREMAN_ENABLED).append("\n");
            sb.append("# Foreman's Post: while one stands, at most this many builders work\n");
            sb.append("# one construction site (vanilla limit is 7), and never more than\n");
            sb.append("# there are delivered resources left to build with.\n");
            sb.append(KEY_FOREMAN_CAP).append("=").append(DEF_FOREMAN_CAP).append("\n");
            sb.append("# Frame profiler. Prints a breakdown to the console every few seconds\n");
            sb.append("# and appends the same numbers to tilta-perf.csv next to this file.\n");
            sb.append("# This file is re-read while the game runs, so you can switch the\n");
            sb.append("# profiler on and off mid-game without restarting and without a hotkey.\n");
            sb.append("# The line to look at is the frame breakdown:\n");
            sb.append("#   frame = render + update + other/GPU\n");
            sb.append("# A large 'other/GPU' with cheap modules means the resolution and fill\n");
            sb.append("# rate are the limit. Expensive modules mean the CPU is the limit.\n");
            sb.append(KEY_PERF_PROFILE).append("=").append(DEF_PERF_PROFILE).append("\n");
            sb.append(KEY_PERF_REPORT).append("=").append(DEF_PERF_REPORT).append("\n");
            sb.append("# Hot-spot fixes that do not change behaviour, only cost. Set to false\n");
            sb.append("# to run the vanilla code paths if you ever want to compare.\n");
            sb.append(KEY_PERF_OPTIMIZE).append("=").append(DEF_PERF_OPTIMIZE).append("\n");
            sb.append("# Particle density independent of screen resolution. Vanilla only\n");
            sb.append("# compensates at zoom 1, but the visible area is Display / worldScale,\n");
            sb.append("# so a 4K screen shows 4x the emitters of a 1080p one at the same zoom\n");
            sb.append("# and spawns 4x the particles. This normalises that to the 1080p\n");
            sb.append("# density. It DOES change how busy the screen looks - set false to keep\n");
            sb.append("# vanilla behaviour.\n");
            sb.append(KEY_PERF_PARTICLE_NORM).append("=").append(DEF_PERF_PARTICLE_NORM).append("\n");
            sb.append("\n");
            sb.append("# --- Tier 4: every tower branches three ways, like vanilla towers do ---\n");
            sb.append("# Bonus a branch adds to the stat it specialises in.\n");
            sb.append(KEY_BRANCH_FOCUS).append("=").append(fmt(DEF_BRANCH_FOCUS)).append("\n");
            sb.append("# Conduit beacon: essence pushed into a dry tower each cycle.\n");
            sb.append(KEY_CONDUIT_ENERGY).append("=").append(DEF_CONDUIT_ENERGY).append("\n");
            sb.append("# Pyre reclaimer: damage dealt around a burnt corpse, and its radius.\n");
            sb.append(KEY_PYRE_DAMAGE).append("=").append(DEF_PYRE_DAMAGE).append("\n");
            sb.append(KEY_PYRE_RADIUS).append("=").append(DEF_PYRE_RADIUS).append("\n");
            sb.append("# Barrow reclaimer: every riteTicks, if it reclaimed a corpse, it holds\n");
            sb.append("# a rite that lifts the faith of villagers around it and grants a little\n");
            sb.append("# god XP. Faith feeds the influence cap, so in the end it buys spells.\n");
            sb.append("# Numbers are vanilla-sized on purpose: almost every vanilla faith event\n");
            sb.append("# is exactly +1 within 4 to 6 tiles, and 0.01 is the common god XP tick\n");
            sb.append("# (a rite grants two of them).\n");
            sb.append(KEY_BARROW_RITE).append("=").append(DEF_BARROW_RITE).append("\n");
            sb.append(KEY_BARROW_FAITH).append("=").append(DEF_BARROW_FAITH).append("\n");
            sb.append(KEY_BARROW_RADIUS).append("=").append(DEF_BARROW_RADIUS).append("\n");
            sb.append(KEY_BARROW_XP).append("=").append(fmt(DEF_BARROW_XP)).append("\n");
            sb.append("# Maw anchor: chance to take a second victim in the same cycle.\n");
            sb.append(KEY_MAW_SECOND).append("=").append(DEF_MAW_SECOND).append("\n");
            sb.append("# Sanctuary anchor: rescue an ally below this percentage of health.\n");
            sb.append(KEY_SANCTUARY_HP).append("=").append(DEF_SANCTUARY_HP).append("\n");
            sb.append("# Toll anchor: extra essence per victim, in percent of what the gate itself\n");
            sb.append("# gives for it (a level 1 monster gives 8, level 5 gives 40), and the share of\n");
            sb.append("# the usual instability the gate still takes.\n");
            sb.append(KEY_TOLL_ESSENCE).append("=").append(DEF_TOLL_ESSENCE).append("\n");
            sb.append(KEY_TOLL_INSTABILITY).append("=").append(DEF_TOLL_INSTABILITY).append("\n");
            sb.append("\n");
            sb.append("# --- Water Catapult: lobbed splash shots ---\n");
            sb.append("# false = no new catapults can be built; standing ones keep working.\n");
            sb.append(KEY_CATAPULT_ENABLED).append("=").append(DEF_CATAPULT_ENABLED).append("\n");
            sb.append("# Damage multiplier for catapult shots only, on top of\n");
            sb.append("# tower.damage.multiplier and the beacon aura.\n");
            sb.append(KEY_CATAPULT_DAMAGE).append("=").append(fmt(DEF_CATAPULT_DAMAGE)).append("\n");
            sb.append("# Firing range in tiles, before tower.range.multiplier and the beacon aura.\n");
            sb.append("# " + DEF_CATAPULT_RANGE + " is the catapult's own. It never aims closer than " + TiltaCatapult.DEAD_ZONE
                    + " tiles, so " + MIN_CATAPULT_RANGE + " .. " + MAX_CATAPULT_RANGE + ".\n");
            sb.append(KEY_CATAPULT_RANGE).append("=").append(DEF_CATAPULT_RANGE).append("\n");
            sb.append("# Soaked: a fire elemental hit by the catapult does not regenerate for this\n");
            sb.append("# many ticks (60 = 1 second). 501 outlasts its 500-tick regen timer. 0 = off.\n");
            sb.append(KEY_CATAPULT_SOAK_TICKS).append("=").append(DEF_CATAPULT_SOAK_TICKS).append("\n");
            sb.append("# Chilled: the ice catapult slows fire elementals, specters and drones, which\n");
            sb.append("# ignore vanilla cold, to this share of their speed for chill.ticks.\n");
            sb.append("# A new hit refreshes the timer, never stacks. 1.0 = off, range 0.1 .. 1.0.\n");
            sb.append(KEY_CATAPULT_CHILL_MULTIPLIER).append("=").append(fmt(DEF_CATAPULT_CHILL_MULTIPLIER)).append("\n");
            sb.append(KEY_CATAPULT_CHILL_TICKS).append("=").append(DEF_CATAPULT_CHILL_TICKS).append("\n");
            sb.append("# From Upgrade 1 on, a finished catapult refills one shot per this many ticks\n");
            sb.append("# of rain, never above its 10-shot load. 804 = a well's rain rate per\n");
            sb.append("# 4 bucket uses. Range 100 .. 10000.\n");
            sb.append(KEY_CATAPULT_RAIN_TICKS).append("=").append(DEF_CATAPULT_RAIN_TICKS).append("\n");
            sb.append("# Essence per ice shot. Without it the ice catapult throws water. 0 .. 250.\n");
            sb.append(KEY_CATAPULT_ESSENCE).append("=").append(DEF_CATAPULT_ESSENCE).append("\n");
            out.write(sb.toString().getBytes("ISO-8859-1"));
            out.flush();
            return true;
        } catch (Throwable ignored) {
            return false;
        } finally {
            closeQuietly(out);
        }
    }

    /**
     * One log line per failure site, but only ONCE (TILTA-PATCH-22).
     *
     * WHY THIS IS NEEDED
     *
     * We have several catch (Throwable) in hot places: work time calculation,
     * mob AI, rendering. The protection is right: the mod has no right to crash the game. But in
     * 2.10.0 it cost dearly: both the soul lure and the road camp failed with a
     * NullPointerException on the very first line of useful work (see TiltaRange), and
     * the empty catch turned that into "the building simply does nothing". The player
     * reported twice that the lure did not work, and I fixed the wrong place three times.
     *
     * So swallowing an exception is fine, but keeping quiet about it is not. One print per
     * key, not every tick: the call comes from places that run dozens of times per
     * frame, and the stream of messages would itself become a problem: the game log is written to a file.
     *
     * Console.out, not System.out.println: the game redirects stdout to
     * logs/<date>.txt, but the game console shows the line immediately, and it is easier
     * to dig into the cause there. If the console is unavailable (early loading), we fall back to
     * stdout: it ends up in the log file anyway.
     */
    public static void warnOnce(String key, Throwable t) {
        try {
            if (key == null) {
                key = "?";
            }
            synchronized (warned) {
                if (warned.contains(key)) {
                    return;
                }
                warned.add(key);
            }
            String msg = "[tilta] " + key + " failed: " + t
                    + (t != null && t.getStackTrace() != null && t.getStackTrace().length > 0
                            ? " @ " + t.getStackTrace()[0] : "")
                    + " — this mechanic does not work here, please report it";
            try {
                rtr.console.Console.out(msg, false);
            } catch (Throwable ignored) {
                System.out.println(msg);
            }
        } catch (Throwable ignored) {
            // a warning has no right to become the cause of a crash itself
        }
    }

    /** Keys already reported. Grows up to the number of failure sites, i.e. a handful. */
    private static final java.util.HashSet<String> warned = new java.util.HashSet<String>();

    private static void closeQuietly(InputStream c) {
        if (c != null) {
            try {
                c.close();
            } catch (Throwable ignored) {
            }
        }
    }

    private static void closeQuietly(OutputStream c) {
        if (c != null) {
            try {
                c.close();
            } catch (Throwable ignored) {
            }
        }
    }
}
