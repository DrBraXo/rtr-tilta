package rtr.objects.towerhead;

import java.util.ArrayList;

import org.newdawn.slick.SlickException;

import rtr.SoundModule;
import rtr.mobs.MobBase;
import rtr.particles.ParticleModule;
import rtr.objects.ObjectBase;
import rtr.objects.towerhead.towerheadflags.SoulAnchorTowerHeadFlags;
import rtr.save.YMLDataMap;
import rtr.tilta.Tilta;
import rtr.utilities.OrderedPair;
import rtr.utilities.Utilities;

/**
 * Soul Anchor: once per period grabs a random monster in its radius and throws it
 * into the nearest Cullis Gate.
 *
 * The mod invents none of this. The teleport is MobBase.move(OrderedPair), the
 * same call the vanilla BANISH_BOLT uses to scatter mobs across the map. The game
 * itself consumes the victim: ObjectBase.sacrificeToCullisGate(MobBase) awards
 * essence by the mob's level and experience, gives divine experience, affects faith,
 * plays the death sound and winds up the gate's instability.
 *
 * Hence the balance: it is not the tower that holds things back but the gate. Instability
 * per victim is level * (251 + random(250)) capped at 2000, and an overloaded gate
 * starts behaving badly. So that automation does not blow up the player's gate,
 * the tower does not feed the gate above the soulAnchor.maxGateInstabilityPercent threshold.
 *
 * The "both the enemy and the gate in range" requirement is deliberate: the tower makes
 * sense placed next to an Ancient Cullis Gate found on the map, not just anywhere.
 */
public class TowerSoulAnchor extends TowerBase {

    private int cycleTick = 0;

    public TowerSoulAnchor(int x, int y, ObjectBase t) throws SlickException {
        super(x, y, t);
        this.towerFlags = this.object.getTowerHeadFlagFactory()
                .getTowerFlags(TowerBase.TowerType.SOUL_ANCHOR, Tilta.buildingStage(t));
    }

    public TowerSoulAnchor(YMLDataMap dataMap, ObjectBase t) throws SlickException {
        super(dataMap, t);
        // saves before 2.14.2 wrote BASE for any upgrade: trust the building stage
        this.towerFlags = this.object.getTowerHeadFlagFactory()
                .getTowerFlags(TowerBase.TowerType.SOUL_ANCHOR, Tilta.buildingStage(t));
    }

    private int stage() {
        if (this.towerFlags == null) {
            return 0;
        }
        return SoulAnchorTowerHeadFlags.stageIndex(this.towerFlags.getTowerUpgradeStage());
    }

