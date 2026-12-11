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
 * Economy and requirements of Support Beacon.
 *
 * Balance idea: the beacon is not limited by invented numbers, it feeds on essence,
 * and the consumption grows with the number of covered towers. Hence:
 *   - a mandatory ESSENCE_COLLECTOR in support (like upgrade-3 towers);
 *   - canAcceptEssence + energyMax; without essence the aura simply does not work;
 *   - the cost is in a late resource (crylithium), so it does not appear at the start;
 *   - baseDesirability -4, twice as bad as a regular tower: the beacon uglifies the
 *     village and reduces the inflow of nomads.
 */
public class SupportBeaconFlags extends ObjectFlags {

    /**
     * Upgrade stages work like in vanilla multi-stage towers:
     * one flags class for all stages, told apart by currentType.
     * configConstruction sets the PREVIOUS stage: while the upgrade is being built,
     * the tower keeps working at the old level, exactly as in vanilla.
     */

    public SupportBeaconFlags(MapTilesLoader.TileSet currentType, ObjectBase.ObjectSubType subType) {
        super(currentType, subType);
    }

    @Override
    protected void configBasics() {
        this.baseType = MapTilesLoader.TileSet.SUPPORT_BEACON;
        this.width = 2;
        this.height = 2;
        String systemName = "supportBeacon";
        this.baseName = TiltaText.get("object.building." + systemName + ".base.name");
        // Asks for an altar nearby, not a collector: the beacon lives on essence all the
        // time, and by design it is deeper in the tree than the corpse reclaimer.
        this.requiredSupportBuildings.add(new MapTilesLoader.TileSet[]{MapTilesLoader.TileSet.ESSENCE_ALTAR});
        // Cost: the expensive half of the pair. The beacon is a force multiplier for the
        // whole defense cluster plus a constant essence drain, so it should cost like
        // a late building, not like a mid-tier tower.
        // Reference: the top Essence Collector upgrade: ROCK 40, CUT_STONE 48,
        // CRYSTAL 32, CRYLITHIUM 16, IRON_INGOT 4. We are roughly there.
        // Overlap with the reclaimer is only in ROCK/CUT_STONE/CRYSTAL, while
        // CRYLITHIUM and iron are only here: the branches are visible from the cost.
        // Upgrades cost about 1.3 and 1.7 times the base: they only add
        // radius and aura strength, not a new mechanic.
        switch (this.currentType) {
            case SUPPORT_BEACON_UPGRADE_1:
                this.name = TiltaText.get("object.building." + systemName + ".base.name");
                this.description = TiltaText.get("object.building." + systemName + ".base.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 32);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CUT_STONE, 52);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 44);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 20);
                this.resourceBaseValues.put(ResourceModule.ResourceType.IRON_INGOT, 12);
                break;
            case SUPPORT_BEACON_UPGRADE_2:
                this.name = TiltaText.get("object.building." + systemName + ".established.name");
                this.description = TiltaText.get("object.building." + systemName + ".established.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 40);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CUT_STONE, 68);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 60);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 28);
                this.resourceBaseValues.put(ResourceModule.ResourceType.IRON_INGOT, 16);
                break;
            // TILTA: fourth tier. All three branches cost the same, the way the
            // vanilla FIRE/POISON/ICE fork works: only the specialization differs
            // there, not the price.
            case SUPPORT_BEACON_UPGRADE_3_FIRE:
                this.name = TiltaText.get("object.building." + systemName + ".fire.name");
                this.description = TiltaText.get("object.building." + systemName + ".fire.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 56);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CUT_STONE, 92);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 84);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 40);
                this.resourceBaseValues.put(ResourceModule.ResourceType.IRON_INGOT, 24);
                break;
            case SUPPORT_BEACON_UPGRADE_3_ICE:
                this.name = TiltaText.get("object.building." + systemName + ".ice.name");
                this.description = TiltaText.get("object.building." + systemName + ".ice.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 56);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CUT_STONE, 92);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 84);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 40);
                this.resourceBaseValues.put(ResourceModule.ResourceType.IRON_INGOT, 24);
                break;
            case SUPPORT_BEACON_UPGRADE_3_LIGHTNING:
                this.name = TiltaText.get("object.building." + systemName + ".lightning.name");
                this.description = TiltaText.get("object.building." + systemName + ".lightning.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 56);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CUT_STONE, 92);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 84);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 40);
                this.resourceBaseValues.put(ResourceModule.ResourceType.IRON_INGOT, 24);
                break;
            default:
                this.name = TiltaText.get("object.building." + systemName + ".makeshift.name");
                this.description = TiltaText.get("object.building." + systemName + ".makeshift.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 24);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CUT_STONE, 40);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 32);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 14);
                this.resourceBaseValues.put(ResourceModule.ResourceType.IRON_INGOT, 8);
                break;
        }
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
        if (this.currentType != MapTilesLoader.TileSet.SUPPORT_BEACON) {
            this.baseDesirability = -4;
            this.towerCoordinates = OrderedPair.getOrderedPair(0, 0);
            this.towerType = TowerBase.TowerType.SUPPORT_BEACON;
        this.canAcceptEssence = true;
        this.essenceReturnCoordinates = OrderedPair.getOrderedPair(0, 0);
        this.essenceReturnCoordinatesPixelOffset = OrderedPair.getOrderedPair(8, 8);
        this.energyMax = 250;
        }
        switch (this.currentType) {
            case SUPPORT_BEACON_UPGRADE_1:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.BASE;
                    this.baseRange = Tilta.auraRadius(0);
                break;
            case SUPPORT_BEACON_UPGRADE_2:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_1;
                    this.baseRange = Tilta.auraRadius(1);
                break;
            case SUPPORT_BEACON_UPGRADE_3_FIRE:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_2;
                    this.baseRange = Tilta.auraRadius(2);
                break;
            case SUPPORT_BEACON_UPGRADE_3_ICE:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_2;
                    this.baseRange = Tilta.auraRadius(2);
                break;
            case SUPPORT_BEACON_UPGRADE_3_LIGHTNING:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_2;
                    this.baseRange = Tilta.auraRadius(2);
                break;
            default:
                break;
        }
    }

    @Override
    protected void configBuilt() {
        this.mobGroup = MobBase.MobGroup.VILLAGER;
        this.baseDesirability = -4;
        this.towerCoordinates = OrderedPair.getOrderedPair(0, 0);
        this.towerType = TowerBase.TowerType.SUPPORT_BEACON;
        switch (this.currentType) {
            case SUPPORT_BEACON_UPGRADE_1:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_1;
                this.canUpgrade = true;
                this.nextUpgradeType = MapTilesLoader.TileSet.SUPPORT_BEACON_UPGRADE_2;
                this.baseRange = Tilta.auraRadius(1);
                break;
            case SUPPORT_BEACON_UPGRADE_2:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_2;
                this.baseRange = Tilta.auraRadius(2);
                // TILTA: the fourth-tier fork. Three slots is the engine limit:
                // ObjectFlags has exactly three nextUpgradeType fields.
                this.canUpgrade = true;
                this.nextUpgradeType = MapTilesLoader.TileSet.SUPPORT_BEACON_UPGRADE_3_FIRE;
                this.nextUpgradeType2 = MapTilesLoader.TileSet.SUPPORT_BEACON_UPGRADE_3_ICE;
                this.nextUpgradeType3 = MapTilesLoader.TileSet.SUPPORT_BEACON_UPGRADE_3_LIGHTNING;
                break;
            case SUPPORT_BEACON_UPGRADE_3_FIRE:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.FIRE;
                this.baseRange = Tilta.auraRadius(3);
                break;
            case SUPPORT_BEACON_UPGRADE_3_ICE:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.ICE;
                this.baseRange = Tilta.auraRadius(3);
                break;
            case SUPPORT_BEACON_UPGRADE_3_LIGHTNING:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.LIGHTNING;
                this.baseRange = Tilta.auraRadius(3);
                break;
            default:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.BASE;
                this.canUpgrade = true;
                this.nextUpgradeType = MapTilesLoader.TileSet.SUPPORT_BEACON_UPGRADE_1;
                this.baseRange = Tilta.auraRadius(0);
                break;
        }
        this.canAcceptEssence = true;
        this.essenceReturnCoordinates = OrderedPair.getOrderedPair(0, 0);
        this.essenceReturnCoordinatesPixelOffset = OrderedPair.getOrderedPair(8, 8);
        this.energyMax = 250;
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
