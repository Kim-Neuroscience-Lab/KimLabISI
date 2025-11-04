# KimLabISI Documentation

Pure-Python implementation of Intrinsic Signal Imaging for retinotopic mapping.

## Quick Start

1. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

2. **Run the application**
   ```bash
   python -m isi.main
   ```

3. **Workflow**
   - Generate stimulus library
   - Connect camera
   - Configure acquisition parameters
   - Run acquisition
   - Analyze recorded session

## Documentation

- [Architecture](architecture.md) - System design and components
- [Scientific Validity](scientific-validity.md) - Timing guarantees and validation
- [Stimulus Generation](stimulus-generation.md) - How stimuli are created
- [Acquisition Flow](acquisition-flow.md) - Acquisition sequence details
- [Analysis Pipeline](analysis-pipeline.md) - Fourier analysis algorithms

## Key Features

### Frame-Based Timing
All timing is frame-based, not time-based. The number of frames in a sweep is determined by spatial parameters during stimulus generation, not hardcoded.

### Hardware Timestamps
Both camera and stimulus use hardware timestamps for microsecond precision. Post-hoc timestamp matching ensures accurate synchronization.

### Independent Threads
Camera and stimulus run completely independently with no synchronization during acquisition. This ensures:
- Zero dropped camera frames
- Absolute VSync-locked stimulus timing
- No interference between systems

### GPU Acceleration
- Stimulus generation: PyTorch GPU rendering
- Stimulus display: OpenGL hardware acceleration
- Analysis (optional): GPU-accelerated FFT

## System Requirements

- Python 3.10+
- PyQt6 (free, GPL)
- NVIDIA/AMD GPU (recommended) or CPU fallback
- Industrial camera with hardware timestamp support
- Calibrated display at known refresh rate

## Scientific Validity

This implementation preserves scientific rigor:
- ✅ Hardware timestamps (camera and stimulus)
- ✅ Post-hoc synchronization (independent capture/presentation)
- ✅ Complete data provenance in HDF5
- ✅ Validated Fourier analysis algorithms
- ✅ Frame-based timing (not time-based)

## References

- Kalatsky, V. A., & Stryker, M. P. (2003). New paradigm for optical imaging: temporally encoded maps of intrinsic signal. *Neuron*, 38(4), 529-545.
- Zhuang, J., et al. (2017). An extended retinotopic map of mouse cortex. *eLife*, 6, e18372.
- Juavinett, A. L., et al. (2017). Automated identification of mouse visual areas with intrinsic signal imaging. *Nature Protocols*, 12(1), 32-43.
