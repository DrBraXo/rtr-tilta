package rtr.tilta;

import java.util.ArrayList;
import java.util.EnumSet;

import rtr.ModuleBase;
import rtr.mobs.MobBase;
import rtr.mobs.MobFactory;
import rtr.mobs.MobModule;
import rtr.objects.towerhead.TowerBase;
import rtr.spawning.SpawnModule;
import rtr.states.StateBase;

/**
 * A tower's "favourite target": a layer ON TOP of the vanilla selection, not a replacement for it.
 *
 * The vanilla algorithm (Tower*.findTargetMob) collects candidates within range,
 * drops those with no line of fire and those already hit by lethal damage in flight,
 * splits the rest into high/regular/low by vulnerability to the missile's damage type
 * and takes the nearest. All of that stays as is.
 *
 * We only add: if the candidates include a mob of the chosen type,
 * shoot the nearest of them; only when there are none does vanilla take over.
 *
 * The list of options comes from SpawnModule.getAllMonsterSpawnTypes(), i.e.
 * from the monsters that can actually spawn, not from all 107 mob types.
 */
public final class TiltaTargeting {

    /** The "no preference" value. Stored in the save as a plain string. */
    public static final String ANY = "ANY";

    private TiltaTargeting() {
    }

    /**
     * Options the button cycles through: ANY, then the monster types.
     * The order is stable, otherwise the button would jump between runs.
     */
    public static ArrayList<String> options() {
        ArrayList<String> out = new ArrayList<String>();
        out.add(ANY);
        try {
            SpawnModule spawn = (SpawnModule) StateBase.getModule(ModuleBase.ModuleType.SPAWN);
            if (spawn != null) {
                ArrayList<MobBase.MobType> types = spawn.getAllMonsterSpawnTypes();
                if (types != null) {
                    for (MobBase.MobType t : types) {
                        String name = t.toString();
                        if (!out.contains(name)) {
                            out.add(name);
                        }
                    }
                }
            }
        } catch (Throwable ignored) {
            // before the modules are initialised the list collapses to ANY, which is acceptable
        }
        return out;
    }

    /** The next option, wrapping around. back = true to go backwards (right click). */
    public static String cycle(String current, boolean back) {
        ArrayList<String> opts = options();
        if (opts.size() <= 1) {
            return ANY;
        }
        int i = opts.indexOf(current == null ? ANY : current);
        if (i < 0) {
            i = 0;
        }
        i = back ? (i - 1 + opts.size()) % opts.size() : (i + 1) % opts.size();
        return opts.get(i);
    }

    /**
     * The nearest candidate of the chosen type, or null, in which case vanilla takes over.
     * The candidate list is NOT mutated: we sort a copy, because the calling code
     * below goes on splitting the original mobList into high/regular/low.
     */
    /**
     * Towers where the favourite target works (2.19.2): exactly those that call pickFavourite.
     * The button, the Target line and the click are gated on this, not on canTargetMob: the
     * recombobulator targets its own golems, Static and Banish can't do a favourite target, and
     * corrupted towers are hostile. verify.py checks that this list matches the pickFavourite calls.
     */
    private static final EnumSet<TowerBase.TowerType> FAVOURITE_TOWERS = EnumSet.of(
            TowerBase.TowerType.BOW,
            TowerBase.TowerType.BALLISTA,
            TowerBase.TowerType.BULLET,
            TowerBase.TowerType.SLING,
            TowerBase.TowerType.SPRAY,
            TowerBase.TowerType.PHANTOM_DART,
            TowerBase.TowerType.ELEMENTAL_BOLT,
            TowerBase.TowerType.GOD_BOW,
            TowerBase.TowerType.WATER_CATAPULT);

    public static boolean usesFavourite(TowerBase.TowerType type) {
        return type != null && FAVOURITE_TOWERS.contains(type);
    }

    /** Whether this tower has a target choice: for the button, the Target line and the click. */
    public static boolean hasFavourite(TowerBase tower) {
        return tower != null && tower.getTowerFlags() != null && usesFavourite(tower.getTowerFlags().getTowerType());
    }

