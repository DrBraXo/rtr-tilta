package tilta.config;

import java.awt.BorderLayout;
import java.awt.Color;
import java.awt.Component;
import java.awt.Container;
import java.awt.Dimension;
import java.awt.FlowLayout;
import java.awt.Font;
import java.awt.Graphics2D;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.awt.Rectangle;
import java.awt.RenderingHints;
import java.awt.image.BufferedImage;
import java.io.File;
import java.math.BigDecimal;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

import javax.imageio.ImageIO;
import javax.swing.BorderFactory;
import javax.swing.Box;
import javax.swing.BoxLayout;
import javax.swing.DefaultListCellRenderer;
import javax.swing.DefaultListModel;
import javax.swing.JButton;
import javax.swing.JCheckBox;
import javax.swing.JComponent;
import javax.swing.JFileChooser;
import javax.swing.JFrame;
import javax.swing.JLabel;
import javax.swing.JList;
import javax.swing.JOptionPane;
import javax.swing.JPanel;
import javax.swing.JScrollPane;
import javax.swing.JSlider;
import javax.swing.JSpinner;
import javax.swing.JTextArea;
import javax.swing.JTextField;
import javax.swing.ListSelectionModel;
import javax.swing.Scrollable;
import javax.swing.SpinnerNumberModel;
import javax.swing.SwingUtilities;
import javax.swing.UIManager;
import javax.swing.event.DocumentEvent;
import javax.swing.event.DocumentListener;

/**
 * Tilta configurator: the settings of tilta.properties grouped by module, each with
 * a plain description, default, vanilla value and range. The mod re-reads the file
 * while the game runs, so saving takes effect in a running game too.
 */
public final class TiltaConfigApp {

    private static final String CONFIG_NAME = "tilta.properties";
    private static final String SETTINGS_NAME = "tilta-settings.json";
    private static final Color CHANGED = new Color(0xB3, 0x5C, 0x00);
    private static final Color MUTED = new Color(0x6B, 0x6B, 0x6B);
    private static final int WINDOW_WIDTH = 1120;
    private static final int WINDOW_HEIGHT = 780;
    private static final int MODULE_LIST_WIDTH = 230;
    private static final int SLIDER_MAX_STEPS = 400;
    private static final float SUB_HEADER_FONT_SIZE = 15f;
    private static final int SUB_HEADER_TOP_GAP = 12;
    private static final double RANGE_EPSILON = 1e-9;
    private static final String OUTSIDE_RANGE_NOTE = "outside the usual range (set in the file)";
    private static final int PREVIEW_LAYOUT_PASSES = 3;

    private final Schema schema;
    private final Source source;
    private ConfigFile config;
    private final Map<String, String> edited = new LinkedHashMap<String, String>();
    private String query = "";

    private final JPanel root = new JPanel(new BorderLayout());
    private final DefaultListModel<Schema.Module> moduleModel = new DefaultListModel<Schema.Module>();
    private final JList<Schema.Module> moduleList = new JList<Schema.Module>(moduleModel);
    private final WidthTrackingPanel page = new WidthTrackingPanel();
    private final JLabel pathLabel = new JLabel();
    private final JLabel statusLabel = new JLabel();
    private final JLabel sourceLabel = new JLabel();

    private TiltaConfigApp(Source source, ConfigFile config) {
        this.schema = source.schema;
        this.source = source;
        this.config = config;
        reloadValues();
        buildLayout();
    }

