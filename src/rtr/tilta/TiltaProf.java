package rtr.tilta;

import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStreamWriter;
import java.io.Writer;

import rtr.ModuleBase;
import rtr.SettingsParser;
import rtr.console.Console;
import rtr.mobs.MobModule;
import rtr.objects.ObjectModule;
import rtr.particles.ParticleModule;
import rtr.resources.ResourceModule;
import rtr.states.StateBase;
import rtr.system.ScaleControl;

/**
 * Frame profiler (TILTA-PATCH-18).
 *
 * Why it is needed at all when the game has its own. In PlayState.render and
 * PlayState.update the author ALREADY placed measurements around every module, exactly where
 * they are needed. But they are switched on by a local variable profiling = false,
 * which can't be touched from the game, and the timer itself (Utilities.startTimer) is built so
 * that it is of no use for this task:
 *
 *   1. It is in MILLISECONDS. A whole frame at 60 fps is 16 ms and there are about forty modules,
 *      so nearly every one honestly shows 0 and the culprit is invisible.
 *   2. It prints EVERY measurement to the console. Forty lines per frame, sixty
 *      frames per second: 2400 lines per second; the output itself becomes the main
 *      slowdown, and what is measured stops having anything to do with the game without the profiler.
 *   3. It keeps ONE static startTime/endTime pair, so it only measures
 *      sequential sections and silently lies on any nested measurement.
 *
 * Hence here: nanoseconds, accumulation instead of printing, a report every N seconds and
 * a CSV next to tilta.properties. The measurement points are the author's own:
 * the patch only replaces the timer calls, not a single new line is added to the render
 * order.
 *
 * The FULL frame time is counted separately. This is not decoration: sum(modules) noticeably
 * below the frame means the CPU has handed everything off and we are waiting for the GPU or
 * the swap, i.e. bound by resolution and fill rate, not by logic. The opposite means
 * CPU-bound. Without this line the per-module numbers alone can't tell
 * two completely different diagnoses apart.
 *
 * Enabled from tilta.properties (perf.profile=true) and does NOT take a hot
 * key: the config is re-read on the fly, so the profiler can be switched on and
 * off right during a game, and no existing key risks
 * changing its behaviour.
 */
public final class TiltaProf {

    /** Maximum number of sections. With headroom: PlayState has about forty. */
    private static final int MAX_SLOTS = 96;

    private static final String[] names = new String[MAX_SLOTS];
    private static final long[] totalNanos = new long[MAX_SLOTS];
    private static final long[] maxNanos = new long[MAX_SLOTS];
    private static final long[] calls = new long[MAX_SLOTS];
    private static final boolean[] isRender = new boolean[MAX_SLOTS];
    private static int slotCount;

    /** Item counters: not time but the number of passes inside hot loops. */
    private static final int MAX_COUNTERS = 32;
    private static final String[] counterNames = new String[MAX_COUNTERS];
    private static final long[] counterValues = new long[MAX_COUNTERS];
    private static int counterCount;

    private static long sectionStart;
    private static long frames;
    private static long windowStart;
    private static long frameWallTotal;
    private static long frameWallMax;
    private static long lastFrameMark;

    private static Writer csv;
    private static boolean csvFailed;
    private static long reportIndex;

    private TiltaProf() {
    }

    public static boolean enabled() {
        return Tilta.perfProfile();
    }

    /** Start of a section. Paired with stop(). */
    public static void start() {
        sectionStart = System.nanoTime();
    }

    /**
     * End of a section.
     *
     * The slot is looked up by name with a linear scan. This is deliberate: there are forty slots, and
     * a HashMap here would mean hashing the string and possibly allocating on each
     * of the forty sections every frame, i.e. the profiler would be measuring itself.
     * Forty reference comparisons against interned literals are cheaper.
     */
    public static void stop(String name, boolean render) {
        long dt = System.nanoTime() - sectionStart;
        int slot = slotFor(name, render);
        if (slot < 0) {
            return;
        }
        totalNanos[slot] += dt;
        ++calls[slot];
        if (dt > maxNanos[slot]) {
            maxNanos[slot] = dt;
        }
    }

    private static int slotFor(String name, boolean render) {
        for (int i = 0; i < slotCount; i++) {
            if (names[i] == name || names[i].equals(name)) {
                return i;
            }
        }
        if (slotCount >= MAX_SLOTS) {
            return -1;
        }
        names[slotCount] = name;
        isRender[slotCount] = render;
        return slotCount++;
    }

