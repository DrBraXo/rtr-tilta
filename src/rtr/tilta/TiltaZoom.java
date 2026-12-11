package rtr.tilta;

import java.lang.reflect.Field;

import rtr.system.ScaleControl;

/**
 * An extra camera zoom-out step on large screens (TILTA-PATCH-28, 2.15.0).
 *
 * WHY YOU CANNOT ZOOM OUT ON 4K
 *
 * Vanilla ScaleControl.decreaseWorldScale() lets the world scale go down only while
 * it is greater than the INTERFACE scale:
 *
 *     if (setWorldScale > interfaceScale) setWorldScale -= 1.0f;
 *
 * And ScaleControl.setDisplay() picks the interface scale by the screen: the largest
 * integer at which 1280x720 still fits. On 1080p that is 1, on 1440p 2, on 4K 3. The
 * visible world area is Display / worldScale, so on ANY screen the zoom-out limit
 * shows the same 1280x720 game pixels. A large monitor does not let you see more of
 * the map, it shows the same thing bigger.
 *
 * WHY THE EXTRA STEP IS SAFE
 *
 * Everything that draws the world clips by ScaleControl.getWorldWidth/Height every
 * frame (map, shadows, light, particles, background); there are no screen-sized
 * buffers allocated at startup. MapModule.setMapPosition limits scrolling to the
 * 4096-pixel map plus a 1025 margin on each side, so even 3840 on 4K at scale 1 fits.
 * The game already uses world scale 1 on 1080p. The only new thing: the world is
 * smaller than the interface (getScalingDifference < 1), and all mouse and label
 * coordinate conversions through it are linear.
 *
 * WHY REFLECTION AND NOT A PATCH TO ScaleControl
 *
 * The target scale setWorldScale in ScaleControl is private, with no getter. Patching
 * the class itself means pulling its decompile into src, and CFR could not recover
 * setDisplay in it ("Unable to fully structure code"), so the file does not compile.
 * The field is read and written by name, and the self-test checks on the real jar that
 * it exists and is a float. If the field is missing, we fall back to the vanilla call.
 */
public final class TiltaZoom {

    private static Field target;
    private static boolean resolved;

    private TiltaZoom() {
    }

    /** Zoom out one step, honoring the extra steps from the config. Called instead of the vanilla one. */
    public static void zoomOut() {
        try {
            Field f = targetField();
            if (f == null) {
                ScaleControl.decreaseWorldScale();
                return;
            }
            float now = f.getFloat(null);
            float next = nextTarget(now, ScaleControl.getInterfaceScale(), Tilta.zoomExtraOutSteps());
            if (next != now) {
                f.setFloat(null, next);
            }
        } catch (Throwable t) {
            Tilta.warnOnce("zoom.out", t);
            try {
                ScaleControl.decreaseWorldScale();
            } catch (Throwable ignored) {
                // the vanilla call does not throw by itself; insurance against a second failure
            }
        }
    }

    /**
     * Next target scale when zooming out. A pure function, exercised by the self-test.
     *
     * Vanilla: step down while target > interfaceScale. Here: while target is greater
     * than interfaceScale - extra, and never below 1: at scale 0 the world width is
     * Display / 0, a division by zero. With extra = 0 the behavior is vanilla.
     */
    public static float nextTarget(float target, float interfaceScale, int extra) {
        float floor = interfaceScale - Math.max(0, extra);
        if (floor < 1.0f) {
            floor = 1.0f;
        }
        if (target > floor && target - 1.0f >= 1.0f) {
            return target - 1.0f;
        }
        return target;
    }

    /** The target scale field, or null if it is missing (then the vanilla path). */
    public static synchronized Field targetField() {
        if (!resolved) {
            resolved = true;
            try {
                Field f = ScaleControl.class.getDeclaredField("setWorldScale");
                if (f.getType() == float.class) {
                    f.setAccessible(true);
                    target = f;
                } else {
                    Tilta.warnOnce("zoom.field", new IllegalStateException(
                            "ScaleControl.setWorldScale is " + f.getType() + ", expected float"));
                }
            } catch (Throwable t) {
                Tilta.warnOnce("zoom.field", t);
            }
        }
        return target;
    }
}