    @Override
    public void update() throws SlickException {
        super.update();
        if (this.tower.isPaused()) {
            this.setPositionFace();
            return;
        }
        // The global attack speed knob applies here too: the panel shows
        // Reload Time through the patched getReloadRate(), and the pace must
        // match it, otherwise the number in the UI lies.
        int period = Tilta.scaleDelay(Tilta.soulAnchorPeriodTicks(this.stage()),
                Tilta.towerAttackSpeedMultiplier());
        // TILTA-PATCH-23: and the beacon aura on top of the global knob. The multipliers
        // are independent; auraExtraTicks bypasses this tower, it has its own cycleTick.
        period = Tilta.auraScaledDelay(this.tower.getID(), period);
        if (++this.cycleTick < period) {
            return;
        }
        this.cycleTick = 0;

        try {
            int radius = this.tiltaRadius();
            int branch = this.branch();

            // Sanctuary works regardless of whether a victim was found: rescuing
            // an ally must not depend on a monster being nearby.
            if (branch == Tilta.BRANCH_ICE) {
                this.runSanctuary(radius);
            }

            int victims = 1;
            if (branch == Tilta.BRANCH_FIRE && Utilities.randomInt(100) < Tilta.mawSecondVictimPercent()) {
                victims = 2; // Maw sometimes manages to take two
            }
            boolean took = false;
            // How much instability the coldest gate in range is willing to take.
            // Computed ONCE and before choosing the victim: otherwise a random level-5
            // monster (and it costs the full 2000, a quarter of the gate's scale) cancelled
            // the whole cycle, even though a weak one that would easily fit stood nearby.
            int headroom = this.bestHeadroom(radius);
            int price = Tilta.soulAnchorEssencePerSoul();
            // Victims of this cycle. sacrificeToCullisGate only removes the mob from the module
            // lists (it does not become dead), and getMobsNearby reads nodes that are
            // rebuilt only on the next tick: without this Maw could take the same
            // mob a second time, doubling essence, experience and gate instability.
            ArrayList<MobBase> taken = new ArrayList<MobBase>(victims);
            for (int i = 0; i < victims; i++) {
                // Payment for the soul. Checked BEFORE each victim, not once
                // per cycle: Maw takes two and must pay twice.
                if (price > 0 && this.tower.getEnergy() < price) {
                    break;
                }
                // The victim is chosen FIRST: its level determines how much
                // instability the gate gets, and therefore whether it fits at all.
                MobBase victim = this.pickVictim(radius, headroom, taken);
                if (victim == null) {
                    break;
                }
                ObjectBase gate = this.findGate(radius, instabilityCost(victim));
                if (gate == null) {
                    break; // no gate can take this victim within the cap
                }
                int before = gate.getInstabilityAmount();
                // The vanilla payout is computed BEFORE the sacrifice, while the mob is still
                // in the world: after sacrificeToCullisGate it is removed, and the toll is
                // a percentage of exactly that payout.
                int vanillaEssence = sacrificeEssence(victim);

                // Deducted BEFORE the sacrifice: sacrificeToCullisGate already adds
                // essence to the common pool, and if we deduct afterwards, the order of
                // numbers in the economy log becomes unreadable.
                if (price > 0) {
                    this.tower.decreaseEnergy(price);
                }

                // First show the capture WHERE THE ENEMY STILL STANDS, then move it:
                // sacrificeToCullisGate takes the sound and particle coordinates from the
                // mob itself, so its own effects will play at the gate.
                int fromX = victim.getCenterPixelX(true);
                int fromY = victim.getCenterPixelY(true);
                this.runGrabEffects(victim);
                victim.move(OrderedPair.getOrderedPair(gate.getFunctionalXOnMap(), gate.getFunctionalYOnMap()));
                this.runArrivalEffects(gate, fromX, fromY);
                gate.sacrificeToCullisGate(victim);
                taken.add(victim);
                if (branch == Tilta.BRANCH_THIRD) {
                    this.runToll(gate, before, vanillaEssence);
                }
                took = true;
            }
            if (took) {
                this.runRandomRotation();
            }
        } catch (Throwable ignored) {
            // the mod has no right to crash the game
        }
    }

    /**
     * Capture: without this the tower worked silently and there was no way to tell
     * whether it had fired.
     *
     * All effects are vanilla; the occultist uses the same calls when catching
     * a soul (AICaptureSoulInHand): a collapsing ring, a beam from the source
     * to the target, static on the ground and a puff of smoke. The sound is MAGIC_RECALL,
     * a short teleport sound with a 5-tick cooldown, not MAGIC_BANISH, which has
     * a cooldown of 30 and sounds like a map-wide event.
     */
    private void runGrabEffects(MobBase victim) throws SlickException {
        try {
            int vx = victim.getCenterPixelX(true);
            int vy = victim.getCenterPixelY(true);
            this.projectile.newEnergyBeam(this.towerCenterX, this.towerCenterY, vx, vy);
            // The ring was 40 and got lost in the background of a fight. 56 is still less
            // than a tile across by eye, but the capture is now visible from the corner of the eye.
            this.projectile.newConstrictingEnergyRing(vx, vy, 56, 0.35f,
                    ParticleModule.ParticleSet.MAGIC_PURPLE, ParticleModule.ParticleSet.MAGIC_BLUE);
            this.projectile.newGroundStatic(vx, vy, ParticleModule.ParticleSet.MAGIC_PURPLE);
            // A flash at the tower itself: before, a frame did not show WHICH of the
            // buildings fired, especially when two stand side by side.
            this.projectile.newExpandingEnergyTrail(this.towerCenterX, this.towerCenterY,
                    ParticleModule.ParticleSet.MAGIC_PURPLE);
            this.particle.newParticleGroup((float) vx, (float) vy,
                    ParticleModule.ParticleGroup.MAGIC_SMOKE, ParticleModule.ParticleSet.MAGIC_PURPLE);
            this.sound.playSound(SoundModule.SoundType.MAGIC_RECALL, (float) vx, (float) vy);
        } catch (Throwable ignored) {
            // cosmetics have no right to crash the game
        }
    }

