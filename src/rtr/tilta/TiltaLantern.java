package rtr.tilta;

import java.util.ArrayList;

import rtr.ModuleBase;
import rtr.map.MapTilesLoader;
import rtr.mobs.MobBase;
import rtr.mobs.jobs.MobJobBase;
import rtr.objects.ObjectBase;
import rtr.objects.ObjectModule;
import rtr.states.StateBase;
import rtr.utilities.Utilities;
import rtr.utilities.OrderedPair;

/**
 * Finding a Soul Lantern to lure souls to (TILTA-PATCH-16).
 *
 * This lives in its own class rather than inside AIWander for two reasons. First,
 * the insertion into vanilla AIWander stays a few lines long and is easy to read
 * next to the vanilla wander modes. Second, Tilta.java must not depend on any
 * rtr.* class (the whole config self-test without launching the game relies on
 * that), so everything that touches game modules is moved here.
 */
public final class TiltaLantern {

    private TiltaLantern() {
    }

    /**
     * The lantern this soul decided to walk to right now, or null.
     *
     * The radius cutoff is gone: a lantern is heard from the WHOLE map, but the
     * farther away, the less often the call fires. The formula is exactly:
     *
     *   weight = lureWeight * max(1, distance / baseRange)
     *
     * and the check is the vanilla one, the same as in the other wander modes:
     * randomInt(weight) == 0. So inside baseRange the chance is full, at two radii
     * it is half, at four radii a quarter. A soul from the far side of the map will
     * come, just not right away, and that is exactly the behavior the player asked for.
     *
     * The radius still matters: it is the zone of FULL strength and is still drawn
     * as a circle on selection, so the player sees where the call works at full
     * strength rather than a "not heard beyond this" border.
     *
     * The roll is made HERE, not in AIWander, because the weight depends on which
     * lantern is closest, and that is unknown from outside.
     */
    public static ObjectBase findLantern(int tileX, int tileY) {
        try {
            // Missing staff does NOT forbid the call, it weakens it.
            //
            // Any hard refusal means the mechanic silently does nothing and the
            // player cannot tell why. This building has had that twice already:
            // an empty tank made it invisible to prayer, and the CONSTRUCTION stage
            // turned the lure off during an upgrade. Both times it looked the same
            // from outside: "it just doesn't work".
            //
            // TILTA-PATCH-26: there used to be a GLOBAL penalty here based on
            // getCurrentWorkers(TILTA_SOUL_WARDEN): one warden anywhere on the map
            // lifted it from all lanterns, empty ones included. Removed: "is THIS
            // lantern staffed" is now read from its own tank, see lanternTankPenalty.
            ObjectModule objects = (ObjectModule) StateBase.getModule(ModuleBase.ModuleType.OBJECT);
            if (objects == null) {
                return null;
            }
            // List of finished lanterns, collected by ObjectModule once per tick.
            //
            // This used to be getObjectsArrayList(), a full pass over every object
            // on the map. Measurements on the player's save showed the result:
            // 1395 objects, called from ghost AI, and on top of that it sat INSIDE
            // AIWander's retry loop. The Mob section cost 30 ms per frame with a
            // 610 ms peak, and the peak repeated in every window. There are only a
            // handful of lanterns on a map, so this is a list of two or three entries.
            ArrayList<ObjectBase> all = objects.getTiltaLanterns();
            if (all == null || all.isEmpty()) {
                return null;
            }
            int base = Tilta.lanternLureWeight();
            if (base < 1) {
                base = 1;
            }
            int cost = Tilta.lanternLureEnergyCost();
            if (cost < 0) {
                cost = 0;
            }
            ObjectBase best = null;
            long bestWeight = Long.MAX_VALUE;
            for (int i = 0; i < all.size(); i++) {
                ObjectBase o = all.get(i);
                if (o == null || o.getObjectFlags() == null) {
                    continue;
                }
                // The call radius is OUR OWN, not the building's vanilla baseRange.
                // baseRange is the village radius (RangeBuilder spreads the
                // desirability map over it and each building's isInRange is computed
                // from it), and while the lure used it, a third-stage lantern
                // reported 56, the level of an almost fully upgraded castle.
                int radius = Tilta.lanternLureRadius(lureStage(o));
                if (radius <= 0) {
                    continue;
                }
                // TILTA-PATCH-26: ONE smooth penalty, from this lantern's tank
                // level. There used to be an energy < cost threshold (i.e. < 2 with
                // a 200 tank): a hundred full-strength calls, then a sudden drop to a
                // quarter. Now: full strength at fullStrengthPercent and above, then
                // smoothly down to unstaffedPenalty towards zero. Details and why the
                // tank in particular: Tilta.lanternTankPenalty.
                double thisPenalty = Tilta.lanternTankPenalty(o.getEnergy(),
                        o.getObjectFlags().getEnergyMax());
                // Center and metric come from TiltaRange, the same as the drawn circle.
                //
                // This used to be getFunctionalXOnMap(), and that is exactly why the
                // lure NEVER called anyone: a Soul Lantern has no functional point,
                // the call threw NullPointerException on the very first iteration,
                // and the catch below returned null. Analysis in TiltaRange.
                long dist = TiltaRange.distance(TiltaRange.centerX(o) - tileX,
                                                TiltaRange.centerY(o) - tileY);
                // the multiplier is rounded UP, so inside the radius it is exactly 1
                long mult = (dist + radius - 1L) / (long) radius;
                if (mult < 1L) {
                    mult = 1L;
                }
                // the weight is fractional because of the smooth penalty; it is never
                // below 1, otherwise randomInt(0) below throws instead of "a sure call"
                long weight = Math.round((double) base * (double) mult * thisPenalty);
                if (weight < 1L) {
                    weight = 1L;
                }
                if (weight < bestWeight) {
                    bestWeight = weight;
                    best = o;
                }
            }
            if (best == null) {
                return null;
            }
            if (bestWeight > (long) Integer.MAX_VALUE) {
                return null;
            }
            if (Utilities.randomInt((int) bestWeight) != 0) {
                return null;
            }
            // Pay ONLY for a call that fired, not for every check. Otherwise the cost
            // would depend on the number of ghosts on the map and on the AI tick rate,
            // so the tank would drain faster the fewer souls actually came.
            if (cost > 0 && best.getEnergy() >= cost) {
                best.decreaseEnergy(cost);
            }
            return best;
        } catch (Throwable t) {
            // The mod must not crash the game from mob AI, but it must report that
            // it failed: this very catch hid an NPE for three versions, while the
            // lure looked like "works, but calls no one".
            Tilta.warnOnce("lantern.findLantern", t);
            return null;
        }
    }

