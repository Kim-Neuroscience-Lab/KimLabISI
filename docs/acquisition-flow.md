# Acquisition Flow

## Overview

The acquisition sequence coordinates camera capture and stimulus presentation while maintaining their complete independence.

**Key Principle**: Camera and stimulus run independently. No synchronization during acquisition.

## Sequence Structure

```
┌─────────────────────────────────────────┐
│  INITIAL BASELINE                       │
│  Duration: N frames (e.g., 1800)        │
│  Camera: Capturing                      │
│  Stimulus: Gray background              │
└─────────────────────────────────────────┘
              ↓
┌─────────────────────────────────────────┐
│  FOR EACH DIRECTION (LR, RL, TB, BT)    │
│    FOR EACH CYCLE (1 to num_cycles)    │
│                                         │
│    ┌───────────────────────────────┐   │
│    │  SWEEP                        │   │
│    │  Duration: M frames (e.g 600) │   │
│    │  Camera: Capturing            │   │
│    │  Stimulus: Checkerboard sweep │   │
│    └───────────────────────────────┘   │
│              ↓                          │
│    ┌───────────────────────────────┐   │
│    │  BETWEEN SWEEPS               │   │
│    │  Duration: K frames (e.g 300) │   │
│    │  Camera: Capturing            │   │
│    │  Stimulus: Gray background    │   │
│    └───────────────────────────────┘   │
│                                         │
└─────────────────────────────────────────┘
              ↓
┌─────────────────────────────────────────┐
│  FINAL BASELINE                         │
│  Duration: N frames (e.g., 1800)        │
│  Camera: Capturing                      │
│  Stimulus: Gray background              │
└─────────────────────────────────────────┘
```

## Phase Breakdown

### Phase 1: Initial Baseline

**Purpose**: Establish baseline brain activity before stimulation

**Parameters**:
- Duration: `frames_baseline_initial` (e.g., 1800 frames)
- At 60 FPS: 30 seconds

**Camera**: Capturing continuously
**Stimulus**: Uniform gray at `background_luminance`

### Phase 2-5: Directional Sweeps

For each direction (LR, RL, TB, BT) and each cycle:

#### Sweep Sub-Phase

**Purpose**: Present moving checkerboard stimulus

**Parameters**:
- Duration: Determined by generated stimulus frame count
  - LR/RL: `library.frames_per_sweep_LR` frames
  - TB/BT: `library.frames_per_sweep_TB` frames
- Direction-specific

**Camera**: Capturing continuously
**Stimulus**: Presenting checkerboard frames in sequence

#### Between Sub-Phase

**Purpose**: Allow brain activity to return to baseline

**Parameters**:
- Duration: `frames_between_sweeps` (e.g., 300 frames)
- At 60 FPS: 5 seconds

**Camera**: Capturing continuously
**Stimulus**: Uniform gray at `background_luminance`

### Phase 6: Final Baseline

**Purpose**: Establish baseline after all stimulation

**Parameters**:
- Duration: `frames_baseline_final` (e.g., 1800 frames)
- At 60 FPS: 30 seconds

**Camera**: Capturing continuously
**Stimulus**: Uniform gray at `background_luminance`

## Example Timeline

For typical parameters:
- 3 cycles
- 4 directions
- 600 frames per sweep (10 sec @ 60 FPS)
- 300 frames between (5 sec @ 60 FPS)
- 1800 frames baseline (30 sec @ 60 FPS)

**Total frames**:
- Initial baseline: 1800
- Sweeps: 4 directions × 3 cycles × 600 = 7200
- Between: 4 directions × 3 cycles × 300 = 3600
- Final baseline: 1800
- **Total stimulus frames: 14,400 (240 seconds = 4 minutes)**

**Camera frames** (at 30 FPS):
- 240 seconds × 30 FPS = **7,200 frames**

## Thread Coordination

### Camera Thread

Runs continuously throughout entire acquisition:

```python
# Before acquisition
camera_thread.start_capture()

# During acquisition
# (camera just keeps capturing in background)

# After acquisition
camera_thread.stop_capture()
frames = camera_thread.get_all_frames()
```

**No knowledge of stimulus phases**. Just captures continuously.

### Stimulus Thread

Executes each phase in sequence:

```python
# Initial baseline
present_background(frames=1800)

# Sweeps
for direction in ["LR", "RL", "TB", "BT"]:
    for cycle in range(3):
        # Sweep
        present_sweep(direction, frames=600)

        # Between
        present_background(frames=300)

# Final baseline
present_background(frames=1800)
```

**No knowledge of camera**. Just presents frames according to sequence.

### Orchestration

The `Acquisition` class coordinates both:

```python
class Acquisition:
    def run(self):
        # Start camera
        self.camera_thread.start_capture()

        # Execute stimulus sequence
        for phase in self.phases:
            if phase.type == "baseline":
                self.stimulus_thread.present_background(phase.num_frames)
            elif phase.type == "sweep":
                self.stimulus_thread.present_sweep(
                    phase.direction,
                    phase.num_frames
                )

        # Stop camera
        self.camera_thread.stop_capture()

        # Collect results
        return self.get_results()
```