    /**
     * Arrival at the gate.
     *
     * Before, there was a single small flash at the gate here, and the main thing was not
     * visible at all: THE TRANSFER ITSELF. The mob vanished in one place and appeared in
     * another with no link between the points, so from the outside it read as
     * "the monster went somewhere", not as the work of a particular tower.
     *
     * Now we draw the trajectory as a beam from the capture point to the gate and a ring on
     * arrival. The gate itself then plays its own part in sacrificeToCullisGate, so
     * the addition is deliberately short: one line and one ring, no fireworks.
     */
    private void runArrivalEffects(ObjectBase gate, int fromX, int fromY) {
        try {
            int gx = gate.getFunctionalXOnMap() * 16 + 8;
            int gy = gate.getFunctionalYOnMap() * 16 + 8;
            this.projectile.newEnergyBeam(fromX, fromY, gx, gy);
            this.projectile.newSmallBlast(gx, gy, ParticleModule.ParticleSet.MAGIC_PURPLE);
            this.projectile.newConstrictingEnergyRing(gx, gy, 48, 0.5f,
                    ParticleModule.ParticleSet.MAGIC_BLUE, ParticleModule.ParticleSet.MAGIC_PURPLE);
        } catch (Throwable ignored) {
        }
    }

    /** Sanctuary rescue: a green response, so it is not confused with capturing an enemy. */
    private void runRescueEffects(MobBase who, OrderedPair to) throws SlickException {
        try {
            int fx = who.getCenterPixelX(true);
            int fy = who.getCenterPixelY(true);
            int tx = to.getX() * 16 + 8;
            int ty = to.getY() * 16 + 8;
            this.projectile.newEnergyBeam(fx, fy, tx, ty);
            this.projectile.newConstrictingEnergyRing(tx, ty, 40, 0.35f,
                    ParticleModule.ParticleSet.MAGIC_GREEN, ParticleModule.ParticleSet.WHITE);
            this.projectile.newGroundStatic(fx, fy, ParticleModule.ParticleSet.MAGIC_GREEN);
            this.sound.playSound(SoundModule.SoundType.MAGIC_HEAL, (float) tx, (float) ty);
        } catch (Throwable ignored) {
        }
    }

    private int branch() {
        if (this.towerFlags == null) {
            return Tilta.BRANCH_NONE;
        }
        return SoulAnchorTowerHeadFlags.branchIndex(this.towerFlags.getTowerUpgradeStage());
    }

    /**
     * Toll: the same sacrifice, but more profitable and safer.
     *
     * Vanilla sacrificeToCullisGate awards essence as
     * (level * expMultiplier + experience) / 25 * 4 and adds
     * level * (251 + rand(250)) instability to the gate, capped at 2000. We do not touch
     * the method itself: the bonus is dropped as separate essence, and part of the instability
     * is taken back, computed from how much was actually added.
     */
    private void runToll(ObjectBase gate, int instabilityBefore, int vanillaEssence) throws SlickException {
        int added = gate.getInstabilityAmount() - instabilityBefore;
        if (added > 0) {
            int keep = added * Tilta.tollInstabilityPercent() / 100;
            int refund = added - keep;
            if (refund > 0) {
                gate.increaseCullisGateInstability(-refund);
            }
        }
        int amount = tollEssence(vanillaEssence, Tilta.tollEssenceBonusPercent());
        if (amount <= 0) {
            return;
        }
        rtr.mobs.essence.EssenceModule essence = (rtr.mobs.essence.EssenceModule)
                rtr.states.StateBase.getModule(rtr.ModuleBase.ModuleType.ESSENCE);
        if (essence == null) {
            return;
        }
        // Orbs of at most 16, as the gate itself hands out: a big orb would look
        // foreign, and the total is the same.
        int x = gate.getFunctionalXOnMap() * 16 + 8;
        int y = gate.getFunctionalYOnMap() * 16 + 8;
        while (amount > 0) {
            int orb = amount > 16 ? 16 : amount;
            essence.newEssence(x, y, orb, 1);
            amount -= orb;
        }
    }

