package rtr.objects.towerhead;

import java.util.ArrayList;
import java.util.Set;

import org.newdawn.slick.SlickException;

import rtr.ModuleBase;
import rtr.SoundModule;
import rtr.missiles.MissileBase;
import rtr.missiles.MissileModule;
import rtr.mobs.MobBase;
import rtr.objects.ObjectBase;
import rtr.objects.towerhead.spritesheet.templates.TowerSpriteTemplateBase;
import rtr.objects.towerhead.towerheadflags.WaterCatapultTowerHeadFlags;
import rtr.save.YMLDataMap;
import rtr.states.StateBase;
import rtr.tilta.Tilta;
import rtr.tilta.TiltaCatapult;
import rtr.tilta.TiltaHeadSheet;
import rtr.tilta.TiltaTargeting;
import rtr.utilities.OrderedPair;
import rtr.utilities.Utilities;
import rtr.weather.WeatherModule;

/**
 * Water catapult (2.19.0): the vanilla sling cycle (TowerSling.update), its own
 * catapult head (TiltaHeadSheet), a lobbed ball with area damage
 * (MissileCatapultShotBase).
 *
 * Ammo is dirty water in the building: an empty barrel is loaded in whole bucket
 * moves, MOVES_PER_SHOT per shot. From Upgrade 1 a finished tower in the rain adds
 * a shot by itself, straight into the barrel, bypassing buckets: rainwater in buckets
 * would go off to the farms, and clean water would turn the tower into a fountain.
 *
 * Fires only through the newMissile overloads with a building as shooter: only they
 * call setFiringObject, i.e. the mod's multipliers, the beacon aura and the range clock.
 */
public class TowerWaterCatapult extends TowerBase {

    /** Tile and visibility margin, as in TowerBase.render. */
    private static final int TILE_PIXELS = 16;
    private static final int VIEW_MARGIN = 10;

    private final WeatherModule weather = (WeatherModule) StateBase.getModule(ModuleBase.ModuleType.WEATHER);
    /** Rain ticks toward the next shot. Not saved: the loss is less than one shot. */
    private final TiltaCatapult.RainCharge rain = new TiltaCatapult.RainCharge();
    /** The head and its sheet: with its own sheet, render switches the texture. */
    private final TiltaHeadSheet.Head head;

    public TowerWaterCatapult(int x, int y, ObjectBase t) throws SlickException {
        super(x, y, t);
        this.towerFlags = this.object.getTowerHeadFlagFactory()
                .getTowerFlags(TowerBase.TowerType.WATER_CATAPULT, Tilta.buildingStage(t));
        this.head = TiltaHeadSheet.create(this.object, this.stageIndex());
        this.sprite = this.head.sprite;
    }

    public TowerWaterCatapult(YMLDataMap dataMap, ObjectBase t) throws SlickException {
        super(dataMap, t);
        this.towerFlags = this.object.getTowerHeadFlagFactory()
                .getTowerFlags(TowerBase.TowerType.WATER_CATAPULT, Tilta.buildingStage(t));
        // TowerBase(YMLDataMap) takes the sheet by its type, and TowerSpriteLoader has no
        // catapult: without its own head a save would crash on sprite.isStopped()
        this.head = TiltaHeadSheet.create(this.object, this.stageIndex());
        this.sprite = this.head.sprite;
    }

    /**
     * ObjectModule.renderTowers binds towers.png once for all heads, and
     * frames are drawn with drawEmbedded without their own binding: our sheet would get
     * towers.png pixels. For the duration of our head, our texture; towers.png is restored
     * on any outcome, otherwise the next head and endUse in renderTowers will crash.
     */
    @Override
    public void render() throws SlickException {
        if (!this.head.ownSheet()
                || !this.map.isInView(this.towerX * TILE_PIXELS, this.towerY * TILE_PIXELS, VIEW_MARGIN)) {
            super.render();
            return;
        }
        try {
            this.head.towers.endUse();
        } catch (RuntimeException e) {
            // not towers.png in use: nothing to draw our sheet on, state untouched
            Tilta.warnOnce("catapult.head", e);
            return;
        }
        try {
            try {
                this.head.sheet.startUse();
                super.render();
            } finally {
                this.head.sheet.endUse();
            }
        } finally {
            this.head.towers.startUse();
        }
    }

