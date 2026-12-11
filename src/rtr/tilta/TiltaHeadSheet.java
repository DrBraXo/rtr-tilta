package rtr.tilta;

import java.io.File;
import java.util.HashMap;
import java.util.Map;
import java.util.function.Predicate;

import org.newdawn.slick.Image;
import org.newdawn.slick.SlickException;

import r2d.image.SpriteSheet;
import rtr.ImageLoader;
import rtr.objects.ObjectModule;
import rtr.objects.towerhead.TowerBase;
import rtr.objects.towerhead.spritesheet.TowerSprite;
import rtr.objects.towerhead.spritesheet.templates.TowerSpriteTemplateSlingTower;
import rtr.objects.towerhead.towerheadflags.WaterCatapultTowerHeadFlags;

/**
 * Water Catapult head (2.19.0): its own sheets next to vanilla towers.png:
 * res/towers/waterCatapult.png (BASE, U1, U2) and waterCatapultIce.png (ICE: ice in
 * the bucket, the tower shoots ice). Sheet 256x128, frame 32: 8 frames per row, rows
 * FACE_LOADED, FACE_UNLOADED, FIRE, RELOAD; timings are the vanilla sling template.
 * TowerSpriteLoader cuts heads only from towers.png, so vanilla is left alone and the
 * tower itself (TowerWaterCatapult) substitutes the sheet.
 *
 * The sheet is loaded once, via ImageLoader: a cache by path and the NEAREST filter
 * (new Image would give LINEAR, blurry when rotated). A failure is remembered too, so
 * the disk is not hit for every tower. Any trouble means a log line and a fallback:
 * ice -> regular sheet -> sling head from towers.png. The size is strictly 256x128:
 * TowerSprite cuts 8x4 frames, it would crash on a smaller sheet and change the timing
 * on a larger one.
 *
 * Load only outside rendering: towers are created in state updates and while loading
 * modules, on the main thread, not between the heads' startUse and endUse.
 * No Slick statics: the self-test and LinkCheck load the class without GL.
 */
public final class TiltaHeadSheet {

    public static final String SHEET = "res/towers/waterCatapult.png";
    public static final String ICE_SHEET = "res/towers/waterCatapultIce.png";
    /** ObjectModule.renderTowers binds it once for all heads. */
    public static final String TOWERS = "res/towers/towers.png";
    public static final int FRAME = 32;
    private static final int FRAMES_PER_ANIMATION = 8;
    private static final int ANIMATIONS = 4;
    public static final int WIDTH = FRAME * FRAMES_PER_ANIMATION;
    public static final int HEIGHT = FRAME * ANIMATIONS;

    /** Path -> cut sheet; null means the sheet is unusable, we do not try a second time. */
    private static final Map<String, SpriteSheet> SHEETS = new HashMap<String, SpriteSheet>();
    /** From the ImageLoader cache: the same object as TowerSpriteLoader's, its texture is the one in use. */
    private static Image towers;

    private TiltaHeadSheet() {
    }

    /** Head of one tower: the sprite and the sheet its frames are cut from. */
    public static final class Head {
        public final TowerSprite sprite;
        /** null means the sling head: frames from towers.png, no texture switch needed. */
        public final Image sheet;
        public final Image towers;

        private Head(TowerSprite sprite, Image sheet, Image towers) {
            this.sprite = sprite;
            this.sheet = sheet;
            this.towers = towers;
        }

        public boolean ownSheet() {
            return this.sheet != null;
        }
    }

    /** Sheets in fallback order: ice only for ICE, then the regular one. */
    public static String[] sheets(int stage) {
        if (stage == WaterCatapultTowerHeadFlags.STAGE_ICE) {
            return new String[] {ICE_SHEET, SHEET};
        }
        return new String[] {SHEET};
    }

    /** First usable sheet in fallback order; null means the sling head. The next one is not touched. */
    public static String choose(int stage, Predicate<String> usable) {
        for (String path : sheets(stage)) {
            if (usable.test(path)) {
                return path;
            }
        }
        return null;
    }

    public static boolean validSize(int width, int height) {
        return width == WIDTH && height == HEIGHT;
    }

    /**
     * Head for a stage (WaterCatapultTowerHeadFlags.stageIndex). Call outside rendering:
     * the first load touches GL.
     */
    public static synchronized Head create(ObjectModule object, int stage) throws SlickException {
        Predicate<String> loaded = new Predicate<String>() {
            @Override
            public boolean test(String path) {
                return sheet(path) != null;
            }
        };
        for (String path = choose(stage, loaded); path != null; path = choose(stage, loaded)) {
            SpriteSheet sheet = SHEETS.get(path);
            try {
                return new Head(new TowerSprite(sheet, new TowerSpriteTemplateSlingTower()), sheet.getSheet(), towers);
            } catch (SlickException | RuntimeException e) {
                SHEETS.put(path, null);
                log(path + " cannot be cut into frames (" + e + ")");
            }
        }
        return new Head(object.createTowerSpriteSheet(TowerBase.TowerType.SLING), null, null);
    }

    private static SpriteSheet sheet(String path) {
        if (SHEETS.containsKey(path)) {
            return SHEETS.get(path);
        }
        SpriteSheet sheet = null;
        try {
            sheet = load(path);
        } catch (SlickException | RuntimeException e) {
            log(path + " failed to load (" + e + ")");
        }
        SHEETS.put(path, sheet);
        return sheet;
    }

    private static SpriteSheet load(String path) throws SlickException {
        // path relative to the game folder, like the shadow layer in MapTilesLoader:
        // without the file ImageLoader would throw "Resource not found"
        if (!new File(path).isFile()) {
            log(path + " not found");
            return null;
        }
        Image image = ImageLoader.getImage(path);
        if (!validSize(image.getWidth(), image.getHeight())) {
            log(path + " is " + image.getWidth() + "x" + image.getHeight() + ", need " + WIDTH + "x" + HEIGHT);
            return null;
        }
        if (towers == null) {
            towers = ImageLoader.getImage(TOWERS);
        }
        return new SpriteSheet(image, FRAME, FRAME);
    }

    private static void log(String reason) {
        System.out.println("[tilta] catapult head: " + reason + " - falling back (ice sheet -> water sheet -> sling head)");
    }
}
