package rtr.tilta;

import java.util.HashMap;
import java.util.Iterator;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.IntPredicate;

import rtr.mobs.MobBase;

/**
 * Water Catapult statuses (2.19.0): registries by mobID, duration in game ticks.
 *
 * "Soaked": a fire elemental does not regenerate (FireElemental.updateStatistics,
 * TILTA-PATCH-42). "Iced": FireElemental, Specter, SpecterChild and Drone move slower
 * (calculatedCurrentVelocity): they have no allowThermal, and the vanilla cold from
 * ICE damage does not affect them.
 *
 * No stacking: a repeated hit overwrites the duration. The clock is Tilta.gameTick:
 * it stops on pause and runs faster with game speed-up. Not written to the save: a
 * status lives for tens of seconds. Every SWEEP_TICKS the registry is cleared of
 * expired entries and of dead and vanished mobs.
 */
public final class TiltaStatus {

    /** Vanilla lower bound of mob speed (MobBase.calculatedCurrentVelocity). */
    public static final float MIN_VELOCITY = 0.15f;
    public static final long SWEEP_TICKS = 600L;

    private static final Timers SOAK = new Timers();
    private static final Timers CHILL = new Timers();
    private static long nextSweepAt = Long.MIN_VALUE;

    private TiltaStatus() {
    }

    /** From any catapult hit; affects only the fire elemental. */
    public static void soak(MobBase mob) {
        try {
            if (mob == null || mob.isDead() || mob.getMobType() != MobBase.MobType.FIRE_ELEMENTAL) {
                return;
            }
            long now = Tilta.gameTick();
            sweepIfDue(now);
            SOAK.refresh(mob.getID(), now, Tilta.catapultSoakTicks());
        } catch (Throwable t) {
            Tilta.warnOnce("status.soak", t);
        }
    }

    /** From the ice core; affects only the four classes without allowThermal. */
    public static void chill(MobBase mob) {
        try {
            if (mob == null || mob.isDead() || !isChillable(mob.getMobType())) {
                return;
            }
            long now = Tilta.gameTick();
            sweepIfDue(now);
            CHILL.refresh(mob.getID(), now, Tilta.catapultChillTicks());
        } catch (Throwable t) {
            Tilta.warnOnce("status.chill", t);
        }
    }

    public static boolean isSoaked(MobBase mob) {
        return mob != null && !SOAK.isEmpty() && active(SOAK, mob, Tilta.catapultSoakTicks(), "status.isSoaked");
    }

    public static boolean isChilled(MobBase mob) {
        return mob != null && !CHILL.isEmpty() && active(CHILL, mob, Tilta.catapultChillTicks(), "status.isChilled");
    }

    /** Speed after the vanilla calculation: for an iced mob, the multiplier and the vanilla 0.15 floor. */
    public static float chilledVelocity(MobBase mob, float velocity) {
        try {
            return isChilled(mob) ? chilledVelocity(velocity, Tilta.catapultChillMultiplier()) : velocity;
        } catch (Throwable t) {
            Tilta.warnOnce("status.chilledVelocity", t);
            return velocity;
        }
    }

    // ------------------------------------------------------------------ pure functions for the self-test

    public static float chilledVelocity(float velocity, float multiplier) {
        float v = velocity * multiplier;
        return v < MIN_VELOCITY ? MIN_VELOCITY : v;
    }

    /**
     * An entry is alive if its end is ahead, but no farther than ttl. An end farther
     * than ttl means time went backwards: a save load or a rewind, and the entry is
     * from another session, where the same mobID belongs to a different mob.
     */
    public static boolean alive(long until, long now, long ttl) {
        return until > now && until - now <= ttl;
    }

    /** Registry "mobID -> end tick". Time is passed explicitly, so the self-test checks it. */
    public static final class Timers {

        private final ConcurrentHashMap<Integer, Long> until = new ConcurrentHashMap<Integer, Long>();

        /**
         * No stacking: a repeated hit overwrites the duration rather than adding to it.
         * 0 ticks turns the status off.
         */
        public void refresh(int id, long now, long ttl) {
            Integer key = Integer.valueOf(id);
            if (ttl <= 0L) {
                this.until.remove(key);
                return;
            }
            this.until.put(key, Long.valueOf(now + ttl));
        }

        public boolean active(int id, long now, long ttl) {
            Integer key = Integer.valueOf(id);
            Long end = this.until.get(key);
            if (end == null) {
                return false;
            }
            if (alive(end.longValue(), now, ttl)) {
                return true;
            }
            this.until.remove(key, end);
            return false;
        }

        /** Removes expired entries and mobs that exists does not recognize (null: durations only). */
        public int sweep(long now, long ttl, IntPredicate exists) {
            int removed = 0;
            Iterator<Map.Entry<Integer, Long>> it = this.until.entrySet().iterator();
            while (it.hasNext()) {
                Map.Entry<Integer, Long> e = it.next();
                if (!alive(e.getValue().longValue(), now, ttl)
                        || exists != null && !exists.test(e.getKey().intValue())) {
                    it.remove();
                    removed++;
                }
            }
            return removed;
        }

        public int size() {
            return this.until.size();
        }

        public boolean isEmpty() {
            return this.until.isEmpty();
        }
    }

    // ------------------------------------------------------------------ internals

    private static boolean isChillable(MobBase.MobType type) {
        return type == MobBase.MobType.FIRE_ELEMENTAL || type == MobBase.MobType.SPECTER
                || type == MobBase.MobType.SPECTER_CHILD || type == MobBase.MobType.DRONE;
    }

    private static boolean active(Timers timers, MobBase mob, int ttl, String where) {
        try {
            long now = Tilta.gameTick();
            sweepIfDue(now);
            return timers.active(mob.getID(), now, ttl);
        } catch (Throwable t) {
            Tilta.warnOnce(where, t);
            return false;
        }
    }

    private static void sweepIfDue(long now) {
        // time went backwards (a save load or a rewind): sweep right away without waiting
        if (now < nextSweepAt && nextSweepAt - now <= SWEEP_TICKS) {
            return;
        }
        nextSweepAt = now + SWEEP_TICKS;
        IntPredicate exists = liveMobs();
        SOAK.sweep(now, Tilta.catapultSoakTicks(), exists);
        CHILL.sweep(now, Tilta.catapultChillTicks(), exists);
    }

    private static IntPredicate liveMobs() {
        rtr.mobs.MobModule module = (rtr.mobs.MobModule) rtr.states.StateBase.getModule(rtr.ModuleBase.ModuleType.MOB);
        if (module == null) {
            return null;
        }
        final HashMap<Integer, MobBase> byId = module.getMobHashMap();
        return new IntPredicate() {
            @Override
            public boolean test(int id) {
                MobBase m = byId.get(Integer.valueOf(id));
                return m != null && !m.isDead();
            }
        };
    }
}
