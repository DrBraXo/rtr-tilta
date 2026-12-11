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
 * Economy and requirements of Soul Anchor.
 *
 * The base stage cost was set by the tower's author: 30 wood, 20 planks, 15 rock,
 * 5 iron, 30 crylithium and one soul urn. The urn is not there for the number but for
 * the new mechanic: EERIE_VESSEL is the only resource that cannot be dug up with
 * a shovel; occultists fill it from dead villagers. A tower that steals souls
 * into a sacrificial gate should start with one borrowed soul.
 *
 * Upgrades shorten the cooldown (10 -> 8 -> 6 seconds) and cost about 1.4 and
 * 1.9 times more, and the second upgrade asks for a second urn.
 *
 * Requires an ESSENCE_COLLECTOR nearby: the tower works off the gate and essence, and
 * without a collector the essence from victims just spills on the ground. The requirement
 * is a hint: the game only draws a label, it does not forbid building.
 */
public class SoulAnchorFlags extends ObjectFlags {

    /**
     * Essence tank capacity. Larger than the beacon's 250 on purpose: the beacon deducts
     * little and often, the anchor in large chunks at the price of a soul, and with an
     * empty tank it just stands idle. 400 is a dozen-plus victims in reserve, i.e. a couple
     * of minutes of work on four gates without resupply.
     */
    private static final int ENERGY_MAX = 400;

    public SoulAnchorFlags(MapTilesLoader.TileSet currentType, ObjectBase.ObjectSubType subType) {
        super(currentType, subType);
    }

