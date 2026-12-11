package rtr.objects.objectflags.village;

import rtr.PerkModule;
import rtr.map.MapTilesLoader;
import rtr.mobs.MobBase;
import rtr.mobs.jobs.MobJobBase;
import rtr.objects.ObjectBase;
import rtr.objects.objectflags.ObjectFlags;
import rtr.resources.ResourceModule;
import rtr.tilta.Tilta;
import rtr.tilta.TiltaText;
import rtr.utilities.OrderedPair;

/**
 * Soul Lantern (TILTA-PATCH-16): lures wandering souls into its radius.
 *
 * Our first building that is NOT a tower. Hence several differences from the three
 * before it, all of them deliberate.
 *
 * towerType is not set at all: the building has no barrel, no target, no shot,
 * and declaring it a tower would put empty damage and reload lines in the panel
 * plus a target priority button with nothing to choose.
 *
 * baseRange, on the contrary, is set, and it is not about shooting. TiltaLantern
 * reads the radius when looking for a building for a ghost, and the panel draws it
 * as a circle on selection. So the player sees exactly the zone where the lure works
 * instead of guessing it from the description.
 *
 * Staff is a vanilla mechanism: workerJobType plus workersProvided, exactly like the
 * reliquary (occultists 2 -> 4) and Essence Altar (4). MobJobModule itself sums
 * the slots over buildings in range and shows the profession in the workforce
 * panel. Wardens get an honest job with GHOST_DUST: before this building there was
 * NOT A SINGLE place in the game where ghost dust could be put: its template has
 * dontAddMisc = true, and Miscellaneous Storage does not take it.
 */
public class SoulLanternFlags extends ObjectFlags {

    public SoulLanternFlags(MapTilesLoader.TileSet currentType, ObjectBase.ObjectSubType subType) {
        super(currentType, subType);
    }

