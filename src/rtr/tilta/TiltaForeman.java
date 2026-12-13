package rtr.tilta;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;

import rtr.ModuleBase;
import rtr.map.MapTilesLoader;
import rtr.mobs.MobBase;
import rtr.mobs.jobs.MobJobBase;
import rtr.objects.ObjectBase;
import rtr.objects.ObjectModule;
import rtr.resources.ResourceModule;
import rtr.states.StateBase;
import rtr.utilities.Assignment;

/**
 * Foreman's Post: builders stop rushing to a site as a crowd (TILTA-PATCH-29).
 *
 * WHAT IS BROKEN IN VANILLA
 *
 * One builder hit takes ONE delivered resource unit from the site
 * (ObjectBase.build: +1 progress, the resource is removed). So a site holding two
 * resources has exactly two hits of work. But AIBuildWork.workerCountTooHigh compares
 * resources only against those ALREADY STANDING at the site:
 *
 *     workerCount > 6 || workerCountOnSite > needed || workerCountOnSite > available
 *
 * Builders on the way are not counted: while they walk, "on site" is zero, and every
 * free builder passes the check until there are seven. The first two eat both
 * resources, the other five arrive, see an empty site and turn around. Demolition and
 * repair in the same game do count builders on the way (getTotalValue - workerCount,
 * hitPoints + workerCount*25), so for construction it looks like a simple oversight.
 *
 * WHAT THE FOREMAN'S POST DOES WHILE IT STANDS (no radius, the whole village)
 *
 *  1. Before sending a builder, the post lays out the remaining hits the way they will
 *     play out in the game (allocate): each builder arrives at his own time, by
 *     distance and his own speed, and hits at his own pace, by the vanilla work-time
 *     formula. A newcomer goes only if he gets at least one hit, i.e. the closer ones
 *     cannot finish without him before he arrives. Otherwise he moves on down the
 *     priority list: the vanilla findWorkNewBuilding loop can already do that
 *     (continue block5), it was just never told "taken".
 *     It was not like this at first: in 2.16.0 the rule was "one hit, one builder",
 *     and the player's saves showed three builders running 200 tiles to a wall with
 *     three crystallium, though one who arrived would have put in all three.
 *  2. An already ASSIGNED builder is checked by the same layout: once he no longer
 *     gets a hit, he turns around right away rather than after arriving. One layout
 *     for both "go" and "stay", so two builders do not steal the place from each other.
 *  3. Within one priority group, sites are taken from nearest to farthest rather than
 *     in placement order. Wall groups are left alone: their vanilla "inside/outside
 *     the castle" sorting is intentional.
 *
 * No more builders on a site than the foremanPost.maxBuildersPerSite cap (vanilla: 7).
 */
public final class TiltaForeman {

    /** Ticks between "is there still enough for me?" checks of a walking builder. */
    static final int TURN_BACK_PERIOD = 30;

    private static int tick = 0;

    private TiltaForeman() {
    }

    // ------------------------------------------------------------------ building

    public static boolean isForemanPost(MapTilesLoader.TileSet t) {
        return t == MapTilesLoader.TileSet.FOREMAN_POST;
    }

    /** There is at least one finished, unpaused Foreman's Post. */
    public static boolean active() {
        try {
            ObjectModule objects = (ObjectModule) StateBase.getModule(ModuleBase.ModuleType.OBJECT);
            if (objects == null) {
                return false;
            }
            ArrayList<ObjectBase> posts = objects.getTiltaForemanPosts();
            for (int i = 0; i < posts.size(); i++) {
                ObjectBase o = posts.get(i);
                if (o != null && !o.isPaused() && !o.isDestroyed()) {
                    return true;
                }
            }
            return false;
        } catch (Throwable t) {
            Tilta.warnOnce("foreman.active", t);
            return false;
        }
    }

    /** Called from ObjectModule.update once per tick: the clock for the rare turn-back check. */
    public static void onTick() {
        tick++;
    }

    // ------------------------------------------------------------------ numbers

