package rtr.objects.towerhead.towerheadflags;

import rtr.map.CollisionModule;
import rtr.objects.towerhead.TowerBase;
import rtr.tilta.Tilta;

/**
 * Combat parameters of Support Beacon. It does not shoot at all:
 * missileType and ammoType stay null, canTargetMob/Object = false.
 *
 * Important: targetMobGroups is empty on purpose. The patched
 * TowerHeadFlags.getDistance() multiplies the radius only for towers
 * that hit MONSTER, so tower.range.multiplier does not stretch
 * the aura: its radius is set by a separate key, beacon.aura.radius.
 */
public class SupportBeaconTowerHeadFlags extends TowerHeadFlags {

    public SupportBeaconTowerHeadFlags(TowerBase.TowerUpgradeStage subType) {
        super(subType);
    }

    @Override
    protected void configTower() {
        this.towerType = TowerBase.TowerType.SUPPORT_BEACON;
        this.collisionHeight = CollisionModule.CollisionHeight.HIGH;
        // radius grows with the stage: the panel draws its circle from distance
        this.distance = Tilta.auraRadius(SoulAnchorTowerHeadFlags.stageIndex(this.upgradeStage));
        this.rotationRate = 900;
        this.findTargetRate = 600;
        this.changeTargetRate = 600;
        // TILTA-PATCH-23: the real tick, not the 60/60 placeholder (see the reclaimer).
        // The beacon re-checks the list of covered towers once every SCAN_PERIOD ticks;
        // that is its cycle. There is no shot, so fireRate = 0.
        this.reloadRate = rtr.objects.towerhead.TowerSupportBeacon.SCAN_PERIOD;
        this.fireRate = 0;
        this.canTargetMob = false;
        this.canTargetObject = false;
        this.canTargetCoordinates = false;
    }

    /**
     * Aura radius from the config on every call (beacon.aura.radius, radiusPerUpgrade). Head flags
     * are built once per stage and cached, so the panel circle kept the startup radius while the
     * beacon itself (TowerSupportBeacon) already used the new one. Not scaled by
     * tower.range.multiplier, see the class comment.
     */
    @Override
    public int getDistance() {
        return Tilta.auraRadius(SoulAnchorTowerHeadFlags.stageIndex(this.upgradeStage));
    }
}
