package rtr.tilta;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Startup check that Tilta's classes in Core.jar are still Tilta's (2.20.4).
 *
 * WHY THIS IS NEEDED
 *
 * Tilta lives inside Core.jar, as new classes and as patched game classes. A mod that writes
 * its own copies of game classes into Core.jar after Tilta takes those over, and nothing says
 * so: RtR Additional Options replaced 8 of Tilta's classes (PlayState and
 * RightObjectDescriptionPanel among them) but not RightPanel, so the build menu still drew
 * Tilta's buttons while hovering showed no description and clicking placed nothing.
 *
 * HOW
 *
 * build.sh puts tilta/classes.sha256 into Core.jar: the sha256 of every class the mod adds
 * or changes, exactly the classes of the release delta. Once per run, at the first config
 * refresh (also without tilta.properties), a daemon thread hashes every listed class as
 * Tilta's own class loader returns it and names in the game log each class that differs
 * or is missing. getResourceAsStream on that loader is the lookup the JVM uses to load the
 * class, so a class shadowed through the classpath or a nested jar is caught as well.
 * Hashes and not probes for Tilta's methods: many patches are inline code without a member
 * of their own to look for.
 *
 * System.out, not the game console: the check runs off the game thread, and the game sends
 * stdout to logs/<date>.txt. Nothing is thrown out: a check that cannot run says so in one
 * log line. Java 8 API only: the game's JRE is 1.8.0_202.
 */
public final class TiltaIntegrity {

    /** The class manifest build.sh writes next to tilta/version.txt. */
    public static final String MANIFEST = "tilta/classes.sha256";

    private static final String LOG_PREFIX = "[tilta] ";
    private static final String WARNING = LOG_PREFIX + "WARNING: ";
    private static final String THREAD_NAME = "tilta-integrity";
    private static final String CLASS_SUFFIX = ".class";
    /** A manifest line: lowercase hex sha256, two spaces, the class entry name. */
    private static final Pattern LINE = Pattern.compile("([0-9a-f]{64})  (\\S+\\.class)");
    private static final char[] HEX = "0123456789abcdef".toCharArray();
    private static final int BUFFER_BYTES = 8192;

    private static final AtomicBoolean STARTED = new AtomicBoolean(false);

    private TiltaIntegrity() {
    }

    /** What one check found. */
    public static final class Result {
        /** false: the loader does not see tilta/classes.sha256, nothing was checked. */
        public final boolean manifestFound;
        /** Listed classes compared. */
        public final int checked;
        /** Dotted names of listed classes that differ or are missing, sorted. */
        public final List<String> replaced;

        private Result(boolean manifestFound, int checked, List<String> replaced) {
            this.manifestFound = manifestFound;
            this.checked = checked;
            this.replaced = Collections.unmodifiableList(new ArrayList<String>(replaced));
        }
    }

    /**
     * Starts the check once per JVM on a daemon thread and returns at once. Called from
     * Tilta.refreshIfNeeded on every config refresh: after the first call it only reads a flag.
     */
    public static void startOnce() {
        try {
            if (!STARTED.compareAndSet(false, true)) {
                return;
            }
            Thread thread = new Thread(new Runnable() {
                @Override
                public void run() {
                    checkAndLog();
                }
            }, THREAD_NAME);
            thread.setDaemon(true);
            thread.start();
        } catch (Throwable t) {
            System.out.println(LOG_PREFIX + "integrity check failed: " + t);
        }
    }

    /**
     * The check without the thread and the log: reads tilta/classes.sha256 through the
     * loader and hashes every listed class as the same loader returns it.
     */
    public static Result check(ClassLoader loader) throws IOException {
        InputStream manifest = loader.getResourceAsStream(MANIFEST);
        if (manifest == null) {
            return new Result(false, 0, Collections.<String>emptyList());
        }
        Map<String, String> listed;
        try {
            listed = readManifest(manifest);
        } finally {
            manifest.close();
        }
        MessageDigest digest = sha256();
        List<String> replaced = new ArrayList<String>();
        for (Map.Entry<String, String> entry : listed.entrySet()) {
            if (!entry.getValue().equals(sha256Of(loader, entry.getKey(), digest))) {
                replaced.add(className(entry.getKey()));
            }
        }
        Collections.sort(replaced);
        return new Result(true, listed.size(), replaced);
    }

