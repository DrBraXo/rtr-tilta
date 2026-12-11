package rtr.missiles.catapult;

import rtr.missiles.MissileModule;
import rtr.mobs.MobBase;
import rtr.tilta.TiltaCatapult;

/** Water catapult, UPGRADE_2; the ice one also fires it when there is no essence. */
public class MissileReinforcedWaterCatapultShot extends MissileCatapultShotBase {

    @Override
    protected void initMissile(int x, int y) {
        this.missileType = MissileModule.MissileType.REINFORCED_WATER_CATAPULT_SHOT;
        this.decayRate = TiltaCatapult.DECAY_TICKS;
        this.damageTypesMin.put(MobBase.DamageType.WATER, TiltaCatapult.REINFORCED_MIN);
        this.damageTypesMax.put(MobBase.DamageType.WATER, TiltaCatapult.REINFORCED_MAX);
        this.isTop = true;
        this.missileImage = this.missile.getMissileImage(this.missileType);
    }
}
