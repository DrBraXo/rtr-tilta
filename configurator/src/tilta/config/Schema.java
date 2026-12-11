package tilta.config;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/** Settings schema: modules and keys with type, default, range and texts. */
final class Schema {

    enum Type { BOOL, INT, FLOAT }

    static final class Module {
        final String id;
        final String title;
        final String description;

        Module(Map<String, Object> raw) {
            this.id = (String) raw.get("id");
            this.title = (String) raw.get("title");
            this.description = (String) raw.get("description");
        }
    }

    static final class Setting {
        final String key;
        final String module;
        /** Sub-header inside the module, such as "Tier 4"; null when the setting has none. */
        final String group;
        final Type type;
        final Object defaultValue;
        final Object vanillaValue;
        /** The usual range the controls offer; the mod itself accepts a wider one from the file. */
        final double min;
        final double max;
        final double step;
        final String unit;
        final String title;
        final String description;

        Setting(Map<String, Object> raw) {
            this.key = (String) raw.get("key");
            this.module = (String) raw.get("module");
            this.group = (String) raw.get("group");
            this.type = Type.valueOf(((String) raw.get("type")).toUpperCase());
            this.defaultValue = raw.get("default");
            this.vanillaValue = raw.get("vanilla");
            this.min = number(raw.get("min"), 0);
            this.max = number(raw.get("max"), 0);
            this.step = number(raw.get("step"), 1);
            this.unit = raw.get("unit") == null ? "" : (String) raw.get("unit");
            this.title = (String) raw.get("title");
            this.description = (String) raw.get("description");
        }
    }

    final int ticksPerSecond;
    final String modVersion;
    final List<Module> modules;
    final List<Setting> settings;

    private Schema(Map<String, Object> raw) {
        this.ticksPerSecond = (int) number(raw.get("ticksPerSecond"), 60);
        this.modVersion = (String) raw.get("modVersion");
        List<Module> parsedModules = new ArrayList<Module>();
        for (Object item : (List<?>) raw.get("modules")) {
            parsedModules.add(new Module(asMap(item)));
        }
        List<Setting> parsedSettings = new ArrayList<Setting>();
        for (Object item : (List<?>) raw.get("settings")) {
            parsedSettings.add(new Setting(asMap(item)));
        }
        this.modules = Collections.unmodifiableList(parsedModules);
        this.settings = Collections.unmodifiableList(parsedSettings);
    }

    /** Fallback copy inside the configurator, for when tilta-settings.json is missing next to the mod. */
    static Schema loadBundled() throws IOException {
        InputStream in = Schema.class.getResourceAsStream("/tilta/config/schema.json");
        if (in == null) {
            throw new IOException("schema.json is missing from the configurator jar");
        }
        return new Schema(asMap(Json.parse(readAll(in))));
    }

    /** tilta-settings.json, which the installer puts next to Core.jar together with the mod. */
    static Schema loadFile(File file) throws IOException {
        return new Schema(asMap(Json.parse(readAll(new FileInputStream(file)))));
    }

    /** Installed mod version: tilta/version.txt inside Core.jar; null when the mod is not installed. */
    static String installedModVersion(File coreJar) {
        if (!coreJar.isFile()) {
            return null;
        }
        try (ZipFile zip = new ZipFile(coreJar)) {
            ZipEntry entry = zip.getEntry("tilta/version.txt");
            return entry == null ? null : readAll(zip.getInputStream(entry)).trim();
        } catch (IOException unreadable) {
            return null;
        }
    }

    private static String readAll(InputStream in) throws IOException {
        try {
            ByteArrayOutputStream buffer = new ByteArrayOutputStream();
            byte[] chunk = new byte[8192];
            int read;
            while ((read = in.read(chunk)) > 0) {
                buffer.write(chunk, 0, read);
            }
            return new String(buffer.toByteArray(), StandardCharsets.UTF_8);
        } finally {
            in.close();
        }
    }

    List<Setting> settingsOf(String moduleId) {
        List<Setting> result = new ArrayList<Setting>();
        for (Setting setting : settings) {
            if (setting.module.equals(moduleId)) {
                result.add(setting);
            }
        }
        return result;
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> asMap(Object value) {
        return (Map<String, Object>) value;
    }

    private static double number(Object value, double fallback) {
        return value instanceof Number ? ((Number) value).doubleValue() : fallback;
    }
}
