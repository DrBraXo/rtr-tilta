package rtr.objects.towerhead;

import java.util.ArrayList;

import org.newdawn.slick.SlickException;

import rtr.mobs.MobBase;
import rtr.objects.ObjectBase;
import rtr.save.YMLDataMap;
import rtr.tilta.Tilta;

/**
 * Corpse Reclaimer: "pops" corpses in its radius, as the player does with the mouse
 * or the divine Dissolve does, but ONLY corpses: it does not touch the living.
 *
 * The mod does NOT award essence itself. MobBase.decay() already does it the standard way
 * (randomInt(3) essences of randomInt(3) amount), and poke() calls decay().
 * So the reward is identical to a manual pop, with no risk of paying it twice.
 *
 * Pop mechanics: the destruction threshold is decayTick >= 200000, and poke() adds
 * exactly 20000. To get one pop per cycle instead of ten vague
 * pokes, the counter is brought up to 180000, after which one poke() takes the corpse
 * to the threshold, plays POP, emits particles and drops essence.
 */
public class TowerCorpseReclaimer extends TowerBase {

    /** Vanilla corpse destruction threshold. */
    private static final int DECAY_POP_THRESHOLD = 200000;

    /** How much decayTick one poke() adds. */
    private static final int POKE_STEP = 20000;

    /**
     * How many ticks after death a corpse is untouchable.
     *
     * 120 ticks = 2 seconds. In that time AIDeath manages to finish: hand out
     * statistics and goals, award god XP, drop loot and, most importantly, create and
     * bind the ghost. Before that moment the corpse must not be touched: the window between
     * "isDead() == true" and "the soul is bound" really exists.
     */
    private static final int SETTLE_TICKS = 120;

    private int cycleTick = 0;
    /** Length of the current cycle before the beacon aura; 0 means not rolled yet. */
    private int cyclePeriod = 0;
    /** Ticks since the last Barrow rite. */
    private int riteTick = 0;

    public TowerCorpseReclaimer(int x, int y, ObjectBase t) throws SlickException {
        super(x, y, t);
        this.towerFlags = this.object.getTowerHeadFlagFactory()
                .getTowerFlags(TowerBase.TowerType.CORPSE_RECLAIMER, Tilta.buildingStage(t));
    }

    public TowerCorpseReclaimer(YMLDataMap dataMap, ObjectBase t) throws SlickException {
        super(dataMap, t);
        // saves before 2.14.2 wrote BASE for any upgrade: trust the building stage
        this.towerFlags = this.object.getTowerHeadFlagFactory()
                .getTowerFlags(TowerBase.TowerType.CORPSE_RECLAIMER, Tilta.buildingStage(t));
    }

    @Override
    public void update() throws SlickException {
        super.update();
        if (this.riteTick < Integer.MAX_VALUE) {
            this.riteTick++;
        }
        if (this.tower.isPaused()) {
            this.setPositionFace();
            return;
        }
        // TILTA-PATCH-23: the beacon aura shortens the cycle.
        // With its own cycle counter this tower does not take part in auraExtraTicks, which
        // speeds up shooting towers, so the speed-up has to be applied here; otherwise
        // the beacon takes essence for it and gives nothing.
        // The random cycle length is rolled ONCE per cycle: reclaimerPeriodTicks rolls the die on
        // every call, and with the call right inside the condition the cycle broke off on the first
        // small roll: about 70 ticks instead of 60-120, periodTicksMax effectively did not work.
        // The aura stays in the condition: a beacon placed mid-cycle speeds it up at once.
        if (this.cyclePeriod <= 0) {
            this.cyclePeriod = Tilta.reclaimerPeriodTicks(this.stage(), this.branch());
        }
        if (++this.cycleTick < Tilta.auraScaledDelay(this.tower.getID(), this.cyclePeriod)) {
            return;
        }
        this.cycleTick = 0;
        this.cyclePeriod = 0; // the next cycle is a new roll, with the current stage, branch and config

        MobBase corpse = this.findCorpse();
        if (corpse == null) {
            return;
        }

        try {
            int corpseX = corpse.getTileX();
            int corpseY = corpse.getTileY();
            int need = DECAY_POP_THRESHOLD - POKE_STEP - corpse.getDecayTick();
            if (need > 0) {
                corpse.runDecayTick(need);
            }
            corpse.poke();
            this.runBranchEffect(corpseX, corpseY);
            this.runRandomRotation();
        } catch (Throwable ignored) {
            // the mod has no right to crash the game
        }
    }

