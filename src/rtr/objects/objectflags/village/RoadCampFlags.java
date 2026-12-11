package rtr.objects.objectflags.village;

import rtr.PerkModule;
import rtr.map.MapTilesLoader;
import rtr.mobs.MobBase;
import rtr.objects.ObjectBase;
import rtr.objects.objectflags.ObjectFlags;
import rtr.resources.ResourceModule;
import rtr.tilta.Tilta;
import rtr.tilta.TiltaText;

/**
 * Road Camp (TILTA-PATCH-21): speeds up road laying around itself.
 *
 * WHAT MATTERS HERE.
 *
 * The speed-up uses a vanilla mechanism, not an invented one. ObjectFlags has
 * a field buildingRoadSpeedReduction, a percentage MobJobModule subtracts from
 * the work time when the work type is BUILDING_ROAD:
 *
 *     speedBase = speedBase - speedBase * (percentReduction / 100)
 *
 * so 50 is exactly twice as fast, and the game itself caps it at 90.
 * The only vanilla building with this field is Way Maker Shack, and it gives
 * 10 percent (15 at the top upgrade). Our 50 equals three to five shacks, and that is
 * the payoff for the camp being disposable and working only around itself.
 *
 * The reverse mechanic, lowering the resource COST of a road, does not exist
 * in vanilla: the road price does not live in building flags. So the work
 * gets faster rather than the material cheaper.
 *
 * baseRange is NOT set here, and that matters. In vanilla baseRange is the radius
 * of the VILLAGE: RangeBuilder spreads the desirability map over it, and
 * isInRange() of all buildings is computed from that map. The Soul Lantern already
 * got burned on exactly this by declaring radius 56 and becoming a second castle.
 * The camp has its own speed-up radius; TiltaRoadCamp computes it from where
 * the worker stands.
 *
 * The vanilla buildingRoadSpeedReduction field is NOT set either: the game sums
 * it over the whole village, while the camp must work only around itself. But the
 * building panel and the village efficiency panel read exactly that field, so we
 * draw the speed-up line ourselves.
 */
public class RoadCampFlags extends ObjectFlags {

    public RoadCampFlags(MapTilesLoader.TileSet currentType, ObjectBase.ObjectSubType subType) {
        super(currentType, subType);
    }

    @Override
    protected void configBasics() {
        this.baseType = MapTilesLoader.TileSet.ROAD_CAMP;
        this.width = 5;
        this.height = 5;
        String systemName = "roadCamp";
        this.baseName = TiltaText.get("object.building." + systemName + ".makeshift.name");
        this.name = this.baseName;
        this.description = TiltaText.get("object.building." + systemName + ".makeshift.description");
        // Cost exactly as the player asked. The palette is fair for a disposable building:
        // wood and rock as the base, timber and block as the "engineering" part,
        // crystal with crylithium as the only expensive ingredient.
        this.resourceBaseValues.put(ResourceModule.ResourceType.WOOD, 20);
        this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 10);
        this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 10);
        this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 2);
        this.resourceBaseValues.put(ResourceModule.ResourceType.BOARD, 10);
        this.resourceBaseValues.put(ResourceModule.ResourceType.CUT_STONE, 10);
        // 2.14.3: demolishable. Without allowDismantle the panel showed no demolish button,
        // and a placed building could not be removed at all. The demolition itself is the
        // base configDismantle from ObjectFlags, the same way our three towers are demolished.
        this.allowDismantle = true;
        this.allowPause = true;
    }

    @Override
    protected void configConstruction() {
        this.mobGroup = MobBase.MobGroup.VILLAGER;
    }

    @Override
    protected void configBuilt() {
        this.mobGroup = MobBase.MobGroup.VILLAGER;
        // A camp at a construction site is a noisy, dusty place. Same as the Soul
        // Lantern: an unpleasant building, but not a frightening one.
        this.baseDesirability = -3;
        // No staff on purpose. The road builders themselves speed up the road, and the
        // camp is a tool, not a workplace: a worker slot would mean pulling a villager
        // off the road to make the road get built faster.
        //
        // No canUpgrade either: the camp is disposable, place it and demolish it.
    }

    @Override
    protected void configPerkAdjustments() {
        this.perkAdjustment(PerkModule.PerkType.EFFICIENT_CONSTRUCTION);
    }

    /** Speed-up percentage the camp gives to the road around itself. */
    public static double roadSpeedPercent() {
        return Tilta.roadCampSpeedPercent();
    }
}