    /**
     * Center of the lantern the soul should walk to, or null (TILTA-PATCH-24).
     *
     * WHY A SEPARATE METHOD
     *
     * In 2.11.0 I removed getFunctionalXOnMap() from findLantern but missed the
     * SECOND call, in the insertion into AIWander.findWanderCoordinates. That one is
     * not in a try/catch, so it is not a silent zero but a game crash:
     *
     *     java.lang.NullPointerException
     *         at rtr.objects.ObjectBase.getFunctionalXOnMap(ObjectBase.java:258)
     *         at rtr.mobs.ai.AIWander.findWanderCoordinates(AIWander.java:110)
     *
     * And it started crashing PRECISELY because of the fix: before 2.11.0 findLantern
     * returned null (an NPE inside it, swallowed by the catch), and line 110 simply
     * never ran. Fixing the lure activated the bug.
     *
     * Now this method hands out the coordinates, and AIWander has no functional
     * point at all. The check in verify.py was extended: it only looked at
     * src/rtr/tilta, while the insertion lives in a vanilla file, which is why it missed it.
     */
    public static OrderedPair lureCenter(int tileX, int tileY) {
        try {
            ObjectBase lantern = findLantern(tileX, tileY);
            if (lantern == null) {
                return null;
            }
            return OrderedPair.getOrderedPair(TiltaRange.centerX(lantern),
                                              TiltaRange.centerY(lantern));
        } catch (Throwable t) {
            Tilta.warnOnce("lantern.lureCenter", t);
            return null;
        }
    }

