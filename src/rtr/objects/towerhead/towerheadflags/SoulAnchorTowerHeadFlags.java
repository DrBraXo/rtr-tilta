package rtr.objects.towerhead.towerheadflags;

import rtr.map.CollisionModule;
import rtr.mobs.MobBase;
import rtr.objects.towerhead.TowerBase;
import rtr.tilta.Tilta;

/**
 * Soul Anchor fires no missiles: it does not shoot the enemy, it moves it.
 * Hence canTargetMob = false: vanilla target search is not needed, the tower
 * picks its victim itself in TowerSoulAnchor.
 *
 * MONSTER is still added to targetMobGroups: by this sign the patched
 * TowerHeadFlags.getDistance() recognizes a player tower and applies the global
 * tower.range.multiplier knob to its radius. Without it the anchor radius would
 * ignore the setting the player uses to tune every other tower.
 */
public class SoulAnchorTowerHeadFlags extends TowerHeadFlags {

    public SoulAnchorTowerHeadFlags(TowerBase.TowerUpgradeStage subType) {
        super(subType);
    }

    @Override
    protected void configTower() {
        this.towerType = TowerBase.TowerType.SOUL_ANCHOR;
        this.collisionHeight = CollisionModule.CollisionHeight.HIGH;
        this.targetMobGroups.add(MobBase.MobGroup.MONSTER);
        this.distance = Tilta.soulAnchorRadius();
        this.rotationRate = 700;
        this.findTargetRate = 600;
        this.changeTargetRate = 600;
        // Display values for the panel: the real rhythm is set by
        // Tilta.soulAnchorPeriodTicks(stage) in the tower itself.
        int period = Tilta.soulAnchorPeriodTicks(stageIndex(this.upgradeStage));
        this.reloadRate = period;
        this.fireRate = 0;
        this.canTargetMob = false;
        this.canTargetObject = false;
        this.canTargetCoordinates = false;
    }

    /**
     * Radius from the config on every call (soulAnchor.radius). Head flags are built once per stage
     * and cached, so the value set in configTower kept the panel circle at the startup radius while
     * the tower itself (TowerSoulAnchor) already used the new one. Scaled like every tower that
     * targets MONSTER, the same formula as the tower.
     */
    @Override
    public int getDistance() {
        return Tilta.scaleUp(Tilta.soulAnchorRadius(), Tilta.towerRangeMultiplier());
    }

    /**
     * BASE -> 0, UPGRADE_1 -> 1, UPGRADE_2 -> 2, any fourth-tier branch -> 3.
     *
     * The branches live in the vanilla constants FIRE / ICE / LIGHTNING / POISON: they
     * already exist in TowerUpgradeStage, and TowerHeadFlagFactory registers all stages
     * for all tower types, so the enum did not need patching.
     */
    public static int stageIndex(TowerBase.TowerUpgradeStage stage) {
        if (stage == TowerBase.TowerUpgradeStage.UPGRADE_1) {
            return 1;
        }
        if (stage == TowerBase.TowerUpgradeStage.UPGRADE_2) {
            return 2;
        }
        if (stage == TowerBase.TowerUpgradeStage.UPGRADE_3) {
            return 2;
        }
        if (branchIndex(stage) != Tilta.BRANCH_NONE) {
            return 3;
        }
        return 0;
    }

    /**
     * Which fourth-tier branch this is. The reclaimer's third branch sits in POISON,
     * the beacon's and the anchor's in LIGHTNING: vanilla towers pick different
     * third elements the same way (POISON for the bow, LIGHTNING for Elemental Bolt).
     */
    public static int branchIndex(TowerBase.TowerUpgradeStage stage) {
        if (stage == TowerBase.TowerUpgradeStage.FIRE) {
            return Tilta.BRANCH_FIRE;
        }
        if (stage == TowerBase.TowerUpgradeStage.ICE) {
            return Tilta.BRANCH_ICE;
        }
        if (stage == TowerBase.TowerUpgradeStage.LIGHTNING || stage == TowerBase.TowerUpgradeStage.POISON) {
            return Tilta.BRANCH_THIRD;
        }
        return Tilta.BRANCH_NONE;
    }
}
