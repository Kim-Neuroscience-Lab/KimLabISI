# Configuration Guide

## Configuration File

The ISI system stores user preferences in `isi_config.json` in the project root directory.

### Location

- **Config file**: `KimLabISI/isi_config.json`
- **Default template**: `KimLabISI/isi_config.default.json`

The config file is **gitignored** so your local settings won't be committed to version control.

### Auto-save Behavior

Configuration is **automatically saved** whenever you change any parameter in the GUI:

- Stimulus parameters (bar width, drift speed, checker size, strobe rate)
- Monitor parameters (distance, width, height)
- Acquisition parameters (cycles, baseline, between, session name)

### Hardware Detection

Hardware is **always detected fresh on startup** and never persisted:

- **Monitors**: Detected using Qt display API, refreshed every startup
- **Cameras**: Detected using OpenCV, refreshed every startup

This ensures the app always works correctly when you:
- Connect/disconnect external monitors
- Plug in different cameras
- Move the setup to a different machine

### First Run

On first run, the app will:
1. Use default values from `isi/config.py`
2. Detect available hardware (cameras and monitors)
3. Create `isi_config.json` when you change any parameter

### Reset to Defaults

To reset all settings to defaults:

```bash
# Option 1: Delete the config file
rm isi_config.json

# Option 2: Copy from default template
cp isi_config.default.json isi_config.json
```

The app will recreate `isi_config.json` with your new settings when you make changes.

### Sharing Configurations

To share your configuration with collaborators:

```bash
# Save your config as a named preset
cp isi_config.json presets/my_setup.json

# Load a shared preset
cp presets/lab_standard.json isi_config.json
```

### Configuration Structure

```json
{
  "display": {
    "monitor_distance_cm": 10.0,
    "monitor_width_cm": null,
    "monitor_height_cm": null,
    "measured_fps": null
  },
  "stimulus": {
    "bar_width_degrees": 20.0,
    "background_luminance": 0.0,
    "checker_size_degrees": 25.0,
    "drift_speed_deg_per_sec": 9.0,
    "strobe_rate_hz": 6.0,
    "baseline_sec": 5.0,
    "between_sec": 5.0
  },
  "acquisition": {
    "num_cycles": 10,
    "directions": ["LR", "RL", "TB", "BT"],
    "save_directory": "data",
    "session_name": "session"
  }
}
```

### Notes

- **Monitor distance** defaults to 10.0 cm (typical for mouse retinotopy)
- **Monitor width/height** have NO defaults - you must measure and enter your monitor's physical dimensions
- **Monitor angles** default to 0.0° (monitor perpendicular to viewing axis)
- **Camera resolution** is auto-detected when you connect to a camera
- **Background luminance** is always 0.0 (black)
- **Contrast** is always 1.0 (full range)
- **Checker size** is in degrees, not pixels
- **Monitor parameters** affect field-of-view calculations
- **Measured FPS** is determined at runtime, not in config

### Important: Hardware-Specific Parameters

⚠️ **You MUST configure hardware-specific values on first use:**

**Monitor Dimensions (Required)**
- Measure your monitor's active display area with a ruler
- Enter width and height in centimeters in the Monitor Configuration section
- Without these values:
  - Screen field-of-view will be 0°
  - Stimulus generation will be incorrect
  - Warning displayed: "⚠️ Please set monitor dimensions"

**Monitor Angles (Optional)**
- Horizontal angle: Monitor rotation around vertical axis (-180° to +180°)
- Vertical angle: Monitor tilt around horizontal axis (-90° to +90°)
- Defaults to 0° (monitor perpendicular to viewing axis)
- Adjust if your monitor is angled relative to the mouse

**Display Selection (Required)**
- Select which display/monitor to use for stimulus presentation
- Dropdown populated with all detected displays on startup
- Saved to config when you make a selection
- If not set, app uses first display with a warning

**Camera Selection (Required)**
- Select which camera to use for acquisition
- Dropdown populated with all detected cameras on startup
- Camera resolution auto-detected and saved when you connect
- If no cameras detected, dropdown shows "No cameras detected"

**Camera Exposure/Gain (Optional)**
- Camera-specific settings
- Leave as `null` to use camera defaults
- Set manually if you need specific values for your camera

### Troubleshooting

**Problem**: Configuration not persisting
- Check file permissions on `isi_config.json`
- Check for errors in the log output

**Problem**: App ignores config file
- Verify the file is valid JSON (use `python -m json.tool isi_config.json`)
- Check file is in project root, not home directory

**Problem**: Wrong camera or monitor detected
- Hardware is detected fresh every startup
- Use the dropdown selectors to choose the correct device
- Selected device indices are NOT persisted (only user parameters)