    /**
     * How much essence vanilla gives for a mob in the gate, character for character as in
     * ObjectBase.sacrificeToCullisGate(ResourceBase, MobBase):
     *
     *     essenceAmount = (level * experienceMultiplier + experience) / 25;
     *     essenceAmount *= 4;
     *
     * Integer division BEFORE multiplying by 4: that is how vanilla does it, and only then
     * does the toll percentage match what the player sees flying out of the gate.
     * All vanilla monsters have experienceMultiplier = 50, so a level-1
     * monster with no experience gives 8, a level-5 one 40.
     */
    static int sacrificeEssence(MobBase m) {
        try {
            if (m == null || m.getMobFlags() == null) {
                return 0;
            }
            int raw = (m.getLevel() * m.getMobFlags().getExperienceMultiplier() + m.getExperience()) / 25;
            return raw <= 0 ? 0 : raw * 4;
        } catch (Throwable t) {
            Tilta.warnOnce("soulAnchor.sacrificeEssence", t);
            return 0;
        }
    }

    /**
     * Toll (2.14.3): exactly percent percent of the vanilla payout, rounded to
     * the nearest.
     *
     * Before, the bonus was fixed (1 + percent / 25 orbs of 4, i.e. 12
     * at 50): the key was called "percent" but was not a percentage: for a level-10
     * monster "+50%" gave the same 12 out of 80. The excuse in the comment was "the payout
     * cannot be computed, sacrificeToCullisGate returns nothing", but the formula
     * in vanilla is open and depends only on the mob, and we hold the mob before the sacrifice.
     */
    public static int tollEssence(int vanillaEssence, int percent) {
        if (vanillaEssence <= 0 || percent <= 0) {
            return 0;
        }
        long v = Math.round((double) vanillaEssence * (double) percent / 100.0);
        return v > 100000L ? 100000 : (int) v;
    }

    /**
     * Sanctuary: pulls a badly wounded ally out of harm's way.
     *
     * "Farther from the threat" is computed not by eye but from the vanilla threat map
     * MapThreatMap: every monster writes +10 into it within radius 10, corruption towers +10
     * over their range, and corruption tiles are pinned at 127. We look within the tower's
     * radius for the tile with the least threat and move the ally there with the same
     * MobBase.move() the tower uses to throw victims into the gate.
     */
    private void runSanctuary(int radius) {
        try {
            int threshold = Tilta.sanctuaryHitPointsPercent();
            ArrayList<MobBase> nearby =
                    this.mob.getMobsNearby(this.towerX, this.towerY, radius, MobBase.MobGroup.VILLAGER);
            if (nearby == null || nearby.isEmpty()) {
                return;
            }
            MobBase worst = null;
            int worstPercent = threshold;
            for (MobBase m : nearby) {
                if (m == null || m.isDead() || !m.isAvailable()) {
                    continue;
                }
                // rescue only those under threat right now: a wounded ally at rest heals,
                // and yanking it to the edge of the circle every cycle does harm
                if (this.map.getMapThreatMap().getThreatMap()[m.getTileX()][m.getTileY()] <= 0) {
                    continue;
                }
                int max = m.getHitPointsMax();
                if (max <= 0) {
                    continue;
                }
                int percent = m.getHitPoints() * 100 / max;
                if (percent < worstPercent) {
                    worstPercent = percent;
                    worst = m;
                }
            }
            if (worst == null) {
                return;
            }
            OrderedPair safe = this.findSafeTile(worst);
            if (safe == null) {
                return;
            }
            this.runRescueEffects(worst, safe);
            worst.move(safe);
        } catch (Throwable ignored) {
            // a rescue must not crash the game
        }
    }

