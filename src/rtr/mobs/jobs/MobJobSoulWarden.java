package rtr.mobs.jobs;

import org.newdawn.slick.Color;

import rtr.tilta.TiltaText;
import rtr.resources.ResourceModule;

/**
 * Soul Warden, the profession of the Soul Lantern (TILTA-PATCH-16).
 *
 * Why a separate profession and not the vanilla occultist: there are already too few
 * occultists for the reliquary and the altars, and sharing them with this building too
 * would mean paying for the soul lure with the capital of a neighboring mechanic.
 * The player chose a separate one.
 *
 * What the warden ACTUALLY does. In vanilla, work is defined not by its own AI but by
 * a set of canWorker* flags, and a profession with none of them means the villager
 * will not even walk to the building: there is no reason to, the slot counts as
 * filled, and nobody comes. So the warden got an honest vanilla job: haul, store and
 * hand out GHOST_DUST.
 *
 * This is not decoration but a fix for a real hole in vanilla. Ghost dust is consumed
 * by NOTHING in the game (the only source is a departing soul in AIGhostBehavior,
 * there are no consumers at all), and on top of that its template has
 * dontAddMisc = true, so Miscellaneous Storage, Castle, Ancillary and
 * Migration Way Station build their accepted list as "everything except TRASH and
 * except dontAddMisc" and do not take the dust. So before this building there was not
 * a single place in the game where ghost dust could be put: it lay where it dropped
 * until someone carried it off to sell.
 *
 * Colors follow the same logic as vanilla professions: the base is ghostly
 * blue, the accent is almost white, so the warden stands out among occultists.
 */
public class MobJobSoulWarden extends MobJobBase {

    public MobJobSoulWarden() {
        this.mobJobName = TiltaText.get("mobJob.tiltaSoulWarden.single");
        this.mobJobNamePlural = TiltaText.get("mobJob.tiltaSoulWarden.plural");
        this.description = TiltaText.get("mobJob.tiltaSoulWarden.description");
        this.baseColor = new Color(72, 96, 168);
        this.accentColor = new Color(214, 232, 255);
        // Pace taken from the occultist: the same fuss with the same matter.
        this.refineSpeedBase = 10000;
        // canPray is the only vanilla mechanism that brings a worker INTO
        // A BUILDING and makes it stand there and work. Without it wardens
        // counted as employed but hung around all over the map: the dust hauling
        // job does not tie them to the building, it fires only when dust actually
        // needs moving. AIPray requires a prayer point on the building:
        // a pixel at offset +11 in the data layer, which now exists.
        //
        // The side effect is honest and declared: at the end of the cycle AIPray pours
        // 25..45 energy into the building, and with a full tank drops essence on the ground.
        // So wardens give income, like occultists at an altar. The pace is half
        // the occultist's (1800), so the income is half too: a rite over souls
        // is not a prayer to a god, it goes slowly.
        this.canPray = true;
        this.prayingSpeedBase = 3600;
        this.canWorkerSortClosest.add(ResourceModule.ResourceType.GHOST_DUST);
        this.canWorkerStore.add(ResourceModule.ResourceType.GHOST_DUST);
        this.canWorkerRedistribute.add(ResourceModule.ResourceType.GHOST_DUST);
    }
}
