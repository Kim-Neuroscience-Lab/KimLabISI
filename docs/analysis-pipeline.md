# Analysis Pipeline

## Overview

Fourier-based analysis pipeline following Kalatsky & Stryker (2003) methodology for retinotopic mapping.

**Critical**: Algorithms must match MATLAB reference implementation exactly for scientific validity.

## Pipeline Steps

```
1. Load Session Data
   ↓
2. Match Timestamps (Camera ↔ Stimulus)
   ↓
3. Fourier Analysis (Per Direction)
   ↓
4. Bidirectional Analysis (Azimuth & Elevation)
   ↓
5. Visual Field Sign Computation
   ↓
6. Two-Stage Filtering
   ↓
7. Visualization & Export
```

## Step 1: Load Session Data

Load HDF5 file containing:
- Camera frames: `(N_camera, H, W)` numpy array
- Camera timestamps: `(N_camera,)` hardware timestamps
- Stimulus timestamps: `(N_stimulus,)` presentation timestamps
- Stimulus angles: `(N_stimulus,)` visual field angles
- All metadata and configuration

```python
session = load_session('session_001.h5')
camera_frames = session['camera_frames']
camera_ts = session['camera_timestamps']
stimulus_ts = session['stimulus_timestamps']
stimulus_angles = session['stimulus_angles']
```

## Step 2: Timestamp Matching

### Purpose

Assign a visual field angle to each camera frame based on what stimulus was presented at that moment.

### Algorithm

For each camera timestamp, find the nearest stimulus timestamp:

```python
def match_timestamps(camera_ts, stimulus_ts, stimulus_angles):
    matched_angles = np.zeros(len(camera_ts))

    for i, cam_t in enumerate(camera_ts):
        # Find index of nearest stimulus timestamp
        idx = np.argmin(np.abs(stimulus_ts - cam_t))
        matched_angles[i] = stimulus_angles[idx]

    return matched_angles
```

### Validation

```python
# Check matching error
errors = []
for cam_t in camera_ts:
    idx = np.argmin(np.abs(stimulus_ts - cam_t))
    error = abs(stimulus_ts[idx] - cam_t)
    errors.append(error)

max_error = np.max(errors)
mean_error = np.mean(errors)

# Should be < 1/(2*camera_fps)
# For 30 FPS camera: < 16.7ms
assert max_error < 0.017, f"Max matching error too large: {max_error*1000:.1f}ms"
```

## Step 3: Fourier Analysis

### Per-Pixel Temporal Analysis

For each pixel and each direction:

1. Extract temporal signal (intensity over time)
2. Apply FFT
3. Extract phase and magnitude at fundamental frequency
4. Compute coherence (normalized magnitude)

### Implementation

```python
def fourier_analysis_pixel(signal, angles):
    """
    Fourier analysis for single pixel.

    Args:
        signal: Temporal signal (N,) - intensity values
        angles: Visual field angles (N,) - matched angles

    Returns:
        phase, magnitude, coherence
    """
    # Convert angles to complex representation
    # (angle represents phase of sinusoid)
    complex_signal = signal * np.exp(1j * np.deg2rad(angles))

    # Average over all time points (equivalent to FFT at fundamental)
    fourier_component = np.mean(complex_signal)

    # Extract phase and magnitude
    phase = np.angle(fourier_component)
    magnitude = np.abs(fourier_component)

    # Coherence (normalized magnitude)
    coherence = magnitude / np.mean(signal)

    return phase, magnitude, coherence
```

### Full Map Generation

```python
def fourier_analysis_direction(frames, angles, direction):
    """
    Fourier analysis for entire field of view, one direction.

    Args:
        frames: Camera frames (N, H, W)
        angles: Matched angles for each frame (N,)
        direction: Direction identifier

    Returns:
        phase_map: (H, W)
        magnitude_map: (H, W)
        coherence_map: (H, W)
    """
    N, H, W = frames.shape

    # Initialize result maps
    phase_map = np.zeros((H, W))
    magnitude_map = np.zeros((H, W))
    coherence_map = np.zeros((H, W))

    # Analyze each pixel
    for i in range(H):
        for j in range(W):
            signal = frames[:, i, j]
            phase, mag, coh = fourier_analysis_pixel(signal, angles)

            phase_map[i, j] = phase
            magnitude_map[i, j] = mag
            coherence_map[i, j] = coh

    return phase_map, magnitude_map, coherence_map
```