    /** The tile with the least threat in the tower radius that the wounded ally can actually reach. */
    private OrderedPair findSafeTile(MobBase who) {
        byte[][] threat = this.map.getMapThreatMap().getThreatMap();
        int radius = this.tiltaRadius();
        OrderedPair best = null;
        int bestThreat = Integer.MAX_VALUE;
        ArrayList<OrderedPair> tiles = Utilities.getAllCoordinatesWithin(this.towerX, this.towerY, radius);
        if (tiles == null) {
            return null;
        }
        for (int i = 0; i < tiles.size(); i++) {
            OrderedPair o = tiles.get(i);
            if (o == null || Utilities.isOutOfBoundsOfUsableMap(o.getX(), o.getY())) {
                continue;
            }
            if (!who.canReach(o)) {
                continue; // pointless to teleport into a pocket with no way out
            }
            int value = threat[o.getX()][o.getY()];
            if (value < bestThreat) {
                bestThreat = value;
                best = o;
                if (value <= 0) {
                    break; // zero threat: it will not get any better
                }
            }
        }
        return best;
    }

    /**
     * A short status line for the panel: how many gates, their total load,
     * the real throughput and the reason for idling.
     *
     * Everything is computed OVER ALL gates in range, and this is not pedantry. The previous
     * version took one gate and lied more the more gates were built:
     * it showed the pace for one (with four it is four times higher), the wait
     * for one too (but you have to wait for whichever frees up FIRST), and the load
     * of the coldest one (while a hot one nearby could be at the cap).
     *
     * About the pace itself: a gate sheds instability strictly 1 per tick, i.e.
     * 3600 per minute, REGARDLESS of the cap. So the sustained pace is
     * 3600 * (number of gates) / victim cost, and the mode does not move it: the mode
     * buys a burst. But there is a second cap, the tower's own: it does not fire more often
     * than once per period with any number of gates. We show the SMALLER of the
     * two, because the bottleneck can be on either side.
     */
    /**
     * The tower's working radius: the nominal one multiplied by the aura radius (TILTA-PATCH-23).
     *
     * One method for all places: the cycle, the shelter search and the panel line. Before, these
     * were three copies of the same call, and any radius change would drift apart between
     * the mechanics and what the player sees.
     */
    private int tiltaRadius() {
        // 2.14.3: the global tower.range.multiplier knob applies too.
        //
        // SoulAnchorTowerHeadFlags puts MONSTER into targetMobGroups precisely so
        // that the patched TowerHeadFlags.getDistance() multiplies the radius by it, and
        // the circle on selection and in the menu is drawn already multiplied. But the mechanics
        // took the nominal soulAnchorRadius() without the multiplier: at range=1.5 the tower
        // drew 15 but worked at 10. The formula here is exactly the same as in
        // getDistance (scaleUp with the same multiplier), only the radius value is
        // live rather than captured when the flags were created.
        int base = Tilta.scaleUp(Tilta.soulAnchorRadius(), Tilta.towerRangeMultiplier());
        return Tilta.auraScaledRadius(this.tower.getID(), base);
    }

