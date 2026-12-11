package rtr.tilta;

import rtr.map.MapTilesLoader;
import rtr.objects.ObjectBase;
import rtr.objects.objectflags.ObjectFlags;

/**
 * Influence radius of our buildings: ONE center, ONE shape (TILTA-PATCH-22).
 *
 * WHY THIS CLASS APPEARED
 *
 * The player reported that placing a Road Camp shows no coverage radius. The
 * analysis showed the problem was not the drawing: the mechanic had never worked
 * at all, neither for the camp nor for the soul lure.
 *
 * Both the camp and the Soul Lantern measured distance from o.getFunctionalXOnMap().
 * That is the ObjectBase.functionalCoordinates field, and it is set in exactly one
 * place in the game: from the sprite's data layer, by a flag in column +10 of row 0
 * of the cell. Measured on the real game: of 481 vanilla data sheets only 29 have
 * this flag: combobulators, courier stations, lightning rods and gate stones, i.e.
 * exactly the buildings whose vanilla code calls getFunctionalXOnMap(). For all the
 * others, ours included, functionalCoordinates stays null and the call throws
 * NullPointerException.
 *
 * And both our calls sat inside catch (Throwable). The guard was put there on
 * purpose (the mod must not crash the game from mob AI or from the work-time
 * calculation), but it turned a hard failure into a silent zero. The soul lure
 * returned null on the very first iteration and never called anyone (the player
 * reported it twice), and the camp returned 0 percent and never sped anything up.
 * My earlier "fixes" of the lure (the radius, moving the call out of the loop, the
 * energy tank) all missed, because the NPE was silent.
 *
 * WHY THE GEOMETRIC CENTER AND NOT THE FUNCTIONAL POINT
 *
 * I could have painted the +10 flag into our data sheets. I did not: that ties the
 * mechanic to a pixel in an image, and exactly that kind of coupling just silently
 * killed two buildings. The geometric center is always defined, is computed from the
 * object's flags and coordinates, and matches the center around which the game itself
 * draws the circle on placement.
 *
 * WHY THE SHAPE IS A CIRCLE AND NOT A SQUARE
 *
 * Both buildings measured distance as max(|dx|, |dy|), i.e. their zone was a
 * SQUARE. Drawing the vanilla circle then would be a lie: the corners would work but
 * not be shown. The vanilla shape is defined in two places, and they agree:
 *
 *   Utilities.createRangeMap(d)     sets a cell when (int)sqrt(dx*dx+dy*dy) < d
 *   MobModule.getMobsNearby(...)    takes a mob when (int)sqrt(dx*dx+dy*dy) < distance
 *
 * Drawing goes through createRangeMap, so the predicate here is the very same, and
 * the drawn circle matches the working zone cell for cell. Verified exhaustively in a
 * test: TiltaSelfTest checks inside() against createRangeMap() for all radii 1..40
 * and all offsets.
 */
public final class TiltaRange {

    private TiltaRange() {
    }

    /**
     * Building center in map tiles.
     *
     * Integer division by 2, as in vanilla renderObjectOutline, where
     * offsetX = objectWidth / 2 and the top-left corner is placed at tileX - offsetX.
     * So for a building of any width the center falls exactly on the tile under the
     * cursor, and the built object gives the same tile: objectX + width / 2.
     */
    public static int centerX(ObjectBase o) {
        ObjectFlags f = o.getObjectFlags();
        return o.getObjectX() + f.getWidth() / 2;
    }

    public static int centerY(ObjectBase o) {
        ObjectFlags f = o.getObjectFlags();
        return o.getObjectY() + f.getHeight() / 2;
    }

    /**
     * Is the tile inside the radius? The expression is the vanilla one, character for
     * character.
     *
     * Strict "less than", not "less than or equal", and the cast to int BEFORE the
     * comparison: that is exactly how createRangeMap has it, and any deviation here
     * breaks the match between the drawn and the working zone along the circle's edge.
     */
    public static boolean inside(int dx, int dy, int radius) {
        return (int) Math.sqrt(dx * dx + dy * dy) < radius;
    }

    /** Distance in the same metric as the circle: for smooth falloffs. */
    public static int distance(int dx, int dy) {
        return (int) Math.sqrt(dx * dx + dy * dy);
    }

    /**
     * Influence radius of an already placed building, or 0.
     *
     * Works both during construction and during an upgrade: the type is taken from the
     * flags, and for a building under construction they are already the real ones. That
     * is why the circle is visible right after placement, not only on a finished building.
     */
    public static int radiusOf(ObjectBase o) {
        try {
            if (o == null || o.getObjectFlags() == null) {
                return 0;
            }
            return radiusOf(o.getObjectFlags().getBaseType());
        } catch (Throwable t) {
            Tilta.warnOnce("range.radiusOf", t);
            return 0;
        }
    }

    /**
     * Influence radius by building type, for the placement preview, when the object
     * does not exist yet.
     */
    public static int radiusOf(MapTilesLoader.TileSet t) {
        if (t == null) {
            return 0;
        }
        if (t == MapTilesLoader.TileSet.ROAD_CAMP) {
            return Tilta.roadCampRadius();
        }
        if (t == MapTilesLoader.TileSet.SOUL_LANTERN) {
            return Tilta.lanternLureRadius(0);
        }
        if (t == MapTilesLoader.TileSet.SOUL_LANTERN_UPGRADE_1) {
            return Tilta.lanternLureRadius(1);
        }
        if (t == MapTilesLoader.TileSet.SOUL_LANTERN_UPGRADE_2) {
            return Tilta.lanternLureRadius(2);
        }
        return 0;
    }

    /**
     * Circle color: one for the camp, another for the Soul Lantern.
     *
     * Red is taken by towers, yellow by the lightning rod. I use green for roads (the
     * color of road work in the panel) and light blue for the soul call, the same shade
     * the game uses to draw spell radii.
     */
    public static int[] colorOf(MapTilesLoader.TileSet t) {
        if (t == MapTilesLoader.TileSet.ROAD_CAMP) {
            return new int[] { 0, 220, 120 };
        }
        return new int[] { 0, 200, 200 };
    }
}
