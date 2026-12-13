package rtr.tilta;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.Random;

import org.newdawn.slick.Image;
import org.newdawn.slick.ImageBuffer;

import rtr.ModuleBase;
import rtr.map.MapTilesLoader;
import rtr.objects.ObjectBase;
import rtr.objects.ObjectModule;
import rtr.resources.ResourceModule;
import rtr.states.StateBase;

/**
 * Foreman's Post focus: which category to build first (TILTA-PATCH-32, 2.17.0).
 *
 * WHY
 *
 * The game's priority list is an order of groups by building type. To get "all
 * towers first", the player has to raise every tower separately and then put
 * everything back. Focus does that with one button on the Foreman's Post and is
 * undone with one button too.
 *
 * HOW
 *
 * ObjectModule.sortPriorityList rebuilds the common list every tick
 * (objectMasterBuildingPriorityList) from the player's groups. Right after that
 * rebuild apply() stably moves the buildings of the chosen category to the front:
 * the order among them and the order of the rest do not change. The player's groups
 * (objectGroupedPriorityList) are left alone: the list panel and the save show the
 * player's own order, and Default gives back exactly the vanilla behavior.
 *
 * The same common list is read by builders (AIBuildWork) and haulers
 * (AIDeliverConstructionResource): a resource is carried to the first site in the
 * list that needs it. Which resource to carry, though, the hauler picks at random;
 * preferFocusTypes fixes that (2.17.2). Focus does not touch hit allocation
 * (TiltaForeman.allocate): how many builders go to one site is decided as before.
 *
 * CATEGORIES
 *
 * Exactly the build menu tabs: what the player sees on the Defense tab is what
 * Defense mode raises. verify.py checks the lists below against the RightPanel
 * pages; if they drift apart, the build fails. Upgrades (X_UPGRADE_...), outlines
 * and wall construction sites (X_OUTLINE, X_CONSTRUCTION) belong to their base X.
 *
 * WHEN IT APPLIES
 *
 * Only while there is a finished Foreman's Post that is not paused. Pause it or
 * demolish it and focus is off; the mode is remembered (the panel line says so).
 *
 * COMPLETELY RANDOM (2.20.6)
 *
 * Not a tab: the common list is shuffled every tick instead of being sorted. A builder
 * (AIBuildWork.findWorkNewBuilding) copies the list when it looks for work, takes the first
 * site that needs what it can build and keeps that site until it is done, gone or crowded;
 * it never re-reads the order on the way. So every new pick is random while started work
 * is finished, and haulers likewise carry to a random site. TiltaForeman.nearestWithinGroups
 * stands aside in this mode, otherwise the nearest site would win again. The cap on
 * builders per site stays.
 *
 * ICON
 *
 * Shown on every Foreman's Post whenever the mode is not Default: paused, under
 * construction and marked for demolition too. It is a reminder: "the build list may
 * not follow the panel, because focus is set here". Pause and demolition keep their
 * icons; ours takes the next slot to the right.
 */
public final class TiltaFocus {

    public static final String KEY = "tiltaFocus";

    public enum Mode {
        DEFAULT("Default"),
        WALLS("Gates & Walls"),
        DEFENSE("Defense"),
        FOOD("Food & Water"),
        HOUSING("Housing"),
        CIVICS("Civics"),
        MAGIC("Magic"),
        INDUSTRY("Industry"),
        RANDOM("Completely random");

        public final String label;

        Mode(String label) {
            this.label = label;
        }
    }

