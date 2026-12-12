import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.net.URLClassLoader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Arrays;
import java.util.Collections;
import java.util.Enumeration;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import java.util.zip.ZipOutputStream;

import rtr.tilta.TiltaIntegrity;

/**
 * Startup integrity check of Tilta's classes in Core.jar (TiltaIntegrity, 2.20.4).
 *
 * A mod that writes game classes into Core.jar after Tilta takes Tilta's versions of them over
 * without a sign: the build buttons stay in the menu, but hovering shows no description and
 * clicking places nothing. The check must name every such class. Each case builds a jar in a
 * temp folder and checks it through a URLClassLoader without a parent, so the check sees that
 * jar alone, the way the game's loader sees only Core.jar.
 *
 * Usage: IntegrityTest <dist/Core.jar> <dist/Core-delta.sha256> <vanilla/Core.jar>
 */
public class IntegrityTest {
    private static final String PLAY_STATE = "rtr/states/PlayState.class";
    private static final String DESCRIPTION_PANEL = "rtr/gui/states/shared/RightObjectDescriptionPanel.class";
    private static final String BUILD_MENU = "rtr/tilta/TiltaBuildMenu.class";
    private static final String WARNING = "[tilta] WARNING:";

    static int passed, failed;

    public static void main(String[] args) throws Exception {
        File built = new File(args[0]);
        int listed = deltaClassCount(new File(args[1]));
        File vanilla = new File(args[2]);
        File dir = Files.createTempDirectory("tilta-integrity").toFile();
        try {
            intact(built, dir, listed);
            replacedByVanilla(built, vanilla, dir, listed);
            noManifest(built, dir);
            missingClass(built, dir, listed);
        } finally {
            deleteTree(dir);
        }
        System.out.println("passed=" + passed + " failed=" + failed);
        if (failed > 0) {
            System.exit(1);
        }
    }

    /** (a) The built jar as is. */
    private static void intact(File built, File dir, int listed) throws Exception {
        File jar = new File(dir, "intact.jar");
        Files.copy(built.toPath(), jar.toPath());
        TiltaIntegrity.Result r = runCheck(jar);
        check("целый jar: манифест найден", r.manifestFound);
        check("целый jar: проверено " + r.checked + " классов, в манифесте дельты " + listed, r.checked == listed);
        check("целый jar: подменённых нет " + r.replaced, r.replaced.isEmpty());
        List<String> log = TiltaIntegrity.logLines(r);
        check("целый jar: в логе одна строка «all " + listed + " ... intact» " + log, log.equals(Collections.singletonList(
                "[tilta] integrity: all " + listed + " Tilta classes in Core.jar are intact")));
    }

    /** (b) Another mod brought its copies of two classes: here they carry the vanilla bytes. */
    private static void replacedByVanilla(File built, File vanilla, File dir, int listed) throws Exception {
        Map<String, byte[]> changes = new HashMap<String, byte[]>();
        changes.put(PLAY_STATE, read(vanilla, PLAY_STATE));
        changes.put(DESCRIPTION_PANEL, read(vanilla, DESCRIPTION_PANEL));
        TiltaIntegrity.Result r = runCheck(rewrite(built, new File(dir, "replaced.jar"), changes));
        List<String> want = Arrays.asList("rtr.gui.states.shared.RightObjectDescriptionPanel", "rtr.states.PlayState");
        check("подмена: манифест найден", r.manifestFound);
        check("подмена: проверены все " + listed + " классов (" + r.checked + ")", r.checked == listed);
        check("подмена: названы ровно два подменённых класса " + r.replaced, r.replaced.equals(want));
        List<String> log = TiltaIntegrity.logLines(r);
        boolean allWarnings = !log.isEmpty();
        for (String line : log) {
            allWarnings &= line.startsWith(WARNING);
        }
        check("подмена: каждая строка лога начинается с " + WARNING, allWarnings);
        check("подмена: первая строка называет число — 2 из " + listed,
                !log.isEmpty() && log.get(0).contains("2 of " + listed));
        check("подмена: по строке на класс", log.contains(WARNING + "   " + want.get(0))
                && log.contains(WARNING + "   " + want.get(1)));
        String text = String.join("\n", log);
        check("подмена: в логе сказано, что делать (Steam и установщик Tilta)",
                text.contains("Steam") && text.contains("installer"));
    }