    public String tiltaGateStatus() {
        try {
            int radius = this.tiltaRadius();
            int limit = this.gateLimit();
            int cheapest = this.cheapestVictimCost(radius);

            // One pass over all gates in range:
            // [0] how many, [1] sum of instability, [2] sum of scales,
            // [3] minimum wait in ticks, [4] whether the prey fits anywhere at all
            long[] s = this.scanGates(radius, limit, cheapest);
            int count = (int) s[0];
            if (count == 0) {
                return "no gate in range";
            }
            long sumMax = s[2];
            StringBuilder out = new StringBuilder();
            // The cap is NOT repeated here: it is one line above, in the mode
            // caption. The player complained about exactly this: percentages in two lines
            // meant different things but looked the same.
            out.append(count).append(count == 1 ? " gate" : " gates");
            if (sumMax > 0) {
                out.append(", at ").append((int) (s[1] * 100L / sumMax)).append("%");
            }

            int cost = this.typicalVictimCost(radius);
            if (cost > 0) {
                // 3600 = 60 ticks per second * 60 seconds, the instability ONE gate
                // manages to shed; gates cool down independently
                long byGates = 36000L * count / cost;
                // the tower's own cap: one cycle, one soul
                // (Maw sometimes takes two, hence the correction for its chance)
                int period = Tilta.scaleDelay(Tilta.soulAnchorPeriodTicks(this.stage()),
                        Tilta.towerAttackSpeedMultiplier());
                long byTower = period > 0 ? 36000L / period : Long.MAX_VALUE;
                if (this.branch() == Tilta.BRANCH_FIRE) {
                    byTower = byTower * (100L + Tilta.mawSecondVictimPercent()) / 100L;
                }
                long rate = byGates < byTower ? byGates : byTower;
                out.append(", ").append(rate / 10).append(".").append(rate % 10).append("/min");
            }

            // The reason for idling, if any. Checks go from the most
            // "hopeless" to the most temporary, so the player sees the main thing.
            int price = Tilta.soulAnchorEssencePerSoul();
            if (price > 0 && this.tower != null && this.tower.getEnergy() < price) {
                out.append(", no essence");
            } else if (cheapest > 0 && s[4] == 0L) {
                // the prey will not fit into any gate even when empty: the cap is the issue
                out.append(", need ").append((int) s[3]).append("%+");
            } else if (cheapest > 0 && s[3] > 0L) {
                // decay goes exactly 1 per tick, so the wait is that many ticks
                out.append(", waiting ").append((int) (s[3] / 60L)).append("s");
            }
            return out.toString();
        } catch (Throwable t) {
            return "";
        }
    }

    /**
     * One pass over the gates in range. Returns an array, not an object, to avoid
     * producing garbage: the method is called from panel rendering every frame.
     *
     * [0] how many gates are in range
     * [1] sum of their current instability
     * [2] sum of their scales
     * [3] if the prey fits anywhere, the minimum wait in ticks;
     *     if nowhere, the minimum cap in percent at which it would fit
     * [4] 1 if the prey fits into some gate at this cap
     */
    private long[] scanGates(int radius, int limit, int cheapest) {
        long[] out = new long[] {0L, 0L, 0L, 0L, 0L};
        long minWait = Long.MAX_VALUE;
        long minNeed = Long.MAX_VALUE;
        try {
            ArrayList<ObjectBase> all = this.object.getObjectsArrayList();
            if (all == null) {
                return out;
            }
            for (int i = 0; i < all.size(); i++) {
                ObjectBase o = all.get(i);
                if (o == null || o.getObjectFlags() == null || !o.getObjectFlags().isCullisGate()) {
                    continue;
                }
                int dx = o.getFunctionalXOnMap() - this.towerX;
                int dy = o.getFunctionalYOnMap() - this.towerY;
                if (Math.abs(dx) > radius || Math.abs(dy) > radius) {
                    continue;
                }
                out[0]++;
                int max = o.getObjectFlags().getInstabilityAmountMax();
                int current = o.getInstabilityAmount();
                out[1] += current;
                out[2] += max;
                if (max <= 0 || cheapest <= 0) {
                    out[4] = 1L; // a gate without a scale accepts anything
                    minWait = 0L;
                    continue;
                }
                int cap = max * limit / 100;
                if (cheapest > cap) {
                    // the prey will not fit into this gate even when empty: compute which
                    // cap that needs, and take the most lenient among the gates
                    long need = ((long) cheapest * 100L + max - 1L) / max;
                    if (need < minNeed) {
                        minNeed = need;
                    }
                    continue;
                }
                out[4] = 1L;
                long wait = (long) current + cheapest - cap;
                if (wait < 0L) {
                    wait = 0L;
                }
                if (wait < minWait) {
                    minWait = wait;
                }
            }
        } catch (Throwable ignored) {
            return out;
        }
        if (out[4] == 1L) {
            out[3] = minWait == Long.MAX_VALUE ? 0L : minWait;
        } else {
            out[3] = minNeed == Long.MAX_VALUE ? 0L : minNeed;
        }
        return out;
    }