    // --- Breakdown by mob AI type.
    //
    // A separate mechanism, not the regular slots, for two reasons. First, this is a
    // NESTED measurement: it runs inside the "Mob" section of PlayState.update, while
    // start()/stop() keep a single static mark and would overwrite the outer measurement.
    // So here the mark lives in the caller's local variable.
    // Second, there are not forty calls per frame here but one per EVERY mob: with
    // 1167 mobs, a slot lookup by string would mean over a thousand string comparisons
    // per tick, i.e. the profiler would be measuring itself. We index by ordinal.
    private static final int MAX_AI = 64;
    private static final String[] aiNames = new String[MAX_AI];
    private static final long[] aiTotal = new long[MAX_AI];
    private static final long[] aiMax = new long[MAX_AI];
    private static final long[] aiCalls = new long[MAX_AI];

    /** Current time for nested measurements. The caller keeps the mark. */
    public static long nanos() {
        return System.nanoTime();
    }

    public static void addAi(int ordinal, String name, long startNanos) {
        if (ordinal < 0 || ordinal >= MAX_AI) {
            return;
        }
        long dt = System.nanoTime() - startNanos;
        aiNames[ordinal] = name;
        aiTotal[ordinal] += dt;
        ++aiCalls[ordinal];
        if (dt > aiMax[ordinal]) {
            aiMax[ordinal] = dt;
        }
    }

    /** Add to an item counter (loop passes, number of entities, etc.). */
    public static void count(String name, long amount) {
        if (!enabled()) {
            return;
        }
        for (int i = 0; i < counterCount; i++) {
            if (counterNames[i] == name || counterNames[i].equals(name)) {
                counterValues[i] += amount;
                return;
            }
        }
        if (counterCount >= MAX_COUNTERS) {
            return;
        }
        counterNames[counterCount] = name;
        counterValues[counterCount] = amount;
        ++counterCount;
    }

    /**
     * Frame start mark. The full frame time is also computed here, from the difference
     * between two marks rather than the sum of sections, otherwise waiting for the GPU and the swap
     * would not be measured at all.
     */
    public static void frame() {
        if (!enabled()) {
            if (frames > 0) {
                reset();
            }
            return;
        }
        long now = System.nanoTime();
        if (windowStart == 0L) {
            windowStart = now;
            lastFrameMark = now;
            return;
        }
        long wall = now - lastFrameMark;
        lastFrameMark = now;
        frameWallTotal += wall;
        if (wall > frameWallMax) {
            frameWallMax = wall;
        }
        ++frames;
        long windowNanos = now - windowStart;
        if (windowNanos >= (long) Tilta.perfReportSeconds() * 1000000000L) {
            report(windowNanos);
            reset();
            windowStart = now;
            lastFrameMark = now;
        }
    }

    private static void reset() {
        for (int i = 0; i < slotCount; i++) {
            totalNanos[i] = 0L;
            maxNanos[i] = 0L;
            calls[i] = 0L;
        }
        for (int i = 0; i < counterCount; i++) {
            counterValues[i] = 0L;
        }
        for (int i = 0; i < MAX_AI; i++) {
            aiTotal[i] = 0L;
            aiMax[i] = 0L;
            aiCalls[i] = 0L;
        }
        frames = 0L;
        frameWallTotal = 0L;
        frameWallMax = 0L;
    }

    private static void report(long windowNanos) {
        if (frames <= 0) {
            return;
        }
        double fps = (double) frames * 1000000000.0 / (double) windowNanos;
        double frameMs = (double) frameWallTotal / (double) frames / 1000000.0;

        long renderSum = 0L;
        long updateSum = 0L;
        for (int i = 0; i < slotCount; i++) {
            if (isRender[i]) {
                renderSum += totalNanos[i];
            } else {
                updateSum += totalNanos[i];
            }
        }
        double renderMs = (double) renderSum / (double) frames / 1000000.0;
        double updateMs = (double) updateSum / (double) frames / 1000000.0;
        // Everything that fell outside every section: GUI, fonts, swap and WAITING FOR THE GPU.
        // This is the line that tells "CPU-bound" from "resolution-bound":
        // when GPU-bound the modules are cheap and the remainder is huge.
        double otherMs = frameMs - renderMs - updateMs;

        StringBuilder sb = new StringBuilder(2048);
        sb.append("[tilta-prof] #").append(reportIndex)
                .append(" fps ").append(round1(fps))
                .append(" | frame ").append(round2(frameMs)).append(" ms")
                .append(" (max ").append(round2((double) frameWallMax / 1000000.0)).append(")")
                .append(" = render ").append(round2(renderMs))
                .append(" + update ").append(round2(updateMs))
                .append(" + other/GPU ").append(round2(otherMs));
        line(sb.toString());
        line("[tilta-prof]   " + describeView());

        appendCounts();

        // Top sections by contribution to the frame. Only noticeable ones are printed: with forty
        // modules the full list is unreadable, and a zero in the console helps nobody.
        int[] order = orderByTotal();
        int shown = 0;
        for (int k = 0; k < slotCount && shown < 14; k++) {
            int i = order[k];
            if (calls[i] == 0L) {
                continue;
            }
            double perFrame = (double) totalNanos[i] / (double) frames / 1000000.0;
            if (perFrame < 0.05) {
                break;
            }
            line("[tilta-prof]   " + (isRender[i] ? "R " : "U ") + pad(names[i], 18)
                    + round2(perFrame) + " ms/frame"
                    + "  max " + round2((double) maxNanos[i] / 1000000.0)
                    + "  calls/frame " + round1((double) calls[i] / (double) frames));
            ++shown;
        }
        reportAi();
        writeCsv(fps, frameMs, renderMs, updateMs, otherMs, order);
        ++reportIndex;
    }