    public static void main(String[] args) throws Exception {
        if (args.length >= 2 && args[0].equals("--render")) {
            renderPreview(args);
            return;
        }
        UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName());
        File file = locateConfig(args);
        final TiltaConfigApp app = new TiltaConfigApp(loadSchema(file), ConfigFile.load(file));
        SwingUtilities.invokeLater(new Runnable() {
            @Override
            public void run() {
                app.showWindow();
            }
        });
    }

    // ------------------------------------------------------------------ where the descriptions come from

    /** Setting descriptions plus a note on where they came from and whether they match the installed mod. */
    private static final class Source {
        final Schema schema;
        final String note;
        final boolean warning;

        Source(Schema schema, String note, boolean warning) {
            this.schema = schema;
            this.note = note;
            this.warning = warning;
        }
    }

    /**
     * Descriptions ship with the mod: tilta-settings.json next to Core.jar. A tower patch
     * updates the file too, so the configurator never needs rebuilding. The built-in copy
     * is used only when the file is missing. File and mod versions are compared.
     */
    private static Source loadSchema(File configFile) throws Exception {
        File gameDirectory = configFile.getAbsoluteFile().getParentFile();
        File settings = new File(gameDirectory, SETTINGS_NAME);
        if (!settings.isFile()) {
            return new Source(Schema.loadBundled(),
                    SETTINGS_NAME + " not found next to the game: built-in descriptions, may be out of date. Reinstall the mod.",
                    true);
        }
        Schema schema = Schema.loadFile(settings);
        String installed = Schema.installedModVersion(new File(gameDirectory, "Core.jar"));
        String described = schema.modVersion == null ? "?" : schema.modVersion;
        if (installed != null && !installed.equals(described)) {
            return new Source(schema,
                    "Descriptions are for Tilta " + described + ", but Tilta " + installed + " is installed. Reinstall the mod.",
                    true);
        }
        return new Source(schema, "Settings of Tilta " + described, false);
    }

    // ------------------------------------------------------------------ locating the file

    /** The argument, the configurator's own folder (it lives in the game folder) or the default Steam paths. */
    private static File locateConfig(String[] args) {
        if (args.length > 0) {
            File given = new File(args[0]);
            return given.isDirectory() ? new File(given, CONFIG_NAME) : given;
        }
        File own = ownDirectory();
        if (own != null && new File(own, CONFIG_NAME).isFile()) {
            return new File(own, CONFIG_NAME);
        }
        String home = System.getProperty("user.home");
        String[] candidates = {
            "C:\\Program Files (x86)\\Steam\\steamapps\\common\\Rise to Ruins",
            "C:\\Program Files\\Steam\\steamapps\\common\\Rise to Ruins",
            home + "/Library/Application Support/Steam/steamapps/common/Rise to Ruins",
            home + "/.steam/steam/steamapps/common/Rise to Ruins",
            home + "/.local/share/Steam/steamapps/common/Rise to Ruins",
        };
        for (String candidate : candidates) {
            File file = new File(candidate, CONFIG_NAME);
            if (file.isFile()) {
                return file;
            }
        }
        JFileChooser chooser = new JFileChooser();
        chooser.setDialogTitle("tilta.properties (Rise to Ruins folder)");
        if (chooser.showOpenDialog(null) == JFileChooser.APPROVE_OPTION) {
            return chooser.getSelectedFile();
        }
        System.exit(0);
        return null;
    }

    private static File ownDirectory() {
        try {
            File jar = new File(TiltaConfigApp.class.getProtectionDomain().getCodeSource().getLocation().toURI());
            return jar.getParentFile();
        } catch (Exception ignored) {
            return null;
        }
    }

    // ------------------------------------------------------------------ window

    private void showWindow() {
        JFrame frame = new JFrame("Tilta Config");
        frame.setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);
        frame.setContentPane(root);
        frame.setSize(WINDOW_WIDTH, WINDOW_HEIGHT);
        frame.setLocationRelativeTo(null);
        frame.setVisible(true);
    }

    private void buildLayout() {
        root.setBorder(BorderFactory.createEmptyBorder(10, 10, 10, 10));
        root.add(buildTopBar(), BorderLayout.NORTH);

        for (Schema.Module module : schema.modules) {
            moduleModel.addElement(module);
        }
        moduleList.setSelectionMode(ListSelectionModel.SINGLE_SELECTION);
        moduleList.setCellRenderer(new DefaultListCellRenderer() {
            @Override
            public Component getListCellRendererComponent(JList<?> list, Object value, int index,
                                                          boolean selected, boolean focus) {
                Schema.Module module = (Schema.Module) value;
                String label = module.title + "  (" + schema.settingsOf(module.id).size() + ")";
                JLabel cell = (JLabel) super.getListCellRendererComponent(list, label, index, selected, focus);
                cell.setBorder(BorderFactory.createEmptyBorder(6, 8, 6, 8));
                return cell;
            }
        });
        moduleList.addListSelectionListener(event -> {
            if (!event.getValueIsAdjusting()) {
                rebuildPage();
            }
        });
        JScrollPane moduleScroll = new JScrollPane(moduleList);
        moduleScroll.setPreferredSize(new Dimension(MODULE_LIST_WIDTH, 0));

        page.setLayout(new BoxLayout(page, BoxLayout.Y_AXIS));
        page.setBorder(BorderFactory.createEmptyBorder(4, 14, 4, 14));
        JScrollPane pageScroll = new JScrollPane(page);
        pageScroll.getVerticalScrollBar().setUnitIncrement(16);

        JPanel center = new JPanel(new BorderLayout(10, 0));
        center.add(moduleScroll, BorderLayout.WEST);
        center.add(pageScroll, BorderLayout.CENTER);
        root.add(center, BorderLayout.CENTER);
        root.add(buildBottomBar(), BorderLayout.SOUTH);
        moduleList.setSelectedIndex(0);
    }

    private JComponent buildTopBar() {
        JPanel bar = new JPanel(new BorderLayout(10, 0));
        bar.setBorder(BorderFactory.createEmptyBorder(0, 0, 10, 0));
        JLabel title = new JLabel("Tilta");
        title.setFont(title.getFont().deriveFont(Font.BOLD, 20f));
        bar.add(title, BorderLayout.WEST);

        JPanel controls = new JPanel(new FlowLayout(FlowLayout.RIGHT, 8, 0));
        final JTextField search = new JTextField(18);
        search.setToolTipText("Search all settings");
        search.getDocument().addDocumentListener(new DocumentListener() {
            @Override
            public void insertUpdate(DocumentEvent e) {
                onSearch(search.getText());
            }

            @Override
            public void removeUpdate(DocumentEvent e) {
                onSearch(search.getText());
            }

            @Override
            public void changedUpdate(DocumentEvent e) {
                onSearch(search.getText());
            }
        });
        // Plain text: the game's Java 8 has no font for an emoji magnifier and drew a box.
        controls.add(new JLabel("Search"));
        controls.add(search);
        bar.add(controls, BorderLayout.EAST);
        return bar;
    }

    private JComponent buildBottomBar() {
        JPanel bar = new JPanel(new BorderLayout(10, 0));
        bar.setBorder(BorderFactory.createEmptyBorder(10, 0, 0, 0));
        pathLabel.setForeground(MUTED);
        JPanel left = new JPanel();
        left.setLayout(new BoxLayout(left, BoxLayout.Y_AXIS));
        left.add(statusLabel);
        left.add(sourceLabel);
        left.add(pathLabel);
        bar.add(left, BorderLayout.CENTER);
        JPanel buttons = new JPanel(new FlowLayout(FlowLayout.RIGHT, 8, 0));
        JButton revert = new JButton("Revert");
        revert.addActionListener(event -> {
            reloadValues();
            rebuildPage();
        });
        JButton save = new JButton("Save");
        save.addActionListener(event -> save());
        buttons.add(revert);
        buttons.add(save);
        bar.add(buttons, BorderLayout.EAST);
        return bar;
    }

    // ------------------------------------------------------------------ page

    private void onSearch(String text) {
        query = text.trim().toLowerCase(Locale.ROOT);
        rebuildPage();
    }

    private void rebuildPage() {
        page.removeAll();
        if (!query.isEmpty()) {
            addHeader("Search" + ": " + query, null);
            for (Schema.Setting setting : schema.settings) {
                if (matches(setting)) {
                    addRow(setting, true);
                }
            }
        } else {
            Schema.Module module = moduleList.getSelectedValue();
            if (module != null) {
                addHeader(module.title, module.description);
                String group = null;
                for (Schema.Setting setting : schema.settingsOf(module.id)) {
                    if (setting.group != null && !setting.group.equals(group)) {
                        addSubHeader(setting.group);
                    }
                    group = setting.group;
                    addRow(setting, false);
                }
            }
        }
        page.add(Box.createVerticalGlue());
        page.revalidate();
        page.repaint();
        if (page.getParent() != null) {
            page.scrollRectToVisible(new Rectangle(0, 0, 1, 1));
        }
    }

    private boolean matches(Schema.Setting setting) {
        String haystack = (setting.key + " " + setting.title + " " + setting.description).toLowerCase(Locale.ROOT);
        return haystack.contains(query);
    }

    private void addHeader(String title, String description) {
        JLabel heading = new JLabel(title);
        heading.setFont(heading.getFont().deriveFont(Font.BOLD, 18f));
        heading.setAlignmentX(Component.LEFT_ALIGNMENT);
        page.add(heading);
        if (description != null) {
            page.add(wrappedText(description, MUTED));
        }
        page.add(Box.createVerticalStrut(8));
    }

    private void addSubHeader(String title) {
        JLabel heading = new JLabel(title);
        heading.setFont(heading.getFont().deriveFont(Font.BOLD, SUB_HEADER_FONT_SIZE));
        heading.setBorder(BorderFactory.createEmptyBorder(SUB_HEADER_TOP_GAP, 0, 4, 0));
        heading.setAlignmentX(Component.LEFT_ALIGNMENT);
        page.add(heading);
    }

    private void addRow(final Schema.Setting setting, boolean showModule) {
        JPanel row = new JPanel(new GridBagLayout());
        row.setAlignmentX(Component.LEFT_ALIGNMENT);
        row.setBorder(BorderFactory.createCompoundBorder(
                BorderFactory.createMatteBorder(1, 0, 0, 0, new Color(0xDD, 0xDD, 0xDD)),
                BorderFactory.createEmptyBorder(8, 0, 8, 0)));
        GridBagConstraints c = new GridBagConstraints();
        c.gridy = 0;
        c.anchor = GridBagConstraints.WEST;
        c.insets = new Insets(0, 0, 2, 8);

        final JLabel title = new JLabel();
        title.setFont(title.getFont().deriveFont(Font.BOLD));
        c.gridx = 0;
        c.weightx = 1;
        c.fill = GridBagConstraints.HORIZONTAL;
        row.add(title, c);

        final JLabel seconds = new JLabel();
        seconds.setForeground(MUTED);
        final JLabel rangeNote = new JLabel(OUTSIDE_RANGE_NOTE);
        rangeNote.setForeground(CHANGED);
        rangeNote.setFont(rangeNote.getFont().deriveFont(rangeNote.getFont().getSize2D() - 1f));
        JComponent control = buildControl(setting, title, seconds, rangeNote);
        c.gridx = 1;
        c.weightx = 0;
        c.fill = GridBagConstraints.NONE;
        row.add(control, c);
        c.gridx = 2;
        row.add(seconds, c);

        JButton reset = new JButton("\u21BA");
        reset.setToolTipText("Reset to default");
        reset.setMargin(new Insets(1, 6, 1, 6));
        reset.addActionListener(event -> {
            edited.put(setting.key, format(setting, setting.defaultValue));
            rebuildPage();
            updateStatus();
        });
        c.gridx = 3;
        row.add(reset, c);

        c.gridy = 1;
        c.gridx = 0;
        c.gridwidth = 4;
        c.weightx = 1;
        c.fill = GridBagConstraints.HORIZONTAL;
        row.add(wrappedText(setting.description, null), c);
        c.gridy = 2;
        JLabel meta = new JLabel(metaLine(setting, showModule));
        meta.setForeground(MUTED);
        meta.setFont(meta.getFont().deriveFont(meta.getFont().getSize2D() - 1f));
        row.add(meta, c);
        c.gridy = 3;
        row.add(rangeNote, c);

        refreshTitle(setting, title, seconds, rangeNote);
        row.setMaximumSize(new Dimension(Integer.MAX_VALUE, row.getPreferredSize().height));
        page.add(row);
    }

    private JComponent buildControl(final Schema.Setting setting, final JLabel title, final JLabel seconds,
                                    final JLabel rangeNote) {
        String current = edited.get(setting.key);
        if (setting.type == Schema.Type.BOOL) {
            final boolean on = Boolean.parseBoolean(current);
            final JCheckBox box = new JCheckBox(onOff(on), on);
            // Item events fire on clicks and on programmatic resets alike, so the label always matches the box.
            box.addItemListener(event -> box.setText(onOff(box.isSelected())));
            box.addActionListener(event -> {
                edited.put(setting.key, Boolean.toString(box.isSelected()));
                refreshTitle(setting, title, seconds, rangeNote);
                updateStatus();
            });
            return box;
        }
        double value = controlValue(setting, current);
        // A hand-edited value outside the usual range widens this control instead of being clamped:
        // SpinnerNumberModel throws on a value outside its bounds, and the file must keep what was written.
        final double low = Math.min(setting.min, value);
        final double high = Math.max(setting.max, value);
        final SpinnerNumberModel model = setting.type == Schema.Type.INT
                ? new SpinnerNumberModel((int) Math.round(value), (int) Math.floor(low), (int) Math.ceil(high), 1)
                : new SpinnerNumberModel(value, low, high, setting.step);
        final JSpinner spinner = new JSpinner(model);
        spinner.setEditor(new JSpinner.NumberEditor(spinner, setting.type == Schema.Type.FLOAT ? "0.0##" : "0"));
        spinner.setPreferredSize(new Dimension(90, spinner.getPreferredSize().height));
        JPanel box = new JPanel(new FlowLayout(FlowLayout.LEFT, 6, 0));
        final int steps = (int) Math.round((high - low) / setting.step);
        if (steps > 0 && steps <= SLIDER_MAX_STEPS) {
            final JSlider slider = new JSlider(0, steps, (int) Math.round((value - low) / setting.step));
            slider.setPreferredSize(new Dimension(220, slider.getPreferredSize().height));
            slider.addChangeListener(event -> {
                double fromSlider = low + slider.getValue() * setting.step;
                if (Math.abs(((Number) spinner.getValue()).doubleValue() - fromSlider) > setting.step / 2) {
                    spinner.setValue(setting.type == Schema.Type.INT ? (Object) (int) Math.round(fromSlider) : (Object) fromSlider);
                }
            });
            spinner.addChangeListener(event -> slider.setValue(
                    (int) Math.round((((Number) spinner.getValue()).doubleValue() - low) / setting.step)));
            box.add(slider);
        }
        spinner.addChangeListener(event -> {
            edited.put(setting.key, format(setting, spinner.getValue()));
            refreshTitle(setting, title, seconds, rangeNote);
            updateStatus();
        });
        box.add(spinner);
        if (!setting.unit.isEmpty() && !setting.unit.equals("ticks")) {
            JLabel unit = new JLabel(unitLabel(setting.unit));
            unit.setForeground(MUTED);
            box.add(unit);
        }
        // A description too long for one line makes GridBagLayout fall back to minimum sizes;
        // at its minimum this FlowLayout box would wrap the spinner onto a clipped second line.
        box.setMinimumSize(box.getPreferredSize());
        return box;
    }

    private void refreshTitle(Schema.Setting setting, JLabel title, JLabel seconds, JLabel rangeNote) {
        boolean changed = !normalized(setting, edited.get(setting.key)).equals(format(setting, setting.defaultValue));
        title.setText(setting.title + (changed ? "  \u2022" : ""));
        title.setForeground(changed ? CHANGED : null);
        title.setToolTipText(changed ? "Differs from the default" : null);
        rangeNote.setVisible(outsideUsualRange(setting, edited.get(setting.key)));
        if ("ticks".equals(setting.unit)) {
            double ticks = controlValue(setting, edited.get(setting.key));
            seconds.setText("ticks" + " = " + trim(ticks / schema.ticksPerSecond) + " s");
        } else if ("x".equals(setting.unit) && !setting.key.endsWith("PerUpgrade") && !setting.key.equals("branch.focusBonus")) {
            long percent = Math.round((controlValue(setting, edited.get(setting.key)) - 1) * 100);
            seconds.setText(percent == 0 ? "as is" : (percent > 0 ? "+" : "−") + Math.abs(percent) + "%");
        }
    }

    private String metaLine(Schema.Setting setting, boolean showModule) {
        StringBuilder text = new StringBuilder();
        if (showModule) {
            for (Schema.Module module : schema.modules) {
                if (module.id.equals(setting.module)) {
                    text.append(module.title).append(" \u00B7 ");
                }
            }
            if (setting.group != null) {
                text.append(setting.group).append(" \u00B7 ");
            }
        }
        text.append("Default ").append(display(setting, setting.defaultValue));
        if (setting.vanillaValue != null) {
            text.append(" \u00B7 ").append("Vanilla ").append(display(setting, setting.vanillaValue));
        }
        if (setting.type != Schema.Type.BOOL) {
            text.append(" \u00B7 ").append("Range ").append(trim(setting.min)).append("\u2013")
                    .append(trim(setting.max));
        }
        text.append(" \u00B7 ").append(setting.key);
        return text.toString();
    }

    // ------------------------------------------------------------------ values

    private void reloadValues() {
        edited.clear();
        for (Schema.Setting setting : schema.settings) {
            String stored = config.get(setting.key);
            edited.put(setting.key, stored != null ? normalized(setting, stored) : format(setting, setting.defaultValue));
        }
        pathLabel.setText(config.file().getAbsolutePath());
        updateStatus();
    }

    private Map<String, String> changes() {
        Map<String, String> result = new LinkedHashMap<String, String>();
        for (Schema.Setting setting : schema.settings) {
            String stored = config.get(setting.key);
            String value = edited.get(setting.key);
            if (stored == null || !normalized(setting, stored).equals(value)) {
                result.put(setting.key, value);
            }
        }
        return result;
    }

    private void updateStatus() {
        sourceLabel.setText(source.note);
        sourceLabel.setForeground(source.warning ? CHANGED : MUTED);
        int count = changes().size();
        statusLabel.setText(count == 0
                ? "No unsaved changes. Saved values reach the game within a second, no restart needed."
                : "Unsaved changes: " + count);
    }

    private void save() {
        try {
            config.save(changes());
            updateStatus();
            statusLabel.setText("Saved. The game picks changes up within a second, no restart needed.");
        } catch (Exception failure) {
            JOptionPane.showMessageDialog(root, failure.toString(), "Tilta", JOptionPane.ERROR_MESSAGE);
        }
    }

    private static String normalized(Schema.Setting setting, String raw) {
        if (raw == null) {
            return format(setting, setting.defaultValue);
        }
        if (setting.type == Schema.Type.BOOL) {
            return Boolean.toString(gameBoolean(raw, "true".equals(format(setting, setting.defaultValue))));
        }
        try {
            return format(setting, gameNumber(setting, raw));
        } catch (NumberFormatException garbage) {
            return raw.trim();
        }
    }

    /** A boolean the way the mod reads it (Tilta.parseBoolean): anything else means the default. */
    private static boolean gameBoolean(String raw, boolean fallback) {
        String text = raw.trim().toLowerCase(Locale.ROOT);
        if (text.equals("true") || text.equals("1") || text.equals("yes") || text.equals("on")) {
            return true;
        }
        if (text.equals("false") || text.equals("0") || text.equals("no") || text.equals("off")) {
            return false;
        }
        return fallback;
    }

    /** A number the way the mod reads it: whole-number keys go through Integer.parseInt there, so "12.0" is garbage. */
    private static double gameNumber(Schema.Setting setting, String raw) {
        String text = raw.trim();
        return setting.type == Schema.Type.INT ? Integer.parseInt(text) : Double.parseDouble(text);
    }

    private static String format(Schema.Setting setting, Object value) {
        if (setting.type == Schema.Type.BOOL) {
            return Boolean.toString(Boolean.TRUE.equals(value) || "true".equals(String.valueOf(value)));
        }
        double number = ((Number) value).doubleValue();
        if (setting.type == Schema.Type.INT) {
            return Long.toString(Math.round(number));
        }
        String text = new BigDecimal(Double.toString(number)).setScale(4, BigDecimal.ROUND_HALF_UP)
                .stripTrailingZeros().toPlainString();
        return text.contains(".") ? text : text + ".0";
    }

    private String display(Schema.Setting setting, Object value) {
        if (setting.type == Schema.Type.BOOL) {
            return onOff(Boolean.TRUE.equals(value));
        }
        return format(setting, value);
    }

    private static String onOff(boolean on) {
        return on ? "on" : "off";
    }

    private static double parseOr(Schema.Setting setting, String raw, double fallback) {
        try {
            return gameNumber(setting, raw);
        } catch (Exception garbage) {
            return fallback;
        }
    }

    /** The number a control starts at: the file value, or the default where the mod would not read one. */
    private static double controlValue(Schema.Setting setting, String raw) {
        double fallback = ((Number) setting.defaultValue).doubleValue();
        double value = parseOr(setting, raw, fallback);
        if (Double.isNaN(value) || Double.isInfinite(value)) {
            return fallback;
        }
        if (setting.type == Schema.Type.INT && (value > Integer.MAX_VALUE || value < Integer.MIN_VALUE)) {
            return fallback;
        }
        return value;
    }

    private static boolean outsideUsualRange(Schema.Setting setting, String raw) {
        if (setting.type == Schema.Type.BOOL) {
            return false;
        }
        double value = controlValue(setting, raw);
        return value < setting.min - RANGE_EPSILON || value > setting.max + RANGE_EPSILON;
    }

    private static String trim(double value) {
        return new BigDecimal(Double.toString(value)).setScale(2, BigDecimal.ROUND_HALF_UP).stripTrailingZeros()
                .toPlainString();
    }

    private String unitLabel(String unit) {
        switch (unit) {
            case "x":
                return "\u00D7";
            case "tiles":
                return "tiles";
            case "%":
                return "%";
            case "essence":
                return "essence";
            case "workers":
                return "workers";
            case "builders":
                return "builders";
            case "steps":
                return "steps";
            case "seconds":
                return "s";
            default:
                return unit;
        }
    }

    private static JTextArea wrappedText(String text, Color color) {
        JTextArea area = new JTextArea(text);
        area.setLineWrap(true);
        area.setWrapStyleWord(true);
        area.setEditable(false);
        area.setFocusable(false);
        area.setOpaque(false);
        area.setBorder(BorderFactory.createEmptyBorder(2, 0, 2, 0));
        area.setFont(UIManager.getFont("Label.font").deriveFont(Font.PLAIN));
        if (color != null) {
            area.setForeground(color);
        }
        area.setAlignmentX(Component.LEFT_ALIGNMENT);
        return area;
    }

    /** The page tracks the window width, so descriptions wrap instead of running off to the side. */
    private static final class WidthTrackingPanel extends JPanel implements Scrollable {
        @Override
        public Dimension getPreferredScrollableViewportSize() {
            return getPreferredSize();
        }

        @Override
        public int getScrollableUnitIncrement(Rectangle visible, int orientation, int direction) {
            return 16;
        }

        @Override
        public int getScrollableBlockIncrement(Rectangle visible, int orientation, int direction) {
            return visible.height - 32;
        }

        @Override
        public boolean getScrollableTracksViewportWidth() {
            return true;
        }

        @Override
        public boolean getScrollableTracksViewportHeight() {
            return false;
        }
    }

    // ------------------------------------------------------------------ headless preview

    /**
     * --render out.png [moduleId] [basic|full] [tilta.properties]: paints the window to a PNG without
     * showing it. basic is the window as it opens; full makes it tall enough for the whole page.
     */
    private static void renderPreview(String[] args) throws Exception {
        File configFile = new File(args.length > 4 ? args[4] : CONFIG_NAME);
        Source source = loadSchema(configFile);
        System.out.println("source: " + source.note);
        TiltaConfigApp app = new TiltaConfigApp(source, ConfigFile.load(configFile));
        if (args.length > 2) {
            List<Schema.Module> modules = source.schema.modules;
            for (int index = 0; index < modules.size(); index++) {
                if (modules.get(index).id.equals(args[2])) {
                    app.moduleList.setSelectedIndex(index);
                }
            }
        }
        app.rebuildPage();
        int height = WINDOW_HEIGHT;
        app.root.setSize(WINDOW_WIDTH, height);
        settleLayout(app.root);
        if (args.length > 3 && args[3].equals("full")) {
            height += Math.max(0, app.page.getPreferredSize().height - app.page.getParent().getHeight());
            app.root.setSize(WINDOW_WIDTH, height);
            settleLayout(app.root);
        }
        BufferedImage image = new BufferedImage(WINDOW_WIDTH, height, BufferedImage.TYPE_INT_RGB);
        Graphics2D graphics = image.createGraphics();
        graphics.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, RenderingHints.VALUE_TEXT_ANTIALIAS_ON);
        graphics.setColor(app.root.getBackground());
        graphics.fillRect(0, 0, WINDOW_WIDTH, height);
        app.root.printAll(graphics);
        graphics.dispose();
        ImageIO.write(image, "png", new File(args[1]));
        System.out.println("rendered " + args[1]);
    }

    /**
     * Headless nothing revalidates on the event thread, so the passes are made here: the first gives
     * wrapped texts their width, the second lets them report the height for it, the third places them.
     */
    private static void settleLayout(Component root) {
        for (int pass = 0; pass < PREVIEW_LAYOUT_PASSES; pass++) {
            layoutTree(root);
        }
    }

    private static void layoutTree(Component component) {
        component.invalidate();
        component.doLayout();
        if (component instanceof Container) {
            for (Component child : ((Container) component).getComponents()) {
                layoutTree(child);
            }
        }
    }
}