    public static MobBase pickFavourite(ArrayList<MobBase> candidates, String favourite,
                                        int towerX, int towerY, MobModule mob) {
        try {
            if (candidates == null || candidates.isEmpty()) {
                return null;
            }
            if (favourite == null || ANY.equals(favourite)) {
                return null;
            }
            ArrayList<MobBase> matching = new ArrayList<MobBase>();
            for (MobBase m : candidates) {
                if (m != null && m.getMobType() != null && favourite.equals(m.getMobType().toString())) {
                    matching.add(m);
                }
            }
            if (matching.isEmpty()) {
                return null;
            }
            if (mob != null && matching.size() > 1) {
                mob.sortMobsByDistance(towerX, towerY, matching);
            }
            return matching.get(0);
        } catch (Throwable t) {
            Tilta.warnOnce("targeting.pickFavourite", t);
            return null; // the mod has no right to crash the game
        }
    }

    /**
     * A template mob of the chosen type, for drawing the icon in the UI.
     * MobFactory.getMobInstance() returns a shared instance, not a new one,
     * so calling it every frame is safe and allocation-free.
     * The game draws mob icons in the statistics panel the same way.
     */
    public static MobBase iconMob(String favourite) {
        try {
            if (favourite == null || ANY.equals(favourite)) {
                return null;
            }
            return MobFactory.getMobInstance(MobBase.MobType.valueOf(favourite));
        } catch (Throwable t) {
            Tilta.warnOnce("targeting.iconMob", t);
            return null; // a type from the save may be gone in another game version
        }
    }

    /**
     * Label for the UI. ASCII only: the game font is a pixel font.
     * ZOMBIE_CATJEET_CHILD -> "Zombie Catjeet Child"
     */
    public static String label(String favourite) {
        if (favourite == null || ANY.equals(favourite)) {
            return "Any";
        }
        StringBuilder sb = new StringBuilder();
        boolean upper = true;
        for (int i = 0; i < favourite.length(); i++) {
            char c = favourite.charAt(i);
            if (c == '_') {
                sb.append(' ');
                upper = true;
            } else if (upper) {
                sb.append(Character.toUpperCase(c));
                upper = false;
            } else {
                sb.append(Character.toLowerCase(c));
            }
        }
        return sb.toString();
    }

    /**
     * Target list for a tower (TILTA-PATCH-20).
     *
     * The single point through which a tower now gets its candidates. In
     * vanilla the expression
     *   mob.getMobsNearby(towerX, towerY, towerFlags.getDistance(), targetGroups)
     * is repeated 37 times across 18 tower classes, both in target search and in target
     * verification. Both of the player's requests touch exactly this, hence a single hook.
     *
     * What happens here.
     *
     * 1. RANGE GROWS UNDER A BEACON. auraRangeFor gives a multiplier only while
     *    a working beacon covers the tower. Importantly, the same expression is
     *    also used in verifyTargetMob: if the radius were widened only in the
     *    search, the tower would pick a far target and drop it right away in the
     *    check, and we would get jitter instead of shooting.
     *
     * 2. A TOWER UNDER A BEACON IS NOT DISTRACTED BY GRABBED MOBS. Vanilla mechanics:
     *    a mob lifted by a spell stays an ordinary target, and towers turn
     *    to it, losing the target they were already shooting at. The isGrabbed flag
     *    lives on the mob itself, so the filter is honest and does not guess the player's intent.
     *
     * The list from getMobsNearby is a fresh ArrayList on every call (MobModule
     * builds it anew), so removing from it is safe: we don't spoil anyone
     * else's list.
     */
    public static java.util.ArrayList<MobBase> towerCandidates(
            rtr.objects.ObjectBase tower,
            rtr.mobs.MobModule mobModule,
            int towerX, int towerY,
            rtr.objects.towerhead.towerheadflags.TowerHeadFlags flags) {
        int distance = flags.getDistance();
        boolean buffed = false;
        try {
            if (tower != null) {
                float k = Tilta.auraRangeFor(tower.getID());
                buffed = k != 1.0f;
                // 2.17.4: one formula shared with the map circle (shownRange) and the panel
                // line; this used to have its own float rounding.
                distance = auraTowerRange(tower.getID(), distance);
            }
        } catch (Throwable t) {
            Tilta.warnOnce("targeting.towerCandidates.distance", t);
            // the mod has no right to crash the game from target search
        }
        java.util.ArrayList<MobBase> list =
                mobModule.getMobsNearby(towerX, towerY, distance, flags.getTargetMobGroups());
        if (!buffed || !Tilta.auraIgnoresGrabbed()) {
            return list;
        }
        try {
            for (int i = list.size() - 1; i >= 0; i--) {
                MobBase m = list.get(i);
                if (m != null && m.isGrabbed()) {
                    list.remove(i);
                }
            }
        } catch (Throwable t) {
            Tilta.warnOnce("targeting.towerCandidates.filter", t);
            // the filter is not required for correct shooting
        }
        return list;
    }