    // RightPanel pages. verify.py checks these lists against the menu.
    static final String[] WALLS = {
        "CRYLITHIUM_WALL_GATE_NS", "CRYLITHIUM_WALL_GATE_WE", "STONE_WALL_GATE_NS", "STONE_WALL_GATE_WE",
        "WOOD_FENCE_GATE_NS", "WOOD_FENCE_GATE_WE", "CRYLITHIUM_WALL", "CRYLITHIUM_CURTAIN_WALL",
        "CURTAIN_WALL", "STONE_WALL", "TRASHY_CUBE_WALL", "WOOD_FENCE",
    };
    static final String[] DEFENSE = {
        "CRYSTAL_GOLEM_COMBOBULATOR", "STONE_GOLEM_COMBOBULATOR", "WOOD_GOLEM_COMBOBULATOR",
        "ATTRACT_TOWER", "BANISH_TOWER", "BALLISTA_TOWER", "BOW_TOWER", "BULLET_TOWER",
        "ELEMENTAL_BOLT_TOWER", "PHANTOM_DART_TOWER", "SLING_TOWER", "WATER_CATAPULT", "SPRAY_TOWER",
        "STATIC_TOWER", "SUPPORT_BEACON", "LIGHTNING_ROD", "RECOMBOBULATOR_TOWER", "CORPSE_RECLAIMER",
        "SOUL_ANCHOR",
    };
    static final String[] FOOD = {
        "ANIMAL_PEN", "BOTTLER", "CLUCKER_COOP", "FARM", "SMALL_FOUNTAIN", "LARGE_FOUNTAIN",
        "KITCHEN", "OUTPOST", "RAIN_CATCHER", "RANGER_LODGE", "WATER_PURIFIER", "WELL",
    };
    static final String[] HOUSING = {
        "DOGGO_HOUSE", "HOUSING",
    };
    static final String[] CIVICS = {
        "ANCILLARY", "CLINIC", "COURIER_STATION", "MAINTENANCE_BUILDING", "MARKETPLACE",
        "WAY_MAKER_SHACK", "MIGRATION_WAY_STATION", "FOREMAN_POST", "ROAD_CAMP",
    };
    static final String[] MAGIC = {
        "CRYSTAL_MOTIVATOR", "CULLIS_GATE", "ESSENCE_ALTAR", "ESSENCE_COLLECTOR", "RELIQUARY", "SOUL_LANTERN",
    };
    static final String[] INDUSTRY = {
        "CRYSTAL_HARVESTRY", "LUMBER_SHACK", "MINING_FACILITY",
        "ARMORSMITHY", "BOWYER", "ROCK_TUMBLER", "TOOLSMITHY",
        "CRYSTILLERY", "FORGE", "LUMBER_MILL", "STONE_CUTTERY",
    };

    private static volatile Mode mode = Mode.DEFAULT;
    /** Shuffles the common list in RANDOM mode; touched only by the game thread. */
    private static final Random RANDOM_ORDER = new Random();
    private static Mode[] byOrdinal;

    private TiltaFocus() {
    }

    public static Mode mode() {
        return mode;
    }

    public static void setMode(Mode m) {
        mode = m == null ? Mode.DEFAULT : m;
    }

    /** LMB: next mode, RMB: previous one. */
    public static void cycle(boolean back) {
        Mode[] all = Mode.values();
        int i = mode.ordinal() + (back ? all.length - 1 : 1);
        mode = all[i % all.length];
    }

    /** String for the save. */
    public static String encode() {
        return mode.name();
    }

    /** From the save; missing key or garbage gives Default. Also called on a new game (null). */
    public static void load(String saved) {
        mode = parse(saved);
    }

    public static Mode parse(String saved) {
        if (saved != null) {
            for (Mode m : Mode.values()) {
                if (m.name().equals(saved.trim())) {
                    return m;
                }
            }
        }
        return Mode.DEFAULT;
    }

    /** Base of a type: X_UPGRADE_..., X_OUTLINE, X_CONSTRUCTION -> X. */
    public static String baseName(String name) {
        int u = name.indexOf("_UPGRADE");
        if (u > 0) {
            return name.substring(0, u);
        }
        if (name.endsWith("_OUTLINE")) {
            return name.substring(0, name.length() - "_OUTLINE".length());
        }
        if (name.endsWith("_CONSTRUCTION")) {
            return name.substring(0, name.length() - "_CONSTRUCTION".length());
        }
        return name;
    }

    /** Category by type name; DEFAULT means none of the mode tabs. */
    public static Mode categoryOf(String name) {
        String base = baseName(name);
        if (contains(WALLS, base)) return Mode.WALLS;
        if (contains(DEFENSE, base)) return Mode.DEFENSE;
        if (contains(FOOD, base)) return Mode.FOOD;
        if (contains(HOUSING, base)) return Mode.HOUSING;
        if (contains(CIVICS, base)) return Mode.CIVICS;
        if (contains(MAGIC, base)) return Mode.MAGIC;
        if (contains(INDUSTRY, base)) return Mode.INDUSTRY;
        return Mode.DEFAULT;
    }