    /** The coldest gate in range, ignoring the cap: this is for the panel. */
    private ObjectBase coolestGate(int radius) {
        ObjectBase best = null;
        long bestLoad = Long.MAX_VALUE;
        try {
            ArrayList<ObjectBase> all = this.object.getObjectsArrayList();
            if (all == null) {
                return null;
            }
            for (int i = 0; i < all.size(); i++) {
                ObjectBase o = all.get(i);
                if (o == null || o.getObjectFlags() == null || !o.getObjectFlags().isCullisGate()) {
                    continue;
                }
                int dx = o.getFunctionalXOnMap() - this.towerX;
                int dy = o.getFunctionalYOnMap() - this.towerY;
                if (Math.abs(dx) > radius || Math.abs(dy) > radius) {
                    continue;
                }
                int max = o.getObjectFlags().getInstabilityAmountMax();
                long load = max > 0 ? (long) o.getInstabilityAmount() * 100L / (long) max : 0L;
                if (load < bestLoad) {
                    bestLoad = load;
                    best = o;
                }
            }
        } catch (Throwable ignored) {
            return best;
        }
        return best;
    }

    /** The worst roll for the CHEAPEST prey in range: the tower will take it first. */
    private int cheapestVictimCost(int radius) {
        try {
            ArrayList<MobBase> nearby =
                    this.mob.getMobsNearby(this.towerX, this.towerY, radius, MobBase.MobGroup.MONSTER);
            if (nearby == null) {
                return 0;
            }
            int best = 0;
            for (int i = 0; i < nearby.size(); i++) {
                MobBase m = nearby.get(i);
                if (m == null || m.isDead()) {
                    continue;
                }
                int cost = instabilityCost(m);
                if (best == 0 || cost < best) {
                    best = cost;
                }
            }
            return best;
        } catch (Throwable t) {
            return 0;
        }
    }

    /** Cost of a typical victim: the average level of monsters currently in range. */
    private int typicalVictimCost(int radius) {
        try {
            ArrayList<MobBase> nearby =
                    this.mob.getMobsNearby(this.towerX, this.towerY, radius, MobBase.MobGroup.MONSTER);
            int sum = 0;
            int n = 0;
            if (nearby != null) {
                for (int i = 0; i < nearby.size(); i++) {
                    MobBase m = nearby.get(i);
                    if (m != null && !m.isDead()) {
                        sum += m.getLevel();
                        n++;
                    }
                }
            }
            int level = n > 0 ? sum / n : 1;
            if (level < 1) {
                level = 1;
            }
            // the average roll, not the worst: this is a pace estimate, not a guarantee
            long cost = (long) level * 376L;
            return cost > 2000L ? 2000 : (int) cost;
        } catch (Throwable t) {
            return 0;
        }
    }

    /**
     * How much instability the gate will get for this victim, on the worst roll.
     *
     * Vanilla formula from ObjectBase.sacrificeToCullisGate:
     *   instability = level * (251 + randomInt(250)), but no more than 2000.
     * We use the upper bound, otherwise an unlucky roll will break through the cap.
     */
    private static int instabilityCost(MobBase victim) {
        if (victim == null) {
            return 0;
        }
        long worst = (long) victim.getLevel() * 501L;
        return worst > 2000L ? 2000 : (int) worst;
    }

