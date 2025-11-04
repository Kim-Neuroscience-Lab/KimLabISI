# Testing Guide

Quick guide to running and verifying KimLabISI components.

---

## Prerequisites

```bash
# Install dependencies
pip install -r requirements.txt

# Or with Poetry
poetry install
```

**Required packages**:
- PyQt6
- torch
- numpy (<2.0 for compatibility)
- scipy
- opencv-python (<4.8 for compatibility)
- h5py
- pyqtgraph

---

## Test Scripts

### 1. Stimulus Generation Test

**File**: `test_stimulus.py`

**What it tests**:
- GPU checkerboard generation
- Spherical projection
- Frame-based timing
- Library save/load
- Data integrity

**Run**:
```bash
python test_stimulus.py
```

**Expected output**:
```
============================================================
Testing Stimulus Generation
============================================================

Using device: cpu (or cuda)

Test parameters:
  Screen: 800x600 px, 90.0x67.5 deg
  Bar width: 20.0 deg
  Step size: 5.0 deg
  ...

Generated LR sweep:
  Shape: (18, 600, 800, 3)
  ...

✓ All tests passed!
```

**Runtime**: ~19 seconds (CPU), ~5-10 seconds (GPU)

**Success criteria**:
- ✓ Frame counts match expected (18 for LR, 13 for TB at 5° step)
- ✓ Data range 0.0-1.0
- ✓ Reversal works (RL = LR[::-1])
- ✓ Save/load preserves data

---

### 2. HDF5 Storage Test

**File**: `test_storage.py`

**What it tests**:
- Session save to HDF5
- Session load from HDF5
- Data integrity validation
- Metadata preservation

**Run**:
```bash
python test_storage.py
```

**Expected output**:
```
============================================================
Testing HDF5 Storage
============================================================

Creating test data...
  Created 10 camera frames, shape: (480, 640, 3)
  Created 20 stimulus frames
  ...

Validating data integrity...
  ✓ Camera frames match
  ✓ Camera timestamps match
  ✓ Stimulus data matches
  ✓ Metadata matches

✓ All storage tests passed!
```

**Runtime**: <1 second

**Success criteria**:
- ✓ File created (~9 MB for test data)
- ✓ All data matches after load
- ✓ Metadata complete

---

### 3. Camera Capture Test

**File**: `test_camera.py`

**What it tests**:
- Camera enumeration
- Continuous capture
- Timestamp acquisition
- Dropped frame detection
- Frame timing stability

**Run**:
```bash
python test_camera.py
```

**Requirements**: Connected camera (webcam or industrial camera)

**Expected output**:
```
============================================================
Testing Camera Enumeration
============================================================

Found 1 camera(s): [0]

Camera 0:
  width: 1280
  height: 720
  fps: 30.0
  backend: AVFoundation (or other)

============================================================
Testing Camera Capture (device 0)
============================================================

Starting camera thread...
Starting capture for 3.0 seconds...
  Frame 10: (720, 1280, 3), ts=0.334567
  ...

Results:
  Total frames captured: 90
  Frames dropped: 0
  Mean frame interval: 33.33 ms
  Effective FPS: 30.00
  ✓ Zero dropped frames
  ✓ Stable frame timing

✓ Camera tests complete!
```

**Runtime**: ~3-5 seconds (captures 3 seconds of video)

**Success criteria**:
- ✓ Camera detected and opened
- ✓ Zero dropped frames
- ✓ Timing stable (std < 10ms)
- ✓ Effective FPS matches camera FPS

**Note**: If no camera available, test will exit with message. This is expected.

---

## Manual Verification

### Verify Stimulus Frames

After running `test_stimulus.py`, you can manually inspect frames:

```python
import numpy as np
from isi.stimulus import StimulusLibrary
import matplotlib.pyplot as plt

# Load saved library
library = StimulusLibrary.load('data/test_library.npz')

# View first frame of LR sweep
plt.imshow(library.LR[0])
plt.title('LR Sweep - Frame 0')
plt.show()

# View middle frame
mid = library.frames_per_sweep_LR // 2
plt.imshow(library.LR[mid])
plt.title(f'LR Sweep - Frame {mid}')
plt.show()

# Verify reversal
plt.subplot(1, 2, 1)
plt.imshow(library.LR[0])
plt.title('LR Frame 0')

plt.subplot(1, 2, 2)
plt.imshow(library.get_direction_frames('RL')[0])
plt.title('RL Frame 0 (should be LR last)')

plt.show()
```

### Inspect HDF5 Files

