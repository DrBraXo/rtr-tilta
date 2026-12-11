package rtr.missiles.catapult;

import rtr.missiles.MissileModule;
import rtr.mobs.MobBase;
import rtr.tilta.TiltaCatapult;

/** Water catapult, BASE. */
public class MissileWaterCatapultShot extends MissileCatapultShotBase {

    @Override
    protected void initMissile(int x, int y) {
        this.missileType = MissileModule.MissileType.WATER_CATAPULT_SHOT;
        this.decayRate = TiltaCatapult.DECAY_TICKS;
        this.damageTypesMin.put(MobBase.DamageType.WATER, TiltaCatapult.WATER_MIN);
        this.damageTypesMax.put(MobBase.DamageType.WATER, TiltaCatapult.WATER_MAX);
        this.isTop = true;
        this.missileImage = this.missile.getMissileImage(this.missileType);
    }
}