    private static boolean contains(String[] a, String s) {
        for (int i = 0; i < a.length; i++) {
            if (a[i].equals(s)) {
                return true;
            }
        }
        return false;
    }

    public static Mode categoryOf(MapTilesLoader.TileSet t) {
        if (t == null) {
            return Mode.DEFAULT;
        }
        Mode[] map = byOrdinal;
        if (map == null) {
            MapTilesLoader.TileSet[] all = MapTilesLoader.TileSet.values();
            map = new Mode[all.length];
            for (int i = 0; i < all.length; i++) {
                map[i] = categoryOf(all[i].name());
            }
            byOrdinal = map;
        }
        return map[t.ordinal()];
    }

    /**
     * Called from sortPriorityList right after the common list is built.
     *
     * The Foreman's Post is looked up IN THE LIST ITSELF, not via TiltaForeman.active():
     * in ObjectModule.update the list of posts is cleared before sortPriorityList and
     * filled after it, so active() here would always answer "no", and focus would
     * silently never turn on.
     */
    public static void apply(ArrayList<ObjectBase> list) {
        Mode m = mode;
        if (m == Mode.DEFAULT || list == null || list.size() < 2) {
            return;
        }
        try {
            boolean post = false;
            int n = list.size();
            boolean[] hit = new boolean[n];
            int hits = 0;
            for (int i = 0; i < n; i++) {
                ObjectBase o = list.get(i);
                if (o == null || o.getObjectFlags() == null) {
                    continue;
                }
                MapTilesLoader.TileSet t = o.getObjectFlags().getBaseType();
                if (!post && TiltaForeman.isForemanPost(t) && !o.isPaused()
                        && o.getObjectFlags().getSubType() == ObjectBase.ObjectSubType.BUILT) {
                    post = true;
                }
                if (categoryOf(t) == m) {
                    hit[i] = true;
                    hits++;
                }
            }
            if (!post) {
                return;
            }
            if (m == Mode.RANDOM) {
                Collections.shuffle(list, RANDOM_ORDER);
                return;
            }
            if (hits == 0 || hits == n) {
                return;
            }
            int[] order = partition(hit);
            ArrayList<ObjectBase> copy = new ArrayList<ObjectBase>(list);
            for (int i = 0; i < n; i++) {
                list.set(i, copy.get(order[i]));
            }
        } catch (Throwable t) {
            Tilta.warnOnce("focus.apply", t);
        }
    }

    /**
     * Haulers (TILTA-PATCH-33, 2.17.2). Vanilla AIDeliverConstructionResource
     * shuffles the list of needed resources at random and carries the first one that
     * is in storage or on the ground to the highest-priority site that needs it.
     * Priority decides WHERE, but WHICH resource is up to chance: with focus on magic,
     * two trips out of three carried wood and stone to towers.
     *
     * Here, right after the shuffle, resources needed by focus sites move to the front;
     * among themselves they keep the same random order. If a resource is not in stock,
     * the vanilla loop moves on to the next one by itself, so the hauler does not idle
     * but carries to the others. Default or no working Foreman's Post: no change.
     *
     * validConstruction is the vanilla HashMap "resource -> sites that need it"
     * (raw in CFR, hence Map<?, ?>).
     */
    public static void preferFocusTypes(ArrayList<ResourceModule.ResourceType> types, Map<?, ?> validConstruction) {
        Mode m = mode;
        // RANDOM: vanilla already picks the resource at random, there is no tab to prefer
        if (m == Mode.DEFAULT || m == Mode.RANDOM || types == null || validConstruction == null || types.size() < 2) {
            return;
        }
        try {
            if (!TiltaForeman.active()) {
                return;
            }
            int n = types.size();
            boolean[] wanted = new boolean[n];
            int hits = 0;
            for (int i = 0; i < n; i++) {
                Object sites = validConstruction.get(types.get(i));
                if (sites instanceof List && anyInCategory((List<?>) sites, m)) {
                    wanted[i] = true;
                    hits++;
                }
            }
            if (hits == 0 || hits == n) {
                return;
            }
            int[] order = partition(wanted);
            ArrayList<ResourceModule.ResourceType> copy = new ArrayList<ResourceModule.ResourceType>(types);
            for (int i = 0; i < n; i++) {
                types.set(i, copy.get(order[i]));
            }
        } catch (Throwable t) {
            Tilta.warnOnce("focus.delivery", t);
        }
    }

