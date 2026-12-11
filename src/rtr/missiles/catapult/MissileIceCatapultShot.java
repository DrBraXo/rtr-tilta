package rtr.missiles.catapult;

import rtr.missiles.MissileModule;
import rtr.mobs.MobBase;
import rtr.tilta.TiltaCatapult;

/** Ice catapult: ice on the core, the 5x5 ring and icing are in MissileCatapultShotBase. */
public class MissileIceCatapultShot extends MissileCatapultShotBase {

    @Override
    protected void initMissile(int x, int y) {
        this.missileType = MissileModule.MissileType.ICE_CATAPULT_SHOT;
        this.decayRate = TiltaCatapult.DECAY_TICKS;
        this.damageTypesMin.put(MobBase.DamageType.ICE, TiltaCatapult.ICE_MIN);
        this.damageTypesMax.put(MobBase.DamageType.ICE, TiltaCatapult.ICE_MAX);
        this.isTop = true;
        this.missileImage = this.missile.getMissileImage(this.missileType);
    }
}
