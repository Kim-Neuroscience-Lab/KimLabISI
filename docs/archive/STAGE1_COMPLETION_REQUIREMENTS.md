# Stage 1 Completion Requirements

**Goal:** Get standalone minimal but complete scripts working
**Timeline:** TODAY
**Status:** In Progress (~70% complete)

---

## What Stage 1 Means

Stage 1 is about having **functional standalone scripts** that cover the complete experimental pipeline from stimulus generation through analysis. Each script should be:

1. **Runnable independently** via command line
2. **Self-contained** (no GUI required)
3. **Scientifically valid** (correct algorithms, proper timing)
4. **Complete** (produces usable output)

**NOT required for Stage 1:**
- GUI integration (that's Stage 3)
- Live preview during acquisition (that's Stage 2)
- Session management system (deferred to post-Stage 1)
- Publication-quality figure export (nice-to-have)

---

## Current Status Assessment

### ✅ COMPLETE

1. **Stimulus Generation** (`stimulus_generation.py`)
   - GPU-accelerated spherical projection
   - All 4 directions (LR, RL, TB, BT)
   - Saves to HDF5
   - **Status:** WORKING

2. **Stimulus Preview** (`stimulus_preview.py`)
   - VSync-locked presentation
   - Shows exact acquisition rendering
   - Direction cycling
   - **Status:** WORKING

3. **Camera Focus** (`camera_focus.py`)
   - Live preview
   - Exposure adjustment
   - Circle overlay for ROI/head ring
   - **Status:** WORKING

4. **Acquisition - Stimulus Side** (`acquisition.py`)
   - VSync presentation
   - Hardware timestamps
   - Timing analysis
   - **Status:** WORKING

### ⚠️ PARTIALLY COMPLETE

5. **Acquisition - Camera Side** (`acquisition.py`)
   - PCOCamera class exists
   - Hardware timestamp extraction coded
   - FIFO buffer mode implemented
   - **Status:** IMPLEMENTED BUT UNTESTED
   - **Blocker:** Needs hardware testing

6. **Analysis Pipeline** (`analysis.py`)
   - ✅ Timestamp interpolation
   - ✅ Phase map computation (per direction)
   - ❌ VFS (visual field sign) map generation
   - ❌ Retinotopy map combination
   - ❌ Figure rendering
   - ❌ Complete workflow integration
   - **Status:** ~40% COMPLETE

### 🔴 STRUCTURAL ISSUES

7. **Package Structure**
   - Code is in `kimlabisi/` but `pyproject.toml` expects `isi/`
   - Cannot install as proper Python package
   - **Status:** BROKEN

8. **Script Entry Points**
   - No standardized way to run scripts
   - No CLI commands defined
   - **Status:** MISSING

---

## What's Required to Complete Stage 1 TODAY

### Priority 1: Fix Package Structure (30 min)

**Why this matters:** Can't properly test or use the code if it can't be installed.

**Tasks:**
- [ ] Rename `kimlabisi/` → `isi/`
- [ ] Add `isi/__init__.py`
- [ ] Update `README.md` references
- [ ] Test `poetry install` works

### Priority 2: Complete Analysis Pipeline (2-3 hours)

**Why this matters:** This is the only missing piece for a complete workflow.

**Tasks:**
- [ ] Implement VFS map generation (visual field sign from phase gradients)
- [ ] Implement retinotopy map combination (horizontal + vertical)
- [ ] Add complete workflow function that processes all 4 directions
- [ ] Add basic figure generation (at least show the maps)
- [ ] Test with sample data (or simulated data)

### Priority 3: End-to-End Testing (1 hour)

**Why this matters:** Verify the complete pipeline actually works.

**Tasks:**
- [ ] Create test workflow script
- [ ] Generate stimulus library
- [ ] Preview stimuli
- [ ] Simulate or run acquisition (if hardware available)
- [ ] Run analysis
- [ ] Verify output makes sense

### Priority 4: Documentation (30 min)

**Why this matters:** You (and others) need to know how to use it.

**Tasks:**
- [ ] Create `docs/stage1_usage.md`
- [ ] Document how to run each script
- [ ] Document expected inputs/outputs
- [ ] Add example commands

---

## Detailed Requirements for Analysis Completion

### What analysis.py Must Do

```python
# Input: Acquisition data (HDF5 files)
# Output: Retinotopy maps + VFS maps + basic figures

def process_session(acquisition_dir: Path, output_dir: Path):
    """
    Complete analysis workflow.

    Args:
        acquisition_dir: Directory with camera_frames.h5 and stimulus_presentation.h5
        output_dir: Where to save analysis results

    Outputs:
        - phase_maps.h5 (per direction: phase, magnitude, coherence)
        - retinotopy_maps.h5 (azimuth, elevation, combined)
        - vfs_maps.h5 (visual field sign)
        - figures/*.png (basic visualization)
    """
```

### Required Analysis Components

1. **Load Acquisition Data**
   ```python
   def load_acquisition_data(acq_dir: Path) -> Dict:
       """Load camera frames and stimulus timing from HDF5."""
   ```

2. **Process Each Direction**
   ```python
   def process_direction(camera_frames, camera_ts, stimulus_ts, stimulus_angles):
       """
       Compute phase and magnitude maps for one direction.
       Returns: phase_map, magnitude_map, coherence_map
       """
   ```

3. **Combine Directions → Retinotopy**
   ```python
   def compute_retinotopy_maps(phase_maps: Dict) -> Dict:
       """
       Combine LR/RL → horizontal retinotopy
       Combine TB/BT → vertical retinotopy
       Returns: azimuth_map, elevation_map
       """
   ```

4. **Compute Visual Field Sign**
   ```python
   def compute_vfs_map(azimuth_map, elevation_map) -> np.ndarray:
       """
       Compute VFS from gradients of azimuth and elevation.
       VFS = sign(dAz/dx * dEl/dy - dAz/dy * dEl/dx)
       Returns: vfs_map (-1, 0, +1)
       """
   ```

5. **Generate Figures**
   ```python
   def generate_basic_figures(results: Dict, output_dir: Path):
       """
       Create basic visualization figures:
       - Phase/magnitude maps per direction
       - Azimuth/elevation retinotopy
       - VFS map
       - Composite overview
       """
   ```

6. **Save Results**
   ```python
   def save_results(results: Dict, output_dir: Path):
       """Save all analysis results to HDF5 and figures."""
   ```

---

## Minimal Analysis Implementation Plan

### Step 1: VFS Computation (30 min)

```python
def compute_vfs_map(azimuth_map: np.ndarray, elevation_map: np.ndarray) -> np.ndarray:
    """
    Compute visual field sign from retinotopy gradients.

    VFS indicates whether a region represents visual space in a mirror-reversed
    or non-reversed manner. Defined as sign of Jacobian determinant.

    Args:
        azimuth_map: Azimuth retinotopy [H, W] in radians
        elevation_map: Elevation retinotopy [H, W] in radians

    Returns:
        vfs_map: Visual field sign [H, W], values in {-1, 0, +1}
    """
    from scipy.ndimage import sobel

    # Compute gradients
    dAz_dx = sobel(azimuth_map, axis=1)
    dAz_dy = sobel(azimuth_map, axis=0)
    dEl_dx = sobel(elevation_map, axis=1)
    dEl_dy = sobel(elevation_map, axis=0)

    # Jacobian determinant
    jacobian = dAz_dx * dEl_dy - dAz_dy * dEl_dx

    # Sign map
    vfs = np.sign(jacobian)

    return vfs
```

### Step 2: Retinotopy Combination (30 min)

```python
def combine_phase_maps(phase_LR: np.ndarray, phase_RL: np.ndarray) -> np.ndarray:
    """
    Combine opposing sweep directions.

    Args:
        phase_LR: Phase map from left-right sweep [H, W]
        phase_RL: Phase map from right-left sweep [H, W]

    Returns:
        combined: Combined phase map [H, W]
    """
    # Average with circular statistics
    # RL is reversed, so flip it
    phase_RL_flipped = np.pi - phase_RL

    # Circular mean
    combined = np.angle(np.exp(1j * phase_LR) + np.exp(1j * phase_RL_flipped))

    return combined
```

### Step 3: Figure Generation (30 min)

```python
def generate_basic_figures(results: Dict, output_dir: Path):
    """Generate minimal visualization figures."""
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(12, 10))

    # Horizontal retinotopy
    axes[0, 0].imshow(results['azimuth'], cmap='twilight')
    axes[0, 0].set_title('Azimuth (Horizontal)')
    axes[0, 0].axis('off')

    # Vertical retinotopy
    axes[0, 1].imshow(results['elevation'], cmap='twilight')
    axes[0, 1].set_title('Elevation (Vertical)')
    axes[0, 1].axis('off')

    # VFS map
    vfs_display = axes[1, 0].imshow(results['vfs'], cmap='RdBu_r', vmin=-1, vmax=1)
    axes[1, 0].set_title('Visual Field Sign')
    axes[1, 0].axis('off')
    plt.colorbar(vfs_display, ax=axes[1, 0])

    # Magnitude (response strength)
    axes[1, 1].imshow(results['magnitude'], cmap='hot')
    axes[1, 1].set_title('Response Magnitude')
    axes[1, 1].axis('off')

    plt.tight_layout()
    plt.savefig(output_dir / 'retinotopy_overview.png', dpi=150)
    plt.close()
```

### Step 4: Complete Workflow (1 hour)

```python
def analyze_session(acquisition_dir: Path, output_dir: Path):
    """
    Complete analysis workflow for Stage 1.

    Minimal but functional implementation.
    """
    import h5py
    from pathlib import Path

    # Create output directory
    output_dir.mkdir(parents=True, exist_ok=True)

    # Load acquisition data
    camera_h5 = acquisition_dir / "camera_frames.h5"
    stimulus_h5 = acquisition_dir / "stimulus_presentation.h5"

    results = {}

    # Process each direction
    for direction in ['LR', 'RL', 'TB', 'BT']:
        print(f"Processing {direction}...")

        with h5py.File(camera_h5, 'r') as cf, h5py.File(stimulus_h5, 'r') as sf:
            camera_frames = cf[direction]['frames'][:]
            camera_ts = cf[direction]['timestamps'][:]
            stimulus_ts = sf[direction]['timestamps'][:]
            stimulus_angles = sf[direction]['angles'][:]

        phase, magnitude = process_direction(
            camera_frames, camera_ts, stimulus_ts, stimulus_angles, direction
        )

        results[direction] = {'phase': phase, 'magnitude': magnitude}

    # Combine into retinotopy maps
    azimuth = combine_phase_maps(results['LR']['phase'], results['RL']['phase'])
    elevation = combine_phase_maps(results['TB']['phase'], results['BT']['phase'])

    # Compute VFS
    vfs = compute_vfs_map(azimuth, elevation)

    # Average magnitude
    magnitude = np.mean([results[d]['magnitude'] for d in ['LR', 'RL', 'TB', 'BT']], axis=0)

    # Save results
    final_results = {
        'azimuth': azimuth,
        'elevation': elevation,
        'vfs': vfs,
        'magnitude': magnitude
    }

    # Save to HDF5
    with h5py.File(output_dir / "retinotopy_results.h5", 'w') as f:
        for key, data in final_results.items():
            f.create_dataset(key, data=data)

    # Generate figures
    generate_basic_figures(final_results, output_dir)

    print(f"Analysis complete! Results saved to {output_dir}")

    return final_results
```

---

## Testing Strategy

### Option 1: With Hardware
If camera available:
1. Run complete acquisition
2. Run analysis on real data
3. Verify maps look reasonable

### Option 2: With Simulated Data
If no hardware:
1. Create synthetic camera frames with known phase
2. Create synthetic stimulus timing
3. Run analysis
4. Verify recovered phase matches input

### Option 3: With Archived Data
If you have old MATLAB data:
1. Convert MATLAB data to new HDF5 format
2. Run analysis
3. Compare to MATLAB results (should be r > 0.99)

---

## Success Criteria for Stage 1 Completion

### Must Have
- [ ] All scripts run without errors
- [ ] Package installs via `poetry install`
- [ ] Analysis produces phase maps, retinotopy maps, VFS maps
- [ ] Basic figures are generated
- [ ] README documents how to use each script

### Nice to Have
- [ ] Example data included
- [ ] Analysis validated against MATLAB
- [ ] Performance is acceptable (<5 min for typical dataset)

### Can Defer
- Session management (documented, not implemented)
- Video export
- Publication-quality figures
- GUI

---

## Timeline for TODAY

### Morning (3-4 hours)
1. Fix package structure (30 min)
2. Implement VFS computation (30 min)
3. Implement retinotopy combination (30 min)
4. Implement figure generation (30 min)
5. Integrate into complete workflow (1 hour)
6. Test with simulated data (30 min)

### Afternoon (2-3 hours)
7. Test with real data (if available) (1 hour)
8. Debug and fix issues (1 hour)
9. Update documentation (30 min)
10. Commit and celebrate! (30 min)

### Total: 5-7 hours

---

**Let's focus on this TODAY and get Stage 1 done!**

Session management is well-documented and ready for implementation AFTER Stage 1 is solid.
