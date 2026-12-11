package rtr.tilta;

import rtr.mobs.MobBase;

/**
 * Monster health multiplier (TILTA-PATCH-37, 2.17.5).
 *
 * Called from the overridden calculateHitPointsMax() of each monster class
 * (rtr/mobs/monsters, the insertion is made by patch.py). The vanilla recalculation
 * hitPointsMax = strength * 3 fires on spawn, on every level and on any stat change,
 * and the multiplier is applied on top of it every time.
 *
 * Only for the MONSTER group: a charmed monster (CHARMED_MONSTER) fights for the
 * player, and on the next recalculation honestly returns to the vanilla pool.
 */
public final class TiltaMonsters {

    private TiltaMonsters() {
    }

    public static int hitPointsMax(MobBase m, int vanillaMax) {
        try {
            if (m == null || m.getMobGroup() != MobBase.MobGroup.MONSTER) {
                return vanillaMax;
            }
            return scale(vanillaMax, Tilta.monsterHealth());
        } catch (Throwable t) {
            Tilta.warnOnce("monsters.hitPointsMax", t);
            return vanillaMax;
        }
    }

    /** A pure function for the self-test: never below 1, exactly vanilla at 1.0. */
    public static int scale(int vanillaMax, float k) {
        if (vanillaMax <= 0) {
            return vanillaMax;
        }
        return Tilta.scaleUp(vanillaMax, k);
    }
}