    /** The log lines for a result, prefix included. */
    public static List<String> logLines(Result result) {
        List<String> lines = new ArrayList<String>();
        if (!result.manifestFound) {
            lines.add(LOG_PREFIX + "integrity: check skipped, " + MANIFEST + " is not in Core.jar");
        } else if (result.replaced.isEmpty()) {
            lines.add(LOG_PREFIX + "integrity: all " + result.checked + " Tilta classes in Core.jar are intact");
        } else {
            lines.add(WARNING + result.replaced.size() + " of " + result.checked
                    + " Tilta classes in Core.jar were replaced or removed, most likely by another mod:");
            for (String name : result.replaced) {
                lines.add(WARNING + "  " + name);
            }
            lines.add(WARNING + "Tilta features in these classes will not work,"
                    + " for example placing Tilta buildings and their descriptions in the build menu.");
            lines.add(WARNING + "To fix: verify the game files in Steam, remove the other mod,"
                    + " then run the Tilta installer again.");
        }
        return Collections.unmodifiableList(lines);
    }

    private static void checkAndLog() {
        try {
            ClassLoader loader = TiltaIntegrity.class.getClassLoader();
            print(logLines(check(loader != null ? loader : ClassLoader.getSystemClassLoader())));
        } catch (Throwable t) {
            System.out.println(LOG_PREFIX + "integrity check failed: " + t);
        }
    }

    /** One block: the game thread prints to the same stream meanwhile. */
    private static void print(List<String> lines) {
        synchronized (System.out) {
            for (String line : lines) {
                System.out.println(line);
            }
        }
    }

    /** Class entry name -> sha256, in manifest order; blank lines and '#' comments are skipped. */
    private static Map<String, String> readManifest(InputStream in) throws IOException {
        BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.US_ASCII));
        Map<String, String> listed = new LinkedHashMap<String, String>();
        int number = 0;
        for (String line = reader.readLine(); line != null; line = reader.readLine()) {
            number++;
            if (line.isEmpty() || line.startsWith("#")) {
                continue;
            }
            Matcher m = LINE.matcher(line);
            if (!m.matches()) {
                throw new IOException(MANIFEST + " line " + number + " is not \"<sha256>  <class entry>\": " + line);
            }
            if (listed.put(m.group(2), m.group(1)) != null) {
                throw new IOException(MANIFEST + " line " + number + " lists " + m.group(2) + " a second time");
            }
        }
        return listed;
    }

    /** Hex sha256 of the entry as the loader returns it; null if the loader does not find it. */
    private static String sha256Of(ClassLoader loader, String entry, MessageDigest digest) throws IOException {
        InputStream in = loader.getResourceAsStream(entry);
        if (in == null) {
            return null;
        }
        digest.reset();
        try {
            byte[] buffer = new byte[BUFFER_BYTES];
            for (int n = in.read(buffer); n != -1; n = in.read(buffer)) {
                digest.update(buffer, 0, n);
            }
        } finally {
            in.close();
        }
        return hex(digest.digest());
    }

    private static MessageDigest sha256() {
        try {
            return MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException("SHA-256 is required of every Java platform", e);
        }
    }

    private static String hex(byte[] bytes) {
        char[] out = new char[bytes.length * 2];
        for (int i = 0; i < bytes.length; i++) {
            out[2 * i] = HEX[(bytes[i] >> 4) & 0xF];
            out[2 * i + 1] = HEX[bytes[i] & 0xF];
        }
        return new String(out);
    }

    /** rtr/states/PlayState.class -> rtr.states.PlayState */
    private static String className(String entry) {
        return entry.substring(0, entry.length() - CLASS_SUFFIX.length()).replace('/', '.');
    }
}
