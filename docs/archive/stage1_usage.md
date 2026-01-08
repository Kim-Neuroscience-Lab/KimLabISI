# Stage 1 Usage Guide

**Status:** Complete - Ready for testing
**Version:** 0.1.0 (Pre-release)

This guide describes how to use the Stage 1 standalone scripts for complete ISI acquisition and analysis.

---

## Quick Start

```bash
# 1. Create a session
poetry run python -m isi.session_minimal data/sessions --create M137 --age P60 --summary

# 2. Focus camera and set head ring
poetry run python -m isi.camera_focus --session data/sessions/mouse_M137_P60_YYYYMMDD_HHMMSS

# 3. Preview stimulus (optional)
poetry run python -m isi.stimulus_preview

# 4. Run acquisition
poetry run python -m isi.acquisition --session data/sessions/mouse_M137_P60_YYYYMMDD_HHMMSS

# 5. Analyze data
poetry run python -m isi.analysis data/sessions/mouse_M137_P60_YYYYMMDD_HHMMSS
```

---

## Complete Workflow

### Step 1: Create Session

Create a new session directory with standardized naming:

```bash
poetry run python -m isi.session_minimal data/sessions --create M137 --age P60 --note V1mapping --summary
```

**Output:**
```
Creating session: mouse_M137_P60_20251126_143022_V1mapping

============================================================
Session: mouse_M137_P60_20251126_143022_V1mapping
============================================================
Created: 2025-11-26T14:30:22.123456
Location: C:/Program Files/Kim-Neuroscience-Lab/KimLabISI/data/sessions/mouse_M137_P60_20251126_143022_V1mapping

Head Ring: Not set
Acquisition: Not run
Analysis: Not run
============================================================
```

This creates the session directory structure:
```
data/sessions/mouse_M137_P60_20251126_143022_V1mapping/
├── session_config.json    # Session metadata
├── acquisition/           # (created during acquisition)
└── analysis/              # (created during analysis)
```

---

### Step 2: Focus Camera & Set Head Ring

**Prerequisites:**
- PCO camera connected and powered on
- Animal positioned under camera
- Illumination on

**Run camera focus:**

```bash
poetry run python -m isi.camera_focus --session data/sessions/mouse_M137_P60_20251126_143022_V1mapping
```

**Controls:**
- **Mouse scroll** or **[/]** keys: Adjust exposure
- **m** key: Switch mode (exposure adjustment ↔ circle radius adjustment)
- **Mouse drag**: Move circle to center over imaging window
- **+/-** keys or **scroll (in circle mode)**: Adjust circle radius
- **c** key: Toggle circle visibility
- **s** key: Save anatomical image as PNG
- **q** or **ESC**: Quit

**Workflow:**
1. Adjust exposure until you can see brain vasculature clearly
2. Switch to circle mode (press **m**)
3. Drag circle to center over cranial window
4. Adjust radius to match window size
5. Press **q** to quit
6. When prompted, press **y** to save head ring parameters

**Output:**
```
Head Ring Parameters:
  Center: (1024, 1024) pixels
  Radius: 400 pixels

Save head ring to session? (y/n): y
Head ring saved: center=(1024, 1024), radius=400
```

The head ring parameters are saved to `session_config.json` and will be used during analysis to crop the region of interest.

---

### Step 3: Preview Stimulus (Optional)

Before running acquisition, you can preview the stimulus to verify it appears correctly on the monitor.

```bash
poetry run python -m isi.stimulus_preview
```

**What this shows:**
- Exactly what will be presented during acquisition
- Same rendering code as acquisition
- VSync-locked at 60 Hz
- All 4 sweep directions (LR, RL, TB, BT)

**Controls:**
- **ESC**: Skip to next direction
- **q**: Quit preview

**Note:** This uses the configuration from `isi_config.json` for monitor geometry and stimulus parameters.

---

### Step 4: Run Acquisition

**Prerequisites:**
- Camera focused and head ring set
- Stimulus previewed (optional but recommended)
- Animal stable and anesthetized

**Run acquisition:**