    /**
     * Fourth-tier branches. Ossuary (ICE) needs no separate code: its radius and
     * pace grow, and stageIndex -> 3 already accounts for that.
     *
     * Pyre (FIRE) turns a corpse into a mine: monsters around it get hit by fire.
     * Ark (POISON) converts reclaiming into faith: god XP of type
     * CAPTURING_SOULS, the vanilla category for working with souls.
     */
    private void runBranchEffect(int corpseX, int corpseY) throws SlickException {
        int branch = this.branch();
        if (branch == Tilta.BRANCH_FIRE) {
            int damage = Tilta.pyreDamage();
            if (damage <= 0) {
                return;
            }
            java.util.ArrayList<MobBase> nearby =
                    this.mob.getMobsNearby(corpseX, corpseY, Tilta.pyreRadius(), MobBase.MobGroup.MONSTER);
            if (nearby == null) {
                return;
            }
            for (MobBase m : nearby) {
                if (m == null || m.isDead() || !m.isAvailable()) {
                    continue;
                }
                m.takeDamage(damage, (float)(corpseX * 16 + 8), (float)(corpseY * 16 + 8),
                        null, this.tower, MobBase.DamageType.FIRE, MobBase.DamageCause.TOWER);
            }
            return;
        }
        if (branch == Tilta.BRANCH_THIRD) {
            this.runBarrowRite();
        }
    }

    /**
     * Barrow: a rite is read over the laid-to-rest, and it raises the faith of villagers nearby.
     *
     * The previous version of this branch gave out a full soul urn, the most expensive
     * item in the game (baseValue 5000), and was not a mechanic but a printing press.
     * This tower no longer touches urns at all, neither full nor empty.
     *
     * The scale is taken from vanilla, not assigned: the vast majority of vanilla
     * faith events are exactly +1 in a 4-6 tile radius, and the typical god XP portion
     * is 0.01 (52 such calls in the code). The rite happens no more than once per
     * barrowRiteTicks and only if a corpse was actually laid to rest this cycle, so
     * it is paid for by the tower's work, not by time.
     *
     * Why this is not a press: each villager's faith hits its own cap, and
     * bad events take it away. No items appear.
     */
    private void runBarrowRite() throws SlickException {
        if (this.tower == null) {
            return;
        }
        if (this.riteTick < Tilta.barrowRiteTicks()) {
            return;
        }
        this.riteTick = 0;

        int faith = Tilta.barrowFaithPerRite();
        if (faith > 0) {
            // vanilla raises faith from the gate, the altar and prayer with the same call
            this.mob.influenceFaithInArea(this.towerX, this.towerY, Tilta.barrowFaithRadius(), faith, true);
        }
        float xp = Tilta.barrowGodXp();
        if (xp > 0.0f) {
            rtr.GodModule god = (rtr.GodModule) rtr.states.StateBase.getModule(rtr.ModuleBase.ModuleType.GOD);
            if (god != null) {
                god.increaseGodXP((double) xp, rtr.GodModule.GodXPType.CAPTURING_SOULS);
            }
        }
        this.sound.playSound(rtr.SoundModule.SoundType.MAGIC_SPARKLES,
                (float)(this.towerCenterX), (float)(this.towerCenterY));
        this.projectile.newExpandingEnergyTrail(this.towerCenterX, this.towerCenterY,
                rtr.particles.ParticleModule.ParticleSet.MAGIC_GREEN);
    }

