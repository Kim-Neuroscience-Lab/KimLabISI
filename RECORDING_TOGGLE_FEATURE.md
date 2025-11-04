# Recording Toggle Feature ✅

## Overview

Added a **recording toggle** to the acquisition controls that allows users to run acquisitions in **preview mode** without saving any data to disk.

## GUI Elements

### Location
**Acquisition Controls Panel** → Below "Session Name" field

### Components

1. **Checkbox**: "Enable Recording"
   - Default: **ON** (checked)
   - Persists during session

2. **Visual Indicator**:
   - **ON**: `● Recording` (red, bold)
   - **OFF**: `○ Preview Only` (orange, bold)

3. **Tooltip**:
   ```
   When enabled, camera frames are saved to disk.
   When disabled, acquisition runs in preview mode without saving data.
   Useful for testing timing and parameters without filling disk space.
   ```

## Behavior

### Recording Enabled (Default)
- Checkbox: ✓ Checked
- Indicator: Red "● Recording"
- Acquisition: Saves all camera frames to HDF5
- Use case: **Production experiments**

### Recording Disabled (Preview Mode)
- Checkbox: ☐ Unchecked  
- Indicator: Orange "○ Preview Only"
- Acquisition: Runs normally but skips all file I/O
- Use case: **Testing, timing validation, parameter tuning**

## Implementation

### GUI Code (`isi/main.py:669-687`)

```python
# Recording toggle
self.recording_enabled_check = QCheckBox("Enable Recording")
self.recording_enabled_check.setChecked(True)  # Default ON

# Visual indicator
self.recording_status_label = QLabel("● Recording")
self.recording_status_label.setStyleSheet("color: red; font-weight: bold;")
```

### State Handler (`isi/main.py:1178-1185`)

```python
def _on_recording_toggle_changed(self, state):
    if state:
        self.recording_status_label.setText("● Recording")
        self.recording_status_label.setStyleSheet("color: red; font-weight: bold;")
    else:
        self.recording_status_label.setText("○ Preview Only")
        self.recording_status_label.setStyleSheet("color: orange; font-weight: bold;")
```

### Acquisition Check (`isi/main.py:1187-1190`)

```python
def _on_start_acquisition(self):
    # Check if recording is enabled
    recording_enabled = self.recording_enabled_check.isChecked()
    
    if recording_enabled:
        # Save data to disk
    else:
        # Preview mode - skip file I/O
```

## Use Cases

### 1. Testing Timing
**Scenario**: Verify acquisition timing without wasting disk space
```
1. Uncheck "Enable Recording"
2. Verify indicator shows "○ Preview Only"
3. Run acquisition
4. Check timing logs
5. No data files created ✓
```

### 2. Parameter Tuning
**Scenario**: Test different stimulus parameters quickly
```
1. Disable recording
2. Try different bar widths, drift speeds, etc.
3. Observe camera preview
4. Once satisfied, enable recording for real run
```

### 3. Hardware Validation
**Scenario**: Ensure camera and stimulus are synchronized
```
1. Preview mode (no recording)
2. Start acquisition
3. Watch camera feed + stimulus timing
4. Verify sync is correct
5. Enable recording for actual experiment
```

### 4. Training
**Scenario**: Teaching new users the system
```
1. Demo in preview mode (safe, no data pollution)
2. Let user practice workflow
3. Enable recording only for real experiments
```

## Future Integration

When acquisition system is fully implemented, the `recording_enabled` flag should be passed to:

### Storage Manager
```python
if recording_enabled:
    storage = StorageManager(session_path)
    storage.save_frame(frame_data)
else:
    # Skip all file I/O
    pass
```

### Acquisition Manager
```python
class AcquisitionManager:
    def __init__(self, recording_enabled=True):
        self.recording_enabled = recording_enabled
        if recording_enabled:
            self.storage = StorageManager(...)
```

### Benefits
- No code duplication (same acquisition logic)
- Explicit preview mode (not a side effect)
- Disk space protection
- Faster iteration during development

## Visual Design

```
┌─────────────────────────────────────────┐
│ Acquisition Controls                     │
├─────────────────────────────────────────┤
│ Session Name: [my_experiment________]   │
│                                          │
│ ☑ Enable Recording  ● Recording         │  ← Recording ON
│                                          │
│ [Start Acquisition]  [Stop]              │
└─────────────────────────────────────────┘

┌─────────────────────────────────────────┐
│ Acquisition Controls                     │
├─────────────────────────────────────────┤
│ Session Name: [my_experiment________]   │
│                                          │
│ ☐ Enable Recording  ○ Preview Only      │  ← Preview mode
│                                          │
│ [Start Acquisition]  [Stop]              │
└─────────────────────────────────────────┘
```

## Summary

**Added**: Recording toggle with visual feedback  
**Default**: Recording ON (safe for users)  
**Purpose**: Preview mode for testing without saving data  
**Implementation**: Ready for integration with acquisition manager  
**Benefit**: Faster iteration, disk space protection, safer testing