    /**
     * The radius at which the tower ACTUALLY searches for a target, for the map circles (2.17.4).
     *
     * The player: "next to a support beacon, the bullet tower's range circle on selection
     * is smaller than the real one". It was so: the Overlay and the tower coverage map drew
     * the nominal getDistance(), while under a beacon the target search used the radius
     * multiplied by the aura (towerCandidates). The panel line "Beacon: 10 -> 12" told
     * the truth, the circle did not.
     *
     * This is exactly the same formula as in the mechanics:
     *   - towers that search through towerCandidates: auraTowerRange;
     *   - the reclaimer and Soul Anchor search with their own code via Tilta.auraScaledRadius
     *     with the same scaleUp, and their base getDistance is their nominal radius;
     *   - vanilla Attract and Motivator search bypassing towerCandidates, the aura does not
     *     widen their radius, so we show the nominal one.
     */
    public static int shownRange(rtr.objects.ObjectBase o) {
        try {
            if (o == null || o.getTower() == null || o.getTower().getTowerFlags() == null) {
                return 0;
            }
            int base = o.getTower().getTowerFlags().getDistance();
            if (!auraRangeApplies(o.getTower())) {
                return base;
            }
            return auraTowerRange(o.getID(), base);
        } catch (Throwable t) {
            Tilta.warnOnce("targeting.shownRange", t);
            try {
                return o.getTower().getTowerFlags().getDistance();
            } catch (Throwable ignored) {
                return 0; // no circle, but no crash either
            }
        }
    }

    /** Radius under a beacon aura: one formula for target search, the circle and the panel. */
    public static int auraTowerRange(int objectId, int base) {
        float k = Tilta.auraRangeFor(objectId);
        return k > 1.0f ? Tilta.scaleUp(base, k) : base;
    }

    /** Whether the aura widens this tower's target search radius. */
    public static boolean auraRangeApplies(rtr.objects.towerhead.TowerBase t) {
        return t != null
                && !(t instanceof rtr.objects.towerhead.TowerAttract)
                && !(t instanceof rtr.objects.towerhead.TowerMotivator);
    }