    /** (c) A jar without tilta/classes.sha256: nothing to compare with. */
    private static void noManifest(File built, File dir) throws Exception {
        Map<String, byte[]> changes = new HashMap<String, byte[]>();
        changes.put(TiltaIntegrity.MANIFEST, null);
        TiltaIntegrity.Result r = runCheck(rewrite(built, new File(dir, "no-manifest.jar"), changes));
        check("без манифеста: манифест не найден", !r.manifestFound);
        check("без манифеста: ничего не проверено и не названо", r.checked == 0 && r.replaced.isEmpty());
        List<String> log = TiltaIntegrity.logLines(r);
        check("без манифеста: в логе одна строка про пропуск проверки " + log,
                log.size() == 1 && log.get(0).startsWith("[tilta] ") && log.get(0).contains(TiltaIntegrity.MANIFEST)
                        && log.get(0).contains("skipped"));
    }

    /** (d) A listed class is gone from the jar. */
    private static void missingClass(File built, File dir, int listed) throws Exception {
        Map<String, byte[]> changes = new HashMap<String, byte[]>();
        changes.put(BUILD_MENU, null);
        TiltaIntegrity.Result r = runCheck(rewrite(built, new File(dir, "missing.jar"), changes));
        check("пропажа: проверены все " + listed + " классов (" + r.checked + ")", r.manifestFound && r.checked == listed);
        check("пропажа: назван ровно пропавший класс " + r.replaced,
                r.replaced.equals(Collections.singletonList("rtr.tilta.TiltaBuildMenu")));
    }

    private static TiltaIntegrity.Result runCheck(File jar) throws Exception {
        URLClassLoader loader = new URLClassLoader(new URL[] {jar.toURI().toURL()}, null);
        try {
            return TiltaIntegrity.check(loader);
        } finally {
            loader.close();
        }
    }

    /** Class lines of the delta manifest: the classes Tilta adds or changes. */
    private static int deltaClassCount(File manifest) throws IOException {
        int count = 0;
        for (String line : new String(Files.readAllBytes(manifest.toPath()), StandardCharsets.US_ASCII).split("\n")) {
            if (line.matches("[0-9a-f]{64}  \\S+\\.class")) {
                count++;
            }
        }
        return count;
    }

    /** A copy of the jar with entries replaced (new bytes) or dropped (null). */
    private static File rewrite(File source, File target, Map<String, byte[]> changes) throws IOException {
        Set<String> seen = new HashSet<String>();
        try (ZipFile in = new ZipFile(source);
             ZipOutputStream out = new ZipOutputStream(new FileOutputStream(target))) {
            Enumeration<? extends ZipEntry> entries = in.entries();
            while (entries.hasMoreElements()) {
                ZipEntry entry = entries.nextElement();
                String name = entry.getName();
                byte[] data = changes.containsKey(name) ? changes.get(name) : readAll(in.getInputStream(entry));
                seen.add(name);
                if (data == null) {
                    continue;
                }
                out.putNextEntry(new ZipEntry(name));
                out.write(data);
                out.closeEntry();
            }
        }
        if (!seen.containsAll(changes.keySet())) {
            throw new IllegalStateException(source + " lacks one of " + changes.keySet());
        }
        return target;
    }

    private static byte[] read(File jar, String name) throws IOException {
        try (ZipFile zip = new ZipFile(jar)) {
            ZipEntry entry = zip.getEntry(name);
            if (entry == null) {
                throw new IllegalStateException(jar + " lacks " + name);
            }
            return readAll(zip.getInputStream(entry));
        }
    }

    private static byte[] readAll(InputStream in) throws IOException {
        try (InputStream stream = in) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buffer = new byte[8192];
            for (int n; (n = stream.read(buffer)) > 0; ) {
                out.write(buffer, 0, n);
            }
            return out.toByteArray();
        }
    }

    private static void deleteTree(File file) {
        File[] children = file.listFiles();
        if (children != null) {
            for (File child : children) {
                deleteTree(child);
            }
        }
        if (!file.delete()) {
            System.out.println("  note не удалён временный файл " + file);
        }
    }

    private static void check(String what, boolean ok) {
        if (ok) {
            passed++;
            System.out.println("  ok   " + what);
        } else {
            failed++;
            System.out.println("  FAIL " + what);
        }
    }
}