    /**
     * How many builders it makes sense to keep on a site at once.
     * A pure function, exercised by the self-test.
     *
     * @param freeResources free (unreserved) resources on the site that this
     *                      builder can build with
     * @param neededLeft    how many units are still missing until completion
     * @param cap           cap from the config
     */
    public static int slots(int freeResources, int neededLeft, int cap) {
        int s = Math.min(freeResources, neededLeft);
        if (s > cap) {
            s = cap;
        }
        return s < 0 ? 0 : s;
    }

    /**
     * How many hits each builder gets if the work goes as in the game.
     * A pure function, exercised by the self-test (2.16.1).
     *
     * Each builder arrives at the site at his own time eta[i] (0: already there)
     * and then puts in one hit every hit[i] ticks. Hits are handed out greedily: the
     * next one goes to whoever would finish it first. Ties go to the closer one, then
     * by mob ID, so the same layout always gives the same answer.
     *
     * Zero hits for a builder means the site will be finished without him: the others
     * will be done before he arrives. That is exactly what the "one hit, one builder"
     * rule in 2.16.0 did not see: it sent three builders 200 tiles to a wall with three
     * crystallium, though one who arrived would have put in all three.
     */
    public static int[] allocate(long[] eta, long[] hit, int[] id, int hits) {
        int n = eta.length;
        int[] out = new int[n];
        if (n == 0 || hits <= 0) {
            return out;
        }
        long[] next = new long[n];
        for (int i = 0; i < n; i++) {
            next[i] = Math.max(0L, eta[i]);
        }
        for (int h = 0; h < hits; h++) {
            int best = -1;
            long bestDone = Long.MAX_VALUE;
            for (int i = 0; i < n; i++) {
                long done = next[i] + Math.max(1L, hit[i]);
                if (best < 0 || done < bestDone
                        || (done == bestDone && (eta[i] < eta[best]
                            || (eta[i] == eta[best] && id[i] < id[best])))) {
                    best = i;
                    bestDone = done;
                }
            }
            out[best]++;
            next[best] = bestDone;
        }
        return out;
    }

    // ------------------------------------------------------------------ AIBuildWork hooks

    /**
     * Replacement for vanilla workerCountTooHigh while a Foreman's Post stands.
     *
     * A new builder goes only if the allocate() layout gives him at least one hit,
     * i.e. he makes it before the assigned ones finish without him, and there are
     * fewer assigned than the cap. An already assigned one (continueBuildWork after a
     * hit) stays if he still gets a hit and is within the cap by proximity. The same
     * layout for "go" and "stay", so two builders do not steal the place from each
     * other.
     */
    public static boolean tooManyBuilders(MobBase me, ObjectBase o, ArrayList<MobBase> builders) {
        try {
            return !keeps(me, o, builders);
        } catch (Throwable t) {
            Tilta.warnOnce("foreman.tooMany", t);
            return false;
        }
    }

    /**
     * Whether a walking builder should turn around: the same layout as at assignment.
     * Called from pathfindToBuilding on every tick of the path, but computes once per
     * TURN_BACK_PERIOD ticks.
     */
    public static boolean shouldTurnBack(MobBase me, ObjectBase o, ArrayList<MobBase> builders) {
        try {
            if (o == null || !active()) {
                return false;
            }
            if (((tick + me.getID()) % TURN_BACK_PERIOD) != 0) {
                return false;
            }
            return !keeps(me, o, builders);
        } catch (Throwable t) {
            Tilta.warnOnce("foreman.turnBack", t);
            return false;
        }
    }