    /**
     * Frame context: resolution, zoom, how many tiles are actually visible, shadows.
     *
     * Written to EVERY CSV row, and this is not redundancy. The cost of a frame depends
     * on the visible area, and the visible area is Display / worldScale, i.e.
     * CHANGING THE ZOOM has exactly the same effect as changing the resolution. So
     * one run in which the player played with the zoom is enough: it yields
     * several "frame cost versus visible area" points on the same
     * hardware and the same save. This is even cleaner than comparing two runs on
     * different machines, because the world state does not change between the points.
     *
     * Shadows are in the list because a mob's shadow is drawn by a separate unbatched call
     * for every visible mob, so the setting directly affects the number of calls.
     */
    private static String describeView() {
        try {
            int ww = ScaleControl.getWorldWidth();
            int wh = ScaleControl.getWorldHeight();
            float zoom = ScaleControl.getWorldScale();
            long tiles = (long) (ww / 16) * (long) (wh / 16);
            return "view: " + Math.round(ww * zoom) + "x" + Math.round(wh * zoom)
                    + ", zoom " + round1(zoom)
                    + ", visible " + (ww / 16) + "x" + (wh / 16) + " = " + tiles + " tiles"
                    + ", shadows " + (SettingsParser.getShadows() ? "on" : "off");
        } catch (Throwable ignored) {
            return "view: unavailable";
        }
    }

    /** The same numbers, but as CSV columns. The order matches the header. */
    private static String viewColumns() {
        try {
            int ww = ScaleControl.getWorldWidth();
            int wh = ScaleControl.getWorldHeight();
            float zoom = ScaleControl.getWorldScale();
            return Math.round(ww * zoom) + "," + Math.round(wh * zoom) + ","
                    + round1(zoom) + "," + ((long) (ww / 16) * (long) (wh / 16)) + ","
                    + (SettingsParser.getShadows() ? 1 : 0) + ","
                    + sceneCount(ModuleBase.ModuleType.MOB) + ","
                    + sceneCount(ModuleBase.ModuleType.OBJECT) + ","
                    + sceneCount(ModuleBase.ModuleType.PARTICLE) + ","
                    + sceneCount(ModuleBase.ModuleType.RESOURCE);
        } catch (Throwable ignored) {
            return "0,0,0,0,0,0,0,0,0";
        }
    }

    private static int sceneCount(ModuleBase.ModuleType type) {
        try {
            Object m = StateBase.getModule(type);
            if (m == null) {
                return -1;
            }
            if (m instanceof MobModule) {
                return ((MobModule) m).getMobArray().size();
            }
            if (m instanceof ObjectModule) {
                return ((ObjectModule) m).getObjectsArrayList().size();
            }
            if (m instanceof ParticleModule) {
                return ((ParticleModule) m).getParticleCount();
            }
            if (m instanceof ResourceModule) {
                return ((ResourceModule) m).getResources().size();
            }
            return -1;
        } catch (Throwable ignored) {
            return -1;
        }
    }

