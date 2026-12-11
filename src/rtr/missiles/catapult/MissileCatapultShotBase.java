package rtr.missiles.catapult;

import java.util.ArrayList;
import org.newdawn.slick.Color;
import org.newdawn.slick.SlickException;
import rtr.SoundModule;
import rtr.missiles.MissileBase;
import rtr.missiles.MissileModule;
import rtr.mobs.MobBase;
import rtr.particles.ParticleModule;
import rtr.tilta.Tilta;
import rtr.tilta.TiltaCatapult;
import rtr.tilta.TiltaStatus;
import rtr.utilities.Utilities;

/**
 * Water catapult ball (2.19.0). Homes in at the speed of an EB bolt, walls
 * do not stop it, hits an area centered on the tile where it lands. It never misses:
 * if the target is gone, the ball falls on its last position; if the flight time runs
 * out, it falls where it is. The arc is only drawn.
 *
 * Subclasses only define initMissile: type, stage damage, lifetime, isTop. The factory
 * template lives without a target and without a tower: nothing here touches them before update().
 */
public class MissileCatapultShotBase extends MissileBase {

    /** Light blue tint over the grey stone ball; ice is drawn from its own cell. */
    private static final Color WATER_TINT = new Color(110, 175, 255);
    private static final Color SHADOW = new Color(0, 0, 0, 100);
    /** Shadow on the ground one pixel below the ball: the vanilla height of a missile on the ground. */
    private static final int SHADOW_DROP = 1;
    private static final int VIEW_MARGIN = 10;
    private static final int SPLASH_DROPS = 10;
    private static final int SPLASH_SPREAD = 6;
    /** As many small flashes as the EB ice bolt has. */
    private static final int ICE_SPARKS = 5;
    private static final float RING_SPEED = 2.0f;
    private static final float TILE_PIXELS = 16.0f;

    /** d0: computed on first access, both for a new ball and for one loaded from a save. */
    private float startDistance = -1.0f;
    private boolean landed;

    @Override
    public void update() throws SlickException {
        super.update();
        if (this.landed) {
            return;
        }
        if (this.decayRateTick > this.decayRate) {
            this.land();
            return;
        }
        if (this.targetMob != null && this.targetMob.isAvailable()) {
            this.targetX = (float) this.targetMob.getCenterPixelX(true);
            this.targetY = (float) this.targetMob.getCenterPixelY(true);
        }
        this.startDistance(); // d0 from the target point on the first flight tick, before it runs away
        float dx = this.targetX - this.missileX;
        float dy = this.targetY - this.missileY;
        float distance = (float) Math.sqrt((double) (dx * dx + dy * dy));
        if (distance <= TiltaCatapult.SPEED) {
            this.missileX = this.targetX;
            this.missileY = this.targetY;
            this.land();
            return;
        }
        this.missileX += dx / distance * TiltaCatapult.SPEED;
        this.missileY += dy / distance * TiltaCatapult.SPEED;
        this.updateMissileAngle(false);
        this.runFlightEffects();
    }

    @Override
    public void render() throws SlickException {
        if (this.missileImage == null || !this.map.isInView(this.missileX, this.missileY, VIEW_MARGIN)) {
            return;
        }
        float width = (float) this.missileImage.getWidth();
        float height = (float) this.missileImage.getHeight();
        float x = this.missileX + this.map.getMapX() - width / 2.0f;
        float y = this.missileY + this.map.getMapY() - height / 2.0f;
        this.missileImage.drawEmbedded(x, y + (float) SHADOW_DROP, width, height, this.angleDraw, SHADOW);
        this.missileImage.drawEmbedded(x, y - this.arcLift(), width, height, this.angleDraw,
                this.isIce() ? Color.white : WATER_TINT);
    }

    @Override
    public float tiltaShotDamageMultiplier() {
        return Tilta.catapultDamageMultiplier();
    }

    protected boolean isIce() {
        return this.missileType == MissileModule.MissileType.ICE_CATAPULT_SHOT;
    }

    private void land() throws SlickException {
        this.landed = true;
        this.isActive = false;
        this.missile.remove(this);
        int tileX = TiltaCatapult.clampTile((int) (this.missileX / TILE_PIXELS));
        int tileY = TiltaCatapult.clampTile((int) (this.missileY / TILE_PIXELS));
        // A shot at bare coordinates (no target) does not know the group: hit monsters.
        MobBase.MobGroup group = this.mobGroup != null ? this.mobGroup : MobBase.MobGroup.MONSTER;
        boolean ice = this.isIce();
        this.splashCore(tileX, tileY, group, ice);
        if (ice) {
            this.splashIceRing(tileX, tileY, group);
        }
        this.hitTargetObject();
        this.runHitEffects(tileX, tileY, ice);
    }