    @Override
    protected void configBasics() {
        this.baseType = MapTilesLoader.TileSet.SOUL_LANTERN;
        this.width = 7;
        this.height = 7;
        String systemName = "soulLantern";
        this.baseName = TiltaText.get("object.building." + systemName + ".base.name");
        // Cost. At the base stage the building costs more than our three towers combined,
        // and that is the player's request: "an expensive building". The palette follows
        // the magic category: rock, crystals, crylithium, no wood.
        // Plus GOLD_INGOT: in vanilla gold only shows up where souls are handled
        // (the smith's empty urn is GOLD_INGOT + IRON_INGOT), so it is not
        // arbitrary expense but the same matter.
        // The cost is set FOR EACH STAGE separately, and that is not cosmetic.
        //
        // In vanilla an upgrade costs only the DIFFERENCE: initConstruction() remembers
        // totalValuesOffset = getTotalValue(), and construction counts from it. While all
        // three stages declared the same cost, the difference was ZERO: the upgrade
        // cost nothing and the upgrade panel had nothing to show; the player saw
        // an empty list of required resources. Our towers have per-stage costs,
        // so they do have the list.
        switch (this.currentType) {
            case SOUL_LANTERN_UPGRADE_1:
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 84);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CUT_STONE, 116);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 88);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 36);
                this.resourceBaseValues.put(ResourceModule.ResourceType.GOLD_INGOT, 12);
                break;
            case SOUL_LANTERN_UPGRADE_2:
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 112);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CUT_STONE, 156);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 120);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 52);
                this.resourceBaseValues.put(ResourceModule.ResourceType.GOLD_INGOT, 18);
                break;
            default:
                this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 60);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CUT_STONE, 80);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 60);
                this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 24);
                this.resourceBaseValues.put(ResourceModule.ResourceType.GOLD_INGOT, 8);
                break;
        }
        switch (this.currentType) {
            case SOUL_LANTERN_UPGRADE_1:
                this.baseName = TiltaText.get("object.building." + systemName + ".base.name");
                this.name = this.baseName;
                this.description = TiltaText.get("object.building." + systemName + ".base.description");
                break;
            case SOUL_LANTERN_UPGRADE_2:
                this.baseName = TiltaText.get("object.building." + systemName + ".established.name");
                this.name = this.baseName;
                this.description = TiltaText.get("object.building." + systemName + ".established.description");
                break;
            default:
                this.baseName = TiltaText.get("object.building." + systemName + ".makeshift.name");
                this.name = this.baseName;
                this.description = TiltaText.get("object.building." + systemName + ".makeshift.description");
                break;
        }
        // 2.14.3: demolishable. Without allowDismantle the panel showed no demolish button,
        // and a placed building could not be removed at all. The demolition itself is the
        // base configDismantle from ObjectFlags, the same way our three towers are demolished.
        this.allowDismantle = true;
        this.allowPause = true;
    }

    @Override
    protected void configConstruction() {
        this.mobGroup = MobBase.MobGroup.VILLAGER;
        // While an UPGRADE is being built, the building keeps working at the previous stage.
        // The "this is not the very first construction" check is exactly as in vanilla
        // BowTowerFlags and in our towers: without it, during the upgrade both the
        // radius and the staff disappeared, so souls scattered and wardens lost their job.
        if (this.currentType != MapTilesLoader.TileSet.SOUL_LANTERN) {
            this.baseDesirability = -3;
            this.workerJobType = MobJobBase.MobJobType.TILTA_SOUL_WARDEN;
            this.storeResources();
        }
        switch (this.currentType) {
            case SOUL_LANTERN_UPGRADE_1:
                this.baseRange = Tilta.lanternRadius(0);
                this.workersProvided = Tilta.lanternWorkers(0);
                this.energyMax = Tilta.lanternEnergyMax(0);
                break;
            case SOUL_LANTERN_UPGRADE_2:
                this.baseRange = Tilta.lanternRadius(1);
                this.workersProvided = Tilta.lanternWorkers(1);
                this.energyMax = Tilta.lanternEnergyMax(1);
                break;
            default:
                break;
        }
    }

    @Override
    protected void configBuilt() {
        this.mobGroup = MobBase.MobGroup.VILLAGER;
        // Nobody wants to live next to a building full of ghosts. Less than the
        // anchor (-6): that one stole souls from enemies, this one looks after our own.
        this.baseDesirability = -3;
        this.workerJobType = MobJobBase.MobJobType.TILTA_SOUL_WARDEN;
        this.storeResources();
        // energyMax is not cosmetic but a condition for the building to work.
        //
        // AIPray picks where to go pray with the condition
        //   energy >= energyMax + energyInRoute  ->  skip
        // and with energyMax == 0 it is ALWAYS true. While there was no tank, the building was
        // invisible to prayer, wardens went off to the occultists' altars, and the building
        // stood empty, exactly what the player observed. The soul call itself spends the energy
        // (TiltaLantern), otherwise a full tank would make the building invisible again.
        switch (this.currentType) {
            case SOUL_LANTERN_UPGRADE_1:
                this.baseRange = Tilta.lanternRadius(1);
                this.workersProvided = Tilta.lanternWorkers(1);
                this.energyMax = Tilta.lanternEnergyMax(1);
                this.canUpgrade = true;
                this.nextUpgradeType = MapTilesLoader.TileSet.SOUL_LANTERN_UPGRADE_2;
                break;
            case SOUL_LANTERN_UPGRADE_2:
                this.baseRange = Tilta.lanternRadius(2);
                this.workersProvided = Tilta.lanternWorkers(2);
                this.energyMax = Tilta.lanternEnergyMax(2);
                break;
            default:
                this.baseRange = Tilta.lanternRadius(0);
                this.workersProvided = Tilta.lanternWorkers(0);
                this.energyMax = Tilta.lanternEnergyMax(0);
                this.canUpgrade = true;
                this.nextUpgradeType = MapTilesLoader.TileSet.SOUL_LANTERN_UPGRADE_1;
                break;
        }
        // hasFillArt is NOT set here: the sprite sheet has one column, and
        // fill phases exist only in the two-column layout; with the flag
        // getTileLayer crashes with an NPE. The same pitfall as Soul Anchor.
    }

    /**
     * Ghost dust storage, the only one in the game.
     *
     * In vanilla GHOST_DUST is consumed by no recipe and accepted by no
     * storage (dontAddMisc = true), so it just lies where it dropped
     * from a departing soul. The Soul Lantern is thematically exactly where it belongs,
     * and this gives wardens a real job instead of a decorative slot.
     */
    private void storeResources() {
        this.canBuildingStore.add(ResourceModule.ResourceType.GHOST_DUST);
        this.buildingStorePriority.put(ResourceModule.ResourceType.GHOST_DUST,
                ObjectBase.ResourceStorePriority.HIGH);
        this.resourceStorageMax.put(ResourceModule.ResourceType.GHOST_DUST, 24);
    }

    @Override
    protected void configPerkAdjustments() {
        this.perkAdjustment(PerkModule.PerkType.EFFICIENT_CONSTRUCTION);
    }
}