### GPU Acceleration (Optional)

For faster analysis, can use PyTorch:

```python
def fourier_analysis_gpu(frames, angles):
    """GPU-accelerated Fourier analysis"""
    frames_gpu = torch.from_numpy(frames).cuda()
    angles_gpu = torch.from_numpy(angles).cuda()

    # Complex representation
    complex_signal = frames_gpu * torch.exp(1j * angles_gpu[:, None, None])

    # FFT
    fourier = torch.fft.fft(complex_signal, dim=0)

    # Extract fundamental frequency
    # (implementation details)

    return phase_map, magnitude_map, coherence_map
```

## Step 4: Bidirectional Analysis

### Purpose

Combine forward and backward sweeps to eliminate artifacts and improve SNR.

### Algorithm

**Azimuth** (horizontal retinotopy):
```python
azimuth = (phase_LR - phase_RL) / 2
```

**Elevation** (vertical retinotopy):
```python
elevation = (phase_TB - phase_BT) / 2
```

### Why Bidirectional?

1. **Cancels stimulus artifacts**: Any non-retinotopic signal (e.g., heartbeat) appears in both directions and cancels out
2. **Improves SNR**: Averaging effect reduces noise
3. **Standard methodology**: Established in literature

### Implementation

```python
def compute_bidirectional(phase_forward, phase_backward):
    """
    Compute bidirectional phase map.

    Args:
        phase_forward: Phase map from forward sweep
        phase_backward: Phase map from backward sweep

    Returns:
        Bidirectional phase map
    """
    return (phase_forward - phase_backward) / 2.0
```

## Step 5: Visual Field Sign (VFS)

### Purpose

Identify visual cortical areas based on the sign of the visual field representation (mirror vs non-mirror).

### Algorithm

Following Garrett et al. (2014):

1. **Smooth** phase maps (FFT-based Gaussian, σ=3.0)
2. **Compute gradients** of azimuth and elevation
3. **Calculate VFS** from gradient cross-product

```python
def compute_vfs(azimuth, elevation, sigma=3.0):
    """
    Compute visual field sign.

    Args:
        azimuth: Azimuth phase map (H, W)
        elevation: Elevation phase map (H, W)
        sigma: Smoothing sigma in pixels

    Returns:
        VFS map (H, W), values in {-1, +1}
    """
    # Step 1: Smooth
    azimuth_smooth = gaussian_filter(azimuth, sigma=sigma)
    elevation_smooth = gaussian_filter(elevation, sigma=sigma)

    # Step 2: Gradients
    dAz_dx, dAz_dy = np.gradient(azimuth_smooth)
    dEl_dx, dEl_dy = np.gradient(elevation_smooth)

    # Step 3: VFS (cross product)
    vfs_raw = dAz_dx * dEl_dy - dAz_dy * dEl_dx

    # Step 4: Sign
    vfs = np.sign(vfs_raw)

    return vfs
```

### Interpretation

- **VFS = +1**: Non-mirror representation (e.g., V1)
- **VFS = -1**: Mirror representation (e.g., higher visual areas)
- **VFS = 0**: Boundaries between areas

## Step 6: Two-Stage Filtering

### Purpose

Remove noisy pixels that don't have reliable retinotopic signals.

### Stage 1: Coherence Threshold

Keep only pixels with high coherence (signal quality):

```python
coherence_mean = np.mean([
    coherence_LR, coherence_RL,
    coherence_TB, coherence_BT
], axis=0)

mask_coherence = coherence_mean > coherence_threshold  # e.g., 0.3
```

### Stage 2: Statistical Threshold

Remove outliers in VFS:

```python
vfs_mean = np.mean(vfs)
vfs_std = np.std(vfs)

mask_statistical = np.abs(vfs - vfs_mean) < (1.5 * vfs_std)
```

### Combined Filtering

```python
mask = mask_coherence & mask_statistical

vfs_filtered = vfs.copy()
vfs_filtered[~mask] = 0  # Set filtered pixels to 0
```

## Step 7: Visualization

### Phase Maps

Display azimuth and elevation as color-coded maps:

```python
import matplotlib.pyplot as plt

fig, axes = plt.subplots(1, 2, figsize=(12, 5))

# Azimuth
im1 = axes[0].imshow(azimuth, cmap='hsv')
axes[0].set_title('Azimuth')
plt.colorbar(im1, ax=axes[0])

# Elevation
im2 = axes[1].imshow(elevation, cmap='hsv')
axes[1].set_title('Elevation')
plt.colorbar(im2, ax=axes[1])

plt.show()
```

### VFS Map

Display with custom colormap:

```python
# Custom colormap: -1 (blue), 0 (white), +1 (red)
cmap = plt.cm.RdBu_r

plt.imshow(vfs_filtered, cmap=cmap, vmin=-1, vmax=1)
plt.colorbar(label='Visual Field Sign')
plt.title('Visual Field Sign Map')
plt.show()
```

### Coherence Maps

Show data quality:

```python
plt.imshow(coherence_mean, cmap='hot')
plt.colorbar(label='Coherence')
plt.title('Signal Coherence')
plt.show()
```

## Validation Against MATLAB Reference

### Load Reference Results

```python
reference = load_matlab_results('reference_session.mat')
ref_azimuth = reference['azimuth']
ref_elevation = reference['elevation']
ref_vfs = reference['vfs']
```

### Compute Correlations

```python
def validate_results(our_results, reference_results):
    """Compare our results to MATLAB reference"""

    correlations = {}

    for key in ['azimuth', 'elevation', 'vfs']:
        our = our_results[key].flatten()
        ref = reference_results[key].flatten()

        # Pearson correlation
        corr = np.corrcoef(our, ref)[0, 1]
        correlations[key] = corr

        print(f"{key}: r = {corr:.4f}")

    return correlations
```

### Acceptance Criteria

- Azimuth: r > 0.99
- Elevation: r > 0.99
- VFS: r > 0.95

If correlations are lower, investigate:
1. Timestamp matching accuracy
2. FFT implementation
3. Smoothing parameters
4. Filtering thresholds

## Parameters Reference

| Parameter | Default | Purpose |
|-----------|---------|---------|
| `coherence_threshold` | 0.3 | Minimum coherence for valid pixel |
| `smoothing_sigma` | 3.0 | Gaussian smoothing for VFS |
| `vfs_stat_threshold` | 1.5 | Statistical outlier threshold (× std) |

## Performance

### Analysis Time

For typical session (7000 camera frames, 512×512 ROI):

- Timestamp matching: < 1 second
- Fourier analysis (CPU): 30-60 seconds
- Fourier analysis (GPU): 5-10 seconds
- VFS computation: < 1 second
- Total: ~1 minute (GPU) or ~2 minutes (CPU)

### Memory Requirements

- Camera frames: ~7 GB (7000 frames × 512 × 512 × 4 bytes)
- Result maps: ~4 MB per map × 10 maps = 40 MB
- Peak usage: ~8 GB

## Quality Metrics

After analysis, compute:

1. **Mean coherence** - Average signal quality
   - Good: > 0.4
   - Acceptable: 0.3-0.4
   - Poor: < 0.3

2. **Pixels retained** - Fraction passing filtering
   - Good: > 50%
   - Acceptable: 30-50%
   - Poor: < 30%

3. **VFS patch count** - Number of distinct areas
   - Expected: 2-4 for mouse visual cortex

4. **Boundary clarity** - Sharpness of area boundaries
   - Qualitative assessment

## Troubleshooting

### Low Coherence

Possible causes:
- Noisy camera data
- Poor stimulus contrast
- Motion artifacts
- Incorrect timestamp matching

### Irregular Phase Maps

Possible causes:
- Dropped frames
- Timing violations
- Incorrect Fourier parameters
- Wrong stimulus angles

### VFS Not Clear

Possible causes:
- Insufficient smoothing (increase σ)
- Too much smoothing (decrease σ)
- Noisy data (increase coherence threshold)
- Poor SNR (more cycles needed)

## Scientific References

1. **Kalatsky & Stryker (2003)** - Fourier analysis method
2. **Garrett et al. (2014)** - VFS computation
3. **Zhuang et al. (2017)** - Mouse retinotopic mapping
4. **Juavinett et al. (2017)** - Automated area identification