    @Override
    public void update() throws SlickException {
        super.update();
        if (this.tower.isPaused()) {
            this.setPositionFace();
            return;
        }
        if (this.verifyTarget()) {
            if (this.targetMob != null) {
                this.updateTargetDirection(this.targetMob.getCenterPixelX(true), this.targetMob.getCenterPixelY(true));
            } else if (this.targetObject != null) {
                this.updateTargetDirection(this.targetObject.getCenterPixelX(), this.targetObject.getCenterPixelY());
            }
        }
        if (this.firing && (this.sprite == null || this.sprite.isStopped())) {
            this.firing = false;
        }
        if (!this.reloading && !this.firing) {
            this.setPositionFace();
        }
        if (this.tower.getAmmo() <= 0) {
            this.loadFromWater();
        }
        this.refillFromRain();
        boolean canFireMain = this.canFireMainAmmo();
        if (!canFireMain && !this.canFireAltAmmo()) {
            return;
        }
        this.reloadRateTick = this.reloaded ? 0 : this.reloadRateTick + 1;
        if (this.reloadRateTick > this.towerFlags.getReloadRate() - this.reloadAnimationTicks()) {
            if (!this.reloading) {
                this.setPositionReload();
                this.restartSprite();
                this.reloading = true;
            }
            if (this.reloadRateTick > this.towerFlags.getReloadRate()) {
                this.reloaded = true;
                this.reloading = false;
                this.reloadRateTick = 0;
            }
        }
        if (!this.reloaded) {
            return;
        }
        ++this.fireRateTick;
        if (!this.verifyTarget() && Utilities.randomInt(this.towerFlags.getFindTargetRate()) == 0
                || Utilities.randomInt(this.towerFlags.getChangeTargetRate()) == 0) {
            this.findTarget();
        }
        if (!this.verifyTarget()) {
            this.resetTarget();
            this.runRandomRotation();
            return;
        }
        if (this.fireRateTick > this.towerFlags.getFireRate()) {
            this.fire(canFireMain);
        }
    }

    /** Empty barrel, in whole bucket moves: a partial bucket does not give a full barrel. */
    private void loadFromWater() throws SlickException {
        int shots = TiltaCatapult.shotsFromWater(this.tower.getTotalDirtyWater(), this.tower.getObjectFlags().getAmmoMax());
        if (shots > 0) {
            this.tower.decreaseDirtyWater(TiltaCatapult.usesForShots(shots));
            this.tower.increaseAmmo(shots);
        }
    }

    /** Rain, like the vanilla catchRain (weather.isRaining), but as a shot into the barrel, not as water. */
    private void refillFromRain() throws SlickException {
        boolean raining = this.weather != null && this.weather.isRaining();
        int shots = this.rain.tick(this.stageIndex(), this.isBuilt(), raining, this.tower.getAmmo(),
                this.tower.getObjectFlags().getAmmoMax(), Tilta.catapultRainTicksPerShot());
        if (shots > 0) {
            this.tower.increaseAmmo(shots);
        }
    }

    private void fire(boolean canFireMain) throws SlickException {
        MissileModule.MissileType type = canFireMain
                ? this.towerFlags.getMissileType() : this.towerFlags.getAltMissileType();
        if (this.targetMob != null) {
            this.missile.newMissile(this.towerCenterX, this.towerCenterY, this.tower, this.targetMob, type);
        } else if (this.targetObject != null) {
            OrderedPair o = this.targetObject.getCenterCoordinates();
            this.missile.newMissile(this.towerCenterX, this.towerCenterY, this.tower, this.targetObject, o.getX(), o.getY(), type);
        }
        int cost = this.towerFlags.getFireEnergyCost();
        if (canFireMain && cost > 0) {
            this.tower.decreaseEnergy(cost);
        }
        this.sound.playSound(SoundModule.SoundType.SLING_FIRE, this.towerCenterX, this.towerCenterY);
        this.tower.decreaseAmmo(1);
        this.setPositionFire();
        this.restartSprite();
        this.firing = true;
        this.reloadRateTick = 0;
        this.fireRateTick = 0;
        this.reloaded = false;
    }

