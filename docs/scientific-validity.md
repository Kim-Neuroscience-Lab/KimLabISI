# Scientific Validity

## Non-Negotiable Requirements

This system must maintain scientific rigor. The following requirements are absolute:

### 1. Hardware Timestamps

**Requirement**: Both camera and stimulus must use hardware timestamps with microsecond precision.

**Why**: Software timestamps can drift and are affected by OS scheduling. Hardware timestamps come directly from camera FPGA and GPU timers.

**Implementation**:
- Camera: Hardware timestamp from camera firmware (via OpenCV or vendor SDK)
- Stimulus: GPU timestamp counter queried after VSync

**Validation**:
- Log timestamp source in HDF5 metadata
- Verify timestamp monotonicity
- Check for gaps or irregularities

### 2. Zero Dropped Frames

**Requirement**: Camera must capture every frame without dropping any.

**Why**: Missing frames create gaps in temporal sampling that corrupt Fourier analysis.

**Implementation**:
- Ring buffer to handle processing lag
- Monitor `cv2.VideoCapture.read()` return value
- Abort acquisition immediately if frame dropped
- Log critical error

**Validation**:
- Check timestamp intervals (should be 1/FPS)
- Verify frame count matches expected

### 3. Absolute Stimulus Timing

**Requirement**: Each stimulus frame must present at exact VSync timing.

**Why**: Irregular timing corrupts the temporal frequency used in Fourier analysis.

**Implementation**:
- VSync-locked presentation (OpenGL swap interval = 1)
- Measure actual presentation time via GPU timestamp
- Verify timing within 1ms tolerance
- Abort if timing violated

**Validation**:
- Record all presentation timestamps
- Compute inter-frame intervals
- Standard deviation should be < 1ms

### 4. Independent Camera and Stimulus

**Requirement**: Camera and stimulus run completely independently with no synchronization during acquisition.

**Why**:
- Prevents camera blocking stimulus (or vice versa)
- Ensures stimulus timing is not affected by camera processing
- Matches methodology of published literature (Kalatsky 2003)

**Implementation**:
- Separate high-priority threads
- Camera free-runs continuously
- Stimulus free-runs during presentation
- Post-hoc timestamp matching ONLY

**Validation**:
- Verify no blocking calls between threads
- Check thread priorities
- Confirm independent timestamp streams

### 5. Complete Data Provenance

**Requirement**: All acquisition parameters and hardware metadata must be saved with data.

**Why**: Scientific reproducibility requires knowing exact conditions of data collection.

**Implementation**:
Save to HDF5:
- All camera parameters (resolution, exposure, gain)
- All stimulus parameters (bar width, luminance, frame counts)
- All display parameters (distance, size, measured FPS)
- Timestamp source (hardware vs software)
- Monitor metadata
- Acquisition date/time
- Software version

**Validation**:
- Load session and verify all metadata present
- Check against required fields

## Frame-Based Timing

**Principle**: Timing is frame-based, not time-based.

### Why Frame-Based?

**Time-based approach (WRONG)**:
```python
sweep_duration_sec = 10.0  # Hardcoded
num_frames = sweep_duration_sec * fps  # Derived
```

**Frame-based approach (CORRECT)**:
```python
num_frames = calculate_from_spatial_params()  # From generation
sweep_duration_sec = num_frames / fps  # Derived
```

### Rationale

1. **VSync is discrete** - Display refreshes at fixed intervals (e.g., 60 Hz = 16.67ms)
2. **Frames are atomic** - Can't present "half a frame"
3. **Spatial coverage determines frames** - Bar width + screen size + step size → frame count
4. **Time emerges from hardware** - Duration = frames / measured_fps

### Example

```python
# Stimulus generation
screen_width_deg = 90.0
bar_width_deg = 20.0
step_size_deg = 0.15

num_frames = int(screen_width_deg / step_size_deg)  # 600 frames

# Acquisition
measured_fps = 60.02  # Measured from hardware
duration = num_frames / measured_fps  # 9.997 seconds

# NOT hardcoded to 10.0 seconds!
```

## Post-Hoc Timestamp Matching

### Algorithm

For each camera frame timestamp, find nearest stimulus frame:

```python
def match_timestamps(camera_ts, stimulus_ts, stimulus_angles):
    matched_angles = []
    for cam_t in camera_ts:
        idx = np.argmin(np.abs(stimulus_ts - cam_t))
        matched_angles.append(stimulus_angles[idx])
    return matched_angles
```

### Why This Works

- Camera captures continuously at ~30 FPS
- Stimulus presents at 60 FPS
- Post-hoc matching assigns each camera frame to nearest stimulus frame
- Temporal resolution limited by camera frame rate, not matching precision

### Validation

- Maximum matching error should be < 1/(2 * camera_fps)
- For 30 FPS camera: max error < 16.7ms
- This is acceptable for retinotopic mapping (slow signals)

## Fourier Analysis Validation

**Requirement**: Analysis must match MATLAB reference implementation exactly.

**Why**: Published methodology (Kalatsky 2003, Zhuang 2017) uses specific algorithms. Deviations could invalidate results.

**Implementation**:
- Use same FFT library (scipy.fft matches MATLAB)
- Same smoothing parameters (σ = 3.0)
- Same VFS calculation (gradient-based)
- Same filtering (coherence + statistical)

**Validation**:
- Test against reference data
- Compute correlation between our results and MATLAB results
- Should achieve r > 0.99 for all maps

### Test Cases

1. Load reference session (from MATLAB processing)
2. Run our analysis pipeline
3. Compare outputs:
   - Azimuth map
   - Elevation map
   - VFS map
4. Compute pixel-wise correlation
5. Verify r > 0.99

## Timing Verification Protocol

### Before Each Acquisition

1. **Measure display FPS**
   - Present 1000 frames
   - Record GPU timestamps
   - Compute mean FPS and jitter
   - Verify < 1ms jitter

2. **Test camera capture**
   - Capture 1000 frames
   - Check for dropped frames
   - Verify hardware timestamps available
   - Check timestamp monotonicity

3. **Validate configuration**
   - All required parameters set
   - No invalid values
   - Timestamp sources confirmed

### During Acquisition

1. **Monitor camera**
   - Check every frame captured successfully
   - Abort if any frame dropped
   - Log timestamp stream

2. **Monitor stimulus**
   - Verify each frame presented within tolerance
   - Abort if timing violated
   - Log presentation timestamps

### After Acquisition

1. **Validate camera timestamps**
   - Check for gaps
   - Verify consistent intervals
   - Confirm hardware source

2. **Validate stimulus timestamps**
   - Check timing regularity
   - Verify frame count matches expected
   - Confirm GPU source

3. **Validate matching**
   - Check all camera frames matched
   - Verify matching error within bounds
   - No unmatched frames

## Risk Mitigation

### Risk: Python GIL interferes with timing

**Mitigation**: All critical paths release GIL
- OpenCV captures releases GIL
- PyTorch GPU ops release GIL
- OpenGL rendering releases GIL
- NumPy ops release GIL

**Validation**: Profile threads, verify independent execution

### Risk: Qt event loop blocks threads

**Mitigation**:
- Use separate QThreads with highest priority
- No blocking calls from threads to GUI
- Qt signals are non-blocking

**Validation**: Measure thread execution times

### Risk: VSync not reliable

**Mitigation**:
- Query actual GPU timestamps
- Verify timing on each frame
- Abort if violated

**Validation**: Test with high-speed camera, verify presentation times

### Risk: Hardware timestamps unavailable

**Mitigation**:
- Check at startup
- Warn user if software timestamps required
- Mark in metadata

**Validation**: Query camera capabilities before acquisition

## Scientific References

This implementation follows established methodology:

1. **Kalatsky & Stryker (2003)** - Fourier-based intrinsic signal imaging
   - Temporal frequency mapping
   - Post-hoc timestamp matching
   - Independent camera/stimulus

2. **Zhuang et al. (2017)** - Extended retinotopic mapping
   - VFS computation
   - Coherence filtering
   - Validation methods

3. **Juavinett et al. (2017)** - Automated area identification
   - Statistical thresholding
   - Boundary detection
   - Quality metrics

All algorithms implemented to match these references exactly.
