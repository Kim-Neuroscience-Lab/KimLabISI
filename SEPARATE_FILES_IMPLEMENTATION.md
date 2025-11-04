# Separate Files Implementation - Stimulus Library Storage

## Summary

The stimulus library now saves each direction (LR and TB) as **separate compressed files**, allowing flexible composition during acquisition. This enables multi-cycle experiments where each cycle consists of [LR, RL, TB, BT] sweeps derived from a single stored copy of LR and TB.

## Changes Made

### 1. Updated `StimulusLibrary.save()` (`isi/stimulus.py:68-98`)

**New Behavior:**
- Takes a base path (without extension)
- Creates TWO separate files:
  - `{base_path}_LR.npz` - Contains LR sweep frames
  - `{base_path}_TB.npz` - Contains TB sweep frames
- Returns tuple of paths to both created files
- Uses `np.savez_compressed()` for efficient storage

**Example:**
```python
library.save(Path("stimulus_library"))
# Creates:
#   - stimulus_library_LR.npz
#   - stimulus_library_TB.npz
```

### 2. Updated `StimulusLibrary.load()` (`isi/stimulus.py:100-143`)

**New Behavior:**
- Takes a base path OR a path to either direction file
- Automatically strips `_LR` or `_TB` suffix if present
- Loads both direction files
- Returns complete `StimulusLibrary` object

**Example:**
```python
# All of these work:
library = StimulusLibrary.load(Path("stimulus_library"))
library = StimulusLibrary.load(Path("stimulus_library_LR.npz"))
library = StimulusLibrary.load(Path("stimulus_library_TB.npz"))
```

### 3. Updated GUI Save (`isi/main.py:865-895`)

**Changes:**
- File dialog asks for base name (no extension required)
- Dialog title clarifies it's a base name
- Success message shows both files created with their locations
- Error handling with full stack traces

### 4. Updated GUI Load (`isi/main.py:897-949`)

**Changes:**
- File dialog filters for `*_LR.npz` and `*_TB.npz` files
- Dialog title clarifies user can select either file
- Automatically extracts base path from selected file
- Loads both directions from base path
- Error handling with full stack traces

## Why Separate Files?

### 1. Flexible Acquisition Design
During acquisition, you can compose multiple cycles:
```python
# 10 cycles of 4 directions each = 40 total sweeps
for cycle in range(10):
    present(library.get_direction_frames("LR"))   # Original
    present(library.get_direction_frames("RL"))   # Time-reversed LR
    present(library.get_direction_frames("TB"))   # Original
    present(library.get_direction_frames("BT"))   # Time-reversed TB
```

### 2. Storage Efficiency
- Only ONE copy of LR and ONE copy of TB stored
- RL and BT are derived at runtime by reversing
- No redundant storage of reversed sequences

### 3. Independent Direction Management
- Can regenerate just LR or TB without affecting the other
- Can mix and match different stimulus sets
- Easier to version control individual directions

### 4. Memory Efficiency During Loading
- Can load just one direction if needed for preview/testing
- Full library still loads both for complete acquisition

## File Structure

### Before (Single File)
```
stimulus_library.npz
  ├─ LR: (1600, 1117, 1728, 3)
  └─ TB: (919, 1117, 1728, 3)
```

### After (Separate Files)
```
stimulus_library_LR.npz
  └─ frames: (1600, 1117, 1728, 3)

stimulus_library_TB.npz
  └─ frames: (919, 1117, 1728, 3)
```

## Acquisition Sequence Example

For a typical retinotopy experiment with 10 cycles:

**Storage (one-time):**
- Generate LR sweep → Save to `stimulus_LR.npz`
- Generate TB sweep → Save to `stimulus_TB.npz`

**Acquisition (runtime):**
```python
library = StimulusLibrary.load("stimulus")  # Loads both files

for cycle in range(config.acquisition.num_cycles):  # e.g., 10 cycles
    for direction in config.acquisition.directions:  # ["LR", "RL", "TB", "BT"]
        # Baseline period (black screen)
        present_black(baseline_duration_sec)

        # Sweep
        frames = library.get_direction_frames(direction)
        present_frames(frames)

        # Interval period (black screen)
        present_black(interval_duration_sec)
```

**Total sweeps presented:** 10 cycles × 4 directions = 40 sweeps
**Total files stored:** 2 files (LR and TB)

## Testing

Run `test_separate_files.py` to verify:
```bash
python3 test_separate_files.py
```

**Tests verify:**
- ✅ Saves create two separate files
- ✅ Files are properly compressed
- ✅ Loading from base path works
- ✅ Loading from either direction file works
- ✅ Data integrity preserved (no data loss)
- ✅ RL and BT correctly derived from reversals
- ✅ File size is reasonable (compressed)

## File Naming Convention

**Pattern:** `{base_name}_{direction}.npz`

**Examples:**
- `retinotopy_stimulus_LR.npz` / `retinotopy_stimulus_TB.npz`
- `mouse_R43_stimulus_LR.npz` / `mouse_R43_stimulus_TB.npz`
- `20250130_session_LR.npz` / `20250130_session_TB.npz`

**Benefits:**
- Clear direction identification
- Easy to glob for specific directions: `*_LR.npz`
- Alphabetically sorted by direction
- Base name preserved for easy matching

## Backward Compatibility

**Old single-file format NOT supported.**

If you have existing `.npz` files with both LR and TB in a single file:
1. Load the old file manually
2. Save using the new method to convert to separate files
3. Delete the old single file

**Migration script example:**
```python
# Load old format
old_data = np.load("old_stimulus.npz")
library = StimulusLibrary(LR=old_data['LR'], TB=old_data['TB'])

# Save in new format
library.save(Path("new_stimulus"))  # Creates _LR.npz and _TB.npz
```

## Future Enhancements

Possible future improvements:
1. **Metadata file:** Store generation parameters alongside frames
2. **Compression options:** Allow user to select compression level
3. **Lazy loading:** Load only needed direction on demand
4. **Direction mixing:** Mix LR from one set with TB from another
5. **Partial regeneration:** Regenerate just one direction if parameters change