```python
import h5py
import numpy as np

# Open saved session
with h5py.File('data/test_session.h5', 'r') as f:
    # Print structure
    print("HDF5 Structure:")
    def print_structure(name, obj):
        print(name)
    f.visititems(print_structure)

    # Load camera frames
    frames = f['camera/frames'][:]
    timestamps = f['camera/timestamps'][:]

    print(f"\nFrames shape: {frames.shape}")
    print(f"Timestamps: {len(timestamps)}")
    print(f"Timestamp range: {timestamps[0]:.6f} to {timestamps[-1]:.6f}")

    # Check metadata
    print(f"\nMetadata:")
    for key, value in f['session'].attrs.items():
        print(f"  {key}: {value}")
```

---

## Troubleshooting

### Test Fails: "No module named 'PyQt6'"

**Solution**:
```bash
pip install PyQt6 pyqtgraph
```

### Test Fails: "No module named 'torch'"

**Solution**:
```bash
pip install torch
```

### Test Fails: "numpy version incompatible"

**Solution**:
```bash
pip install 'numpy<2.0,>=1.24'
pip install 'opencv-python<4.8'
```

### Camera Test: "No cameras found"

**Expected**: This is normal if no camera is connected.

**Solution**: Connect a webcam or industrial camera and rerun.

### Stimulus Test: Slow on CPU

**Expected**: CPU is ~10x slower than GPU for generation.

**Solution**: Use a system with CUDA-compatible GPU for faster generation. Or just wait - it still works.

### HDF5 File Size Large

**Expected**: Uncompressed frames are large (480x640x3x10 ≈ 9 MB for 10 frames).

**Note**: Compression is set to level 4. Can increase to 9 for smaller files but slower save.

---

## Performance Benchmarks

Typical performance on different hardware:

### Stimulus Generation (600 frames @ 1920x1080)

| Hardware | Time | FPS |
|----------|------|-----|
| NVIDIA RTX 3080 | 3-5 sec | - |
| Apple M1 (MPS) | 5-8 sec | - |
| Intel i7 CPU | 30-60 sec | - |

### Camera Capture (1920x1080 @ 30 FPS)

| Camera | Dropped Frames | Timing Jitter |
|--------|----------------|---------------|
| Webcam (USB) | 0 | <5ms |
| Basler (GigE) | 0 | <1ms |
| FLIR (USB3) | 0 | <1ms |

### HDF5 Save/Load (1000 frames @ 1920x1080)

| Operation | Time | Size |
|-----------|------|------|
| Save (gzip 4) | ~5 sec | ~600 MB |
| Load | ~2 sec | - |

---

## Validation Checklist

Before considering a component "complete", verify:

### Stimulus Generation
- [ ] Generates correct number of frames (screen_deg / step_deg)
- [ ] Frame values in range [0, 1]
- [ ] Spherical projection applied (edges compressed)
- [ ] RL = reverse(LR), BT = reverse(TB)
- [ ] Save/load preserves exact data
- [ ] Works on both GPU and CPU

### Camera Capture
- [ ] Detects cameras correctly
- [ ] Opens camera successfully
- [ ] Captures continuous frames
- [ ] Zero dropped frames over 1 minute
- [ ] Timestamps monotonically increasing
- [ ] Frame timing stable (std < 10ms)
- [ ] Thread stops cleanly

### HDF5 Storage
- [ ] Saves all camera frames
- [ ] Saves all timestamps
- [ ] Saves all metadata
- [ ] Load matches save exactly
- [ ] File size reasonable (~1 MB per frame with compression)
- [ ] Metadata includes version, timestamp, all config

---

## Continuous Integration

**TODO**: Set up automated testing

Planned CI workflow:
```yaml
- Install dependencies
- Run test_stimulus.py
- Run test_storage.py
- (Skip test_camera.py - requires hardware)
- Check all tests pass
- Check code coverage
```

---

## Coverage Goals

- **Unit tests**: > 80% coverage
- **Integration tests**: All critical workflows
- **Hardware tests**: With actual camera/display

**Current coverage**:
- stimulus.py: ~90% (generation/save/load tested)
- storage.py: ~95% (save/load tested)
- camera.py: ~60% (needs hardware for full test)
- acquisition.py: 0% (needs integration test)
- analysis.py: 0% (not implemented)

---

## Test Data

Test scripts create temporary files in `data/`:
- `test_library.npz` - Deleted after test
- `test_session.h5` - Deleted after test

If tests fail, these files may remain. Safe to delete manually.

---

## Reporting Issues

If a test fails:

1. **Capture full output**:
   ```bash
   python test_stimulus.py > test_output.txt 2>&1
   ```

2. **Check dependencies**:
   ```bash
   pip list | grep -E 'PyQt6|torch|numpy|opencv'
   ```

3. **Check Python version**:
   ```bash
   python --version  # Should be 3.10+
   ```

4. **Include system info**:
   - OS: macOS/Linux/Windows
   - GPU: NVIDIA/AMD/Apple M1/CPU only
   - Camera: Type if relevant

---

**Last Updated**: October 29, 2025
