package rtr.map.tileSets.objects;

import org.newdawn.slick.Color;
import rtr.map.MapTilesLoader;
import rtr.map.tileSets.TileSetBase;
import rtr.tilta.TiltaText;

/**
 * Geometry and look of the water catapult (2.19.0): 3x3 footprint like the sling,
 * 48x384 sprite sheet, one column of eight cells (0 finished, 1-5 construction,
 * 6 outline, 7 abandoned). The sheet width matches the footprint exactly, otherwise
 * MapTilesLoader.loadObject switches to the fill layout.
 *
 * One class for four stages, like the vanilla StaticTower: upgradePhase 0..3,
 * the last one is the ice branch. Minimap color is the shared color of mod buildings.
 */
public class WaterCatapult extends TileSetBase {

    public WaterCatapult(int tGID, int uP) {
        super(tGID, uP, MapTilesLoader.TileSetType.OBJECT);
    }

    @Override
    public void initialize() {
        this.miniMapColor = new Color(0, 225, 150);
        this.layer = (byte)11;
        this.objectWidth = 3;
        this.objectHeight = 3;
        this.fileName = "waterCatapult";
        this.description = TiltaText.get("object.building." + this.fileName + ".makeshift.description");
        switch (this.upgradePhase) {
            case 1:
                this.name = TiltaText.get("object.building." + this.fileName + ".base.name");
                this.fileName = this.fileName + "Upgrade1";
                break;
            case 2:
                this.name = TiltaText.get("object.building." + this.fileName + ".established.name");
                this.fileName = this.fileName + "Upgrade2";
                break;
            case 3:
                this.name = TiltaText.get("object.building." + this.fileName + ".ice.name");
                this.fileName = this.fileName + "Upgrade3Ice";
                break;
            default:
                this.name = TiltaText.get("object.building." + this.fileName + ".makeshift.name");
                break;
        }
    }
}
