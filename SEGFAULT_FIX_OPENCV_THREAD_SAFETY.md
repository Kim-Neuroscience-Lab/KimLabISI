# Segfault Fix: OpenCV Thread Safety Issue

## Problem
Application was segfaulting at "Phase 1/81: baseline_initial" during acquisition startup.

## Root Cause
**OpenCV thread-safety issue** on macOS with AVFoundation backend.

Two threads were calling OpenCV functions concurrently:
1. **Camera thread**: Calling `cap.read()` to capture frames
2. **GUI thread**: Calling `cv2.cvtColor()` to convert RGB→grayscale for preview display

OpenCV's AVFoundation backend on macOS is not thread-safe for concurrent operations from multiple threads, causing a segmentation fault.

## Investigation Process

### Tests That Worked
1. **Basic camera test** (without Qt): ✅ Worked fine
2. **Camera with Qt threading**: ✅ Worked fine
3. **Camera with blocking sleep** (simulating acquisition): ✅ Worked fine
4. **Acquisition test without GUI**: ✅ Worked fine (passed all phases)

### Key Difference
The GUI application was the only scenario that crashed. The difference: **camera preview updates during acquisition**.

In the GUI:
- Camera thread continuously captures frames and emits signals
- GUI thread receives signals and calls `cv2.cvtColor()` for preview
- This concurrent OpenCV usage from multiple threads causes segfault on macOS

## Solution

**Disable camera preview during acquisition** to prevent concurrent OpenCV calls.

### Code Changes

**File**: `isi/main.py`
**Location**: `_on_camera_frame()` method (line 1155-1157)

Added check to skip preview updates during acquisition:
```python
# Don't update preview during acquisition to avoid thread-safety issues with OpenCV
if self.acquisition is not None and self.acquisition.is_running:
    return
```

### Additional Debug Logging

Also added detailed logging to help diagnose future issues:

**File**: `isi/stimulus.py`
- Added logging in `present_background()` to trace execution

**File**: `isi/acquisition.py`
- Added logging in `_execute_baseline()` to trace execution

## Why This Fixes It

1. During acquisition, camera preview is disabled
2. Only the camera thread calls OpenCV functions (`cap.read()`)
3. No concurrent OpenCV calls = no thread-safety issues
4. No segfault

## Trade-offs

- **Camera preview is frozen during acquisition** (shows last frame before acquisition started)
- **No functional impact**: Preview is only for visual feedback, not required for acquisition
- **Performance benefit**: Eliminates unnecessary cv2.cvtColor() calls during acquisition

## Testing

The user should test:
1. Start GUI
2. Connect camera (preview should work)
3. Generate stimulus
4. Start acquisition in PREVIEW mode
5. Should now complete without segfault

Expected behavior:
- Camera preview freezes at start of acquisition
- Acquisition runs to completion
- Camera preview resumes after acquisition completes

## Technical Background

### OpenCV Thread Safety
- OpenCV's VideoCapture is generally **not thread-safe** for concurrent operations
- Reading from camera (`cap.read()`) and using cv2 functions (`cv2.cvtColor()`) from different threads can cause crashes
- This is especially problematic on macOS with AVFoundation backend

### Qt Signal/Slot Threading
- Qt signals emitted from one thread are received in the receiver object's thread
- Camera thread emits `frame_ready` signal
- Main GUI receives signal in main thread
- Signal handler calls `cv2.cvtColor()` in main thread
- Meanwhile, camera thread is calling `cap.read()`
- **Concurrent OpenCV usage → segfault**

## Future Improvements

If preview during acquisition is needed:
1. Copy frame data to separate buffer before emission
2. Use thread-safe image conversion library instead of OpenCV
3. Use Qt's image format conversion instead of cv2.cvtColor()
4. Process preview in camera thread before emitting signal

For now, disabling preview during acquisition is the simplest and safest solution.
