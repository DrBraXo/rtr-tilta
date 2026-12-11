package rtr.tilta;

import java.util.ArrayList;
import java.util.List;

import rtr.objects.ObjectBase;

/**
 * The build priority order survives saving (TILTA-PATCH-31, 2.16.1).
 *
 * WHAT IS BROKEN IN VANILLA
 *
 * Priority in this game is the order of GROUPS of buildings of one type
 * (ObjectModule.objectGroupedPriorityList); the "up/down/to top/to bottom" buttons
 * reorder the groups. But only the list of buildings is saved (getRegionalSaveData
 * writes object0..N), and after loading sortPriorityList rebuilds the groups from
 * scratch, in the order the buildings were placed. So "this type to the top" lives
 * only until a reload. The player put the Soul Anchor at the top of the list,
 * reloaded, and the anchor was again behind walls and houses placed earlier, and the
 * builders "ignored it". Found by analyzing his saves 62-67: thirty sites without
 * progress with nine builders.
 *
 * WHAT WE DO
 *
 * On save we write the group order as one string (base type names separated by
 * commas) under the tiltaPriorityOrder key next to objectLastID. On load we remember
 * the string, and on the first group rebuild we reorder the groups by it. Types not
 * in the string (built after the save, or a save without the key) go after the known
 * ones in their previous order, exactly where vanilla would put them.
 * A save without the key (vanilla, an old mod version) loads as before.
 */
public final class TiltaPriority {

    public static final String KEY = "tiltaPriorityOrder";

    private static volatile String pending;

    private TiltaPriority() {
    }

    /** String for the save: base types of the groups in the current order. */
    public static String encode(ArrayList<ArrayList<ObjectBase>> groups) {
        try {
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < groups.size(); i++) {
                ArrayList<ObjectBase> g = groups.get(i);
                if (g == null || g.isEmpty() || g.get(0) == null || g.get(0).getObjectFlags() == null) {
                    continue;
                }
                if (sb.length() > 0) {
                    sb.append(',');
                }
                sb.append(g.get(0).getObjectFlags().getBaseType().name());
            }
            return sb.toString();
        } catch (Throwable t) {
            Tilta.warnOnce("priority.encode", t);
            return "";
        }
    }

    /** Called when loading a save: remember the order until the first group rebuild. */
    public static void remember(String saved) {
        pending = (saved == null || saved.isEmpty() || "null".equals(saved)) ? null : saved;
    }

    /** Reorder the groups by the remembered order, once after loading. */
    public static void applyPending(ArrayList<ArrayList<ObjectBase>> groups) {
        String saved = pending;
        if (saved == null) {
            return;
        }
        pending = null;
        try {
            List<String> names = new ArrayList<String>();
            for (int i = 0; i < groups.size(); i++) {
                ArrayList<ObjectBase> g = groups.get(i);
                names.add(g == null || g.isEmpty() ? "" : g.get(0).getObjectFlags().getBaseType().name());
            }
            int[] order = reorder(names, saved);
            ArrayList<ArrayList<ObjectBase>> copy = new ArrayList<ArrayList<ObjectBase>>(groups);
            groups.clear();
            for (int i = 0; i < order.length; i++) {
                groups.add(copy.get(order[i]));
            }
        } catch (Throwable t) {
            Tilta.warnOnce("priority.apply", t);
        }
    }

    /**
     * New order of group indices. A pure function, exercised by the self-test.
     * First the groups named in the saved string, in its order; then the rest in
     * their current order.
     */
    public static int[] reorder(List<String> current, String saved) {
        String[] want = saved.split(",");
        int n = current.size();
        boolean[] used = new boolean[n];
        int[] out = new int[n];
        int k = 0;
        for (int w = 0; w < want.length; w++) {
            String name = want[w].trim();
            for (int i = 0; i < n; i++) {
                if (!used[i] && name.equals(current.get(i))) {
                    used[i] = true;
                    out[k++] = i;
                    break;
                }
            }
        }
        for (int i = 0; i < n; i++) {
            if (!used[i]) {
                out[k++] = i;
            }
        }
        return out;
    }
}
