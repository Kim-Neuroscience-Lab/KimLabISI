# Archive: Original Electron + Python Implementation

This directory contains the original KimLabISI system implementation, preserved for reference and historical purposes.

## Contents

### `apps_electron_python/`

The original dual-process architecture:
- **Backend**: Python 3.10 application (~14,000 LOC)
  - Modular architecture with acquisition, stimulus, camera, analysis managers
  - ZeroMQ IPC for frontend/backend communication
  - Custom shared memory implementation
  - PyTorch GPU-accelerated stimulus generation
  - Scientific analysis pipeline validated against MATLAB reference

- **Desktop**: Electron + React + TypeScript frontend (~777MB with node_modules)
  - Three-viewport interface (stimulus, acquisition, analysis)
  - Real-time camera preview and data visualization
  - Chart.js for plotting
  - ZeroMQ client for backend communication

### `docs_original/`

Comprehensive documentation including:
- Architecture Decision Records (ADRs)
- Component documentation
- Audit history and issue tracking
- Scientific validation notes
- Getting started guides

## Why Archived

The system was refactored to a barebones pure-Python implementation to:
1. Reduce complexity (eliminate Electron/TypeScript/Node.js)
2. Remove IPC layer (no need for separate processes)
3. Simplify deployment (single language, no build step)
4. Maintain scientific validity (same algorithms, hardware timestamps)

## Scientific Validity

The original implementation:
- ✅ Used hardware timestamps for camera and stimulus synchronization
- ✅ Achieved perfect correlation (1.0) with MATLAB reference implementation
- ✅ Implemented post-hoc timestamp matching for independent camera/stimulus
- ✅ Recorded full data provenance in HDF5 format

**All scientific algorithms have been preserved in the new implementation.**

## Git History

All development history is preserved in the git repository. Use `git log` to view the full evolution of the codebase.

## Date Archived

October 29, 2025

## References

- Kalatsky, V. A., & Stryker, M. P. (2003). New paradigm for optical imaging: temporally encoded maps of intrinsic signal. Neuron, 38(4), 529-545.
- Zhuang, J., et al. (2017). An extended retinotopic map of mouse cortex. eLife, 6, e18372.
- Juavinett, A. L., et al. (2017). Automated identification of mouse visual areas with intrinsic signal imaging. Nature Protocols, 12(1), 32-43.