    /**
     * Aiming per the spec: candidates with the beacon aura, dead zone, vanilla anti-overkill,
     * the player's favorite target, then those vulnerable to the missile; within a group,
     * "into the thick of it"; on a tie, the nearest. No line of sight: the ball is lobbed.
     */
    @Override
    protected void findTargetMob() {
        ArrayList<MobBase> nearby = TiltaTargeting.towerCandidates(this.tower, this.mob, this.towerX, this.towerY, this.towerFlags);
        ArrayList<MobBase> candidates = new ArrayList<MobBase>();
        for (MobBase m : nearby) {
            if (!this.inDeadZone(m) && !this.overkilled(m)) {
                candidates.add(m);
            }
        }
        if (candidates.isEmpty()) {
            return;
        }
        MobBase pick = TiltaTargeting.pickFavourite(candidates, this.tiltaFavourite, this.towerX, this.towerY, this.mob);
        if (pick == null) {
            pick = this.densest(this.priorityGroup(candidates), nearby);
        }
        this.targetMob = pick;
        this.updateTargetDirection(pick.getCenterPixelX(true), pick.getCenterPixelY(true));
    }

    /**
     * With no monsters, corrupted buildings, like vanilla towers. But not while a monster
     * is in the dead zone: a hit on corruption spawns defenders, and they would go for a tower
     * that is already being hit at point-blank range.
     */
    @Override
    protected void findTargetObject() {
        if (this.monsterInDeadZone()) {
            return;
        }
        ArrayList<ObjectBase> nearby = this.object.getObjectsNearby(this.towerX, this.towerY,
                this.towerFlags.getDistance(), this.towerFlags.getTargetMobGroups());
        ArrayList<ObjectBase> candidates = new ArrayList<ObjectBase>();
        for (ObjectBase o : nearby) {
            if (!o.canNotBeAttacked() && !this.overkilled(o)) {
                candidates.add(o);
            }
        }
        if (!candidates.isEmpty()) {
            this.targetObject = candidates.get(Utilities.randomInt(candidates.size()));
            this.updateTargetDirection(this.targetObject.getCenterPixelX(), this.targetObject.getCenterPixelY());
        }
    }

    @Override
    protected boolean verifyTargetMob() throws SlickException {
        if (!this.targetMob.isAvailable() || this.inDeadZone(this.targetMob)) {
            return false;
        }
        ArrayList<MobBase> nearby = TiltaTargeting.towerCandidates(this.tower, this.mob, this.towerX, this.towerY, this.towerFlags);
        return nearby.contains(this.targetMob) && !this.overkilled(this.targetMob);
    }

    @Override
    protected boolean verifyTargetObject() throws SlickException {
        if (!this.object.objectExists(this.targetObject) || this.targetObject.canNotBeAttacked()
                || this.monsterInDeadZone()) {
            return false;
        }
        return !this.overkilled(this.targetObject);
    }

    /** Tower panel line: water, ice and rain (SelectedObjectPanel, TILTA-PATCH-44). */
    public String tiltaPanelLine() {
        try {
            int waterShots = this.tower.getTotalDirtyWater() / TiltaCatapult.MOVES_PER_SHOT;
            boolean ice = this.towerFlags.getAltMissileType() != null;
            int cost = this.towerFlags.getFireEnergyCost();
            int iceShots = cost > 0 ? this.tower.getEnergy() / cost : -1;
            boolean rain = TiltaCatapult.rainCharges(this.stageIndex(), this.isBuilt());
            return TiltaCatapult.panelLine(waterShots, ice, iceShots, rain, Tilta.catapultRainTicksPerShot());
        } catch (Throwable t) {
            Tilta.warnOnce("catapult.panelLine", t);
            return null;
        }
    }

