package rtr.map.tileSets.objects;

import org.newdawn.slick.Color;
import rtr.font.Text;
import rtr.map.MapTilesLoader;
import rtr.tilta.TiltaText;
import rtr.map.tileSets.TileSetBase;

/**
 * Geometry and look of Soul Anchor, the tower that throws an enemy into the Cullis Gate.
 *
 * 2x2 footprint like our other two towers: a 32x256 sprite sheet, one column of
 * eight cells. This is the only layout we have already tested in game, and
 * MapTilesLoader.loadObject picks it by the sheet width
 * (baseImage.getWidth() > objW * 16 would switch to the 2x6 scheme).
 *
 * One class serves all three stages, telling them apart by upgradePhase, the same
 * way vanilla BanishTower and BallistaTower are built. The sprite file name gets
 * a stage suffix, so res/maps/* holds soulAnchor, soulAnchorUpgrade1
 * and soulAnchorUpgrade2.
 */
public class SoulAnchor extends TileSetBase {

    public SoulAnchor(int tGID, int uP) {
        super(tGID, uP, MapTilesLoader.TileSetType.OBJECT);
    }

    @Override
    public void initialize() {
        // Minimap color. The same for all three of our buildings: in vanilla ALL
        // 90 building tilesets are painted one color, 0xFF00E1E1 (turquoise), with
        // no distinction by building type at all, so we have nothing to distinguish
        // either: let them read as "mod buildings".
        //
        // The shade was picked by distance to the whole palette, not by eye, and
        // that was necessary: it changed three times.
        //  1) 0xFFCC0000 on the reclaimer: pure red, exactly the one
        //     MiniMapModule.renderEntities uses for MONSTERS. Our own tower looked
        //     like an enemy on the map.
        //  2) light lavender 212/180/246: blended with both the vanilla turquoise and
        //     the purple ground: only 47 to CrystalsPurpleAccent (165/133/255),
        //     49 to FlowersWhiteAccent. The whole purple range is already taken by
        //     terrain, including FlowersPurple (146/0/221).
        //  3) now: a HUE shift of the vanilla turquoise toward green. 75 to a vanilla
        //     building, 94 to the nearest terrain color (CrystalsBlueAccent).
        //
        // Why a hue shift and not a lightness shift: setColor() takes ONE
        // random number randomInt(15) and adds it to all three channels at once,
        // i.e. it adds brightness noise but keeps the hue exact. A lightness
        // difference below ~14 would drown in that noise; a hue difference would not.
        //
        // No building in the game has an outline: the edge-darkening branch in
        // setColor() only works for layers 6, 7, 9 and 10, and all buildings, ours
        // and vanilla, sit on layer 11. And there is nowhere to draw it anyway:
        // a 2x2-tile building is 2x2 pixels in the 256x256 buffer, every pixel is
        // an edge, there is no inside.
        this.miniMapColor = new Color(0, 225, 150);
        this.layer = (byte)11;
        this.objectWidth = 2;
        this.objectHeight = 2;
        this.fileName = "soulAnchor";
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
            // TILTA: fourth tier, three specialization branches, like the vanilla
            // BOW_TOWER_UPGRADE_3_{FIRE,POISON,ICE}
            case 3:
                this.name = TiltaText.get("object.building." + this.fileName + ".fire.name");
                this.fileName = this.fileName + "Upgrade3Fire";
                break;
            case 4:
                this.name = TiltaText.get("object.building." + this.fileName + ".ice.name");
                this.fileName = this.fileName + "Upgrade3Ice";
                break;
            case 5:
                this.name = TiltaText.get("object.building." + this.fileName + ".lightning.name");
                this.fileName = this.fileName + "Upgrade3Lightning";
                break;
        }
    }
}