## Data Collection

### During Acquisition

**Camera collects**:
- Frame arrays (numpy)
- Hardware timestamps for each frame
- Frame numbers

**Stimulus collects**:
- Presentation timestamps for each frame
- Visual angles for each frame
- Frame indices

### After Acquisition

Both timestamp streams are saved to HDF5:

```python
{
    'camera_frames': ndarray(N_camera, H, W),
    'camera_timestamps': ndarray(N_camera,),
    'stimulus_timestamps': ndarray(N_stimulus,),
    'stimulus_angles': ndarray(N_stimulus,),
    'config': {...},
    'metadata': {...}
}
```

## Timing Guarantees

### Camera Timing

**Requirement**: Capture every frame without dropping

**Verification**:
```python
# Check return value every frame
ret, frame = cap.read()
if not ret:
    logging.critical("FRAME DROPPED")
    abort_acquisition()
```

**Post-acquisition validation**:
```python
# Check timestamp intervals
intervals = np.diff(camera_timestamps)
expected_interval = 1.0 / camera_fps

if np.any(intervals > expected_interval * 1.5):
    raise ValueError("Irregular camera capture")
```

### Stimulus Timing

**Requirement**: Present each frame at exact VSync timing

**Verification**:
```python
# Measure presentation time
gpu_timestamp = get_vsnc_timestamp()
expected_time = start_time + (frame_index / fps)
error = abs(gpu_timestamp - expected_time)

if error > 0.001:  # 1ms tolerance
    logging.critical(f"TIMING VIOLATION: {error*1000:.2f}ms")
    abort_acquisition()
```

**Post-acquisition validation**:
```python
# Check presentation regularity
intervals = np.diff(stimulus_timestamps)
std = np.std(intervals)

if std > 0.001:  # 1ms std
    raise ValueError("Irregular stimulus timing")
```

## Error Handling

### Critical Errors (Abort Acquisition)

1. **Camera frame dropped**
   - Detected: `cv2.VideoCapture.read()` returns `False`
   - Action: Stop acquisition, log error, save partial data

2. **Stimulus timing violated**
   - Detected: Frame presented > 1ms late
   - Action: Stop acquisition, log error, save partial data

3. **Camera disconnected**
   - Detected: OpenCV error
   - Action: Stop acquisition, alert user

### Recoverable Warnings

1. **Slow GUI update**
   - Detected: Preview frame rate low
   - Action: Log warning, continue (doesn't affect acquisition)

2. **Disk space low**
   - Detected: Check before saving
   - Action: Warn user, ask to free space or change location

## Progress Reporting

During acquisition, report:

```python
progress = {
    'current_phase': "LR_sweep_2",
    'phase_number': 5,
    'total_phases': 18,
    'frames_in_phase': 234,
    'total_frames_in_phase': 600,
    'camera_frames_captured': 1543,
    'elapsed_time': 51.2,
    'estimated_remaining': 189.3
}
```

Update GUI via Qt signals (non-blocking).

## Saving Results

After acquisition completes:

1. **Validate data**
   - Check camera frame count
   - Check stimulus frame count
   - Verify timestamp integrity

2. **Save to HDF5**
   - Camera frames (compressed)
   - All timestamps
   - All configuration
   - All metadata

3. **Confirm to user**
   - Show saved file path
   - Show data summary
   - Enable analysis

## Workflow

### Before Acquisition

1. Generate stimulus library
2. Connect camera
3. Configure parameters:
   - Number of cycles
   - Baseline duration
   - Between duration
4. Validate:
   - Stimulus library loaded
   - Camera connected
   - Disk space available
   - All parameters set

### During Acquisition

1. Start camera capture
2. Execute stimulus sequence
3. Monitor for errors
4. Update progress display
5. Do NOT interrupt unless critical error

### After Acquisition

1. Stop camera capture
2. Validate timestamps
3. Save to HDF5
4. Show summary
5. Ready for analysis

## Typical Acquisition Duration

| Cycles | Directions | Approx Duration |
|--------|-----------|----------------|
| 1      | 4         | ~2 minutes     |
| 3      | 4         | ~4 minutes     |
| 5      | 4         | ~6 minutes     |

Add baselines: +60 seconds

## Technical Notes

### Why Baselines?

- Establish noise floor
- Identify spontaneous activity
- Improve SNR in analysis
- Standard methodology

### Why Between Phases?

- Allow hemodynamic response to decay
- Prevent adaptation
- Improve trial independence
- Better Fourier analysis

### Frame Count vs Time

Remember: Frame counts are primary, times are derived:

```python
# User configures frames
config.frames_baseline_initial = 1800
config.frames_between_sweeps = 300

# Times are calculated
baseline_duration = 1800 / measured_fps  # ~30 sec
between_duration = 300 / measured_fps    # ~5 sec
```

### Aborting Acquisition

If acquisition must be aborted:
1. Stop camera and stimulus immediately
2. Collect all frames/timestamps captured so far
3. Save partial data (may still be useful)
4. Log reason for abort
5. Allow user to review partial data
