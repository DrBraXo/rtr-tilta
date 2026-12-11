package rtr.objects.towerhead;

import java.util.ArrayList;

import org.newdawn.slick.SlickException;

import rtr.mobs.MobBase;
import rtr.objects.ObjectBase;
import rtr.save.YMLDataMap;
import rtr.tilta.Tilta;
import rtr.utilities.OrderedPair;
import rtr.utilities.Utilities;

/**
 * Support Beacon: does not shoot; once every SCAN_PERIOD ticks it marks neighboring
 * player towers as being under the aura. The bonuses themselves are applied where
 * a concrete tower instance exists:
 *   - damage -> MissileBase.applyTiltaTowerDamage(), by firingObject;
 *   - pace   -> TowerBase.update(), via extra reload ticks.
 *
 * Balance rests on essence: for every covered tower, beacon.aura.energyPerTower is
 * deducted per cycle. If there is not enough energy, no aura is given this cycle
 * at all; we do not buff partially (otherwise "who gets it" would be random).
 */
public class TowerSupportBeacon extends TowerBase {

    /** Less often than the mark TTL in Tilta (3 s), otherwise the aura will flicker. */
    /** Tick for re-checking the list of covered towers. Public: the head flags
     *  show it as Reload Time, and there must be no second copy of this number. */
    public static final int SCAN_PERIOD = 60;

    private int scanTick = 0;
    /** Ticks since the last aura payment and whether it is paid. */
    private int energyTick = 0;
    private boolean paid = true;

    public TowerSupportBeacon(int x, int y, ObjectBase t) throws SlickException {
        super(x, y, t);
        this.towerFlags = this.object.getTowerHeadFlagFactory()
                .getTowerFlags(TowerBase.TowerType.SUPPORT_BEACON, Tilta.buildingStage(t));
    }

    public TowerSupportBeacon(YMLDataMap dataMap, ObjectBase t) throws SlickException {
        super(dataMap, t);
        // saves before 2.14.2 wrote BASE for any upgrade: trust the building stage
        this.towerFlags = this.object.getTowerHeadFlagFactory()
                .getTowerFlags(TowerBase.TowerType.SUPPORT_BEACON, Tilta.buildingStage(t));
    }

    @Override
    public void update() throws SlickException {
        super.update();
        if (this.tower.isPaused()) {
            this.setPositionFace();
            return;
        }
        if (++this.scanTick < SCAN_PERIOD) {
            return;
        }
        this.scanTick = 0;

        int stage = this.stage();
        ArrayList<Integer> targets = this.collectNeighbourTowers(stage);
        if (targets.isEmpty()) {
            return;
        }

        // The payment is taken not every aura cycle but once per auraEnergyPeriodTicks.
        // That way the aura keeps a short TTL (a tower that leaves the radius loses
        // the bonus within a second), and the cost stops being ruinous: with payment
        // every 60 ticks, ten covered towers cost 44000 essence a day,
        // more than a ballista under continuous fire.
        this.energyTick += SCAN_PERIOD;
        if (this.energyTick >= Tilta.auraEnergyPeriodTicks()) {
            this.energyTick = 0;
            int cost = targets.size() * Tilta.auraEnergyPerTower();
            this.paid = cost <= 0 || this.tower.getEnergy() >= cost;
            if (this.paid && cost > 0) {
                this.tower.decreaseEnergy(cost);
            }
            if (this.paid && this.branch() == Tilta.BRANCH_THIRD) {
                // the transfer is also tied to the payment tick, otherwise Conduit
                // would pump out 17600 a day into every dry tower
                this.runConduit(targets);
            }
        }
        if (!this.paid) {
            return; // not enough essence: no aura is given for this period
        }

        int branch = this.branch();
        float dmg = Tilta.auraDamageMultiplier(stage, branch);
        float spd = Tilta.auraAttackSpeedMultiplier(stage, branch);
        float rng = Tilta.auraRangeMultiplier(stage, branch);
        for (Integer id : targets) {
            // the strength goes into the registry: the missile and TowerBase.update() know
            // nothing about the beacon, and the covering beacon can be at any stage
            Tilta.markBuffed(id.intValue(), dmg, spd, rng);
        }
        this.runRandomRotation();
    }

    private int branch() {
        if (this.towerFlags == null) {
            return Tilta.BRANCH_NONE;
        }
        return rtr.objects.towerhead.towerheadflags.SoulAnchorTowerHeadFlags
                .branchIndex(this.towerFlags.getTowerUpgradeStage());
    }

    /**
     * Conduit: the beacon not only buffs but also feeds towers that are running dry.
     *
     * The problem is real, not invented: a bow tower under continuous fire
     * eats 10 essence per shot at fireRate 55..75 ticks, i.e. about
     * 17 600 per game day of 132 000 ticks; a ballista 39 600, a scatter tower
     * 88 000. A tower without essence simply stops shooting.
     *
     * We transfer exactly like vanilla ObjectBase.deliverEssence():
     * raise the target's energy and lower our own, without creating essence out of
     * thin air. We feed only those whose tank is below half.
     */
    private void runConduit(ArrayList<Integer> targets) throws SlickException {
        int portion = Tilta.conduitEnergyPerTower();
        if (portion <= 0) {
            return;
        }
        for (Integer id : targets) {
            if (this.tower.getEnergy() < portion) {
                return; // own aura first, the leftovers go to neighbors
            }
            ObjectBase o = this.object.getObjects().get(id);
            if (o == null || o.getObjectFlags() == null) {
                continue;
            }
            int max = o.getObjectFlags().getEnergyMax();
            if (max <= 0 || o.getEnergy() * 2 >= max) {
                continue;
            }
            o.increaseEnergy(portion);
            this.tower.decreaseEnergy(portion);
        }
    }

    private int stage() {
        if (this.towerFlags == null) {
            return 0;
        }
        return rtr.objects.towerhead.towerheadflags.SoulAnchorTowerHeadFlags
                .stageIndex(this.towerFlags.getTowerUpgradeStage());
    }

    /** Player towers in range, except the beacon itself and other beacons. */
    private ArrayList<Integer> collectNeighbourTowers(int stage) {
        ArrayList<Integer> out = new ArrayList<Integer>();
        ArrayList<OrderedPair> tiles =
                Utilities.getAllCoordinatesWithin(this.towerX, this.towerY, Tilta.auraRadius(stage));
        for (OrderedPair tile : tiles) {
            ObjectBase o = this.object.getBuildingAtLocation(tile.getX(), tile.getY());
            if (o == null || o == this.tower) {
                continue;
            }
            if (o.getTower() == null) {
                continue;
            }
            if (o.getObjectFlags().getTowerType() == TowerBase.TowerType.SUPPORT_BEACON) {
                continue; // beacons do not buff each other
            }
            if (o.getObjectFlags().getMobGroup() != MobBase.MobGroup.VILLAGER) {
                continue; // corruption is not boosted
            }
            if (o.getObjectFlags().getSubType() != ObjectBase.ObjectSubType.BUILT) {
                continue; // construction and demolition are not buffed
            }
            if (o.isPaused()) {
                // 2.14.3: a paused tower does not shoot, yet the beacon took the full
                // essence payment for it (cost = targets.size() * perTower) and, for Conduit,
                // transferred energy into it. Pause means "do not spend on me", and
                // the beacon must respect it just as the tower itself does.
                continue;
            }
            Integer id = Integer.valueOf(o.getID());
            if (!out.contains(id)) {
                out.add(id);
            }
        }
        return out;
    }
}
