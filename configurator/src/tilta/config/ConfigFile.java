package tilta.config;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * tilta.properties edited as text: values change in place, while comments, order
 * and unknown keys stay as they were. Otherwise saving from the configurator would
 * wipe what the installer merged in from the template.
 */
final class ConfigFile {

    private final File file;
    private final List<String> lines;
    private final Map<String, String> values = new LinkedHashMap<String, String>();

    private ConfigFile(File file, List<String> lines) {
        this.file = file;
        this.lines = lines;
        for (String line : lines) {
            String key = keyOf(line);
            if (key != null) {
                values.put(key, line.substring(line.indexOf('=') + 1).trim());
            }
        }
    }

    static ConfigFile load(File file) throws IOException {
        List<String> lines = file.isFile()
                ? new ArrayList<String>(Files.readAllLines(file.toPath(), StandardCharsets.ISO_8859_1))
                : new ArrayList<String>();
        return new ConfigFile(file, lines);
    }

    File file() {
        return file;
    }

    String get(String key) {
        return values.get(key);
    }

    /** Writes changed values onto their own lines; keys not in the file go at the end. */
    void save(Map<String, String> changes) throws IOException {
        List<String> output = new ArrayList<String>(lines.size() + changes.size());
        Map<String, String> pending = new LinkedHashMap<String, String>(changes);
        for (String line : lines) {
            String key = keyOf(line);
            if (key != null && pending.containsKey(key)) {
                output.add(key + "=" + pending.remove(key));
            } else {
                output.add(line);
            }
        }
        for (Map.Entry<String, String> entry : pending.entrySet()) {
            output.add(entry.getKey() + "=" + entry.getValue());
        }
        Files.write(file.toPath(), output, StandardCharsets.ISO_8859_1);
        lines.clear();
        lines.addAll(output);
        values.putAll(changes);
    }

    private static String keyOf(String line) {
        String trimmed = line.trim();
        if (trimmed.isEmpty() || trimmed.startsWith("#") || trimmed.startsWith("!")) {
            return null;
        }
        int equals = trimmed.indexOf('=');
        return equals > 0 ? trimmed.substring(0, equals).trim() : null;
    }
}