    /**
     * Breakdown inside mob.update by AI type.
     *
     * It is what answers the question that the module numbers raise but don't
     * settle: the Mob section turned out to be the most expensive in the frame, yet it holds a dozen
     * different AIs, and without a breakdown it is unclear whether to fix job search, pathfinding or
     * something else.
     */
    private static void reportAi() {
        long total = 0L;
        for (int i = 0; i < MAX_AI; i++) {
            total += aiTotal[i];
        }
        if (total <= 0L) {
            return;
        }
        line("[tilta-prof]   mob AI, total "
                + round2((double) total / (double) frames / 1000000.0) + " ms/frame:");
        // printed in descending order, but without sorting the array: there are few entries
        int shown = 0;
        long printedAbove = Long.MAX_VALUE;
        while (shown < 8) {
            int best = -1;
            for (int i = 0; i < MAX_AI; i++) {
                if (aiCalls[i] == 0L || aiTotal[i] >= printedAbove) {
                    continue;
                }
                if (best < 0 || aiTotal[i] > aiTotal[best]) {
                    best = i;
                }
            }
            if (best < 0) {
                break;
            }
            printedAbove = aiTotal[best];
            double perFrame = (double) aiTotal[best] / (double) frames / 1000000.0;
            if (perFrame < 0.02) {
                break;
            }
            line("[tilta-prof]     " + pad(aiNames[best], 22) + round2(perFrame) + " ms/frame"
                    + "  max " + round2((double) aiMax[best] / 1000000.0)
                    + "  calls/frame " + round1((double) aiCalls[best] / (double) frames));
            ++shown;
        }
    }

    private static void appendCounts() {
        try {
            StringBuilder c = new StringBuilder(160);
            c.append("[tilta-prof]   scene: mobs ").append(sceneCount(ModuleBase.ModuleType.MOB))
                    .append(", objects ").append(sceneCount(ModuleBase.ModuleType.OBJECT))
                    .append(", particles ").append(sceneCount(ModuleBase.ModuleType.PARTICLE))
                    .append(", ground resources ").append(sceneCount(ModuleBase.ModuleType.RESOURCE));
            line(c.toString());
            if (counterCount > 0) {
                StringBuilder k = new StringBuilder(160);
                k.append("[tilta-prof]   counters:");
                for (int i = 0; i < counterCount; i++) {
                    k.append(" ").append(counterNames[i]).append(" ")
                            .append(frames > 0 ? counterValues[i] / frames : counterValues[i])
                            .append("/frame");
                }
                line(k.toString());
            }
        } catch (Throwable ignored) {
            // the report has no right to crash the game
        }
    }

    /** Simple insertion sort: forty slots, a report every five seconds. */
    private static int[] orderByTotal() {
        int[] order = new int[slotCount];
        for (int i = 0; i < slotCount; i++) {
            order[i] = i;
        }
        for (int i = 1; i < slotCount; i++) {
            int cur = order[i];
            int j = i - 1;
            while (j >= 0 && totalNanos[order[j]] < totalNanos[cur]) {
                order[j + 1] = order[j];
                --j;
            }
            order[j + 1] = cur;
        }
        return order;
    }

    private static void writeCsv(double fps, double frameMs, double renderMs,
                                 double updateMs, double otherMs, int[] order) {
        if (csvFailed) {
            return;
        }
        try {
            if (csv == null) {
                csv = openCsv();
                if (csv == null) {
                    csvFailed = true;
                    return;
                }
            }
            String head = reportIndex + "," + round2(fps) + "," + round2(frameMs) + ","
                    + round2(renderMs) + "," + round2(updateMs) + "," + round2(otherMs) + ","
                    + viewColumns() + ",";
            for (int k = 0; k < slotCount; k++) {
                int i = order[k];
                if (calls[i] == 0L) {
                    continue;
                }
                csv.write(head + names[i] + "," + (isRender[i] ? "render" : "update") + ","
                        + round3((double) totalNanos[i] / (double) frames / 1000000.0) + ","
                        + round3((double) maxNanos[i] / 1000000.0) + ","
                        + round2((double) calls[i] / (double) frames) + "\n");
            }
            for (int i = 0; i < counterCount; i++) {
                csv.write(head + "count:" + counterNames[i] + ",count,"
                        + (frames > 0 ? counterValues[i] / frames : counterValues[i]) + ",0,0\n");
            }
            // The AI breakdown MUST go into the CSV. In the previous version it went out
            // only through line(), i.e. to the game console and logs/<date>.txt.
            // The player sent a CSV without the log, and the most needed part of the measurement was lost,
            // although it had been collected.
            for (int i = 0; i < MAX_AI; i++) {
                if (aiCalls[i] == 0L) {
                    continue;
                }
                csv.write(head + "ai:" + aiNames[i] + ",ai,"
                        + round3((double) aiTotal[i] / (double) frames / 1000000.0) + ","
                        + round3((double) aiMax[i] / 1000000.0) + ","
                        + round2((double) aiCalls[i] / (double) frames) + "\n");
            }
            csv.flush();
        } catch (Throwable t) {
            csvFailed = true;
            Console.out("[tilta-prof] CSV unavailable: " + t, true);
        }
    }

