import java.io.File;
import java.lang.reflect.Method;
import java.net.URL;
import java.net.URLClassLoader;
import java.util.ArrayList;
import java.util.List;

/**
 * Smoke test of the built Core.jar: loads its classes with a real class loader.
 *
 * What it catches: a broken constant pool, mismatched descriptors, missing
 * types in signatures, lost superclasses. What it does NOT catch: game logic,
 * which needs a display and LWJGL, so only on a live machine.
 *
 * Tilta is checked fully, including getter calls, because it
 * does not depend on any rtr.* class and initializes without the game.
 */
public class LinkCheck {

    private static int passed = 0;
    private static int failed = 0;

    public static void main(String[] args) throws Exception {
        File jar = new File(args[0]);
        File libs = new File(args[1]);

        List<URL> urls = new ArrayList<URL>();
        urls.add(jar.toURI().toURL());
        File[] libFiles = libs.listFiles();
        if (libFiles != null) {
            for (File f : libFiles) {
                if (f.getName().endsWith(".jar")) {
                    urls.add(f.toURI().toURL());
                }
            }
        }
        URLClassLoader cl = new URLClassLoader(urls.toArray(new URL[0]), null);

        // Structural loading without initialization: game classes pull in LWJGL in static init.
        structural(cl, "rtr.system.Launcher");
        structural(cl, "rtr.objects.towerhead.towerheadflags.TowerHeadFlags");
        structural(cl, "rtr.missiles.MissileBase");
        structural(cl, "rtr.objects.towerhead.towerheadflags.BowTowerHeadFlags");
        structural(cl, "rtr.spawning.SpawnModule");
        structural(cl, "rtr.gui.states.shared.RightObjectDescriptionPanel");
        structural(cl, "rtr.gui.states.playstate.SelectedObjectPanel");
        structural(cl, "rtr.tilta.TiltaTargeting");
        structural(cl, "rtr.objects.towerhead.TowerSupportBeacon");
        structural(cl, "rtr.objects.towerhead.TowerCorpseReclaimer");
        structural(cl, "rtr.objects.towerhead.TowerSoulAnchor");
        structural(cl, "rtr.objects.objectflags.towers.SoulAnchorFlags");
        structural(cl, "rtr.map.tileSets.objects.SoulAnchor");

        // Check that the patch is visible via reflection, not only in the bytes
        methodExists(cl, "rtr.objects.towerhead.towerheadflags.TowerHeadFlags", "getFullReloadRate");
        methodExists(cl, "rtr.missiles.MissileBase", "applyTiltaTowerDamage");
        methodExists(cl, "rtr.objects.towerhead.TowerBase", "cycleTiltaFavourite");
        // target icon: the iconMob signature must match MobBase from the same jar
        methodExists(cl, "rtr.tilta.TiltaTargeting", "iconMob");
        methodExists(cl, "rtr.tilta.TiltaTargeting", "label");
        // upgrade stages and Soul Anchor
        methodExists(cl, "rtr.tilta.Tilta", "soulAnchorPeriodTicks");
        methodExists(cl, "rtr.tilta.Tilta", "auraDamageFor");
        methodExists(cl, "rtr.objects.towerhead.towerheadflags.SoulAnchorTowerHeadFlags", "stageIndex");
        enumOrder(cl, "rtr.objects.towerhead.TowerBase$TowerUpgradeStage",
                "BASE", "UPGRADE_1", "UPGRADE_2", "UPGRADE_3", "FIRE", "POISON", "ICE", "LIGHTNING");
        // tooltip over the cursor: both the drawing itself and the toggle on the button
        methodExists(cl, "rtr.gui.buttons.GUIToolTipOverlay", "renderToolTipAbove");
        methodExists(cl, "rtr.gui.buttons.GUIButton", "setTiltaToolTipAbove");
        enumOrder(cl, "rtr.gui.buttons.GUIToolTipOverlay$ToolTipPosition", "LEFT", "RIGHT");
        // the Soul Lantern and the Soul Warden profession
        structural(cl, "rtr.objects.objectflags.village.SoulLanternFlags");
        structural(cl, "rtr.mobs.jobs.MobJobSoulWarden");
        structural(cl, "rtr.tilta.TiltaLantern");
        methodExists(cl, "rtr.tilta.TiltaLantern", "prayBlocked");
        methodExists(cl, "rtr.tilta.Tilta", "lanternEnergyMax");
        // The profiler is called from PlayState on EVERY frame in 58 places, so
        // a linkage error here means a crash right on entering a game.
        structural(cl, "rtr.tilta.TiltaProf");
        methodExists(cl, "rtr.tilta.TiltaProf", "frame");
        methodExists(cl, "rtr.tilta.TiltaProf", "stop");
        methodExists(cl, "rtr.tilta.Tilta", "perfOptimizations");
        methodExists(cl, "rtr.objects.ObjectModule", "getTiltaVillageTypes");
        // 2.19.0: water catapult: projectiles moved out of vanilla, our own projectiles and statuses
        structural(cl, "rtr.missiles.MissileModule");
        structural(cl, "rtr.missiles.MissileFactory");
        structural(cl, "rtr.missiles.catapult.MissileCatapultShotBase");
        structural(cl, "rtr.missiles.catapult.MissileWaterCatapultShot");
        structural(cl, "rtr.missiles.catapult.MissileHeavyWaterCatapultShot");
        structural(cl, "rtr.missiles.catapult.MissileReinforcedWaterCatapultShot");
        structural(cl, "rtr.missiles.catapult.MissileIceCatapultShot");
        structural(cl, "rtr.tilta.TiltaStatus");
        structural(cl, "rtr.tilta.TiltaCatapult");
        methodExists(cl, "rtr.missiles.MissileBase", "tiltaShotDamageMultiplier");
        methodExists(cl, "rtr.missiles.catapult.MissileCatapultShotBase", "tiltaShotDamageMultiplier");
        methodExists(cl, "rtr.tilta.TiltaStatus", "chilledVelocity");
        methodExists(cl, "rtr.tilta.TiltaStatus", "isSoaked");
        methodExists(cl, "rtr.tilta.Tilta", "catapultDamageMultiplier");
        methodExists(cl, "rtr.mobs.monsters.FireElemental", "updateStatistics");
        for (String monster : new String[] {"FireElemental", "Specter", "SpecterChild", "Drone"}) {
            structural(cl, "rtr.mobs.monsters." + monster);
            methodExists(cl, "rtr.mobs.monsters." + monster, "calculatedCurrentVelocity");
        }
        // 2.19.0: the tower itself: tileset, flags, head, and where they are used
        structural(cl, "rtr.map.tileSets.objects.WaterCatapult");
        structural(cl, "rtr.objects.objectflags.towers.WaterCatapultFlags");
        structural(cl, "rtr.objects.towerhead.TowerWaterCatapult");
        structural(cl, "rtr.objects.towerhead.towerheadflags.WaterCatapultTowerHeadFlags");
        structural(cl, "rtr.tilta.TiltaCatapult$RainCharge");
        methodExists(cl, "rtr.tilta.TiltaCatapult", "densestTarget");
        methodExists(cl, "rtr.tilta.TiltaCatapult", "panelLine");
        methodExists(cl, "rtr.tilta.TiltaCatapult", "shotsFromWater");
        methodExists(cl, "rtr.tilta.TiltaCatapult$RainCharge", "tick");
        methodExists(cl, "rtr.tilta.Tilta", "catapultRainTicksPerShot");
        methodExists(cl, "rtr.tilta.Tilta", "catapultEssencePerShot");
        methodExists(cl, "rtr.tilta.Tilta", "catapultRange");
        methodExists(cl, "rtr.tilta.TiltaPanel", "lastLineTop");
        methodExists(cl, "rtr.objects.towerhead.TowerWaterCatapult", "tiltaPanelLine");
        methodExists(cl, "rtr.objects.towerhead.towerheadflags.WaterCatapultTowerHeadFlags", "stageIndex");
        methodExists(cl, "rtr.objects.towerhead.towerheadflags.WaterCatapultTowerHeadFlags", "getFireEnergyCost");
        // our own head: a sheet loader without Slick statics and the texture switch in render
        structural(cl, "rtr.tilta.TiltaHeadSheet");
        structural(cl, "rtr.tilta.TiltaHeadSheet$Head");
        methodExists(cl, "rtr.tilta.TiltaHeadSheet", "create");
        methodExists(cl, "rtr.tilta.TiltaHeadSheet", "choose");
        methodExists(cl, "rtr.tilta.TiltaHeadSheet", "validSize");
        methodExists(cl, "rtr.objects.towerhead.TowerWaterCatapult", "render");
        // 2.20.0: building toggles: the menu, click, hover and placement all go here
        structural(cl, "rtr.tilta.TiltaBuildMenu");
        methodExists(cl, "rtr.tilta.TiltaBuildMenu", "allows");
        methodExists(cl, "rtr.tilta.TiltaBuildMenu", "hidden");
        methodExists(cl, "rtr.tilta.Tilta", "soulLanternEnabled");
        methodExists(cl, "rtr.gui.states.playstate.RightPanel", "tiltaBuildButton");

        // Tilta is loaded and actually called
        live(cl);

        System.out.println("passed=" + passed + " failed=" + failed);
        if (failed > 0) {
            System.exit(1);
        }
    }

