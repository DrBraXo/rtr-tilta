package rtr.objects.objectflags.towers;

import rtr.PerkModule;
import rtr.map.MapTilesLoader;
import rtr.mobs.MobBase;
import rtr.mobs.jobs.MobJobBase;
import rtr.objects.ObjectBase;
import rtr.objects.objectflags.ObjectFlags;
import rtr.objects.towerhead.TowerBase;
import rtr.resources.ResourceModule;
import rtr.tilta.TiltaCatapult;
import rtr.tilta.TiltaText;
import rtr.utilities.OrderedPair;

/**
 * Water catapult economy (2.19.0): 3x3, its own head, a single upgrade path:
 * BASE -> UPGRADE_1 -> UPGRADE_2 -> ICE, like Static. Each stage costs
 * the same as the bow at that stage.
 *
 * Ammo is dirty water brought by water carriers. It does not starve food production:
 * storage priority is below the farms and the purifier (see DIRTY_WATER_PRIORITY), and
 * the tower brings its own water carrier slot, like a well. The tower neither stores
 * nor makes clean water: a building with clean water is a fountain for the thirsty.
 */
public class WaterCatapultFlags extends ObjectFlags {

    /**
     * Below the farms (HIGH) and the purifier (VERY_HIGH), the only vanilla
     * dirty water storages: warehouses do not take it (dontAddMisc). It is carried to
     * the highest priority with free space (AIStoreResourceInHand), and
     * redistributed only upward (AIRedistributeResources): a tower never takes
     * from a farm. Nothing takes it back from the tower either: keepsBuckets.
     * MEDIUM is the nearest level below food.
     */
    private static final ObjectBase.ResourceStorePriority DIRTY_WATER_PRIORITY = ObjectBase.ResourceStorePriority.MEDIUM;
    private static final int AMMO_MAX = 10;
    private static final int BASE_RANGE = 12;
    private static final int BASE_DESIRABILITY = -2;
    private static final int WATER_MASTER_SLOTS = 1;
    /** Dirty water storage, in buckets: BASE / U1 / U2 / ICE. */
    private static final int[] BUCKETS = {6, 8, 10, 10};
    /** Tank of the ice stage, like the ice sling. */
    private static final int ENERGY_MAX = 250;

    public WaterCatapultFlags(MapTilesLoader.TileSet currentType, ObjectBase.ObjectSubType subType) {
        super(currentType, subType);
    }