```bash
poetry run python -m isi.acquisition --session data/sessions/mouse_M137_P60_20251126_143022_V1mapping
```

**What happens:**
1. Loads configuration from `isi_config.json`
2. Initializes PCO camera
3. Generates stimulus frames (GPU-accelerated)
4. For each direction (LR, RL, TB, BT):
   - Runs baseline period (no stimulus, camera captures baseline activity)
   - Presents stimulus on stimulus monitor (VSync-locked)
   - Captures camera frames (hardware timestamps)
   - Records stimulus presentation times (GPU timestamps)
   - Waits between stimuli
5. Saves data to session directory

**Data saved:**
- `acquisition/camera_frames.h5` - Raw camera data with timestamps
- `acquisition/stimulus_presentation.h5` - Stimulus timing log
- Session metadata updated with acquisition parameters

**Duration:** ~15-30 minutes depending on configuration

**Monitoring:**
Watch console output for:
- Frame capture status
- Timing information
- Any dropped frames (acquisition aborts if frames dropped)

**Output structure:**
```
session_dir/
└── acquisition/
    ├── camera_frames.h5
    │   ├── LR/
    │   │   ├── frames [N, H, W] uint8/uint16
    │   │   ├── timestamps [N] float64
    │   │   └── frame_numbers [N] int64
    │   ├── RL/
    │   ├── TB/
    │   └── BT/
    └── stimulus_presentation.h5
        ├── LR/
        │   ├── timestamps [M] float64
        │   ├── angles [M] float32
        │   └── frame_indices [M] int64
        ├── RL/
        ├── TB/
        └── BT/
```

---

### Step 5: Analyze Data

After acquisition completes, run the analysis pipeline:

```bash
poetry run python -m isi.analysis data/sessions/mouse_M137_P60_20251126_143022_V1mapping
```

**Optional parameters:**
```bash
poetry run python -m isi.analysis data/sessions/mouse_M137_P60_20251126_143022_V1mapping \
  --coherence-threshold 0.35 \
  --magnitude-threshold 0.05 \
  --smoothing-sigma 3.0
```

**What happens:**
1. Loads camera frames and stimulus timestamps
2. For each direction (LR, RL, TB, BT):
   - Interpolates stimulus angles at camera timestamps
   - Computes FFT-based phase map
   - Computes magnitude (response strength)
3. Combines opposing directions:
   - LR + RL → Horizontal retinotopy (azimuth)
   - TB + BT → Vertical retinotopy (elevation)
4. Computes visual field sign (VFS) from gradients
5. Saves results to HDF5
6. Generates publication-quality figures

**Results saved:**
```
session_dir/
└── analysis/
    ├── retinotopy_results.h5
    │   ├── LR/
    │   │   ├── phase [H, W] float32
    │   │   └── magnitude [H, W] float32
    │   ├── RL/
    │   ├── TB/
    │   ├── BT/
    │   ├── azimuth [H, W] float32
    │   ├── elevation [H, W] float32
    │   ├── vfs [H, W] float32
    │   └── magnitude [H, W] float32
    └── figures/
        ├── LR_phase_magnitude.png
        ├── RL_phase_magnitude.png
        ├── TB_phase_magnitude.png
        ├── BT_phase_magnitude.png
        ├── retinotopy_maps.png
        ├── vfs_map.png
        └── composite_overview.png
```

**Duration:** 5-15 minutes depending on data size

---

## Session Management

### View Session Summary

```bash
poetry run python -m isi.session_minimal data/sessions/mouse_M137_P60_20251126_143022_V1mapping --summary
```

Shows:
- Session ID and creation time
- Head ring parameters (if set)
- Acquisition status
- Analysis status

### Session Directory Structure

After complete workflow:

```
mouse_M137_P60_20251126_143022_V1mapping/
├── session_config.json           # All metadata
├── acquisition/
│   ├── camera_frames.h5          # 10-50 GB (raw camera data)
│   └── stimulus_presentation.h5  # ~1 MB (stimulus log)
└── analysis/
    ├── retinotopy_results.h5     # ~10-50 MB (results)
    └── figures/                  # PNG figures
        ├── LR_phase_magnitude.png
        ├── RL_phase_magnitude.png
        ├── TB_phase_magnitude.png
        ├── BT_phase_magnitude.png
        ├── retinotopy_maps.png
        ├── vfs_map.png
        └── composite_overview.png
```

