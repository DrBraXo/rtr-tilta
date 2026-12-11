package rtr.tilta;

import java.util.ArrayList;

import rtr.mobs.MobBase;
import rtr.objects.ObjectBase;
import rtr.utilities.Assignment;
import rtr.utilities.OrderedPair;

/**
 * A safety net for the vanilla "attack a building" AI (TILTA-PATCH-34, 2.17.3).
 *
 * WHAT CRASHED
 *
 * The player's log from October 8:
 *
 *     NullPointerException
 *       at AICombatBuildings.getBestRangedCoordinates
 *       at AICombatBuildings.findTarget
 *
 * A shooter attacking a building aims at the assignment's "secondary point"
 * (Assignment.secondaryCoordinates): a visible cell of the building. It is set by
 * getBuildingsInRangeRanged and MobBase.interuptAndAttack. But the vanilla "out of
 * arrows / bow broke" branch in attackBuildingRanged leaves the shooter a target
 * WITHOUT a point and switches him to melee. If he can then shoot again, findTarget
 * takes the target as is and dereferences a point that does not exist. This is
 * vanilla code: the mod did not modify the class, and the crash reproduces in any game
 * with blight where villagers with bows attack blighted buildings (the player's save
 * has 154 of them).
 *
 * WHAT WE DO
 *
 * Exactly what the game itself does in MobBase.interuptAndAttack: the point is a random
 * cell of the target. If there is no target either, the shooter is honestly reset to
 * search for a new one (the calls below return "no position", and vanilla code does a
 * reset). Nothing is written to the log (2.17.6): this is not an error but a caught crash.
 */
public final class TiltaCombat {

    private TiltaCombat() {
    }

    /** true: the aim point exists (or was restored); false: there is no target. */
    public static boolean ensureRangedAim(MobBase m) {
        try {
            if (m == null) {
                return false;
            }
            Assignment a = m.getAssignment();
            if (a == null) {
                return false;
            }
            if (a.getSecondaryCoordinates() != null) {
                return true;
            }
            ObjectBase target = a.getPrimaryObject();
            ArrayList<OrderedPair> cells = target == null ? null : target.getAllCoordinates();
            // 2.17.6: no more log lines, at the player's request. Triggering is not
            // an error but a caught vanilla crash, and in the log it only scared
            // people. It also fired on the fire elemental (shoots by itself, no bow).
            if (cells == null || cells.isEmpty()) {
                return false;
            }
            OrderedPair aim = cells.get((int) (Math.random() * cells.size()));
            if (aim == null) {
                return false;
            }
            a.setSecondaryCoordinates(aim);
            return true;
        } catch (Throwable t) {
            Tilta.warnOnce("combat.aim", t);
            return false;
        }
    }
}
