# KimLabISI

[![License](https://img.shields.io/github/license/Kim-Neuroscience-Lab/KimLabISI)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)

> Pure-Python intrinsic signal imaging system for retinotopic mapping in visual neuroscience research.

---

## Overview

KimLabISI is a minimal, pure-Python application for intrinsic signal imaging (ISI) acquisition and analysis. It enables researchers to map visual cortex retinotopy using the Kalatsky-Stryker Fourier-based method.

**Key Features:**
- GPU-accelerated stimulus generation (PyTorch)
- VSync-locked stimulus presentation (GLFW + OpenGL)
- Hardware-timestamped camera capture (PCO SDK)
- FFT-based retinotopic analysis with GPU acceleration (CuPy)
- Session-based data organization

---

## Architecture

```
KimLabISI/
├── isi/                        # Core modules
│   ├── stimulus_generation.py  # GPU stimulus generation
│   ├── stimulus_preview.py     # Stimulus preview
│   ├── camera_focus.py         # Camera calibration
│   ├── acquisition.py          # Data acquisition
│   ├── analysis.py             # FFT analysis pipeline
│   └── session_minimal.py      # Session management
├── stimulus_library/           # Pre-generated stimulus frames (HDF5)
├── data/sessions/              # Session data
├── isi_config.json             # Configuration
└── docs/                       # Documentation
```

---

## Installation

1. **Clone the repository**:
   ```bash
   git clone https://github.com/Kim-Neuroscience-Lab/KimLabISI.git
   cd KimLabISI
   ```

2. **Install with Poetry**:
   ```bash
   poetry install
   ```

3. **Install PyTorch with CUDA** (for GPU acceleration):
   ```bash
   poetry run pip install torch --index-url https://download.pytorch.org/whl/cu124
   ```

---

## Usage

### Complete Workflow

```bash
# 1. Generate stimulus library (run once, or when parameters change)
poetry run python -m isi.stimulus_generation

# 2. Preview stimulus (optional - verify before acquisition)
poetry run python -m isi.stimulus_preview

# 3. Camera focus and calibration (creates session data)
poetry run python -m isi.camera_focus --session data/sessions/my_session

# 4. Run acquisition
poetry run python -m isi.acquisition --session data/sessions/my_session

# 5. Analyze data
poetry run python -m isi.analysis --session data/sessions/my_session
```

### Module Details

#### 1. Stimulus Generation
Generates pre-computed stimulus frames with spherical projection correction.

```bash
poetry run python -m isi.stimulus_generation
```
- Uses GPU (PyTorch) for fast generation
- Uses configured resolution if set, else auto-detects from monitor
- Applies spherical projection correction for visual angle accuracy
- Outputs to `stimulus_library/` directory
- Only needs to run once unless parameters change

#### 2. Stimulus Preview
Preview the generated stimulus at acquisition frame rate.

```bash
poetry run python -m isi.stimulus_preview
```
- Press ESC to skip to next direction
- Verifies stimulus before actual acquisition

#### 3. Camera Focus
Live camera preview for focusing and alignment.

```bash
poetry run python -m isi.camera_focus --session data/sessions/my_session
```
**Controls:**
- `q` / `ESC` - Quit and optionally save settings
- `s` - Save anatomical image (PNG)
- `c` - Toggle circle overlay visibility
- `m` - Switch mode (EXP = exposure adjustment, CIRCLE = radius adjustment)
- `+` / `-` - Adjust circle radius
- `[` / `]` - Decrease/increase exposure
- Scroll wheel - Adjust exposure (EXP mode) or circle radius (CIRCLE mode)
- Click + Drag - Move circle overlay

Saves head ring position (center, radius) and exposure settings to session for use in analysis.

#### 4. Acquisition
Run stimulus presentation with synchronized camera capture.

```bash
poetry run python -m isi.acquisition --session data/sessions/my_session
```
- Loads pre-generated stimulus from `stimulus_library/`
- Camera runs continuously in background thread (FIFO mode)
- VSync-locked stimulus presentation with minimal jitter
- Hardware timestamps for post-hoc synchronization
- Supports hardware binning for higher frame rates
- Saves camera frames (HDF5 with LZF compression) and stimulus log to session

#### 5. Analysis
Compute retinotopic phase maps using FFT analysis.

```bash
poetry run python -m isi.analysis --session data/sessions/my_session
```
**Options:**
- `--coherence-threshold 0.35` - Coherence threshold for filtering
- `--magnitude-threshold 0.05` - Magnitude threshold for filtering
- `--smoothing-sigma 3.0` - Gaussian smoothing for VFS computation
- `--no-gpu` - Disable GPU acceleration

Outputs:
- Phase and magnitude maps for each direction
- Combined horizontal/vertical retinotopy
- Visual field sign (VFS) map
- Publication-quality figures

---

## Configuration

Edit `isi_config.json` to configure:

```json
{
  "display": {
    "index": 1,                      // Monitor index (0=primary, 1=stimulus)
    "resolution_width": 1920,        // Explicit width (null = auto-detect)
    "resolution_height": 1080,       // Explicit height (null = auto-detect)
    "distance_cm": 10.0,             // Monitor distance from animal
    "angle_horizontal_deg": 20.0,    // Horizontal angle offset
    "angle_vertical_deg": 30.0,      // Vertical angle offset
    "inverted": true,                // Horizontal flip for rear projection
    "target_fps_divisor": 3          // VSync divisor (e.g., 180Hz/3 = 60Hz)
  },
  "stimulus": {
    "bar_width_deg": 20.0,           // Drifting bar width
    "checker_size_deg": 25.0,        // Checkerboard size
    "drift_speed_deg_per_sec": 9.0,  // Bar drift speed
    "strobe_frequency_hz": 6.0       // Counter-phase frequency
  },
  "camera": {
    "index": 0,                      // Camera index
    "binning": 4,                    // Hardware binning (1, 2, 4, or 8)
    "exposure_us": 10000.0,          // Exposure in microseconds
    "use_hardware_timestamps": true  // Use camera hardware timestamps
  },
  "acquisition": {
    "num_cycles": 1,                 // Repetitions per direction
    "directions": ["LR", "RL", "TB", "BT"]
  },
  "analysis": {
    "coherence_threshold": 0.3,      // Coherence threshold for filtering
    "smoothing_sigma": 3.0,          // Gaussian smoothing sigma
    "vfs_threshold_multiplier": 1.5  // VFS threshold multiplier
  }
}
```

**Resolution Notes:**
- Set `resolution_width` and `resolution_height` to use a specific resolution (e.g., 1920x1080)
- Set to `null` to auto-detect from monitor native resolution
- Stimulus window is centered on the target monitor when using explicit resolution

---

## Session Structure

Each session is organized as:

```
data/sessions/my_session/
├── session_config.json           # Session metadata
├── anatomical.png                # Saved from camera_focus
├── acquisition/
│   ├── camera_frames.h5          # Raw camera data
│   └── stimulus_presentation.h5  # Stimulus timing log
└── analysis/
    ├── retinotopy_results.h5     # Computed maps
    └── figures/                  # PNG visualizations
```

---

## Technology Stack

| Component | Technology |
|-----------|------------|
| Window/Rendering | GLFW + OpenGL |
| Camera Interface | PCO SDK (pco-python) |
| Stimulus Generation | PyTorch (GPU) |
| Analysis | NumPy, SciPy, CuPy (GPU) |
| Data Storage | HDF5 (h5py) |
| Configuration | JSON |

---

## System Requirements

### Hardware
- PCO camera with hardware timestamp support (e.g., pco.panda)
- Display with stable refresh rate (60+ Hz recommended)
- NVIDIA GPU with CUDA support (RTX series recommended)
- 16+ GB RAM
- SSD for data storage (camera frames can be large)

### Software
- Windows 10/11
- Python 3.10+
- CUDA Toolkit 12.x (for GPU-accelerated stimulus generation and analysis)
- PCO SDK (installed automatically with pco-python)

---

## Scientific Methodology

This implementation follows established methodology:

- **Kalatsky & Stryker (2003)** - Fourier-based retinotopic mapping
- **Marshel et al. (2011)** - Spherical projection for stimulus presentation
- **Juavinett et al. (2017)** - Automated visual area identification

### Key Principles

1. **Hardware Timestamps** - Microsecond precision from camera and GPU
2. **Independent Capture** - Camera and stimulus run asynchronously
3. **Post-hoc Synchronization** - Timestamps matched after acquisition
4. **Frame-Based Timing** - Duration determined by spatial parameters, not hardcoded

---

## License

See [LICENSE](LICENSE) file for details.

---

## Documentation

For detailed documentation including planning, architecture, scientific validation, and development guides, see the [`docs/`](docs/) directory:

- **Getting Started**: [`docs/README.md`](docs/README.md) - Documentation index
- **Current Phase**: [`docs/planning/PHASE_0_CORRECTNESS.md`](docs/planning/PHASE_0_CORRECTNESS.md) - Phase 0 plan
- **Tasks**: [`docs/TODO.md`](docs/TODO.md) - Project task tracking
- **Changes**: [`docs/CHANGELOG.md`](docs/CHANGELOG.md) - Version history

---

## Contact

Kim Neuroscience Lab
