package rtr.objects.objectflags.village;

import rtr.PerkModule;
import rtr.map.MapTilesLoader;
import rtr.mobs.MobBase;
import rtr.objects.ObjectBase;
import rtr.objects.objectflags.ObjectFlags;
import rtr.resources.ResourceModule;
import rtr.tilta.TiltaText;

/**
 * Foreman Post (TILTA-PATCH-29): builders get smarter while it stands.
 *
 * No radius: it acts on the whole village, at the player's request. That is why
 * baseRange is NOT set: in vanilla it is the village radius (desirability map and
 * isInRange of all buildings), and the Soul Lantern already got burned on this by
 * declaring 56 and becoming a second castle. No staff: the foreman post is an order,
 * not a workplace; a worker slot would mean pulling a builder off construction
 * to make construction go better.
 *
 * The cost is exactly what the player named, adjusted for the game having no "bricks":
 * builders only work with wood, planks, rock, cut stone, crystal, crystallium and
 * iron. "Brick blocks" = CUT_STONE, "bricks" = ROCK, confirmed by the player.
 */
public class ForemanPostFlags extends ObjectFlags {

    public ForemanPostFlags(MapTilesLoader.TileSet currentType, ObjectBase.ObjectSubType subType) {
        super(currentType, subType);
    }

    @Override
    protected void configBasics() {
        this.baseType = MapTilesLoader.TileSet.FOREMAN_POST;
        this.width = 7;
        this.height = 7;
        String systemName = "foremanPost";
        this.baseName = TiltaText.get("object.building." + systemName + ".makeshift.name");
        this.name = this.baseName;
        this.description = TiltaText.get("object.building." + systemName + ".makeshift.description");
        this.resourceBaseValues.put(ResourceModule.ResourceType.WOOD, 20);
        this.resourceBaseValues.put(ResourceModule.ResourceType.BOARD, 5);
        this.resourceBaseValues.put(ResourceModule.ResourceType.CUT_STONE, 10);
        this.resourceBaseValues.put(ResourceModule.ResourceType.ROCK, 5);
        this.resourceBaseValues.put(ResourceModule.ResourceType.CRYSTAL, 10);
        this.resourceBaseValues.put(ResourceModule.ResourceType.CRYLITHIUM, 2);
        this.resourceBaseValues.put(ResourceModule.ResourceType.IRON_INGOT, 5);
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
        // An office at the construction site: noisy, but orderly. Slightly better than
        // the camp (-3), because it is not a dusty camp but a building with a flag and lanterns.
        this.baseDesirability = -1;
    }

    @Override
    protected void configPerkAdjustments() {
        this.perkAdjustment(PerkModule.PerkType.EFFICIENT_CONSTRUCTION);
    }
}