    @Override
    protected void configBasics() {
        this.baseType = MapTilesLoader.TileSet.WATER_CATAPULT;
        this.width = 3;
        this.height = 3;
        String systemName = "waterCatapult";
        this.baseName = TiltaText.get("object.building." + systemName + ".base.name");
        // A hint where water carriers come from: the farm group, any of the three. Not required:
        // that would hang "Requires Well" over every finished tower, and it has its own carrier slot.
        this.recommendedSupportBuildings.add(new MapTilesLoader.TileSet[]{
                MapTilesLoader.TileSet.RAIN_CATCHER, MapTilesLoader.TileSet.WATER_PURIFIER, MapTilesLoader.TileSet.WELL});
        switch (this.currentType) {
            case WATER_CATAPULT_UPGRADE_1:
                this.name = TiltaText.get("object.building." + systemName + ".base.name");
                this.description = TiltaText.get("object.building." + systemName + ".base.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.WOOD, 24);
                this.resourceBaseValues.put(ResourceModule.ResourceType.BOARD, 16);
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 16);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 4);
                break;
            case WATER_CATAPULT_UPGRADE_2:
                this.name = TiltaText.get("object.building." + systemName + ".established.name");
                this.description = TiltaText.get("object.building." + systemName + ".established.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.WOOD, 32);
                this.resourceBaseValues.put(ResourceModule.ResourceType.BOARD, 24);
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 24);
                this.resourceBaseValues.put(ResourceModule.ResourceType.IRON_INGOT, 8);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 8);
                break;
            case WATER_CATAPULT_UPGRADE_3_ICE:
                this.name = TiltaText.get("object.building." + systemName + ".ice.name");
                this.description = TiltaText.get("object.building." + systemName + ".ice.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.WOOD, 48);
                this.resourceBaseValues.put(ResourceModule.ResourceType.BOARD, 32);
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 32);
                this.resourceBaseValues.put(ResourceModule.ResourceType.IRON_INGOT, 12);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 12);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 4);
                break;
            default:
                this.name = TiltaText.get("object.building." + systemName + ".makeshift.name");
                this.description = TiltaText.get("object.building." + systemName + ".makeshift.description");
                this.resourceBaseValues.put(ResourceModule.ResourceType.WOOD, 12);
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 8);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 2);
                break;
        }
        this.allowDismantle = true;
        this.allowPause = true;
    }

    @Override
    protected void configConstruction() {
        this.mobGroup = MobBase.MobGroup.VILLAGER;
        // While an upgrade is being built, the tower works at the old stage: the whole working
        // set, as in vanilla BowTowerFlags (the 2.1.9 lesson in docs/DEVLOG.ru.md). The very
        // first construction stays inert.
        if (this.currentType != MapTilesLoader.TileSet.WATER_CATAPULT) {
            this.baseRange = BASE_RANGE;
            this.baseDesirability = BASE_DESIRABILITY;
            this.ammoMax = AMMO_MAX;
            this.buildingStorePriority.put(ResourceModule.ResourceType.DIRTY_WATER_BUCKET, DIRTY_WATER_PRIORITY);
            this.canBuildingStore.add(ResourceModule.ResourceType.DIRTY_WATER_BUCKET);
            this.canBuildingFire.add(ResourceModule.ResourceType.DIRTY_WATER_BUCKET);
            this.towerCoordinates = OrderedPair.getOrderedPair(1, 1);
            this.towerType = TowerBase.TowerType.WATER_CATAPULT;
            this.workerJobType = MobJobBase.MobJobType.WATER_MASTER;
            this.workersProvided = WATER_MASTER_SLOTS;
        }
        switch (this.currentType) {
            case WATER_CATAPULT_UPGRADE_1:
                this.resourceStorageMax.put(ResourceModule.ResourceType.DIRTY_WATER_BUCKET, BUCKETS[0]);
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.BASE;
                break;
            case WATER_CATAPULT_UPGRADE_2:
                this.resourceStorageMax.put(ResourceModule.ResourceType.DIRTY_WATER_BUCKET, BUCKETS[1]);
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_1;
                break;
            case WATER_CATAPULT_UPGRADE_3_ICE:
                this.resourceStorageMax.put(ResourceModule.ResourceType.DIRTY_WATER_BUCKET, BUCKETS[2]);
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_2;
                break;
            default:
                break;
        }
    }

    @Override
    protected void configBuilt() {
        this.mobGroup = MobBase.MobGroup.VILLAGER;
        this.baseRange = BASE_RANGE;
        this.baseDesirability = BASE_DESIRABILITY;
        this.ammoMax = AMMO_MAX;
        // Storage holds only dirty water, which is also the ammo: canBuildingFire is needed by
        // the ammo counter in the panel. No clean water: with it the tower would become a fountain.
        this.buildingStorePriority.put(ResourceModule.ResourceType.DIRTY_WATER_BUCKET, DIRTY_WATER_PRIORITY);
        this.canBuildingStore.add(ResourceModule.ResourceType.DIRTY_WATER_BUCKET);
        this.canBuildingFire.add(ResourceModule.ResourceType.DIRTY_WATER_BUCKET);
        this.towerCoordinates = OrderedPair.getOrderedPair(1, 1);
        this.towerType = TowerBase.TowerType.WATER_CATAPULT;
        // Water carrier: a slot in the profession's shared pool, like a well's: more carriers,
        // but each one's bucket goes to the highest priority with free space, and the tower
        // gets the surplus after the farms and the purifier (no binding to the building).
        this.workerJobType = MobJobBase.MobJobType.WATER_MASTER;
        this.workersProvided = WATER_MASTER_SLOTS;
        switch (this.currentType) {
            case WATER_CATAPULT_UPGRADE_1:
                this.resourceStorageMax.put(ResourceModule.ResourceType.DIRTY_WATER_BUCKET, BUCKETS[1]);
                this.canUpgrade = true;
                this.nextUpgradeType = MapTilesLoader.TileSet.WATER_CATAPULT_UPGRADE_2;
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_1;
                break;
            case WATER_CATAPULT_UPGRADE_2:
                this.resourceStorageMax.put(ResourceModule.ResourceType.DIRTY_WATER_BUCKET, BUCKETS[2]);
                // a single fourth-tier branch: ice only
                this.canUpgrade = true;
                this.nextUpgradeType = MapTilesLoader.TileSet.WATER_CATAPULT_UPGRADE_3_ICE;
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.UPGRADE_2;
                break;
            case WATER_CATAPULT_UPGRADE_3_ICE:
                this.resourceStorageMax.put(ResourceModule.ResourceType.DIRTY_WATER_BUCKET, BUCKETS[3]);
                // essence only for ice, like the ice sling
                this.requiredSupportBuildings.add(new MapTilesLoader.TileSet[]{MapTilesLoader.TileSet.ESSENCE_COLLECTOR});
                this.canAcceptEssence = true;
                this.essenceReturnCoordinates = OrderedPair.getOrderedPair(1, 1);
                this.essenceReturnCoordinatesPixelOffset = OrderedPair.getOrderedPair(8, 8);
                this.energyMax = ENERGY_MAX;
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.ICE;
                break;
            default:
                this.resourceStorageMax.put(ResourceModule.ResourceType.DIRTY_WATER_BUCKET, BUCKETS[0]);
                this.canUpgrade = true;
                this.nextUpgradeType = MapTilesLoader.TileSet.WATER_CATAPULT_UPGRADE_1;
                this.towerUpgradeStage = TowerBase.TowerUpgradeStage.BASE;
                break;
        }
        // The fill-art flag is not set: the sheet has one column, a fill phase would crash
        // getTileLayer (docs/DEVLOG.ru.md, the section on fill art).
    }

    /**
     * Delivered buckets stay in the tower (2.19.1, the player's decision): the farm and
     * the purifier do not take them by redistribution, couriers do not carry them away.
     * Sits as the first line of ObjectBase.isResourceAvailable/isFullResourceAvailable
     * (TILTA-PATCH-45). A demolished tower or a ruin gives the buckets back.
     */
    public static boolean keepsBuckets(ObjectFlags flags, ResourceModule.ResourceType type, boolean beDismantled) {
        return type == ResourceModule.ResourceType.DIRTY_WATER_BUCKET
                && flags instanceof WaterCatapultFlags
                && TiltaCatapult.keepsBuckets(beDismantled, flags.getSubType() == ObjectBase.ObjectSubType.ABANDONED);
    }

    @Override
    protected void configPerkAdjustments() {
        this.perkAdjustment(PerkModule.PerkType.EFFICIENT_CONSTRUCTION);
        this.perkAdjustment(PerkModule.PerkType.TOWER_STORAGE);
    }
}
