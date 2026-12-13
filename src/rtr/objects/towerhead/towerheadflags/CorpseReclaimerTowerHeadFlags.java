package rtr.objects.towerhead.towerheadflags;

import rtr.map.CollisionModule;
import rtr.objects.towerhead.TowerBase;
import rtr.tilta.Tilta;

/** Corpse Reclaimer does not shoot: no missile, no ammo, it searches for no targets. */
public class CorpseReclaimerTowerHeadFlags extends TowerHeadFlags {

    public CorpseReclaimerTowerHeadFlags(TowerBase.TowerUpgradeStage subType) {
        super(subType);
    }

    @Override
    protected void configTower() {
        this.towerType = TowerBase.TowerType.CORPSE_RECLAIMER;
        this.collisionHeight = CollisionModule.CollisionHeight.HIGH;
        // radius grows with the stage: the panel draws its circle from distance
        this.distance = Tilta.reclaimerRadius(SoulAnchorTowerHeadFlags.stageIndex(this.upgradeStage),
                SoulAnchorTowerHeadFlags.branchIndex(this.upgradeStage));
        this.rotationRate = 900;
        this.findTargetRate = 600;
        this.changeTargetRate = 600;
        // TILTA-PATCH-23: the real pace, not a placeholder.
        //
        // This used to be 60/60, so getFullReloadRate() returned 120, a number
        // pulled out of thin air. The building panel shows Reload Time from exactly
        // that, while the real cycle lives in Tilta.reclaimerPeriodTicks (by default
        // 60..120 ticks, minus a step for each stage). The player saw a number that
        // matched nothing.
        //
        // fireRate = 0 because getFullReloadRate() adds fireRate and reloadRate,
        // and this tower has no shot, only one cycle.
        //
        // The average, not a random value: head flags are built once per type and
        // stage and cached, so a random number would be frozen forever.
        this.reloadRate = Tilta.reclaimerPeriodTicksAverage(
                SoulAnchorTowerHeadFlags.stageIndex(this.upgradeStage),
                SoulAnchorTowerHeadFlags.branchIndex(this.upgradeStage));
        this.fireRate = 0;
        this.canTargetMob = false;
        this.canTargetObject = false;
        this.canTargetCoordinates = false;
    }

    /**
     * Radius from the config on every call (reclaimer.radius, radiusPerUpgrade). Head flags are
     * built once per stage and cached, so the panel circle kept the startup radius while the tower
     * itself (TowerCorpseReclaimer) already used the new one. No MONSTER in targetMobGroups, so
     * tower.range.multiplier does not scale it.
     */
    @Override
    public int getDistance() {
        return Tilta.reclaimerRadius(SoulAnchorTowerHeadFlags.stageIndex(this.upgradeStage),
                SoulAnchorTowerHeadFlags.branchIndex(this.upgradeStage));
    }
}
