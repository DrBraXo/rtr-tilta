package rtr.map.tileSets.objects;

import org.newdawn.slick.Color;

import rtr.map.MapTilesLoader;
import rtr.map.tileSets.TileSetBase;
import rtr.tilta.TiltaText;

/**
 * Foreman Post (TILTA-PATCH-29), 7x7, no stages.
 *
 * While it stands, builders of the whole village stop crowding onto a construction
 * site that has two hits' worth of work left: see TiltaForeman. Art: foreman_art.py.
 */
public class ForemanPost extends TileSetBase {

    public ForemanPost(int tGID, int uP) {
        super(tGID, uP, MapTilesLoader.TileSetType.OBJECT);
    }

    @Override
    public void initialize() {
        // Same color as our other buildings: on the minimap it means
        // "mod building". Details of the choice are in the CorpseReclaimer comment.
        this.miniMapColor = new Color(0, 225, 150);
        this.layer = (byte) 11;
        this.objectWidth = 7;
        this.objectHeight = 7;
        this.fileName = "foremanPost";
        this.name = TiltaText.get("object.building." + this.fileName + ".makeshift.name");
        this.description = TiltaText.get("object.building." + this.fileName + ".makeshift.description");
    }
}