    /** Whether the builder gets at least one hit on this site, and is within the cap. */
    private static boolean keeps(MobBase me, ObjectBase o, ArrayList<MobBase> builders) {
        int hits = workHits(me, o);
        if (hits <= 0) {
            return false;
        }
        ArrayList<MobBase> crew = new ArrayList<MobBase>();
        for (int i = 0; i < builders.size(); i++) {
            MobBase m = builders.get(i);
            if (m != me && isAssignedTo(m, o)) {
                crew.add(m);
            }
        }
        int cap = Tilta.foremanMaxBuildersPerSite();
        boolean assignedHere = isAssignedTo(me, o);
        if (!assignedHere && crew.size() >= cap) {
            return false;
        }
        int n = crew.size() + 1;
        long[] eta = new long[n];
        long[] hit = new long[n];
        int[] id = new int[n];
        long sum = 0;
        int known = 0;
        for (int i = 0; i < crew.size(); i++) {
            MobBase m = crew.get(i);
            eta[i] = eta(m, o);
            hit[i] = hitTicks(m, -1);
            id[i] = m.getID();
            if (hit[i] > 0) {
                sum += hit[i];
                known++;
            }
        }
        long fallback = known > 0 ? sum / known : FALLBACK_HIT_TICKS;
        for (int i = 0; i < crew.size(); i++) {
            if (hit[i] <= 0) {
                hit[i] = fallback;
            }
        }
        int mine = n - 1;
        eta[mine] = eta(me, o);
        hit[mine] = assignedHere ? hitTicks(me, fallback) : fallback;
        id[mine] = me.getID();
        int[] got = allocate(eta, hit, id, hits);
        if (got[mine] <= 0) {
            return false;
        }
        if (assignedHere) {
            // within the cap by proximity: the nearest cap builders stay
            int ahead = 0;
            for (int i = 0; i < crew.size(); i++) {
                if (eta[i] < eta[mine] || (eta[i] == eta[mine] && id[i] < id[mine])) {
                    ahead++;
                }
            }
            return ahead < cap;
        }
        return true;
    }

    /**
     * Sites within each priority group, from nearest to farthest.
     *
     * The common priority list (ObjectModule.objectMasterBuildingPriorityList) is
     * groups by building type, concatenated in the player's priority order; within
     * a group the order is placement order. A group here is a run of consecutive
     * buildings of one type. The sort is stable, the order between groups does not
     * change. Walls are skipped: they have the vanilla sort from the castle.
     */
    public static void nearestWithinGroups(ArrayList<ObjectBase> list, final MobBase me) {
        try {
            // Completely random focus: the nearest site must not win, the shuffled order stands
            if (list == null || list.size() < 2 || me == null || !active()
                    || TiltaFocus.mode() == TiltaFocus.Mode.RANDOM) {
                return;
            }
            final int mx = me.getTileX();
            final int my = me.getTileY();
            Comparator<ObjectBase> byDistance = new Comparator<ObjectBase>() {
                @Override
                public int compare(ObjectBase a, ObjectBase b) {
                    return distanceSq(a, mx, my) - distanceSq(b, mx, my);
                }
            };
            int start = 0;
            while (start < list.size()) {
                MapTilesLoader.TileSet type = list.get(start).getObjectFlags().getBaseType();
                int end = start + 1;
                while (end < list.size() && list.get(end).getObjectFlags().getBaseType() == type) {
                    end++;
                }
                if (end - start > 1 && type.getTileSetTemplate().getType() != MapTilesLoader.TileSetType.WALL) {
                    Collections.sort(list.subList(start, end), byDistance);
                }
                start = end;
            }
        } catch (Throwable t) {
            Tilta.warnOnce("foreman.nearest", t);
        }
    }

    // ------------------------------------------------------------------ internals

    private static boolean isAssignedTo(MobBase m, ObjectBase o) {
        Assignment a = m.getAssignment();
        return a != null && a.getPrimaryObject() == o
                && a.getAssignmentType() == Assignment.AssignmentType.BUILDING;
    }

    /**
     * Hits on the site for THIS builder: free resources of his profession, but no
     * more than what is left to build. The cap is NOT applied here: it is about
     * people, not hits; with 20 resources and a cap of 7 there are still 20 hits of work.
     */
    private static int workHits(MobBase me, ObjectBase o) {
        if (o.isPaused() || !o.getObjectFlags().canBuildingBeBuilt()) {
            return 0;
        }
        MobJobBase.MobJobType jobType = me.getMobJobType();
        if (jobType == null || jobType == MobJobBase.MobJobType.NONE) {
            return 0;
        }
        MobJobBase job = jobType.getJob();
        int free = 0;
        ResourceModule.ResourceType[] types = ResourceModule.ResourceType.values();
        for (int i = 0; i < types.length; i++) {
            ResourceModule.ResourceType type = types[i];
            if (!job.canWorkerBuild(type) || !o.getObjectFlags().canBuildingBeBuilt(type)) {
                continue;
            }
            int missing = o.getObjectFlags().getResourceValueBaseCount(type) - o.getResourceValueCount(type);
            if (missing <= 0) {
                continue;
            }
            free += Math.min(missing, o.getAvailableResourceCount(type, false));
        }
        int neededLeft = o.getObjectFlags().getTotalValueBase() - o.getTotalValue();
        return slots(free, neededLeft, Integer.MAX_VALUE);
    }

