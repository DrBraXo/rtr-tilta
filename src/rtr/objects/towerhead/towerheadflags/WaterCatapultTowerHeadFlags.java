package rtr.objects.towerhead.towerheadflags;

import rtr.map.CollisionModule;
import rtr.missiles.MissileModule;
import rtr.mobs.MobBase;
import rtr.objects.towerhead.TowerBase;
import rtr.resources.ResourceModule;
import rtr.tilta.Tilta;

/**
 * Water catapult head (2.19.0): sling pace per stage, base range from catapult.range
 * (15 tiles by default since 2.20.5),
 * lobbing over walls (CollisionHeight.NONE, like the ballista).
 *
 * MONSTER in targetMobGroups: by it the patched TowerHeadFlags getters
 * recognize a player tower; radius and pace follow tower.range / tower.attackSpeed.
 *
 * The catapult has four stages: BASE, UPGRADE_1, UPGRADE_2 and ICE. The factory
 * registers a head for every TowerUpgradeStage constant, so UPGRADE_3 and
 * the FIRE / POISON / LIGHTNING branches get the ICE values.
 */
public class WaterCatapultTowerHeadFlags extends TowerHeadFlags {

    /** stageIndex of the ice stage: it has its own head sheet (TiltaHeadSheet). */
    public static final int STAGE_ICE = 3;
    // vanilla sling pace per stage: cycle R + F + 1 = 351 / 301 / 251 / 251
    private static final int[] RELOAD_RATE = {200, 175, 150, 150};
    private static final int[] FIRE_RATE = {150, 125, 100, 100};
    private static final int ROTATION_RATE = 500;
    private static final int FIND_TARGET_RATE = 60;
    private static final int CHANGE_TARGET_RATE = 300;

    public WaterCatapultTowerHeadFlags(TowerBase.TowerUpgradeStage subType) {
        super(subType);
    }

    @Override
    protected void configTower() {
        int stage = stageIndex(this.upgradeStage);
        this.towerType = TowerBase.TowerType.WATER_CATAPULT;
        this.collisionHeight = CollisionModule.CollisionHeight.NONE;
        this.rotationRate = ROTATION_RATE;
        this.findTargetRate = FIND_TARGET_RATE;
        this.changeTargetRate = CHANGE_TARGET_RATE;
        // for the "Fires: Dirty Water Buckets" line in the menu; the tower loads itself
        this.ammoType = ResourceModule.ResourceType.DIRTY_WATER_BUCKET;
        this.canTargetMob = true;
        this.canTargetObject = true;
        this.targetMobGroups.add(MobBase.MobGroup.MONSTER);
        this.distance = Tilta.catapultRange();
        this.reloadRate = RELOAD_RATE[stage];
        this.fireRate = FIRE_RATE[stage];
        this.missileType = missileFor(stage);
        if (stage == STAGE_ICE) {
            // without essence the ice stage fires U2 water (TowerBase.canFireAltAmmo)
            this.altMissileType = MissileModule.MissileType.REINFORCED_WATER_CATAPULT_SHOT;
        }
    }

    /**
     * Base range from the config on every call (catapult.range): head flags are built once per stage
     * and cached, so the value set in configTower would stay until a restart. Scaled the way
     * TowerHeadFlags.getDistance scales every tower that targets MONSTER; TiltaTargeting adds the
     * beacon aura on top.
     */
    @Override
    public int getDistance() {
        return Tilta.scaleUp(Tilta.catapultRange(), Tilta.towerRangeMultiplier());
    }

    /** Cost of an ice shot, read from config on every call: one head per stage lives the whole game. */
    @Override
    public int getFireEnergyCost() {
        return this.altMissileType != null ? Tilta.catapultEssencePerShot() : 0;
    }

    /**
     * The stage's missile. Not a static array: MissileType pulls in the game's texts
     * on initialization, and stageIndex would not load without the game (self-test).
     */
    private static MissileModule.MissileType missileFor(int stage) {
        switch (stage) {
            case 0:
                return MissileModule.MissileType.WATER_CATAPULT_SHOT;
            case 1:
                return MissileModule.MissileType.HEAVY_WATER_CATAPULT_SHOT;
            case 2:
                return MissileModule.MissileType.REINFORCED_WATER_CATAPULT_SHOT;
            default:
                return MissileModule.MissileType.ICE_CATAPULT_SHOT;
        }
    }

    /** BASE -> 0, UPGRADE_1 -> 1, UPGRADE_2 -> 2, ICE and any other branch -> 3. */
    public static int stageIndex(TowerBase.TowerUpgradeStage stage) {
        if (stage == null || stage == TowerBase.TowerUpgradeStage.BASE) {
            return 0;
        }
        if (stage == TowerBase.TowerUpgradeStage.UPGRADE_1) {
            return 1;
        }
        if (stage == TowerBase.TowerUpgradeStage.UPGRADE_2) {
            return 2;
        }
        return STAGE_ICE;
    }
}