    private int branch() {
        if (this.towerFlags == null) {
            return Tilta.BRANCH_NONE;
        }
        return rtr.objects.towerhead.towerheadflags.SoulAnchorTowerHeadFlags
                .branchIndex(this.towerFlags.getTowerUpgradeStage());
    }

    private int stage() {
        if (this.towerFlags == null) {
            return 0;
        }
        return rtr.objects.towerhead.towerheadflags.SoulAnchorTowerHeadFlags
                .stageIndex(this.towerFlags.getTowerUpgradeStage());
    }

    /** The most decayed corpse in range: finish off those closest to the threshold first. */
    private MobBase findCorpse() {
        try {
            // TILTA-PATCH-23: the aura radius applies too. Corpses are not found through
            // TiltaTargeting.towerCandidates (that one has live mobs), so the multiplier
            // has to be applied by hand.
            int radius = Tilta.auraScaledRadius(this.tower.getID(),
                    Tilta.reclaimerRadius(this.stage(), this.branch()));
            ArrayList<MobBase> dead = this.mob.getDeadMobsNearby(this.towerX, this.towerY, radius);
            if (dead == null || dead.isEmpty()) {
                return null;
            }
            MobBase best = null;
            for (MobBase m : dead) {
                if (m == null || !m.isDead()) {
                    continue;
                }
                // The tower works ONLY on enemy corpses. Three checks, and
                // each one closes its own hole.
                //
                // Found from a player complaint: "the reliquary is set to 10 jars,
                // but it holds 7, and I don't see occultists catching souls, even though
                // 3 souls are wandering nearby".
                //
                // An occultist hunts NOT the ghost but the CORPSE:
                // AICaptureSoul.findWork() takes getDeadMobsByGroups(VILLAGER) and
                // discards a corpse whose getBoundGhostBody() == null, and the
                // ghost itself is reached through the corpse: dead.getBoundGhostBody() in
                // AICaptureSoulInHand. There is no "from ghost to vessel" path in the code
                // at all: no corpse, and the soul can never be caught.
                //
                // And findCorpse() simply asked for "dead nearby", without a group
                // filter. Vanilla decay goes exactly 1 per tick (decayTick
                // grows in updateStatistics while dead), so a corpse lives 200000
                // ticks, about a game day and a half, and the occultist has time.
                // Our tower brought the counter up to the threshold in one cycle. In the save
                // it looked like this: ten ghosts, and only two still had a
                // boundGhostBodyID.
                if (m.getMobGroup() != MobBase.MobGroup.MONSTER) {
                    continue;
                }
                // A safeguard in case a monster ever turns out to have a soul
                // (getAllowGhost exists on the flags of any mob, not only villagers).
                if (m.getBoundGhostBody() != null) {
                    continue;
                }
                // And not before the game finishes processing the death.
                //
                // The group check alone is not enough: ghost binding and loot drop
                // live in AIDeath, an AI node that runs only AFTER
                // isDead() has become true:
                //   m3 = spawnMob(thisMob, getGhostSpawnType(), false);
                //   m3.setBoundGhost(thisMob); thisMob.setBoundGhost(m3);
                // So between "the corpse exists" and "the soul is bound" there is a window
                // in which the check above sees nothing. For monsters their own loot falls
                // into the same window (skeleton bones, drone parts,
                // full-moon drops).
                //
                // decayTick is exactly the ticks since death, so the threshold here
                // reads literally: touch the corpse no earlier than two seconds after
                // death. This barely affects the pace: the tower cycle is 60-120
                // ticks anyway.
                if (m.getDecayTick() < SETTLE_TICKS) {
                    continue;
                }
                if (best == null || m.getDecayTick() > best.getDecayTick()) {
                    best = m;
                }
            }
            return best;
        } catch (Throwable t) {
            return null;
        }
    }
}
