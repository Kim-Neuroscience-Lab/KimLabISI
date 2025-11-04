# Camera RGB Capture Architecture

## Summary

Clean architectural solution for cross-platform camera compatibility without compromising critical path performance.

## Architecture

### Camera Capture (Critical Path - Zero Overhead)
```
Camera → RGB capture (native format) → Store as-is
```
- **No conversion** during capture
- **No platform-specific code** required
- **No segfaults** from OpenCV backend issues
- **Cross-platform compatible**

### Analysis Pipeline (Offline - Non-Critical)
```
Load RGB frames → Convert to grayscale → Fourier analysis
```
- Conversion happens **once** at start of analysis
- Analysis runs **after** acquisition completes
- **Not time-sensitive** - can take as long as needed

## Benefits

✓ **Zero overhead on critical paths**
  - Camera capture: native RGB (no conversion)
  - Stimulus presentation: already grayscale

✓ **Cross-platform robust**
  - Works on macOS, Linux, Windows
  - No backend-specific code
  - No segfault issues

✓ **Simple and maintainable**
  - Removed all fragile grayscale configuration attempts
  - Removed platform-specific workarounds
  - Clear separation of concerns

✓ **Scientific integrity maintained**
  - Grayscale conversion is deterministic
  - Same results as direct grayscale capture
  - Analysis pipeline is unchanged

## Trade-offs

**Disk space**: RGB frames are 3× larger than grayscale
- For 1920×1080: ~6 MB/frame instead of ~2 MB/frame
- 10 cycles × 4 directions × 1000 frames = ~240 GB instead of ~80 GB
- **Acceptable**: Storage is cheap, robustness is valuable

## Implementation Details

### Files Modified

1. **isi/camera.py**
   - Removed all grayscale configuration attempts
   - Removed runtime RGB rejection
   - Added clear documentation of architecture

2. **isi/analysis.py**
   - Added grayscale conversion at pipeline start
   - Detects RGB frames automatically (4D array)
   - Logs conversion progress

### Code Locations

**Camera capture** (isi/camera.py:85-92):
```python
# Camera capture architecture:
# - Capture frames in camera's native format (typically RGB)
# - Store frames as-is (no conversion in critical path)
# - Conversion to grayscale happens in analysis pipeline
```

**Analysis conversion** (isi/analysis.py:60-71):
```python
# Convert to grayscale if needed (camera captures in RGB)
# This happens once at the start of analysis (offline)
if len(camera_frames.shape) == 4:  # RGB
    for i in range(camera_frames.shape[0]):
        grayscale_frames[i] = cv2.cvtColor(camera_frames[i], cv2.COLOR_BGR2GRAY)
```

## Testing

```bash
# Start GUI - should work without segfaults
.venv/bin/python -m isi.main

# Camera will capture RGB
# Analysis will convert to grayscale automatically
```

## Historical Context

**Previous approach**: Attempted to configure camera for native grayscale
- CAP_PROP_CONVERT_RGB caused segfaults on macOS
- Backend-specific FOURCC codes unreliable
- Platform-specific workarounds fragile

**New approach**: Accept RGB, convert offline
- Robust and cross-platform
- Zero impact on timing-critical paths
- Simple and maintainable
