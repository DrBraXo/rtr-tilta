package rtr.missiles.catapult;

import rtr.missiles.MissileModule;
import rtr.mobs.MobBase;
import rtr.tilta.TiltaCatapult;

/** Water catapult, UPGRADE_1. */
public class MissileHeavyWaterCatapultShot extends MissileCatapultShotBase {

    @Override
    protected void initMissile(int x, int y) {
        this.missileType = MissileModule.MissileType.HEAVY_WATER_CATAPULT_SHOT;
        this.decayRate = TiltaCatapult.DECAY_TICKS;
        this.damageTypesMin.put(MobBase.DamageType.WATER, TiltaCatapult.HEAVY_MIN);
        this.damageTypesMax.put(MobBase.DamageType.WATER, TiltaCatapult.HEAVY_MAX);
        this.isTop = true;
        this.missileImage = this.missile.getMissileImage(this.missileType);
    }
}
