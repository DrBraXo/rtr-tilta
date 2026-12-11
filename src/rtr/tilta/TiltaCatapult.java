package rtr.tilta;

import java.util.HashMap;

/**
 * Water Catapult (2.19.0): projectile and tower arithmetic with no dependencies on
 * the game: stage damage, splash zones, flight arc, charging from buckets and rain,
 * "into the thick of it" aiming, the panel line. TiltaSelfTest checks it.
 *
 * Damage is the effective budget from the 2.19.0 spec: no monster resists water, so
 * the nominal value is below the bow, with a ±20% spread like Bow BASE. The mod's
 * multipliers (tower.damage, beacon aura, catapult.damage) go on top with one scaleUp
 * in MissileBase.applyTiltaTowerDamage.
 */
public final class TiltaCatapult {

    /** BASE: water. */
    public static final int WATER_MIN = 17;
    public static final int WATER_MAX = 25;
    /** UPGRADE_1: water. */
    public static final int HEAVY_MIN = 20;
    public static final int HEAVY_MAX = 30;
    /** UPGRADE_2: water; ICE also shoots it when out of essence. */
    public static final int REINFORCED_MIN = 22;
    public static final int REINFORCED_MAX = 33;
    /** ICE: ice on the core, a quarter of the roll on the ring. */
    public static final int ICE_MIN = 33;
    public static final int ICE_MAX = 50;

    /** Core: getMobsNearby(tile, 2), a 3x3 square. */
    public static final int CORE_DISTANCE = 2;
    /** Ice ring: getMobsNearby(tile, 3) minus the core, 5x5 without 3x3. */
    public static final int RING_DISTANCE = 3;
    /** Ring share: the vanilla splash share of the EB bolt and the explosive ball. */
    public static final int RING_DIVISOR = 4;
    /** Ball speed, px per tick: the EB bolt's per-axis speed limit. */
    public static final float SPEED = 3.0f;
    /** Flight time in projectile ticks: the ball flies no longer and falls where it is. */
    public static final int DECAY_TICKS = 300;
    /**
     * Bucket uses per shot: a full bucket (40 uses) gives 10 shots, exactly one
     * barrel, like a bundle of balls for the sling.
     */
    public static final int MOVES_PER_SHOT = 4;
    /** Dead zone, tiles: monsters closer than this (getMobsNearby metric) are not picked. */
    public static final int DEAD_ZONE = 3;
    /** Stage index from which the tower charges itself in rain: UPGRADE_1. */
    public static final int RAIN_FROM_STAGE = 1;

    private static final int TILE_PIXELS = 16;
    /** Last map tile: the same clamp as in MissileBase.tileUpdate. */
    private static final int LAST_TILE = 255;
    /** Tile key stride: larger than any y offset, so keys of neighboring columns do not collide. */
    private static final int TILE_KEY_STRIDE = 4096;

    private TiltaCatapult() {
    }

    /** The MobModule.getMobsNearby metric: a mob is inside if (int) sqrt(dx^2 + dy^2) < distance. */
    public static boolean withinSplash(int dx, int dy, int distance) {
        return (int) Math.sqrt((double) (dx * dx + dy * dy)) < distance;
    }

    /** Ice ring: inside RING_DISTANCE, but not in the core. */
    public static boolean inIceRing(int dx, int dy) {
        return withinSplash(dx, dy, RING_DISTANCE) && !withinSplash(dx, dy, CORE_DISTANCE);
    }

    /** Effect ring radius, px: up to the outer edge of the zone's outermost tile row. */
    public static int splashRadiusPixels(int distance) {
        return distance * TILE_PIXELS - TILE_PIXELS / 2;
    }

    public static int clampTile(int tile) {
        if (tile < 0) {
            return 0;
        }
        return tile > LAST_TILE ? LAST_TILE : tile;
    }

    /**
     * Ball height above ground, px: 4H·f(1−f), H = d0 / 4, i.e. a peak of d0 / 4 at
     * mid-path and zero at both ends.
     *
     * f is the fraction of the path: travelled / (travelled + remaining). The target
     * runs, so "d0 minus remaining" would go negative and drop the ball to the ground
     * mid-flight, while this fraction is always in [0, 1]. The arc is only drawn: the
     * hit is computed by update() on the ground.
     */
    public static float arcHeight(float startDistance, float travelled, float remaining) {
        float path = travelled + remaining;
        if (!(startDistance > 0.0f) || !(path > 0.0f)) {
            return 0.0f;
        }
        float f = travelled / path;
        if (f < 0.0f) {
            f = 0.0f;
        } else if (f > 1.0f) {
            f = 1.0f;
        }
        return startDistance * f * (1.0f - f);
    }

    // ------------------------------------------------------------------ charging

    /**
     * How many shots to charge from dirty water: in whole bucket uses of
     * MOVES_PER_SHOT and no more than the barrel. consumeStores would eat the whole
     * bucket, and a partial bucket would turn into a full barrel.
     */
    public static int shotsFromWater(int dirtyWaterUses, int ammoMax) {
        if (dirtyWaterUses <= 0 || ammoMax <= 0) {
            return 0;
        }
        return Math.min(ammoMax, dirtyWaterUses / MOVES_PER_SHOT);
    }

    /** How many bucket uses these shots cost. */
    public static int usesForShots(int shots) {
        return shots <= 0 ? 0 : shots * MOVES_PER_SHOT;
    }