    private void splashCore(int tileX, int tileY, MobBase.MobGroup group, boolean ice) throws SlickException {
        ArrayList<MobBase> core = this.mob.getMobsNearby(tileX, tileY, TiltaCatapult.CORE_DISTANCE, group);
        for (MobBase m : core) {
            if (!m.isAvailable()) {
                continue;
            }
            for (MobBase.DamageType t : this.damageTypesMin.keySet()) {
                m.takeDamage(this.roll(t), this.missileX, this.missileY, this.firingMob, this.firingObject, t, this.damageCause);
            }
            TiltaStatus.soak(m);
            if (ice) {
                TiltaStatus.chill(m);
            }
        }
    }

    private void splashIceRing(int tileX, int tileY, MobBase.MobGroup group) throws SlickException {
        ArrayList<MobBase> ring = this.mob.getMobsNearby(tileX, tileY, TiltaCatapult.RING_DISTANCE, group);
        for (MobBase m : ring) {
            if (!m.isAvailable() || !TiltaCatapult.inIceRing(m.getTileX() - tileX, m.getTileY() - tileY)) {
                continue;
            }
            for (MobBase.DamageType t : this.damageTypesMin.keySet()) {
                m.takeDamage(this.roll(t) / TiltaCatapult.RING_DIVISOR, this.missileX, this.missileY,
                        this.firingMob, this.firingObject, t, this.damageCause);
            }
            TiltaStatus.soak(m);
        }
    }

    /** A building only as the explicit target and only once: each hit on corruption spawns defenders. */
    private void hitTargetObject() throws SlickException {
        if (!this.object.objectExists(this.targetObject)) {
            return;
        }
        for (MobBase.DamageType t : this.damageTypesMin.keySet()) {
            this.targetObject.takeDamage(this.roll(t), this.firingMob, this.firingObject, t, this.damageCause);
        }
    }

    /** Damage roll; when min and max coincide, no vanilla "Random values flipped" in the log. */
    private int roll(MobBase.DamageType type) {
        Integer min = this.damageTypesMin.get(type);
        Integer max = this.damageTypesMax.get(type);
        int low = min == null ? 1 : min.intValue();
        int high = max == null ? low : max.intValue();
        return high > low ? Utilities.randomInt(low, high) : low;
    }

    private void runFlightEffects() {
        if (!this.isIce() || Utilities.randomInt(2) != 0 || !this.map.isInView(this.missileX, this.missileY, VIEW_MARGIN)) {
            return;
        }
        this.particles.newParticleGroup(this.missileX, this.missileY - this.arcLift(),
                ParticleModule.ParticleGroup.FIRE, ParticleModule.ParticleSet.FIRE_BLUE);
    }

    private void runHitEffects(int tileX, int tileY, boolean ice) throws SlickException {
        this.sound.playSound(ice ? SoundModule.SoundType.MAGIC_HIT : SoundModule.SoundType.SPRAY_BULLET_HIT,
                this.missileX, this.missileY);
        if (!this.map.isInView(this.missileX, this.missileY, VIEW_MARGIN)) {
            return;
        }
        int centerX = (int) (tileX * TILE_PIXELS + TILE_PIXELS / 2.0f);
        int centerY = (int) (tileY * TILE_PIXELS + TILE_PIXELS / 2.0f);
        int reach = ice ? TiltaCatapult.RING_DISTANCE : TiltaCatapult.CORE_DISTANCE;
        this.projectile.newExpandingEnergyRing(centerX, centerY, TiltaCatapult.splashRadiusPixels(reach), RING_SPEED,
                ice ? ParticleModule.ParticleSet.FIRE_BLUE : ParticleModule.ParticleSet.WATER);
        if (ice) {
            for (int i = 0; i < ICE_SPARKS; i++) {
                this.projectile.newSmallBlast((int) this.missileX, (int) this.missileY, ParticleModule.ParticleSet.FIRE_BLUE);
            }
            return;
        }
        for (int i = 0; i < SPLASH_DROPS; i++) {
            this.particles.newParticle(this.missileX + (float) Utilities.randomInt(-SPLASH_SPREAD, SPLASH_SPREAD),
                    this.missileY + (float) Utilities.randomInt(-SPLASH_SPREAD, SPLASH_SPREAD),
                    ParticleModule.ParticleType.WATER, ParticleModule.ParticleSet.WATER);
        }
    }

    private float arcLift() {
        float travelled = distance(this.originX, this.originY, this.missileX, this.missileY);
        float remaining = distance(this.missileX, this.missileY, this.targetX, this.targetY);
        return TiltaCatapult.arcHeight(this.startDistance(), travelled, remaining);
    }

    private float startDistance() {
        if (this.startDistance < 0.0f) {
            this.startDistance = distance(this.originX, this.originY, this.targetX, this.targetY);
        }
        return this.startDistance;
    }

    private static float distance(float x1, float y1, float x2, float y2) {
        float dx = x2 - x1;
        float dy = y2 - y1;
        return (float) Math.sqrt((double) (dx * dx + dy * dy));
    }
}