    private static boolean anyInCategory(List<?> sites, Mode m) {
        for (int i = 0; i < sites.size(); i++) {
            Object o = sites.get(i);
            if (o instanceof ObjectBase && ((ObjectBase) o).getObjectFlags() != null
                    && categoryOf(((ObjectBase) o).getObjectFlags().getBaseType()) == m) {
                return true;
            }
        }
        return false;
    }

    /** Stable partition: marked ones first, then the rest. A pure function for the self-test. */
    public static int[] partition(boolean[] first) {
        int[] out = new int[first.length];
        int k = 0;
        for (int i = 0; i < first.length; i++) {
            if (first[i]) {
                out[k++] = i;
            }
        }
        for (int i = 0; i < first.length; i++) {
            if (!first[i]) {
                out[k++] = i;
            }
        }
        return out;
    }

    /** Focus is in effect right now (for the icon and the ring; called after update). */
    public static boolean effective() {
        return mode != Mode.DEFAULT && TiltaForeman.active();
    }

    /**
     * The icon is drawn on this building: on any Foreman's Post (under construction,
     * paused, marked for demolition) while the mode is not Default. Sanya asked for it:
     * the icon should always remind about focus, not only when it is in effect right now.
     */
    public static boolean showIconOn(ObjectBase o) {
        return mode != Mode.DEFAULT && o != null && o.getObjectFlags() != null
                && TiltaForeman.isForemanPost(o.getObjectFlags().getBaseType());
    }

    /**
     * Line in the Foreman's Post panel. It hints at the focus button itself (chevron,
     * 2.17.4: not "press F", it is not a key): a long explanation does not fit in the
     * button tooltip (the game's frame holds up to 12 lines).
     */
    public static String panelLine(ObjectBase o) {
        try {
            if (o == null || o.getObjectFlags() == null
                    || !TiltaForeman.isForemanPost(o.getObjectFlags().getBaseType())) {
                return null;
            }
            Mode m = mode;
            if (m == Mode.DEFAULT) {
                return "$GRE1Focus: $RED0off - use the chevron button";
            }
            if (o.getObjectFlags().getSubType() != ObjectBase.ObjectSubType.BUILT) {
                return "$GRE1Focus: $RED0" + m.label + " - after it is built";
            }
            if (!TiltaForeman.active()) {
                return "$GRE1Focus: $RED0" + m.label + " - off while paused";
            }
            return "$GRE1Focus: $RED0" + m.label + sitesNote(m);
        } catch (Throwable t) {
            Tilta.warnOnce("focus.panelLine", t);
            return null;
        }
    }

    /*
     * ", 2 sites, 1 stocked": how many sites of the chosen tab are waiting and how
     * many already have material. A builder only puts in what was delivered, so a site
     * without material does not hold him, and he honestly moves on down the list.
     * Without this number, "Magic" focus with a ballista under construction looks broken
     * (the player asked exactly that), though magic simply has nothing to build with.
     */
    private static String sitesNote(Mode m) {
        ObjectModule objects = (ObjectModule) StateBase.getModule(ModuleBase.ModuleType.OBJECT);
        if (objects == null) {
            return "";
        }
        ArrayList<ObjectBase> list = objects.getObjectMasterBuildingPriorityList();
        int sites = 0;
        int stocked = 0;
        for (int i = 0; i < list.size(); i++) {
            ObjectBase o = list.get(i);
            if (o == null || o.getObjectFlags() == null || o.isPaused()
                    || o.getObjectFlags().getSubType() != ObjectBase.ObjectSubType.CONSTRUCTION
                    || (m != Mode.RANDOM && categoryOf(o.getObjectFlags().getBaseType()) != m)) {
                continue;
            }
            sites++;
            if (hasDeliveredWork(o)) {
                stocked++;
            }
        }
        return sites == 0 ? " - nothing to build" : ", " + sites + (sites == 1 ? " site, " : " sites, ") + stocked + " stocked";
    }