    /**
     * Line for the selected Soul Lantern's panel, or null. (TILTA-PATCH-26)
     *
     * The vanilla energy bar in the panel already shows the tank, but not what
     * follows from it. "Call: 63%" is the call strength right now, i.e. 1/penalty:
     * the player sees the fade in advance, not when souls suddenly stop coming.
     */
    public static String panelLine(ObjectBase o) {
        try {
            if (o == null || o.getObjectFlags() == null) {
                return null;
            }
            MapTilesLoader.TileSet t = o.getObjectFlags().getBaseType();
            if (t != MapTilesLoader.TileSet.SOUL_LANTERN
                    && t != MapTilesLoader.TileSet.SOUL_LANTERN_UPGRADE_1
                    && t != MapTilesLoader.TileSet.SOUL_LANTERN_UPGRADE_2) {
                return null;
            }
            double pen = Tilta.lanternTankPenalty(o.getEnergy(), o.getObjectFlags().getEnergyMax());
            int pct = (int) Math.round(100.0 / (pen < 1.0 ? 1.0 : pen));
            return "$GRE1Call: $RED0" + pct + "%  r" + Tilta.lanternLureRadius(lureStage(o));
        } catch (Throwable t) {
            Tilta.warnOnce("lantern.panelLine", t);
            return null;
        }
    }

    /** Lantern stage 0..2 from its type: the call's full-strength zone depends on it. */
    private static int lureStage(ObjectBase o) {
        MapTilesLoader.TileSet t = o.getObjectFlags().getBaseType();
        if (t == MapTilesLoader.TileSet.SOUL_LANTERN_UPGRADE_2) {
            return 2;
        }
        return t == MapTilesLoader.TileSet.SOUL_LANTERN_UPGRADE_1 ? 1 : 0;
    }

    /**
     * How often a soul should decide whether to wander (TILTA-PATCH-16).
     *
     * Returns the vanilla value if there is no Soul Lantern on the map at all, and
     * the configured one if there is. The point is that a guaranteed call is useless
     * if the wander decision is made once every fourteen seconds: that is exactly why
     * the mechanic went unnoticed even though it formally worked.
     *
     * Called from tryRun, i.e. for EVERY mob every tick, so this is only an emptiness
     * check of the prebuilt list, no passes over objects. The caller must filter out
     * non-ghosts before the call.
     */
    public static int ghostWanderChance(int vanillaChance) {
        try {
            ObjectModule objects = (ObjectModule) StateBase.getModule(ModuleBase.ModuleType.OBJECT);
            if (objects == null) {
                return vanillaChance;
            }
            ArrayList<ObjectBase> all = objects.getTiltaLanterns();
            if (all == null || all.isEmpty()) {
                return vanillaChance;
            }
            int c = Tilta.lanternGhostWanderChance();
            return c > 0 && c < vanillaChance ? c : vanillaChance;
        } catch (Throwable t) {
            Tilta.warnOnce("lantern.ghostWanderChance", t);
            return vanillaChance;
        }
    }

    /**
     * Whether this villager must not pray in this building (TILTA-PATCH-17).
     *
     * Vanilla AIPray does NOT look at the building's profession at all: it collects
     * prayer points from all reachable buildings and sorts them by whose tank is
     * emptier. Vanilla did not mind: only the occultist prays, and only in his two
     * buildings. As soon as a second praying profession appeared, wardens went to the
     * occultists' altars, and occultists would have gone to the Soul Lantern: both have
     * prayer points, and the code had nothing to tell them apart.
     *
     * The check is deliberately symmetric and deliberately narrow: it fires ONLY when
     * one of the sides is a warden. Any vanilla villager/building pair passes straight
     * through, so vanilla professions' behavior does not change by a single tick.
     */
    public static boolean prayBlocked(MobBase mob, ObjectBase building) {
        try {
            if (mob == null || building == null || building.getObjectFlags() == null) {
                return false;
            }
            boolean mobIsWarden = mob.getMobJobType() == MobJobBase.MobJobType.TILTA_SOUL_WARDEN;
            boolean buildingIsWarden =
                    building.getObjectFlags().getWorkerJobType() == MobJobBase.MobJobType.TILTA_SOUL_WARDEN;
            return mobIsWarden != buildingIsWarden;
        } catch (Throwable t) {
            Tilta.warnOnce("lantern.prayBlocked", t);
            return false;
        }
    }

}
