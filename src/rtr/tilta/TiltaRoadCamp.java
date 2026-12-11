package rtr.tilta;

import java.util.ArrayList;

import rtr.ModuleBase;
import rtr.map.MapTilesLoader;
import rtr.mobs.MobBase;
import rtr.objects.ObjectBase;
import rtr.objects.ObjectModule;
import rtr.states.StateBase;
import rtr.utilities.Assignment;
import rtr.utilities.OrderedPair;

/**
 * Road Camp: speeds up road laying around itself (TILTA-PATCH-21).
 *
 * WHY THE RADIUS IS MEASURED FROM THE WORKER, NOT FROM THE ROAD
 *
 * The vanilla road speed-up mechanism lives in MobJobModule.getCalculatedWorkTime,
 * and what is passed there is the MOB. Neither the coordinates of the future road
 * nor the assignment itself are available there as separate parameters: there is
 * the mob and its assignment. While laying a road the worker stands on the tile he
 * is laying, so the distance to the camp is measured from him, and that is exactly
 * the same thing, but without guesswork.
 *
 * WHY NOT THE VANILLA FLAGS FIELD
 *
 * ObjectFlags has a ready buildingRoadSpeedReduction, and the game would sum it over
 * all buildings by itself and even show it in the village efficiency panel. But it
 * sums over the WHOLE village (the isInRange condition), so the camp would speed up
 * roads on the far side of the map. The player asked for a radius, and the radius is
 * the whole point of the building: it is placed where construction is happening now.
 *
 * WHY NOT baseRange FOR THE RADIUS
 *
 * Because in vanilla baseRange is the VILLAGE radius, not the building's: RangeBuilder
 * spreads the desirability map over it, and each building's isInRange() is computed
 * from that map. The Soul Lantern already got burned on this by reporting 56 and
 * becoming a second castle. The camp radius lives in the config and nowhere else.
 */
public final class TiltaRoadCamp {

    private TiltaRoadCamp() {
    }

    /**
     * Work-time discount in percent, or 0.
     *
     * Camps must NOT stack: two camps next to each other must not give 100 percent,
     * i.e. an instant road. We take the best one, like the vanilla beacon aura, which
     * also does not sum over several beacons but overwrites the mark.
     *
     * Called from getCalculatedWorkTime, i.e. on every work-time calculation, so the
     * work type is checked first (a cheap enum comparison), and only then comes the
     * pass over the camp list, which ObjectModule collects once per tick and which
     * holds a handful of entries.
     */
    public static double roadSpeedPercent(MobBase mob, Assignment.AssignmentType type) {
        // TILTA-PATCH-25: both laying and REPAIR.
        //
        // Repair is a separate assignment type with its own flags field
        // (getRepairingRoadSpeedReduction), and the camp did not touch it. But in the
        // work chain AIRepairRoadWork sits ABOVE AIRoadWork, so in a developed village
        // the road layer spends almost all his time patching old roads: a tile enters
        // the repair queue at durability <= 1000 out of 2000, and the queue never empties.
        // So the camp sped up exactly what they do last.
        if (type != Assignment.AssignmentType.BUILDING_ROAD
                && type != Assignment.AssignmentType.REPAIRING_ROAD) {
            return 0.0;
        }
        try {
            if (mob == null) {
                return 0.0;
            }
            double percent = Tilta.roadCampSpeedPercent();
            if (percent <= 0.0) {
                return 0.0;
            }
            ObjectModule objects = (ObjectModule) StateBase.getModule(ModuleBase.ModuleType.OBJECT);
            if (objects == null) {
                return 0.0;
            }
            ArrayList<ObjectBase> camps = objects.getTiltaRoadCamps();
            if (camps == null || camps.isEmpty()) {
                return 0.0;
            }
            int radius = Tilta.roadCampRadius();
            int mx = mob.getTileX();
            int my = mob.getTileY();
            for (int i = 0; i < camps.size(); i++) {
                ObjectBase o = camps.get(i);
                if (o == null || o.isPaused()) {
                    continue;
                }
                // Center and shape come from TiltaRange, exactly the ones the game draws.
                //
                // This used to be getFunctionalXOnMap() and max(|dx|,|dy|) <= radius:
                // the first always threw NullPointerException (our buildings have no
                // functional point, and in vanilla 452 of 481 buildings have none),
                // the second defined a square that cannot honestly be drawn as a
                // circle. Detailed analysis in TiltaRange.
                if (TiltaRange.inside(TiltaRange.centerX(o) - mx,
                                      TiltaRange.centerY(o) - my, radius)) {
                    return percent;
                }
            }
            return 0.0;
        } catch (Throwable t) {
            // The mod must not crash the game from the work-time calculation, but it
            // must not stay silent either: exactly such an empty catch hid an NPE and
            // pretended the building simply sped nothing up.
            Tilta.warnOnce("roadCamp.speed", t);
            return 0.0;
        }
    }

