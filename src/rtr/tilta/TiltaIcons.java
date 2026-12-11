package rtr.tilta;

import java.util.IdentityHashMap;
import java.util.Map;

import org.newdawn.slick.Image;
import org.newdawn.slick.ImageBuffer;

/**
 * Icons of our round buttons and the mod's pixel images (TILTA-PATCH-35, 2.17.4).
 *
 * WHY
 *
 * Vanilla GUIRoundButton looks for the image res/GUI/buttonRound/<text>.png and, if
 * it is not found, draws the text itself. Our buttons had no images, so they drew the
 * letters T, G, F. The player took the letters for keys (and the line in the Foreman's
 * Post panel reinforced that: "press F"), but there are no keys, these are just
 * buttons. Now they have icons in the style of vanilla buttonPause / buttonTop /
 * buttonDismantle: a glyph of about 10x10 centered in a 20x20 field, a translucent
 * black outline (0,0,0,102), three tones lit from the top-left.
 *
 *   TARGET: a crosshair, red: the tower's favorite target;
 *   GAUGE:  a flask gauge with a yellow cap line: how full the gate may be filled;
 *   FOCUS:  a light-blue double chevron, the same one shown above the Foreman's Post.
 *
 * Pixels in code, like the icon above the Foreman's Post: nothing to install, and a
 * missing file will not crash the game. The image is built via ImageBuffer on first
 * render (needs the GL thread); if it fails to build, the button keeps its letter.
 * Drawn by a script and compared against the vanilla icons on the brown frame.
 */
public final class TiltaIcons {

    /** Pixels as strings + palette {char, r, g, b, a}; '.' is transparent. */
    public static final class Icon {
        public final String[] rows;
        public final int[][] palette;

        public Icon(String[] rows, int[][] palette) {
            this.rows = rows;
            this.palette = palette;
        }
    }

    public static final Icon TARGET = new Icon(new String[] {
        "....................",
        "....................",
        "....................",
        ".........aa.........",
        "........abba........",
        ".......aaaaaa.......",
        "......abbbbcca......",
        ".....abbbaaccca.....",
        "....aabbaaaaccaa....",
        "...ababaaccaadada...",
        "...ababaaccaadada...",
        "....aaccaaaaddaa....",
        ".....acccaaddda.....",
        "......accdddda......",
        ".......aaaaaa.......",
        "........adda........",
        ".........aa.........",
        "....................",
        "....................",
        "....................",
    }, new int[][] { {'a', 0, 0, 0, 102}, {'b', 255, 124, 121, 255}, {'c', 209, 0, 5, 255}, {'d', 151, 0, 4, 255} });

    public static final Icon GAUGE = new Icon(new String[] {
        "....................",
        "....................",
        "....................",
        ".......aaaaaa.......",
        "......aeeeeeea......",
        "......aeffffea......",
        "......aeffffea......",
        ".....awwwwwwwwa.....",
        "......aeffffea......",
        "......aeffffea......",
        "......aebbbbea......",
        "......aeccddea......",
        "......aeccddea......",
        "......aeccddea......",
        "......aeccddea......",
        "......aeeeeeea......",
        ".......aaaaaa.......",
        "....................",
        "....................",
        "....................",
    }, new int[][] { {'a', 0, 0, 0, 102}, {'b', 235, 190, 255, 255}, {'c', 190, 90, 240, 255}, {'d', 120, 40, 170, 255}, {'e', 150, 150, 160, 255}, {'f', 45, 30, 60, 255}, {'w', 255, 226, 0, 255} });

    public static final Icon FOCUS = new Icon(new String[] {
        "....................",
        "....................",
        "....................",
        "....................",
        ".........aa.........",
        "........abca........",
        ".......abddca.......",
        "......abdaadca......",
        ".....abdaaaadca.....",
        ".....adaabcaada.....",
        "......aabddcaa......",
        "......abdaadca......",
        ".....abda..adca.....",
        ".....ada....ada.....",
        "......a......a......",
        "....................",
        "....................",
        "....................",
        "....................",
        "....................",
    }, new int[][] { {'a', 0, 0, 0, 102}, {'b', 200, 255, 255, 255}, {'c', 90, 220, 255, 255}, {'d', 20, 120, 190, 255} });

    private static final Map<Icon, Image> CACHE = new IdentityHashMap<Icon, Image>();
    private static final Map<Icon, Boolean> FAILED = new IdentityHashMap<Icon, Boolean>();

    private TiltaIcons() {
    }

    /** The image, or null (then the caller draws the fallback). */
    public static synchronized Image image(Icon icon) {
        if (icon == null || FAILED.containsKey(icon)) {
            return null;
        }
        Image im = CACHE.get(icon);
        if (im != null) {
            return im;
        }
        try {
            ImageBuffer buf = new ImageBuffer(icon.rows[0].length(), icon.rows.length);
            for (int y = 0; y < icon.rows.length; y++) {
                for (int x = 0; x < icon.rows[y].length(); x++) {
                    int[] c = color(icon, icon.rows[y].charAt(x));
                    if (c != null) {
                        buf.setRGBA(x, y, c[1], c[2], c[3], c[4]);
                    }
                }
            }
            im = buf.getImage(Image.FILTER_NEAREST);
            CACHE.put(icon, im);
            return im;
        } catch (Throwable t) {
            FAILED.put(icon, Boolean.TRUE);
            Tilta.warnOnce("icons.build", t);
            return null;
        }
    }

    public static int[] color(Icon icon, char ch) {
        for (int i = 0; i < icon.palette.length; i++) {
            if (icon.palette[i][0] == ch) {
                return icon.palette[i];
            }
        }
        return null;
    }
}
