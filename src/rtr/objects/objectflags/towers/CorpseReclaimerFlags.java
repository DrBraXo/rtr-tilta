package rtr.objects.objectflags.towers;

import rtr.PerkModule;
import rtr.font.Text;
import rtr.map.MapTilesLoader;
import rtr.mobs.MobBase;
import rtr.objects.ObjectBase;
import rtr.objects.objectflags.ObjectFlags;
import rtr.objects.towerhead.TowerBase;
import rtr.resources.ResourceModule;
import rtr.tilta.Tilta;
import rtr.tilta.TiltaText;
import rtr.utilities.OrderedPair;

/**
 * Corpse Reclaimer economy. Cheaper than the beacon and without the Essence Collector
 * requirement: the tower does not spend essence, it produces it, and requiring a collector
 * would be a closed loop. It is held back by its crystal cost and by being useful only
 * where corpses actually pile up.
 */
public class CorpseReclaimerFlags extends ObjectFlags {

    public CorpseReclaimerFlags(MapTilesLoader.TileSet currentType, ObjectBase.ObjectSubType subType) {
        super(currentType, subType);
    }

    @Override
    protected void configBasics() {
        this.baseType = MapTilesLoader.TileSet.CORPSE_RECLAIMER;
        this.width = 2;
        this.height = 2;
        String systemName = "corpseReclaimer";
        this.baseName = TiltaText.get("object.building." + systemName + ".base.name");
        // Cost: the cheap half of the pair. The reclaimer is economy, not power: it pays
        // for itself with essence from corpses and consumes nothing on an ongoing basis.
        // Reference: Crystal Motivator (ROCK 4, CUT_STONE 24, CRYSTAL 8), the cheapest
        // building of the magic category; we are slightly more expensive.
        // No wood on purpose: the vanilla magic category is built on rock and
        // crystals (ROCK / CUT_STONE / CRYSTAL / CRYLITHIUM) and does not use WOOD.
        // CUT_STONE requires a stonecutter, so it cannot be built until mid-game.
        // Upgrades: radius and pace grow, so the cost grows about 1.4 and 1.9 times.
        switch (this.currentType) {
            case CORPSE_RECLAIMER_UPGRADE_1:
                this.name = TiltaText.get("object.building." + systemName + ".base.name");
                this.description = TiltaText.get("object.building." + systemName + ".base.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 44);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CUT_STONE, 28);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 18);
                break;
            case CORPSE_RECLAIMER_UPGRADE_2:
                this.name = TiltaText.get("object.building." + systemName + ".established.name");
                this.description = TiltaText.get("object.building." + systemName + ".established.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 56);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CUT_STONE, 40);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 26);
                break;
            // TILTA: fourth tier. All three branches cost the same, the way the
            // vanilla FIRE/POISON/ICE fork works: only the specialization differs
            // there, not the price.
            case CORPSE_RECLAIMER_UPGRADE_3_FIRE:
                this.name = TiltaText.get("object.building." + systemName + ".fire.name");
                this.description = TiltaText.get("object.building." + systemName + ".fire.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 76);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CUT_STONE, 56);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 38);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 12);
                break;
            case CORPSE_RECLAIMER_UPGRADE_3_ICE:
                this.name = TiltaText.get("object.building." + systemName + ".ice.name");
                this.description = TiltaText.get("object.building." + systemName + ".ice.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 76);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CUT_STONE, 56);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 38);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 12);
                break;
            case CORPSE_RECLAIMER_UPGRADE_3_POISON:
                this.name = TiltaText.get("object.building." + systemName + ".poison.name");
                this.description = TiltaText.get("object.building." + systemName + ".poison.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 76);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CUT_STONE, 56);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 38);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 12);
                break;
            default:
                this.name = TiltaText.get("object.building." + systemName + ".makeshift.name");
                this.description = TiltaText.get("object.building." + systemName + ".makeshift.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 32);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CUT_STONE, 20);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 12);
                break;
        }
        // Works with essence: like Crystal Motivator, it asks for a collector nearby.
        // This is a hint, not a ban: the game only draws a label over the building.
        this.requiredSupportBuildings.add(new MapTilesLoader.TileSet[]{MapTilesLoader.TileSet.ESSENCE_COLLECTOR});
        this.allowDismantle = true;
        this.allowPause = true;
    }

    @Override
    protected void configConstruction() {
        this.mobGroup = MobBase.MobGroup.VILLAGER;
        // While an UPGRADE is being built, the building keeps working at the previous
        // stage. towerUpgradeStage alone is not enough for that, and this was a real
        // hole: without towerType the panel considered it a non-tower, the priority and
        // gate cap buttons disappeared, and baseRange dropped to zero, i.e. during the
        // upgrade the radius and corruption resistance disappeared. Vanilla
        // BowTowerFlags re-declares exactly the same set of fields here and likewise
        // hides it behind a "this is not the very first construction" check.
        if (this.currentType != MapTilesLoader.TileSet.CORPSE_RECLAIMER) {
            this.baseDesirability = -2;
            this.towerCoordinates = OrderedPair.getOrderedPair(0, 0);
            this.towerType = TowerBase.TowerType.CORPSE_RECLAIMER;
        }
        switch (this.currentType) {
            case CORPSE_RECLAIMER_UPGRADE_1:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.BASE;
                    this.baseRange = Tilta.reclaimerRadius(0);
                break;
            case CORPSE_RECLAIMER_UPGRADE_2:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_1;
                    this.baseRange = Tilta.reclaimerRadius(1);
                break;
            case CORPSE_RECLAIMER_UPGRADE_3_FIRE:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_2;
                    this.baseRange = Tilta.reclaimerRadius(2);
                break;
            case CORPSE_RECLAIMER_UPGRADE_3_ICE:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_2;
                    this.baseRange = Tilta.reclaimerRadius(2);
                break;
            case CORPSE_RECLAIMER_UPGRADE_3_POISON:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_2;
                    this.baseRange = Tilta.reclaimerRadius(2);
                break;
            default:
                break;
        }
    }

    @Override
    protected void configBuilt() {
        this.mobGroup = MobBase.MobGroup.VILLAGER;
        this.baseDesirability = -2;
        this.towerCoordinates = OrderedPair.getOrderedPair(0, 0);
        this.towerType = TowerBase.TowerType.CORPSE_RECLAIMER;
        switch (this.currentType) {
            case CORPSE_RECLAIMER_UPGRADE_1:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_1;
                this.canUpgrade = true;
                this.nextUpgradeType = MapTilesLoader.TileSet.CORPSE_RECLAIMER_UPGRADE_2;
                this.baseRange = Tilta.reclaimerRadius(1);
                break;
            case CORPSE_RECLAIMER_UPGRADE_2:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_2;
                this.baseRange = Tilta.reclaimerRadius(2);
                // TILTA: the fourth-tier fork. Three slots is the engine limit:
                // ObjectFlags has exactly three nextUpgradeType fields.
                this.canUpgrade = true;
                this.nextUpgradeType = MapTilesLoader.TileSet.CORPSE_RECLAIMER_UPGRADE_3_FIRE;
                this.nextUpgradeType2 = MapTilesLoader.TileSet.CORPSE_RECLAIMER_UPGRADE_3_ICE;
                this.nextUpgradeType3 = MapTilesLoader.TileSet.CORPSE_RECLAIMER_UPGRADE_3_POISON;
                break;
            case CORPSE_RECLAIMER_UPGRADE_3_FIRE:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.FIRE;
                this.baseRange = Tilta.reclaimerRadius(3, Tilta.BRANCH_FIRE);
                break;
            case CORPSE_RECLAIMER_UPGRADE_3_ICE:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.ICE;
                this.baseRange = Tilta.reclaimerRadius(3, Tilta.BRANCH_ICE);
                break;
            case CORPSE_RECLAIMER_UPGRADE_3_POISON:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.POISON;
                this.baseRange = Tilta.reclaimerRadius(3, Tilta.BRANCH_THIRD);
                break;
            default:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.BASE;
                this.canUpgrade = true;
                this.nextUpgradeType = MapTilesLoader.TileSet.CORPSE_RECLAIMER_UPGRADE_1;
                this.baseRange = Tilta.reclaimerRadius(0);
                break;
        }
        // hasFillArt is NOT set here, and that matters.
        // Our sprite sheet has one column (32x256), while the FILL_PHASE_1..4 phases
        // exist only in the two-column layout. With hasFillArt=true
        // ObjectBase.updateBuilt() switched the building into a fill phase, the map wrote
        // an unregistered GID (startGID + 500), and getTileLayer crashed with an NPE:
        // a hard game crash as soon as essence reached the building.
        // Vanilla Crystal Motivator, with the same sheet, does not set the flag either.
    }

    @Override
    protected void configPerkAdjustments() {
        this.perkAdjustment(PerkModule.PerkType.EFFICIENT_CONSTRUCTION);
    }
}