    @Override
    protected void configBasics() {
        this.baseType = MapTilesLoader.TileSet.SOUL_ANCHOR;
        this.width = 2;
        this.height = 2;
        String systemName = "soulAnchor";
        this.baseName = TiltaText.get("object.building." + systemName + ".base.name");
        switch (this.currentType) {
            case SOUL_ANCHOR_UPGRADE_1:
                this.name = TiltaText.get("object.building." + systemName + ".base.name");
                this.description = TiltaText.get("object.building." + systemName + ".base.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.WOOD, 40);
                this.resourceBaseValues.put(ResourceModule.ResourceType.BOARD, 28);
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 24);
                this.resourceBaseValues.put(ResourceModule.ResourceType.IRON_INGOT, 8);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 45);
                this.resourceBaseValues.put(ResourceModule.ResourceType.EERIE_VESSEL, 1);
                break;
            case SOUL_ANCHOR_UPGRADE_2:
                this.name = TiltaText.get("object.building." + systemName + ".established.name");
                this.description = TiltaText.get("object.building." + systemName + ".established.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.WOOD, 56);
                this.resourceBaseValues.put(ResourceModule.ResourceType.BOARD, 40);
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 32);
                this.resourceBaseValues.put(ResourceModule.ResourceType.IRON_INGOT, 12);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 60);
                this.resourceBaseValues.put(ResourceModule.ResourceType.EERIE_VESSEL, 2);
                break;
            // TILTA: fourth tier. All three branches cost the same, the way the
            // vanilla FIRE/POISON/ICE fork works: only the specialization differs
            // there, not the price.
            case SOUL_ANCHOR_UPGRADE_3_FIRE:
                this.name = TiltaText.get("object.building." + systemName + ".fire.name");
                this.description = TiltaText.get("object.building." + systemName + ".fire.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.WOOD, 72);
                this.resourceBaseValues.put(ResourceModule.ResourceType.BOARD, 52);
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 44);
                this.resourceBaseValues.put(ResourceModule.ResourceType.IRON_INGOT, 18);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 85);
                this.resourceBaseValues.put(ResourceModule.ResourceType.EERIE_VESSEL, 3);
                break;
            case SOUL_ANCHOR_UPGRADE_3_ICE:
                this.name = TiltaText.get("object.building." + systemName + ".ice.name");
                this.description = TiltaText.get("object.building." + systemName + ".ice.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.WOOD, 72);
                this.resourceBaseValues.put(ResourceModule.ResourceType.BOARD, 52);
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 44);
                this.resourceBaseValues.put(ResourceModule.ResourceType.IRON_INGOT, 18);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 85);
                this.resourceBaseValues.put(ResourceModule.ResourceType.EERIE_VESSEL, 3);
                break;
            case SOUL_ANCHOR_UPGRADE_3_LIGHTNING:
                this.name = TiltaText.get("object.building." + systemName + ".lightning.name");
                this.description = TiltaText.get("object.building." + systemName + ".lightning.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.WOOD, 72);
                this.resourceBaseValues.put(ResourceModule.ResourceType.BOARD, 52);
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 44);
                this.resourceBaseValues.put(ResourceModule.ResourceType.IRON_INGOT, 18);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 85);
                this.resourceBaseValues.put(ResourceModule.ResourceType.EERIE_VESSEL, 3);
                break;
            default:
                this.name = TiltaText.get("object.building." + systemName + ".makeshift.name");
                this.description = TiltaText.get("object.building." + systemName + ".makeshift.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.WOOD, 30);
                this.resourceBaseValues.put(ResourceModule.ResourceType.BOARD, 20);
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 15);
                this.resourceBaseValues.put(ResourceModule.ResourceType.IRON_INGOT, 5);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 30);
                this.resourceBaseValues.put(ResourceModule.ResourceType.EERIE_VESSEL, 1);
                break;
        }
        this.requiredSupportBuildings.add(new MapTilesLoader.TileSet[]{MapTilesLoader.TileSet.ESSENCE_COLLECTOR});
        this.allowDismantle = true;
        this.allowPause = true;
    }

    @Override
    protected void configConstruction() {
        this.mobGroup = MobBase.MobGroup.VILLAGER;
        // While an UPGRADE is being built, the tower keeps working at the previous stage.
        // towerUpgradeStage alone is not enough for that, and this was a real hole:
        // without towerType the panel considered the building a non-tower, the priority and
        // gate cap buttons disappeared, and baseRange dropped to zero, i.e. during the
        // upgrade the tower stopped projecting its radius and corruption resistance.
        // Vanilla BowTowerFlags re-declares exactly the same set of fields here and
        // likewise hides it behind a "this is not the very first construction" check.
        if (this.currentType != MapTilesLoader.TileSet.SOUL_ANCHOR) {
            this.baseDesirability = -6;
            this.towerCoordinates = OrderedPair.getOrderedPair(0, 0);
            this.towerType = TowerBase.TowerType.SOUL_ANCHOR;
            this.baseRange = Tilta.soulAnchorRadius();
            this.canAcceptEssence = true;
            this.essenceReturnCoordinates = OrderedPair.getOrderedPair(0, 0);
            this.essenceReturnCoordinatesPixelOffset = OrderedPair.getOrderedPair(8, 8);
            this.energyMax = ENERGY_MAX;
        }
        switch (this.currentType) {
            case SOUL_ANCHOR_UPGRADE_1:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.BASE;
                break;
            case SOUL_ANCHOR_UPGRADE_2:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_1;
                break;
            case SOUL_ANCHOR_UPGRADE_3_FIRE:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_2;
                break;
            case SOUL_ANCHOR_UPGRADE_3_ICE:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_2;
                break;
            case SOUL_ANCHOR_UPGRADE_3_LIGHTNING:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_2;
                break;
            default:
                break;
        }
    }

    @Override
    protected void configBuilt() {
        this.mobGroup = MobBase.MobGroup.VILLAGER;
        // Uglifies the village more than the beacon: it is a soul-snatching machine.
        this.baseDesirability = -6;
        this.baseRange = Tilta.soulAnchorRadius();
        this.towerCoordinates = OrderedPair.getOrderedPair(0, 0);
        this.towerType = TowerBase.TowerType.SOUL_ANCHOR;
        // Essence tank: the tower pays from it for every victim, as a vanilla
        // tower pays for a shot and the beacon for its aura. This is the only cost
        // that grows with throughput, and throughput grows with the
        // NUMBER OF GATES. Without it the instability cap stopped limiting anything
        // as soon as a second and third gate were built.
        this.canAcceptEssence = true;
        this.essenceReturnCoordinates = OrderedPair.getOrderedPair(0, 0);
        this.essenceReturnCoordinatesPixelOffset = OrderedPair.getOrderedPair(8, 8);
        this.energyMax = ENERGY_MAX;
        switch (this.currentType) {
            case SOUL_ANCHOR_UPGRADE_1:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_1;
                this.canUpgrade = true;
                this.nextUpgradeType = MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_2;
                break;
            case SOUL_ANCHOR_UPGRADE_2:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_2;
                // TILTA: the fourth-tier fork. Three slots is the engine limit:
                // ObjectFlags has exactly three nextUpgradeType fields.
                this.canUpgrade = true;
                this.nextUpgradeType = MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_3_FIRE;
                this.nextUpgradeType2 = MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_3_ICE;
                this.nextUpgradeType3 = MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_3_LIGHTNING;
                break;
            case SOUL_ANCHOR_UPGRADE_3_FIRE:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.FIRE;
                break;
            case SOUL_ANCHOR_UPGRADE_3_ICE:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.ICE;
                break;
            case SOUL_ANCHOR_UPGRADE_3_LIGHTNING:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.LIGHTNING;
                break;
            default:
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.BASE;
                this.canUpgrade = true;
                this.nextUpgradeType = MapTilesLoader.TileSet.SOUL_ANCHOR_UPGRADE_1;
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