    /** Whether rain charges this stage: from UPGRADE_1 and only a finished tower. */
    public static boolean rainCharges(int stageIndex, boolean built) {
        return built && stageIndex >= RAIN_FROM_STAGE;
    }

    /**
     * Rain counter after a tick, like rainCatchRateTick in vanilla catchRain:
     * it grows while rain charges the tower, otherwise it holds, and the remainder
     * carries over to the next rain.
     */
    public static int rainTicksAfter(int ticks, boolean charging, boolean raining) {
        return charging && raining ? ticks + 1 : ticks;
    }

    /** Whether the rain counter has accumulated a shot. */
    public static boolean rainShotDue(int ticks, int ticksPerShot) {
        return ticks >= ticksPerShot;
    }

    /** Shots from rain: one while the barrel is not full; excess rain is lost, as with a full barrel. */
    public static int rainShots(int ammo, int ammoMax) {
        return ammo < ammoMax ? 1 : 0;
    }

    /**
     * Rain self-charging of one tower: a counter of rain ticks, like rainCatchRateTick
     * in vanilla catchRain. The tower calls tick() on each of its ticks outside pause;
     * the self-test runs this same object without the game.
     */
    public static final class RainCharge {

        private int ticks;

        /** How many shots to put in the barrel on this tick: 0 or 1. */
        public int tick(int stageIndex, boolean built, boolean raining, int ammo, int ammoMax, int ticksPerShot) {
            boolean charging = rainCharges(stageIndex, built);
            this.ticks = rainTicksAfter(this.ticks, charging, raining);
            if (!charging || !raining || !rainShotDue(this.ticks, ticksPerShot)) {
                return 0;
            }
            this.ticks = 0;
            return rainShots(ammo, ammoMax);
        }

        /** Rain ticks accumulated towards the next shot. */
        public int ticks() {
            return this.ticks;
        }
    }

    // ------------------------------------------------------------------ aiming

    /** Monster in the dead zone: closer than DEAD_ZONE tiles by the getMobsNearby metric. */
    public static boolean inDeadZone(int dx, int dy) {
        return withinSplash(dx, dy, DEAD_ZONE);
    }

    /**
     * "Into the thick of it" aiming: index of the candidate with the most crowd monsters
     * in the splash core around it; on a tie, the one closer to the tower, then the one
     * earlier in the list. The crowd is binned by tile once, so it is O(N), not O(N^2).
     * -1 means no candidates.
     */
    public static int densestTarget(int[] candidateX, int[] candidateY, int[] crowdX, int[] crowdY,
                                    int towerX, int towerY) {
        HashMap<Integer, Integer> perTile = new HashMap<Integer, Integer>();
        for (int i = 0; i < crowdX.length; i++) {
            Integer key = tileKey(crowdX[i], crowdY[i]);
            Integer n = perTile.get(key);
            perTile.put(key, n == null ? 1 : n + 1);
        }
        int best = -1;
        int bestCount = -1;
        int bestDistance = Integer.MAX_VALUE;
        for (int i = 0; i < candidateX.length; i++) {
            int count = crowdAround(perTile, candidateX[i], candidateY[i]);
            int dx = candidateX[i] - towerX;
            int dy = candidateY[i] - towerY;
            int distance = dx * dx + dy * dy;
            if (count > bestCount || count == bestCount && distance < bestDistance) {
                best = i;
                bestCount = count;
                bestDistance = distance;
            }
        }
        return best;
    }

    private static int crowdAround(HashMap<Integer, Integer> perTile, int x, int y) {
        int reach = CORE_DISTANCE - 1;
        int count = 0;
        for (int dx = -reach; dx <= reach; dx++) {
            for (int dy = -reach; dy <= reach; dy++) {
                Integer n = withinSplash(dx, dy, CORE_DISTANCE) ? perTile.get(tileKey(x + dx, y + dy)) : null;
                if (n != null) {
                    count += n;
                }
            }
        }
        return count;
    }

    private static int tileKey(int x, int y) {
        return x * TILE_KEY_STRIDE + y;
    }

    // ------------------------------------------------------------------ buckets under lock

    /**
     * Buckets delivered to the catapult are not carried away by anyone (2.19.1) unless
     * the tower is being demolished or is a ruin: otherwise on demolition the buckets
     * would vanish with the building. The decision for a specific building is
     * WaterCatapultFlags.keepsBuckets.
     */
    public static boolean keepsBuckets(boolean dismantling, boolean abandoned) {
        return !dismantling && !abandoned;
    }

    // ------------------------------------------------------------------ panel

    /**
     * Catapult panel line: water stock in shots beyond those loaded, ice stock
     * (iceShots < 0 means ice is free) and rain from stage U1. The tower computes the numbers.
     */
    public static String panelLine(int waterShots, boolean ice, int iceShots, boolean rain, int rainTicksPerShot) {
        StringBuilder sb = new StringBuilder("$GRE1Water: $RED0").append(waterShots).append(" shots");
        if (ice) {
            sb.append("  $GRE1Ice: $RED0").append(iceShots < 0 ? "free" : Integer.toString(iceShots));
        }
        if (rain) {
            sb.append("  $GRE1Rain: $RED0+1/").append(rainTicksPerShot).append('t');
        }
        return sb.toString();
    }
}
