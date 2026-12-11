package rtr.map.tileSets.objects;

import org.newdawn.slick.Color;

import rtr.map.MapTilesLoader;
import rtr.map.tileSets.TileSetBase;
import rtr.tilta.TiltaText;

/**
 * Soul Lantern (TILTA-PATCH-16): a building that lures wandering souls to itself
 * so they are easy to resurrect.
 *
 * The lure lives not here but on the ghost's side, in AIWander: it is a choice of
 * wander target, not an action of the building. The building itself does nothing per tick.
 */
public class SoulLantern extends TileSetBase {

    public SoulLantern(int tGID, int uP) {
        super(tGID, uP, MapTilesLoader.TileSetType.OBJECT);
    }

    @Override
    public void initialize() {
        // Same color as our three towers: on the minimap it means "mod
        // building". Details of the choice are in the CorpseReclaimer comment.
        this.miniMapColor = new Color(0, 225, 150);
        this.layer = (byte) 11;
        this.objectWidth = 7;
        this.objectHeight = 7;
        this.fileName = "soulLantern";
        this.description = TiltaText.get("object.building." + this.fileName + ".makeshift.description");
        switch (this.upgradePhase) {
            case 0:
                this.name = TiltaText.get("object.building." + this.fileName + ".makeshift.name");
                break;
            case 1:
                this.name = TiltaText.get("object.building." + this.fileName + ".base.name");
                this.fileName = this.fileName + "Upgrade1";
                break;
            case 2:
                this.name = TiltaText.get("object.building." + this.fileName + ".established.name");
                this.fileName = this.fileName + "Upgrade2";
                break;
        }
    }
}
