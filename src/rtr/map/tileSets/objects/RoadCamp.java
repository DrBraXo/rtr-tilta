package rtr.map.tileSets.objects;

import org.newdawn.slick.Color;

import rtr.map.MapTilesLoader;
import rtr.map.tileSets.TileSetBase;
import rtr.tilta.TiltaText;

/**
 * Road Camp (TILTA-PATCH-21): a temporary building without upgrades that makes
 * road builders around it lay roads about twice as fast.
 *
 * Our only building WITHOUT stages, and that is deliberate: it is meant to be
 * disposable: place it by the construction site, the road gets laid, demolish it.
 * An upgrade on a disposable building would mean it pays to keep it, the opposite intent.
 */
public class RoadCamp extends TileSetBase {

    public RoadCamp(int tGID, int uP) {
        super(tGID, uP, MapTilesLoader.TileSetType.OBJECT);
    }

    @Override
    public void initialize() {
        // Same color as our other buildings: on the minimap it means
        // "mod building". Details of the choice are in the CorpseReclaimer comment.
        this.miniMapColor = new Color(0, 225, 150);
        this.layer = (byte) 11;
        this.objectWidth = 5;
        this.objectHeight = 5;
        this.fileName = "roadCamp";
        this.name = TiltaText.get("object.building." + this.fileName + ".makeshift.name");
        this.description = TiltaText.get("object.building." + this.fileName + ".makeshift.description");
    }
}
