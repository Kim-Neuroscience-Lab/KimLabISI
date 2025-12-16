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
- Auto-detects monitor properties (resolution, refresh rate, physical size)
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
- `q` / `ESC` - Quit
- `s` - Save anatomical image
- `c` - Toggle circle overlay
- `m` - Switch mode (exposure/circle)
- `[` / `]` - Adjust exposure
- `+` / `-` - Adjust circle radius
- Scroll wheel - Adjust exposure (EXP mode) or radius (CIRCLE mode)
- Drag - Move circle

Saves head ring position and exposure settings to session.

#### 4. Acquisition
Run stimulus presentation with synchronized camera capture.

```bash
poetry run python -m isi.acquisition --session data/sessions/my_session
```
- Loads pre-generated stimulus from `stimulus_library/`
- Camera runs continuously in background thread
- VSync-locked stimulus presentation
- Hardware timestamps for post-hoc synchronization
- Saves camera frames and stimulus log to session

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
    "distance_cm": 10.0,             // Monitor distance from animal
    "inverted": true,                // Horizontal flip for rear projection
    "target_fps_divisor": 2          // VSync divisor (e.g., 180Hz/2 = 90Hz)
  },
  "stimulus": {
    "bar_width_deg": 20.0,           // Drifting bar width
    "checker_size_deg": 25.0,        // Checkerboard size
    "drift_speed_deg_per_sec": 90.0, // Bar drift speed
    "strobe_frequency_hz": 6.0       // Counter-phase frequency
  },
  "acquisition": {
    "num_cycles": 1,                 // Repetitions per direction
    "directions": ["LR", "RL", "TB", "BT"]
  }
}
```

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
- PCO camera with hardware timestamp support
- Display with stable refresh rate (60+ Hz)
- NVIDIA GPU (recommended for acceleration)
- 16+ GB RAM
- SSD for data storage

### Software
- Python 3.10+
- CUDA toolkit (optional, for GPU acceleration)
- Windows 10/11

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

## Contact

Kim Neuroscience Lab
