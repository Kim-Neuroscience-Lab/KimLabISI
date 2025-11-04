# Architecture

## Overview

Pure-Python single-process application with three high-priority threads:
- **GUI Thread**: PyQt6 event loop
- **Camera Thread**: Continuous capture with hardware timestamps
- **Stimulus Thread**: VSync-locked presentation with GPU rendering

## Why Pure Python?

Previous implementation used Electron + React + TypeScript frontend with Python backend, connected via ZeroMQ IPC. This added complexity:
- Separate build systems (npm + poetry)
- IPC serialization overhead
- Two programming languages
- Complex state synchronization

Pure Python eliminates all of this while maintaining scientific validity.

## Thread Architecture

```
┌─────────────────────────────────────────────────────┐
│  Main Process (Python)                              │
│                                                     │
│  ┌────────────────┐  ┌──────────────┐  ┌─────────┐│
│  │ GUI Thread     │  │Camera Thread │  │Stimulus ││
│  │ (Qt EventLoop) │  │(QThread)     │  │Thread   ││
│  │                │  │              │  │(QThread)││
│  │ - User input   │  │- Continuous  │  │- VSync  ││
│  │ - Display      │  │  capture     │  │  locked ││
│  │ - Controls     │  │- HW stamps   │  │- GPU    ││
│  │                │  │- Ring buffer │  │  render ││
│  └────────────────┘  └──────────────┘  └─────────┘│
│         │                   │                │     │
│         │                   ▼                ▼     │
│         │          ┌─────────────────────────┐    │
│         └─────────▶│  Shared Memory          │    │
│                    │  (Python objects)       │    │
│                    │  - numpy arrays         │    │
│                    │  - timestamp lists      │    │
│                    │  - No copying           │    │
│                    └─────────────────────────┘    │
└─────────────────────────────────────────────────────┘
```

## Why No IPC?

All threads are in the same Python process, so they share memory naturally:
- numpy arrays passed by reference (zero copy)
- Qt signals for thread-safe notifications
- Simple locks for thread safety
- Direct access to Python objects

No need for ZeroMQ, shared memory services, or serialization.

## GIL Not a Problem

The Global Interpreter Lock (GIL) does NOT affect our critical paths because:
- OpenCV camera capture releases the GIL
- PyTorch GPU operations release the GIL
- OpenGL rendering releases the GIL
- NumPy operations release the GIL

GUI thread can run independently without blocking camera or stimulus.

## Component Modules

### `config.py` - Configuration Management
- Single `ISIConfig` dataclass with all parameters
- Type-safe with validation
- JSON persistence
- No hardcoded defaults

### `camera.py` - Camera Capture
- `CameraThread` - High-priority background thread
- OpenCV interface with hardware timestamps
- Ring buffer for frame storage
- Zero dropped frames guarantee

### `stimulus.py` - Stimulus Generation & Presentation
- `StimulusGenerator` - GPU-accelerated checkerboard generation
- `StimulusLibrary` - Pre-generated frame storage
- `StimulusThread` - VSync-locked presentation
- Frame count determined by generation, not hardcoded

### `acquisition.py` - Orchestration
- `Acquisition` - Coordinates camera + stimulus
- Builds sequence from configuration
- Independent thread execution
- Post-hoc timestamp collection

### `analysis.py` - Fourier Analysis
- `AnalysisPipeline` - Retinotopic mapping algorithms
- Timestamp matching
- Per-pixel Fourier analysis
- VFS computation
- Validated against MATLAB reference

### `storage.py` - HDF5 Persistence
- Complete data provenance
- Compressed frame storage
- All parameters and metadata saved
- Session load/save

### `main.py` - Application Entry Point
- `MainWindow` - Single unified panel
- All controls visible at once
- No tabs, no hidden state
- Qt signal/slot wiring

## UI Design: Single Unified Panel

No tabs - all state visible at once:

```
┌─────────────────────────────────────────────────┐
│ [Stimulus]     [Status]                         │
│ [Camera]                                        │
│ [Acquisition]                                   │
│ [Analysis]                                      │
│ [Log]                                           │
└─────────────────────────────────────────────────┘
```

Benefits:
- No hidden state
- No tab synchronization issues
- Clear workflow visibility
- Enable/disable sections based on state

## Data Flow

```
User Action (GUI)
    ↓
Direct Function Call
    ↓
Thread (Camera/Stimulus)
    ↓
Shared numpy array
    ↓
Qt Signal (update GUI)
    ↓
GUI Display
```

No serialization, no IPC, just Python.

## Dependencies

### Core
- **PyQt6** - GUI framework (GPL, free)
- **PyTorch** - GPU stimulus generation
- **OpenCV** - Camera interface
- **NumPy** - Array operations
- **SciPy** - FFT and signal processing
- **h5py** - HDF5 storage

### Visualization
- **pyqtgraph** - Real-time scientific plotting

### Removed (from old system)
- ❌ Electron, React, TypeScript
- ❌ ZeroMQ
- ❌ Custom shared memory service
- ❌ Node.js and npm
- ❌ Webpack, Vite, electron-builder

## File Structure

```
isi/
├── __init__.py           # Package initialization
├── main.py               # Entry point + main window (~300 LOC)
├── config.py             # Configuration (~150 LOC)
├── camera.py             # Camera capture (~300 LOC)
├── stimulus.py           # Stimulus gen + presentation (~500 LOC)
├── acquisition.py        # Orchestration (~250 LOC)
├── analysis.py           # Fourier pipeline (~500 LOC)
└── storage.py            # HDF5 save/load (~200 LOC)

Total: ~2,200 LOC (vs 14,000+ in old system)
```

## Estimated LOC Reduction

- Old backend: ~14,000 LOC
- Old frontend: ~5,000 LOC
- Total old: ~19,000 LOC

- New system: ~2,200 LOC

**Reduction: ~88%**

## Design Principles

1. **Barebones but complete** - Only essential features
2. **Scientific validity first** - Never compromise timing or data provenance
3. **Single language** - Python only
4. **Direct communication** - No IPC unless absolutely necessary
5. **Frame-based timing** - Stimulus generation determines frame count
6. **Hardware timestamps** - Microsecond precision
7. **Independent capture** - Camera and stimulus free-run
