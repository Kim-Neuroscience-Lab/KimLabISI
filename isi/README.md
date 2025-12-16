# KimLabISI - Minimal Intrinsic Signal Imaging

Clean, minimal scripts for retinotopic mapping with intrinsic signal imaging.

**NO Qt, NO GUI, NO overhead** - just the essential code.

## Architecture

```
stimulus_generation.py  →  Generate stimulus library with spherical projection
stimulus_preview.py     →  (Optional) Preview generated stimulus
camera_focus.py         →  Live camera preview for focusing
acquisition.py          →  Present stimuli with VSync + capture camera data
analysis.py             →  Compute phase maps from camera + stimulus timestamps
```

## Workflow

### 1. Generate Stimulus

```bash
poetry run python kimlabisi/stimulus_generation.py
```

Generates stimulus library:
- Spherical checkerboard projection
- Counter-phase strobing at 6 Hz
- Saves to `stimulus_library/*.h5`

### 2. Preview Stimulus (Optional)

```bash
poetry run python kimlabisi/stimulus_preview.py
```

Preview the generated stimulus:
- Displays each direction at acquisition frame rate
- Verify spherical projection and scaling
- Press ESC to skip to next direction

### 3. Focus Camera

```bash
poetry run python kimlabisi/camera_focus.py
```

Live camera preview for focusing:
- Real-time camera feed display
- Press 's' to save current frame
- Press 'q' to quit when focused

### 4. Run Acquisition

```bash
poetry run python kimlabisi/acquisition.py
```

Presents stimuli with **bare-metal VSync timing**:
- GLFW OpenGL (not Qt)
- Absolute minimum critical path
- Hardware timestamps for each frame
- Saves to `data/acquisition_*.h5`

### 5. Analyze Data

```bash
poetry run python kimlabisi/analysis.py
```

Computes retinotopic phase maps:
- FFT-based analysis
- Interpolates stimulus angles at camera timestamps
- Combines multiple cycles
- Generates visual field sign maps

## Key Features

### Zero Timing Overhead
- No Qt event loop during acquisition
- No signals/slots
- No GUI updates
- Just: `GL.draw()` → `swapBuffers()` → `timestamp()`

### Proper Spherical Projection
- Accounts for monitor distance, tilt, and lateral angle
- Retinotopically correct stimulus
- Configured via `isi_config.json`

### Asynchronous Acquisition
- Camera and stimulus run independently (~40 Hz and ~60 Hz)
- Post-hoc correlation via timestamp interpolation
- FFT analysis robust to timing jitter

## Configuration

Edit `isi_config.json`:

```json
{
  "display": {
    "distance_cm": 10.0,      // Mouse to monitor distance
    "angle_horizontal_deg": 20.0,  // Monitor tilt
    "angle_vertical_deg": 30.0,    // Monitor lateral angle
    "target_fps_divisor": 3,       // VSync divisor (180Hz / 3 = 60Hz)
    "scale_factor": 0.5,           // Generate at 50% resolution
    "inverted": true               // Horizontal flip for upside-down monitor
  },
  "stimulus": {
    "bar_width_deg": 20.0,
    "checker_size_deg": 25.0,
    "drift_speed_deg_per_sec": 9.0,
    "strobe_frequency_hz": 6.0
  },
  "acquisition": {
    "num_cycles": 1,
    "directions": ["LR", "RL", "TB", "BT"]
  }
}
```

## Files

- `stimulus_generation.py` - Generates checkerboard stimulus with spherical projection
- `stimulus_preview.py` - Preview generated stimulus (optional verification step)
- `camera_focus.py` - Live camera feed for focusing before acquisition
- `acquisition.py` - Bare-metal VSync presentation (GLFW, not Qt)
- `analysis.py` - FFT-based phase map computation
- `README.md` - This file

## Why This Architecture?

**Previous system had:**
- Qt event loop adding 3-5ms jitter
- GUI updates during acquisition
- Signals/slots overhead
- 200+ lines of timing verification code
- Result: **FAIR timing** (4-10ms jitter)

**New system has:**
- Raw GLFW OpenGL
- Zero overhead critical path
- No event loop
- No GUI
- Result: **Target EXCELLENT timing** (<0.5ms jitter)

## Next Steps

1. Integrate PCO camera capture into `acquisition.py`
2. Complete phase map computation in `analysis.py`
3. Add VFS map generation to `analysis.py`
4. Test timing quality with full acquisition (verify EXCELLENT timing achieved)
