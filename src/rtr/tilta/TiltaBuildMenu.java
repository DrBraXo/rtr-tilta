package rtr.tilta;

import rtr.map.MapTilesLoader;

/**
 * Toggles for the mod's buildings in the build menu (TILTA-PATCH-47, 2.20.0).
 *
 * The <building>.enabled key in tilta.properties. false means a new building of this
 * type cannot be placed: the menu shows an empty cell instead of the button (RightPanel),
 * clicking its spot places nothing (PlayState), hovering shows no description
 * (RightObjectDescriptionPanel), and a placement already in progress is canceled on the
 * very first click on the map (PlayState). Existing buildings work as before, saves
 * load: the toggle only governs placement.
 *
 * Names are strings, as in TiltaFocus: the self-test runs this without the game, and
 * the TileSet enum creates all tile sets at once on initialization.
 */
public final class TiltaBuildMenu {

    private TiltaBuildMenu() {
    }

    /** Whether a building of this type can be placed. Vanilla and unknown types: always yes. */
    public static boolean allows(MapTilesLoader.TileSet type) {
        return type == null || allows(type.name());
    }

    /** The same, by tile set name. */
    public static boolean allows(String tileSet) {
        if (tileSet == null) {
            return true;
        }
        switch (tileSet) {
            case "SUPPORT_BEACON":
                return Tilta.beaconEnabled();
            case "CORPSE_RECLAIMER":
                return Tilta.reclaimerEnabled();
            case "SOUL_ANCHOR":
                return Tilta.soulAnchorEnabled();
            case "WATER_CATAPULT":
                return Tilta.catapultEnabled();
            case "SOUL_LANTERN":
                return Tilta.soulLanternEnabled();
            case "ROAD_CAMP":
                return Tilta.roadCampEnabled();
            case "FOREMAN_POST":
                return Tilta.foremanPostEnabled();
            default:
                return true;
        }
    }

    /** Tile set placed by a RightPanel menu button; null means the button is not a mod building. */
    public static String tileSetOf(String button) {
        if (button == null) {
            return null;
        }
        switch (button) {
            case "panelSupportBeacon":
                return "SUPPORT_BEACON";
            case "panelCorpseReclaimer":
                return "CORPSE_RECLAIMER";
            case "panelSoulAnchor":
                return "SOUL_ANCHOR";
            case "panelWaterCatapult":
                return "WATER_CATAPULT";
            case "panelSoulLantern":
                return "SOUL_LANTERN";
            case "panelRoadCamp":
                return "ROAD_CAMP";
            case "panelForemanPost":
                return "FOREMAN_POST";
            default:
                return null;
        }
    }

    /** Button of a mod building disabled in the config: clicks and hovering ignore it. */
    public static boolean hidden(String button) {
        String tileSet = tileSetOf(button);
        return tileSet != null && !allows(tileSet);
    }
}