    /**
     * Is the tile within the radius of at least one built camp? (TILTA-PATCH-25)
     *
     * Center and shape come from TiltaRange, i.e. exactly the ones drawn as a circle
     * on selection. The player must see the zone where the priority applies.
     */
    public static boolean covers(int tileX, int tileY) {
        try {
            ObjectModule objects = (ObjectModule) StateBase.getModule(ModuleBase.ModuleType.OBJECT);
            if (objects == null) {
                return false;
            }
            ArrayList<ObjectBase> camps = objects.getTiltaRoadCamps();
            if (camps == null || camps.isEmpty()) {
                return false;
            }
            int radius = Tilta.roadCampRadius();
            for (int i = 0; i < camps.size(); i++) {
                ObjectBase o = camps.get(i);
                if (o == null || o.isPaused()) {
                    continue;
                }
                if (TiltaRange.inside(TiltaRange.centerX(o) - tileX,
                                      TiltaRange.centerY(o) - tileY, radius)) {
                    return true;
                }
            }
            return false;
        } catch (Throwable t) {
            Tilta.warnOnce("roadCamp.covers", t);
            return false;
        }
    }

    /**
     * Tiles within a camp's radius go first, the rest after them (TILTA-PATCH-25).
     *
     * WHY THIS WAY AND NOT "RAISE THE PRIORITY"
     *
     * Priority in this engine is a chain of work TYPES: AIAttemptWork enters at
     * AIPatrolVillage and falls down through failBranch, and the order is hardwired
     * into the AI classes themselves. Moving laying above repair is impossible without
     * rewriting the chain.
     *
     * But the CHOICE of a tile within a type is a sort by proximity
     * (OrderedPair.sortPairsDistance), and that can be honestly interfered with: we
     * stably move tiles covered by a camp to the front, the order within each group
     * (i.e. "nearest first") is preserved. Nothing outside starves: as soon as there
     * is no work within the radius, the rest are taken.
     *
     * The list is modified in place: both callers own their copy: AIRoadWork builds a
     * new ArrayList from keySet, AIRepairRoadWork its own damagedRoads. We do not touch
     * the module's live list.
     */
    public static void preferCamp(ArrayList<OrderedPair> list) {
        try {
            if (list == null || list.size() < 2) {
                return;
            }
            ArrayList<OrderedPair> inside = new ArrayList<OrderedPair>();
            ArrayList<OrderedPair> outside = new ArrayList<OrderedPair>();
            for (int i = 0; i < list.size(); i++) {
                OrderedPair o = list.get(i);
                if (o != null && covers(o.getX(), o.getY())) {
                    inside.add(o);
                } else {
                    outside.add(o);
                }
            }
            if (inside.isEmpty() || outside.isEmpty()) {
                return; // nothing to reorder, skip the extra work
            }
            list.clear();
            list.addAll(inside);
            list.addAll(outside);
        } catch (Throwable t) {
            Tilta.warnOnce("roadCamp.preferCamp", t);
        }
    }

    /**
     * Only tiles covered by a camp, or an empty list (TILTA-PATCH-25).
     *
     * For material delivery reordering is pointless: there the target is chosen by
     * pathFinder.searchFor over the whole list, not by the first element. So the list
     * is NARROWED, and the caller must fall back to the full one if no path was found
     * in the narrowed one; otherwise an unreachable tile within the radius would block
     * delivery altogether.
     */
    public static ArrayList<OrderedPair> campOnly(ArrayList<OrderedPair> list) {
        ArrayList<OrderedPair> out = new ArrayList<OrderedPair>();
        try {
            if (list == null) {
                return out;
            }
            for (int i = 0; i < list.size(); i++) {
                OrderedPair o = list.get(i);
                if (o != null && covers(o.getX(), o.getY())) {
                    out.add(o);
                }
            }
        } catch (Throwable t) {
            Tilta.warnOnce("roadCamp.campOnly", t);
            out.clear();
        }
        return out;
    }

    /** Is this a Road Camp? The list in ObjectModule is collected by this check. */
    public static boolean isRoadCamp(MapTilesLoader.TileSet t) {
        return t == MapTilesLoader.TileSet.ROAD_CAMP;
    }

    /**
     * Line for the selected camp's panel, or null.
     *
     * The village efficiency panel reads the vanilla flags field, which we
     * deliberately do not set, so we have to report the speed-up ourselves; otherwise
     * the building would look as if it did nothing.
     */
    public static String panelLine(ObjectBase camp) {
        try {
            if (camp == null || camp.getObjectFlags() == null) {
                return null;
            }
            if (!isRoadCamp(camp.getObjectFlags().getBaseType())) {
                return null;
            }
            int percent = (int) Math.round(Tilta.roadCampSpeedPercent());
            return "$GRE1Roads: $RED0+" + percent + "%  r" + Tilta.roadCampRadius();
        } catch (Throwable t) {
            Tilta.warnOnce("roadCamp.panelLine", t);
            return null;
        }
    }
}