    /** Ticks of repositioning between hits: continueBuildWork leads to a new cell at the site. */
    static final long REPOSITION_TICKS = 30L;

    /** A hit when there is no one to measure: builder's buildingSpeedBase 300 minus a typical 30%. */
    static final long FALLBACK_HIT_TICKS = 240L;

    /**
     * How many times longer the real path is than a straight line: roads, walls,
     * detours. Chosen with a margin towards "don't go": a wasted trip costs more than a missed hit.
     */
    static final double PATH_FACTOR = 1.3;

    /** Ticks to the site: distance in tiles * 16 pixels / mob speed per tick. */
    private static long eta(MobBase m, ObjectBase o) {
        int d = siteDistance(m, o);
        if (d == 0) {
            return 0L;
        }
        float v = m.getBaseVelocity();
        if (v < 0.15f) {
            v = 0.15f;       // vanilla speed floor in MobBase
        }
        return Math.round(d * 16.0 / v * PATH_FACTOR);
    }

    /**
     * Ticks per hit of this builder, by the vanilla work-time formula
     * (MobJobModule.getCalculatedWorkTime: profession base, perks, buildings,
     * tool, pregnancy), plus repositioning. The formula reads the mob's assignment
     * type, so it is exact only for a builder already assigned to the site.
     */
    private static long hitTicks(MobBase m, long fallback) {
        try {
            Assignment a = m.getAssignment();
            if (a != null && a.getAssignmentType() == Assignment.AssignmentType.BUILDING) {
                rtr.mobs.jobs.MobJobModule jobs = (rtr.mobs.jobs.MobJobModule)
                        StateBase.getModule(ModuleBase.ModuleType.MOB_JOB);
                if (jobs != null) {
                    return Math.max(1, jobs.getCalculatedWorkTime(m)) + REPOSITION_TICKS;
                }
            }
        } catch (Throwable t) {
            Tilta.warnOnce("foreman.hitTicks", t);
        }
        return fallback;
    }

    /**
     * 0 if the builder stands on the site or right next to it: the same "on site"
     * condition as in vanilla workerCountTooHigh. Otherwise the distance to the center.
     */
    private static int siteDistance(MobBase m, ObjectBase o) {
        int tx = m.getTileX();
        int ty = m.getTileY();
        for (int dx = -1; dx <= 1; dx++) {
            for (int dy = -1; dy <= 1; dy++) {
                if (o.isBuildingAtLocation(tx + dx, ty + dy)) {
                    return 0;
                }
            }
        }
        return 1 + TiltaRange.distance(TiltaRange.centerX(o) - tx, TiltaRange.centerY(o) - ty);
    }

    private static int distanceSq(ObjectBase o, int x, int y) {
        int dx = TiltaRange.centerX(o) - x;
        int dy = TiltaRange.centerY(o) - y;
        return dx * dx + dy * dy;
    }

    /** Line for the selected Foreman's Post panel, or null. */
    public static String panelLine(ObjectBase o) {
        try {
            if (o == null || o.getObjectFlags() == null || !isForemanPost(o.getObjectFlags().getBaseType())) {
                return null;
            }
            if (o.getObjectFlags().getSubType() != ObjectBase.ObjectSubType.BUILT) {
                return "$GRE1Builders: $RED0after it is built";
            }
            if (o.isPaused()) {
                return "$GRE1Builders: $RED0paused - crowding again";
            }
            return "$GRE1Builders: $RED0smart, max " + Tilta.foremanMaxBuildersPerSite() + " per site";
        } catch (Throwable t) {
            Tilta.warnOnce("foreman.panelLine", t);
            return null;
        }
    }
}