    /**
     * One report line.
     *
     * verbose = false, not true, and this matters. With verbose = true Console.out
     * prints to stdout and returns WITHOUT adding the line to the game console if the
     * player has not enabled verbose console, and it is off by default. So
     * the report would go only to the log, and someone who deliberately enabled the
     * profiler and is watching the screen would see nothing.
     *
     * There is no System.out.println of our own here: Console.out prints to stdout itself,
     * otherwise every report line would be duplicated in the log. Println remains only
     * as a fallback for the first frames, before the console is up.
     */
    private static boolean consoleBroken;

    private static final String CSV_HEADER =
            "report,fps,frame_ms,render_ms,update_ms,other_ms,"
            + "display_w,display_h,zoom,visible_tiles,shadows,"
            + "mobs,objects,particles,ground_resources,"
            + "section,phase,ms_per_frame,max_ms,calls_per_frame";

    /**
     * Open the CSV WITHOUT corrupting a file from a previous version.
     *
     * The first version simply appended and wrote the header only if the file
     * did not exist. When the set of columns grew, the player still had the file from the previous
     * build: the new rows landed under the OLD eleven-field header, and
     * the file became unreadable to an ordinary parser. It had to be taken apart by hand by
     * the number of fields per row.
     *
     * Now the header is checked, and on a mismatch a new numbered file is taken:
     * tilta-perf-2.csv, -3 and so on. The earlier measurements stay intact,
     * which matters: they sometimes need to be compared across versions.
     */
    private static Writer openCsv() {
        try {
            File dir = Tilta.configDirectory();
            for (int n = 1; n <= 50; n++) {
                File f = new File(dir, n == 1 ? "tilta-perf.csv" : "tilta-perf-" + n + ".csv");
                if (!f.isFile() || f.length() == 0L) {
                    Writer w = new OutputStreamWriter(new FileOutputStream(f, true), "UTF-8");
                    w.write(CSV_HEADER);
                    w.write("\n");
                    line("[tilta-prof] writing " + f.getAbsolutePath());
                    return w;
                }
                if (headerMatches(f)) {
                    line("[tilta-prof] appending to " + f.getAbsolutePath());
                    return new OutputStreamWriter(new FileOutputStream(f, true), "UTF-8");
                }
                // different header: a file from a previous version, leave it alone
            }
            line("[tilta-prof] too many tilta-perf-*.csv files, CSV disabled");
            return null;
        } catch (Throwable t) {
            line("[tilta-prof] CSV unavailable: " + t);
            return null;
        }
    }

    private static boolean headerMatches(File f) {
        java.io.BufferedReader r = null;
        try {
            r = new java.io.BufferedReader(new java.io.InputStreamReader(
                    new java.io.FileInputStream(f), "UTF-8"));
            String first = r.readLine();
            return CSV_HEADER.equals(first);
        } catch (Throwable ignored) {
            return false;
        } finally {
            if (r != null) {
                try {
                    r.close();
                } catch (Throwable ignored) {
                    // failed to close; this does not affect the decision
                }
            }
        }
    }

    private static void line(String s) {
        if (!consoleBroken) {
            try {
                Console.out(s, false);
                return;
            } catch (Throwable t) {
                // Console.out prints to stdout BEFORE it touches
                // the settings and the console's line list, so it is unknown whether it managed
                // to print this line or not. The flag limits the possible
                // duplication to exactly one line per whole run.
                consoleBroken = true;
            }
        }
        System.out.println(s);
    }

    private static String pad(String s, int width) {
        StringBuilder sb = new StringBuilder(s);
        while (sb.length() < width) {
            sb.append(' ');
        }
        return sb.toString();
    }

    // Rounding by hand, without String.format: format on a hot path allocates
    // a formatter and parses the pattern, and we need exactly three digits and zero garbage.
    private static String round1(double v) {
        return String.valueOf(Math.round(v * 10.0) / 10.0);
    }

    private static String round2(double v) {
        return String.valueOf(Math.round(v * 100.0) / 100.0);
    }

    private static String round3(double v) {
        return String.valueOf(Math.round(v * 1000.0) / 1000.0);
    }
}