    /**
     * A Cullis Gate in range that can take the victim WITHOUT GOING over the cap.
     *
     * Checking only the current level is not enough, and this was a real hole: one
     * victim adds up to 2000 out of 8000, i.e. a quarter of the scale at once. With
     * a 45% cap the gate ended up at 70% after feeding and for another 1600 ticks, i.e.
     * 27 seconds, stayed above the 50% storm threshold. That is what the player saw:
     * gates were fed every few seconds and dropped in health, because
     * lightning hits everything within two tiles for 25-49 damage, and the gate stands
     * at the epicenter. Below 10% health the gate also force-casts EARTHQUAKE.
     *
     * So the margin is computed AHEAD: current + worst roll <= cap.
     * isCullisGate() catches both the regular gate and the Ancient one.
     */
    private ObjectBase findGate(int radius, int incoming) {
        ObjectBase best = null;
        long bestDist = Long.MAX_VALUE;
        // the cap comes from the building itself: the player tunes it with a button in the panel,
        // the value survives an upgrade and goes into the save
        int limit = this.gateLimit();
        long bestLoad = Long.MAX_VALUE;
        ArrayList<ObjectBase> all = this.object.getObjectsArrayList();
        if (all == null) {
            return null;
        }
        for (int i = 0; i < all.size(); i++) {
            ObjectBase o = all.get(i);
            if (o == null || o.getObjectFlags() == null || !o.getObjectFlags().isCullisGate()) {
                continue;
            }
            int max = o.getObjectFlags().getInstabilityAmountMax();
            if (max > 0 && ((long) o.getInstabilityAmount() + (long) incoming) * 100L > (long) max * (long) limit) {
                continue; // with this victim the gate would go over the cap: do not feed
            }
            int dx = o.getFunctionalXOnMap() - this.towerX;
            int dy = o.getFunctionalYOnMap() - this.towerY;
            if (Math.abs(dx) > radius || Math.abs(dy) > radius) {
                continue;
            }
            // Take the LEAST loaded gate, not the nearest: with several
            // gates the load is spread out, and none hangs at the cap,
            // where the storm begins. Distance is only a tie-breaker.
            long load = max > 0 ? (long) o.getInstabilityAmount() * 100L / (long) max : 0L;
            long d = (long) dx * dx + (long) dy * dy;
            if (load < bestLoad || (load == bestLoad && d < bestDist)) {
                bestLoad = load;
                bestDist = d;
                best = o;
            }
        }
        return best;
    }

    /**
     * A random live monster in range, except those already given to the gate this cycle.
     * Random, not the nearest: the tower's author asked for that.
     */
    private MobBase pickVictim(int radius, int headroom, ArrayList<MobBase> taken) {
        ArrayList<MobBase> nearby =
                this.mob.getMobsNearby(this.towerX, this.towerY, radius, MobBase.MobGroup.MONSTER);
        if (nearby == null || nearby.isEmpty()) {
            return null;
        }
        ArrayList<MobBase> alive = new ArrayList<MobBase>();
        for (int i = 0; i < nearby.size(); i++) {
            MobBase m = nearby.get(i);
            if (m == null || m.isDead() || taken.contains(m)) {
                continue;
            }
            // Filter out those that certainly will not fit into the gate's remaining room. Cost
            // grows with level, so at a hot gate the tower takes small fry instead of
            // idling while waiting for room for a seasoned one.
            if (instabilityCost(m) > headroom) {
                continue;
            }
            alive.add(m);
        }
        if (alive.isEmpty()) {
            return null;
        }
        return alive.get(Utilities.randomInt(alive.size()));
    }

    /**
     * The largest room left before the cap among gates in range.
     *
     * A gate without an instability scale (max <= 0) has no limits; then
     * the room is infinite.
     */
    private int bestHeadroom(int radius) {
        int best = 0;
        try {
            int limit = this.gateLimit();
            ArrayList<ObjectBase> all = this.object.getObjectsArrayList();
            if (all == null) {
                return 0;
            }
            for (int i = 0; i < all.size(); i++) {
                ObjectBase o = all.get(i);
                if (o == null || o.getObjectFlags() == null || !o.getObjectFlags().isCullisGate()) {
                    continue;
                }
                int dx = o.getFunctionalXOnMap() - this.towerX;
                int dy = o.getFunctionalYOnMap() - this.towerY;
                if (Math.abs(dx) > radius || Math.abs(dy) > radius) {
                    continue;
                }
                int max = o.getObjectFlags().getInstabilityAmountMax();
                if (max <= 0) {
                    return Integer.MAX_VALUE;
                }
                int room = max * limit / 100 - o.getInstabilityAmount();
                if (room > best) {
                    best = room;
                }
            }
        } catch (Throwable ignored) {
            return 0;
        }
        return best;
    }

    /** This tower's cap: the one set by the player, otherwise from the config. */
    private int gateLimit() {
        return this.tower == null
                ? Tilta.soulAnchorMaxGateInstabilityPercent()
                : this.tower.getTiltaGateLimit();
    }
}