    private static void structural(ClassLoader cl, String name) {
        try {
            Class<?> c = Class.forName(name, false, cl);
            c.getDeclaredMethods();
            c.getDeclaredFields();
            c.getDeclaredConstructors();
            if (c.getSuperclass() != null) {
                c.getSuperclass().getName();
            }
            ok("загрузился и разобрался: " + name);
        } catch (Throwable t) {
            bad(name + " -> " + t);
        }
    }

    private static void methodExists(ClassLoader cl, String cls, String method) {
        try {
            Class<?> c = Class.forName(cls, false, cl);
            for (Method m : c.getDeclaredMethods()) {
                if (m.getName().equals(method)) {
                    ok("метод на месте: " + cls + "." + method + "()");
                    return;
                }
            }
            bad("метод не найден: " + cls + "." + method + "()");
        } catch (Throwable t) {
            bad(cls + " -> " + t);
        }
    }

    /** Recompiling an enum must never reorder its constants. */
    private static void enumOrder(ClassLoader cl, String cls, String... expected) {
        try {
            Class<?> c = Class.forName(cls, false, cl);
            Object[] vals = c.getEnumConstants();
            if (vals == null || vals.length != expected.length) {
                bad(cls + ": констант " + (vals == null ? "null" : String.valueOf(vals.length))
                        + ", ждал " + expected.length);
                return;
            }
            for (int i = 0; i < expected.length; i++) {
                if (!expected[i].equals(vals[i].toString())) {
                    bad(cls + ": на позиции " + i + " лежит " + vals[i] + ", ждал " + expected[i]);
                    return;
                }
            }
            ok("порядок констант сохранён: " + cls);
        } catch (Throwable t) {
            bad(cls + " -> " + t);
        }
    }

    private static void live(ClassLoader cl) {
        try {
            Class<?> c = Class.forName("rtr.tilta.Tilta", true, cl);
            float d = (Float) c.getMethod("towerDamageMultiplier").invoke(null);
            float r = (Float) c.getMethod("towerRangeMultiplier").invoke(null);
            float s = (Float) c.getMethod("towerAttackSpeedMultiplier").invoke(null);
            ok("Tilta из jar работает: damage=" + d + " range=" + r + " speed=" + s);

            int scaled = (Integer) c.getMethod("scaleUp", int.class, float.class).invoke(null, 16, 1.5f);
            if (scaled == 24) {
                ok("scaleUp из jar считает верно (16 -> 24)");
            } else {
                bad("scaleUp из jar вернул " + scaled + ", ждал 24");
            }
        } catch (Throwable t) {
            bad("Tilta -> " + t);
        }
    }

    private static void ok(String s) {
        passed++;
        System.out.println("  ok   " + s);
    }

    private static void bad(String s) {
        failed++;
        System.out.println("  FAIL " + s);
    }
}
