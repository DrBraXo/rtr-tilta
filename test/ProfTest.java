import java.io.File;
import java.lang.reflect.Method;

/** Profiler smoke test: it is called 58 times per frame, an error = a crash on entering a game. */
public class ProfTest {
    static int passed, failed;

    public static void main(String[] a) throws Exception {
        File dir = new File(System.getProperty("tilta.profTestDir", "profTestRun"));
        dir.mkdirs();
        File cfg = new File(dir, "tilta.properties");
        java.io.PrintWriter w = new java.io.PrintWriter(cfg, "ISO-8859-1");
        w.println("perf.profile=true");
        w.println("perf.reportSeconds=1");
        w.close();
        java.io.PrintWriter old = new java.io.PrintWriter(new File(dir, "tilta-perf.csv"), "UTF-8");
        old.println("report,fps,frame_ms,render_ms,update_ms,other_ms,section,phase,ms_per_frame,max_ms,calls_per_frame");
        old.println("0,60,16,1,1,14,Foo,render,0.1,0.2,1.0");
        old.close();
        System.setProperty("user.dir", dir.getAbsolutePath());

        Class<?> tilta = Class.forName("rtr.tilta.Tilta");
        // Make Tilta read exactly our file
        java.lang.reflect.Field rf = tilta.getDeclaredField("resolvedFile");
        rf.setAccessible(true);
        rf.set(null, cfg);
        Method refresh = tilta.getDeclaredMethod("refreshIfNeeded");
        refresh.setAccessible(true);
        refresh.invoke(null);

        Method on = tilta.getMethod("perfProfile");
        check("профиль включился из конфига", Boolean.TRUE.equals(on.invoke(null)));

        Class<?> prof = Class.forName("rtr.tilta.TiltaProf");
        Method frame = prof.getMethod("frame");
        Method start = prof.getMethod("start");
        Method stop = prof.getMethod("stop", String.class, boolean.class);
        Method count = prof.getMethod("count", String.class, long.class);
        Method nanos = prof.getMethod("nanos");
        Method addAi = prof.getMethod("addAi", int.class, String.class, long.class);

        // 120 frames of 58 sections each, as in the real PlayState
        String[] names = new String[58];
        for (int i = 0; i < names.length; i++) names[i] = "sec" + i;
        long t0 = System.currentTimeMillis();
        int frames = 0;
        while (System.currentTimeMillis() - t0 < 2500) {
            frame.invoke(null);
            for (int i = 0; i < names.length; i++) {
                start.invoke(null);
                busy(2000);
                stop.invoke(null, names[i], (i % 2 == 0));
            }
            count.invoke(null, "loopIterations", 1234L);
            long ai = (Long) nanos.invoke(null);
            busy(500);
            addAi.invoke(null, 3, "AI_TEST", ai);
            ++frames;
            Thread.sleep(4);
        }
        check("кадры прокрутились без исключений (" + frames + ")", frames > 50);

        // A file from a PREVIOUS version with the old header: the profiler must leave it
        // alone and start a new one, otherwise rows shift under the wrong columns;
        // that is exactly how the player's CSV got corrupted.
        File stale = new File(dir, "tilta-perf.csv");
        File csv = new File(dir, "tilta-perf-2.csv");
        check("CSV создан", csv.isFile() && csv.length() > 0);
        String body = new String(java.nio.file.Files.readAllBytes(csv.toPath()), "UTF-8");
        check("в CSV есть заголовок", body.startsWith("report,fps,frame_ms"));
        // The frame context must be in EVERY row: resolution and zoom define
        // the visible area, and the frame cost depends on it. Without these columns a single
        // run can't be split into "CPU-bound" and "resolution-bound", and
        // we would have to ask the player for a second run on a different screen.
        for (String col : new String[] {"display_w", "display_h", "zoom", "visible_tiles",
                                        "shadows", "mobs", "objects", "particles",
                                        "ground_resources"}) {
            check("в заголовке CSV есть " + col, body.substring(0, body.indexOf(10)).contains(col));
        }
        check("в CSV есть участки render", body.contains(",render,"));
        check("в CSV есть участки update", body.contains(",update,"));
        check("в CSV есть счётчик", body.contains("count:loopIterations"));
        check("файл прошлой версии не тронут",
                new String(java.nio.file.Files.readAllBytes(stale.toPath()), "UTF-8")
                        .contains("Foo,render,0.1"));
        check("в CSV есть строки ИИ", body.contains(",ai,"));
        String[] lines = body.split("\n");
        check("в CSV больше одного отчёта (" + lines.length + " строк)", lines.length > 60);

        // Check that the sum of sections does not exceed the frame time, otherwise the measurement lies
        double worstRatio = 0;
        for (String l : lines) {
            if (l.startsWith("report,")) continue;
            String[] f = l.split(",");
            if (f.length < 6) continue;
            double fr = Double.parseDouble(f[2]);
            double r = Double.parseDouble(f[3]) + Double.parseDouble(f[4]);
            if (fr > 0) worstRatio = Math.max(worstRatio, r / fr);
        }
        check("сумма участков не больше кадра (доля " + Math.round(worstRatio * 100) + "%)",
                worstRatio <= 1.02);

        // Turning off: the profiler must go quiet and reset
        w = new java.io.PrintWriter(cfg, "ISO-8859-1");
        w.println("perf.profile=false");
        w.close();
        Thread.sleep(1200);
        refresh.invoke(null);
        check("профиль выключился из конфига", Boolean.FALSE.equals(on.invoke(null)));
        for (int i = 0; i < 200; i++) frame.invoke(null);
        check("выключенный профиль не падает", true);

        System.out.println("passed=" + passed + " failed=" + failed);
        if (failed > 0) System.exit(1);
    }

    private static long sink;
    private static void busy(int n) {
        long s = 0;
        for (int i = 0; i < n; i++) s += i * 31L;
        sink += s;
    }

    private static void check(String what, boolean ok) {
        if (ok) { passed++; System.out.println("  ok   " + what); }
        else { failed++; System.out.println("  FAIL " + what); }
    }
}
