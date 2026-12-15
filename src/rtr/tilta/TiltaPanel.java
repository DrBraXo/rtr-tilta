package rtr.tilta;

/**
 * Geometry of the selected-building panel for Tilta's lines (2.20.8).
 *
 * The vanilla panel (objectPanel.png, 567 x 159) has a fixed height, and its right column grows
 * downwards line by line: vanilla damage blocks first, then Tilta's lines. Ice Ballista under a
 * beacon with a favourite target ran its last line off the panel. SelectedObjectPanel therefore
 * draws the Tilta multipliers line last, and only while its top is not below lastLineTop().
 */
public final class TiltaPanel {

    /** Vanilla draws the right column at the panel top + row3ListY + 31. */
    static final int ROW_OFFSET = 31;
    /** One BODY size 1 line: its ink reaches about 15 px below the top of the row (measured 2026-12-12). */
    static final int LINE_CELL = 15;
    /** objectPanel.png: the frame takes the bottom 12 rows, 147..158 of 159 (measured 2026-12-15). */
    static final int FRAME_BOTTOM = 12;

    private TiltaPanel() {
    }

    /** The largest row3ListY whose line still ends above the panel frame. */
    public static int lastLineTop(int panelHeight) {
        return panelHeight - FRAME_BOTTOM - LINE_CELL - ROW_OFFSET;
    }
}