    /** Finished building: while an upgrade is being built, the tower shoots but does not load from rain. */
    private boolean isBuilt() {
        return this.tower.getObjectFlags().getSubType() == ObjectBase.ObjectSubType.BUILT;
    }

    private int stageIndex() {
        return WaterCatapultTowerHeadFlags.stageIndex(this.towerFlags.getTowerUpgradeStage());
    }

    private boolean inDeadZone(MobBase m) {
        return TiltaCatapult.inDeadZone(m.getTileX() - this.towerX, m.getTileY() - this.towerY);
    }

    private boolean monsterInDeadZone() {
        for (MobBase m : TiltaTargeting.towerCandidates(this.tower, this.mob, this.towerX, this.towerY, this.towerFlags)) {
            if (this.inDeadZone(m)) {
                return true;
            }
        }
        return false;
    }

    /** Vanilla anti-overkill: missiles already flying at the target are enough to finish it. */
    private boolean overkilled(MobBase m) {
        int incoming = 0;
        for (MissileBase shot : this.missile.getMissileArray()) {
            if (shot.isActive() && shot.getTargetMob() == m) {
                incoming += shot.getAverageDamage();
            }
        }
        return incoming >= m.getHitPoints();
    }

    private boolean overkilled(ObjectBase o) {
        int incoming = 0;
        for (MissileBase shot : this.missile.getMissileArray()) {
            if (shot.isActive() && shot.getTargetObject() == o) {
                incoming += shot.getAverageDamage();
            }
        }
        return incoming >= o.getHitPoints();
    }

    /** Vanilla split by missile prototype: vulnerable, normal, resistant; the first non-empty group. */
    private ArrayList<MobBase> priorityGroup(ArrayList<MobBase> candidates) {
        Set<MobBase.DamageType> shot = this.missile.getMissileFactory()
                .getMissileInstance(this.towerFlags.getMissileType()).getDamageTypesMin().keySet();
        ArrayList<MobBase> vulnerable = new ArrayList<MobBase>();
        ArrayList<MobBase> regular = new ArrayList<MobBase>();
        ArrayList<MobBase> resistant = new ArrayList<MobBase>();
        for (MobBase m : candidates) {
            if (overlaps(m.getMobFlags().getDamageVulnerabilities().keySet(), shot)) {
                vulnerable.add(m);
            } else if (overlaps(m.getMobFlags().getDamageResistances().keySet(), shot)) {
                resistant.add(m);
            } else {
                regular.add(m);
            }
        }
        if (!vulnerable.isEmpty()) {
            return vulnerable;
        }
        return regular.isEmpty() ? resistant : regular;
    }

    private static boolean overlaps(Set<MobBase.DamageType> mobTypes, Set<MobBase.DamageType> shotTypes) {
        for (MobBase.DamageType d : mobTypes) {
            if (shotTypes.contains(d)) {
                return true;
            }
        }
        return false;
    }

    /** "Into the thick of it" in a group: the crowd is every candidate in range; splash hits the filtered-out too. */
    private MobBase densest(ArrayList<MobBase> group, ArrayList<MobBase> crowd) {
        int[] groupX = new int[group.size()];
        int[] groupY = new int[group.size()];
        for (int i = 0; i < group.size(); i++) {
            groupX[i] = group.get(i).getTileX();
            groupY[i] = group.get(i).getTileY();
        }
        int[] crowdX = new int[crowd.size()];
        int[] crowdY = new int[crowd.size()];
        for (int i = 0; i < crowd.size(); i++) {
            crowdX[i] = crowd.get(i).getTileX();
            crowdY[i] = crowd.get(i).getTileY();
        }
        return group.get(TiltaCatapult.densestTarget(groupX, groupY, crowdX, crowdY, this.towerX, this.towerY));
    }

    private int reloadAnimationTicks() {
        if (this.sprite == null) {
            return 0;
        }
        return this.sprite.getSpriteTemplate().getAnimationDurations()
                .get(TowerSpriteTemplateBase.TowerAnimationConfig.RELOAD) * this.sprite.getFrameCount();
    }

    private void restartSprite() {
        if (this.sprite != null) {
            this.sprite.restart();
        }
    }
}