---

## Configuration

### ISI Configuration File

Edit `isi_config.json` to configure:

**Display settings:**
- Monitor geometry (width, height, distance)
- Tilt and lateral angles
- Target FPS and scale factor

**Stimulus parameters:**
- Bar width (degrees)
- Checker size (degrees)
- Drift speed (degrees/second)
- Strobe frequency (Hz)

**Acquisition parameters:**
- Number of cycles per direction
- Baseline duration
- Between-stimulus interval
- Directions to acquire

**Camera settings:**
- Exposure time
- ROI (region of interest)
- Bit depth

See `isi_config.default.json` for reference configuration.

---

## Troubleshooting

### Camera Not Detected

```
Error: PCO SDK not available
```

**Solution:**
1. Ensure camera is powered on
2. Check USB connection
3. Verify PCO SDK is installed
4. Check camera appears in Device Manager (Windows)

### No Frames Captured

```
Error: Timeout waiting for first camera frame
```

**Solution:**
1. Check exposure time is reasonable (10-50 ms)
2. Verify camera is receiving trigger
3. Check illumination is on
4. Try increasing exposure in camera_focus first

### Analysis Fails

```
FileNotFoundError: Camera data not found
```

**Solution:**
1. Ensure acquisition completed successfully
2. Check session directory path is correct
3. Verify camera_frames.h5 exists in acquisition/ subdirectory

### Figures Don't Generate

```
Error in generate_analysis_figures
```

**Solution:**
1. Check matplotlib is installed: `poetry install`
2. Verify analysis results were computed successfully
3. Check disk space for saving figures

---

## Expected Results

### Good Quality Acquisition

**Phase maps:**
- Clear gradients across imaging window
- Smooth transitions
- High magnitude in responsive regions

**Retinotopy maps:**
- Azimuth: Horizontal gradient (nose-to-tail representation)
- Elevation: Vertical gradient (superior-to-inferior)

**VFS map:**
- Clear +1 and -1 regions
- Sharp boundaries between visual areas
- Expected pattern: V1 (+1), LM (-1), AL (+1), etc.

### Poor Quality Indicators

**Low magnitude:**
- Weak signal overall
- Check: Illumination, exposure, anesthesia depth

**Noisy phase maps:**
- Random pixels, no gradient
- Check: Motion artifacts, vasculature interference

**No VFS structure:**
- Uniform sign across window
- Check: Stimulus presentation, monitor positioning

---

## Tips for Best Results

1. **Focus carefully** - Sharp vasculature = good signal
2. **Stable animal** - Any motion ruins analysis
3. **Optimal exposure** - Bright enough to see vessels, not saturated
4. **Test stimulus** - Preview before acquisition to verify
5. **Monitor position** - Ensure animal can see full stimulus
6. **Baseline period** - Capture enough baseline for normalization
7. **Multiple cycles** - 3-5 cycles improves SNR

---

## Next Steps (Post-Stage 1)

After Stage 1 is working:

**Stage 2:** Live preview during acquisition
- Real-time camera feed on user monitor
- On-screen stimulus indicator
- Complex threading/GPU management

**Stage 3:** Full GUI integration
- PyQt6 interface
- Parameter editing
- Interactive visualization

**Stage 4:** Polish
- Automated quality metrics
- Batch processing
- Publication export tools

---

## Getting Help

**Check logs:**
- Console output shows detailed progress
- Error messages indicate specific issues

**Verify installation:**
```bash
poetry install
poetry run python -c "import isi; print(isi.__version__)"
```

**Test minimal functionality:**
```bash
# Test camera
poetry run python -m isi.camera_focus

# Test stimulus
poetry run python -m isi.stimulus_preview
```

---

**Last Updated:** 2025-11-26
**Version:** Stage 1 Complete
