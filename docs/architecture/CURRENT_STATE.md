# Current Implementation State

**Note**: This document describes the current implementation as-is. Many aspects are under evaluation and may change. See `docs/planning/OPEN_QUESTIONS.md` for undecided items.

**Last Updated**: 2026-01-08

## Technology Stack

### Confirmed
- **Language**: Python 3.10
- **GPU Acceleration**: Used (specific approach under evaluation)

### Current (Under Evaluation)
- **Display**: GLFW + OpenGL for stimulus presentation
- **Data Storage**: HDF5 with gzip compression
- **GPU Libraries**: CuPy and PyTorch
- **Camera SDK**: PCO Python SDK
- **Configuration**: JSON files

## Current Components

### Stimulus Generation (`isi/stimulus_generation.py`)
- Generates pre-computed stimulus frames
- Implements spherical projection (Marshel et al. 2011)
- Supports LR, RL, TB, BT sweep directions
- Saves to HDF5 format
- GPU-accelerated with PyTorch

**Known Issues**:
- Generates all 4 directions independently (could optimize: RL = reverse(LR), BT = reverse(TB))
- Missing FOV rectangle calculation and clipping

### Stimulus Preview (`isi/stimulus_preview.py`)
- Loads pre-generated frames
- Displays on secondary monitor using GLFW/OpenGL
- VSync presentation
- Supports horizontal flip for rear projection

### Acquisition (`isi/acquisition.py`)
- PCO camera control
- Background thread for continuous frame reading
- Hardware timestamping
- Synchronized stimulus presentation
- Saves to HDF5

**Known Issues**:
- Timing drift present
- Slow data saving
- Program unresponsive during acquisition

### Analysis (`isi/analysis.py`, `isi/analysis_gpu_optimized.py`)
- Phase map extraction via FFT
- Retinotopy map generation (azimuth, elevation)
- VFS map computation
- GPU-accelerated with CuPy

**Known Issues**:
- Slow (hours for full session)
- RAM bottleneck
- Missing many analysis methods from Garrett et al. 2014

## Threading Model

**Current Implementation**:
- **Main thread**: GLFW window and VSync stimulus presentation (required by GLFW)
- **Background thread**: Camera frame reading (continuous, prevents buffer overflow)
- **Sequential**: Data saving happens after acquisition completes

**Status**: Under evaluation for Phase 1

## Data Flow

1. **Generation**: Stimulus frames pre-generated → saved to HDF5
2. **Acquisition**: Camera captures while stimulus presents → both save to HDF5
3. **Analysis**: Load HDF5 → process → save results to HDF5

## File Structure

```
isi/
├── stimulus_generation.py      # Pre-generate stimulus frames
├── stimulus_preview.py          # Preview generated stimulus
├── acquisition.py               # Camera capture + stimulus presentation
├── analysis.py                  # Phase map and retinotopy analysis
├── analysis_gpu_optimized.py   # GPU-accelerated analysis functions
└── session_minimal.py           # Session management
```

## Configuration

**Format**: JSON (`isi_config.json`)

**Current Parameters**:
- Display settings (monitor index, resolution, angles, distance)
- Stimulus parameters (bar width, checker size, drift speed, strobe frequency)
- Camera settings (binning, exposure, gain)
- Acquisition settings (num cycles, directions, baseline, intervals)
- Analysis settings (thresholds, smoothing)

## Hardware

**System**:
- GPU: NVIDIA GeForce RTX 4070 (12GB VRAM)
- RAM: 34.1GB

**Peripherals**:
- PCO camera (model varies)
- Dual monitors (stimulus display + control)

## Known Limitations

### Scientific Correctness (Phase 0)
- FOV rectangle calculation not implemented
- Many analysis methods from Garrett et al. 2014 not implemented
- Scientific validation against papers not completed
- Timing drift present

### Architecture (Phase 1 - Future)
- Threading model under evaluation
- Data format under evaluation
- No hardware abstraction (PCO-specific)
- No camera plugin system
- No GUI

### Performance (Phase 2 - Future)
- RAM bottleneck in analysis
- Slow data I/O
- GPU not fully utilized
- Analysis takes hours