    private static boolean hasDeliveredWork(ObjectBase o) {
        ResourceModule.ResourceType[] all = ResourceModule.ResourceType.values();
        for (int i = 0; i < all.length; i++) {
            ResourceModule.ResourceType type = all[i];
            if (o.getObjectFlags().canBuildingBeBuilt(type)
                    && o.getResourceValueCount(type) < o.getObjectFlags().getResourceValueBaseCount(type)
                    && o.isResourceAvailable(type)) {
                return true;
            }
        }
        return false;
    }

    // ------------------------------------------------------------------ icon

    /*
     * The 24x24 "focus" icon in the style of vanilla res/GUI/pause.png and dismantle.png:
     * a one-pixel black outline, a light top edge, a gradient downwards, a translucent
     * shadow down-right. Double chevron means "this category first". Light blue, like the
     * game's crystals and magic rings: amber was tried on the sprite and blended into the
     * Foreman's Post's own orange brick roof; light blue is also not confused with the
     * yellow pause or the red demolition.
     *
     * The pixels are here rather than in a png next to the game: the installer does not
     * have to place the image, and its absence cannot crash the game with "Resource not
     * found". Built via ImageBuffer on first render (needs the GL thread).
     */
    public static final String[] ICON = {
        "........................",
        "........................",
        "........................",
        "..........aaaa..........",
        ".........aacdaa.........",
        "........aacdedaa........",
        ".......aacdefedaa.......",
        "......aacdeaafedaa......",
        ".....aacdeaaaafedaa.....",
        "....aacdeaabbaafedaa....",
        "....acdeaaaaaaaafedab...",
        "....adeaaaacdaaaafeab...",
        "....aeaaaacdedaaaafab...",
        "....aaaaacdefedaaaaab...",
        ".....baacdeaafedaabbb...",
        ".....aacdeaaaafedaa.....",
        "....aacdeaabbaafedaa....",
        "....acdeaabb..aafedab...",
        "....adeaabb....aafeab...",
        "....aeaabb......aafab...",
        "....aaabb........aaab...",
        ".....bbb..........bbb...",
        "........................",
        "........................",
    };
    // a outline, b shadow, c/d/e/f from light to dark
    public static final int[][] PALETTE = {
        {'a', 0, 0, 0, 255}, {'b', 0, 0, 0, 128},
        {'c', 200, 255, 255, 255}, {'d', 90, 220, 255, 255},
        {'e', 40, 170, 230, 255}, {'f', 20, 120, 190, 255},
    };

    private static Image icon;
    private static boolean iconFailed;

    /** The icon, or null if it could not be built (then we just do not draw it). */
    public static Image icon() {
        if (icon == null && !iconFailed) {
            try {
                ImageBuffer buf = new ImageBuffer(ICON[0].length(), ICON.length);
                for (int y = 0; y < ICON.length; y++) {
                    for (int x = 0; x < ICON[y].length(); x++) {
                        int[] c = color(ICON[y].charAt(x));
                        if (c != null) {
                            buf.setRGBA(x, y, c[1], c[2], c[3], c[4]);
                        }
                    }
                }
                icon = buf.getImage(Image.FILTER_NEAREST);
            } catch (Throwable t) {
                iconFailed = true;
                Tilta.warnOnce("focus.icon", t);
            }
        }
        return icon;
    }

    public static int[] color(char ch) {
        for (int i = 0; i < PALETTE.length; i++) {
            if (PALETTE[i][0] == ch) {
                return PALETTE[i];
            }
        }
        return null;
    }

    /**
     * Where to draw the icon, in pixels from the building's top-left corner: in the
     * next free slot of the vanilla icon row (ObjectBase.renderOverlayIcons). Pause or
     * "restore" take +4; demolition +4, or +36 when paused; slots are 32 apart.
     */
    public static int iconSlot(boolean paused, boolean dismantle) {
        return 4 + (paused ? 32 : 0) + (dismantle ? 32 : 0);
    }

    /** For the self-test: all names from the category lists. */
    static List<String[]> lists() {
        List<String[]> l = new ArrayList<String[]>();
        l.add(WALLS);
        l.add(DEFENSE);
        l.add(FOOD);
        l.add(HOUSING);
        l.add(CIVICS);
        l.add(MAGIC);
        l.add(INDUSTRY);
        return l;
    }
}