    /**
     * The beacon aura line for the tower panel, or null if the tower is not under an aura.
     *
     * Shows exactly what the aura really changes, in the "before -> after" form,
     * because that is what the player asked for: to see two numbers, the own radius
     * and the boosted one. The percentages next to the numbers don't duplicate them, they answer
     * the second question, "by how much", without making you do mental math.
     */
    public static String auraLine(rtr.objects.ObjectBase tower) {
        try {
            if (tower == null || tower.getTower() == null) {
                return null;
            }
            if (!Tilta.isBuffed(tower.getID())) {
                return null;
            }
            rtr.objects.towerhead.towerheadflags.TowerHeadFlags f = tower.getTower().getTowerFlags();
            if (f == null) {
                return null;
            }
            int base = f.getDistance();
            StringBuilder sb = new StringBuilder();
            if (auraRangeApplies(tower.getTower())) {
                sb.append("$BLU1Beacon: $RED0").append(base).append(" -> ").append(auraTowerRange(tower.getID(), base));
            } else {
                // 2.17.4: vanilla Attract and Motivator search for targets with their own code,
                // bypassing towerCandidates; the beacon does not grow their radius, and "10 -> 12"
                // would be a lie.
                sb.append("$BLU1Beacon: $RED0range ").append(base);
            }
            // Damage is shown only for those that have it. The reclaimer and the anchor
            // have no missile, and a "dmg x1.25" line would be a promise the aura
            // does not keep: the damage multiplier is applied in MissileBase.
            if (f.getMissileType() != null) {
                sb.append("  dmg ").append(Tilta.displayMultiplier(Tilta.auraDamageFor(tower.getID())));
            }
            sb.append("  spd ").append(Tilta.displayMultiplier(Tilta.auraSpeedFor(tower.getID())));
            return sb.toString();
        } catch (Throwable t) {
            Tilta.warnOnce("targeting.auraLine", t);
            return null;
        }
    }

    /**
     * Radius and pace for a tower that does not shoot (TILTA-PATCH-23).
     *
     * The player: "the reclaimer has an empty description when selected" and "the speed and
     * radius numbers should be shown, as we did for vanilla towers".
     *
     * The cause of the emptiness was in the panel: ALL of our block (target priority, the aura
     * line) sat inside
     *
     *     if (selectedObject.getTower().getTowerFlags().canTargetMob())
     *
     * while the reclaimer, the anchor and the beacon have canTargetMob = false: they choose their
     * targets with their own code and don't need the vanilla search. So for three of our four
     * towers the panel showed nothing.
     *
     * The numbers come from THE SAME calls as the mechanics, aura included: showing the
     * nominal value where the boosted one is in effect would be a lie.
     */
    public static String utilityLine(rtr.objects.ObjectBase o) {
        try {
            if (o == null || o.getTower() == null || o.getObjectFlags() == null) {
                return null;
            }
            rtr.objects.towerhead.towerheadflags.TowerHeadFlags f = o.getTower().getTowerFlags();
            if (f == null || f.canTargetMob()) {
                return null; // shooting towers already show these numbers above
            }
            int id = o.getID();
            int radius = Tilta.auraScaledRadius(id, f.getDistance());
            int period = Tilta.auraScaledDelay(id, f.getFullReloadRate());
            String what = "Cycle";
            if (f.getTowerType() == rtr.objects.towerhead.TowerBase.TowerType.SUPPORT_BEACON) {
                what = "Scan";
            }
            return "$GRE1" + what + ": $RED0" + period + "t   $GRE1Range: $RED0" + radius;
        } catch (Throwable t) {
            Tilta.warnOnce("targeting.utilityLine", t);
            return null;
        }
    }

    /**
     * A tower's head flags from the building's flags (TILTA-PATCH-21).
     *
     * Needed when the tower object does not exist yet, during construction. Taken from the same
     * factory and by the same two keys that TowerBase itself uses in its
     * constructor, so the number is exactly the one the tower will show
     * once it is built.
     */
    public static rtr.objects.towerhead.towerheadflags.TowerHeadFlags headFlagsFor(
            rtr.objects.ObjectBase o) {
        try {
            rtr.objects.objectflags.ObjectFlags f = o.getObjectFlags();
            if (f == null || f.getTowerType() == null) {
                return null;
            }
            // The head flag factory lives in ObjectModule, not in the object:
            // TowerBase gets it through this.object, i.e. through the module.
            rtr.objects.ObjectModule objects =
                    (rtr.objects.ObjectModule) rtr.states.StateBase.getModule(rtr.ModuleBase.ModuleType.OBJECT);
            if (objects == null) {
                return null;
            }
            return objects.getTowerHeadFlagFactory().getTowerFlags(f.getTowerType(), f.getTowerUpgradeStage());
        } catch (Throwable t) {
            Tilta.warnOnce("targeting.headFlagsFor", t);
            return null;
        }
    }
}
