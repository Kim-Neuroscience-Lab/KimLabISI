# Stimulus Generation

## Overview

GPU-accelerated checkerboard generation with spherical projection for retinotopic mapping.

**Key Principle**: The number of frames in a sweep is determined by spatial parameters during generation, NOT hardcoded.

## Spatial Parameters

### Required Inputs

1. **Bar width** (degrees of visual angle)
   - Width of the moving bar
   - Typical: 20°

2. **Screen dimensions** (degrees)
   - Calculated from monitor physical size and viewing distance
   - Example: 52cm monitor at 15cm distance ≈ 90° horizontal

3. **Step size** (degrees per frame)
   - How far the bar moves between frames
   - Determines temporal frequency
   - Typical: 0.15° (bar width / 2 for 50% overlap)

4. **Monitor parameters**
   - Physical width and height (cm)
   - Viewing distance (cm)
   - Resolution (pixels)

### Frame Count Calculation

```python
def calculate_num_frames(screen_width_deg, step_size_deg):
    """
    Calculate number of frames needed for full sweep.

    This is THE source of truth for frame count.
    Duration = num_frames / fps (derived, not set).
    """
    return int(screen_width_deg / step_size_deg)
```

**Example**:
- Screen width: 90°
- Step size: 0.15°
- Frames needed: 90 / 0.15 = 600 frames
- At 60 FPS: Duration = 600 / 60 = 10 seconds

## Generation Process

### 1. Calculate Visual Angle Mapping

Convert monitor pixels to degrees of visual angle:

```python
def pixels_to_degrees(monitor_width_cm, monitor_distance_cm, resolution_px):
    """Calculate degrees per pixel"""
    # Visual angle (degrees) = 2 * arctan(size / (2 * distance)) * (180 / π)
    width_deg = 2 * np.arctan(monitor_width_cm / (2 * monitor_distance_cm)) * (180 / np.pi)
    deg_per_pixel = width_deg / resolution_px
    return deg_per_pixel
```

### 2. Generate Checkerboard Pattern (GPU)

For each frame position:

```python
def generate_frame_gpu(position_deg, params):
    """
    Generate single frame on GPU.

    Args:
        position_deg: Bar position in degrees
        params: Stimulus parameters

    Returns:
        Frame as torch tensor on GPU
    """
    # 1. Create checkerboard pattern
    pattern = create_checkerboard_gpu(
        bar_position=position_deg,
        bar_width=params.bar_width_deg,
        square_size=params.square_size_px,
        screen_size=params.resolution,
        luminance_range=(params.lum_min, params.lum_max)
    )

    # 2. Apply spherical projection
    projected = spherical_projection_gpu(
        pattern,
        monitor_distance=params.monitor_distance_cm,
        monitor_width=params.monitor_width_cm,
        monitor_height=params.monitor_height_cm
    )

    return projected
```

### 3. Spherical Projection

Corrects for monitor flatness to maintain constant visual angle:

```python
def spherical_projection_gpu(image, distance_cm, width_cm, height_cm):
    """
    Apply spherical projection to correct for flat monitor.

    For each pixel:
    1. Convert pixel coordinates to physical position on monitor
    2. Calculate actual visual angle to that point
    3. Map to spherical projection
    4. Resample image
    """
    H, W = image.shape[:2]

    # Create coordinate grids (on GPU)
    x = torch.linspace(-width_cm/2, width_cm/2, W, device='cuda')
    y = torch.linspace(-height_cm/2, height_cm/2, H, device='cuda')
    X, Y = torch.meshgrid(x, y)

    # Calculate visual angles
    azimuth = torch.atan2(X, distance_cm)
    elevation = torch.atan2(Y, torch.sqrt(X**2 + distance_cm**2))

    # Map to spherical surface
    # (implementation details here)

    return projected_image
```

## Sweep Directions

### Primary Generation: LR and TB

Only two sweeps are generated:
1. **LR** (Left to Right): Horizontal sweep
2. **TB** (Top to Bottom): Vertical sweep

### Derived Directions: RL and BT

The reverse directions are obtained by simply reversing the frame array:
```python
RL = LR[::-1]  # Reverse LR
BT = TB[::-1]  # Reverse TB
```

This is efficient and maintains exact symmetry.

## Stimulus Library

### Structure

```python
@dataclass
class StimulusLibrary:
    LR: np.ndarray  # (N_frames, H, W, 3)
    TB: np.ndarray  # (M_frames, H, W, 3)

    @property
    def frames_per_sweep_LR(self) -> int:
        return self.LR.shape[0]

    @property
    def frames_per_sweep_TB(self) -> int:
        return self.TB.shape[0]
```

### Storage

Libraries can be saved to disk for reuse:

```python
# Save (compressed)
library.save('stimulus_library.npz')

# Load
library = StimulusLibrary.load('stimulus_library.npz')
```

**File size**: ~2-3 GB compressed (for typical parameters)

## GPU Optimization

### Why GPU?

Checkerboard generation for 600 frames at 1920x1080:
- **CPU**: ~30-60 seconds
- **GPU**: ~3-10 seconds

10x speedup with GPU acceleration.

### Implementation

Uses PyTorch for GPU operations:

```python
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

# Generate all frames on GPU
frames = []
for position in positions:
    frame = generate_frame_gpu(position, params)  # On GPU
    frames.append(frame)

# Stack and transfer to CPU once
frames_array = torch.stack(frames).cpu().numpy()
```

### Fallback

If no GPU available, automatically falls back to CPU:
- Still uses PyTorch for consistency
- Just slower
- No algorithm changes

## Validation

### Spatial Accuracy

Verify that bar positions are correct:

```python
def validate_bar_positions(library, params):
    """Check that bar moves correct distance between frames"""
    # Sample frames and measure bar position
    # Verify step size matches expected
    pass
```

### Visual Inspection

Before acquisition:
1. Preview generated stimulus
2. Verify checkerboard pattern is correct
3. Check smooth motion
4. Verify full screen coverage

### Frame Count

Verify generated frames match calculation:

```python
expected_frames = int(screen_width_deg / step_size_deg)
actual_frames = library.frames_per_sweep_LR

assert actual_frames == expected_frames, "Frame count mismatch!"
```

## Parameters Reference

| Parameter | Typical Value | Unit | Purpose |
|-----------|--------------|------|---------|
| Bar width | 20 | degrees | Width of moving bar |
| Step size | 0.15 | degrees | Distance per frame |
| Square size | 25 | pixels | Checkerboard square size |
| Luminance min | 0.0 | 0-1 | Minimum luminance |
| Luminance max | 1.0 | 0-1 | Maximum luminance |
| Background | 0.5 | 0-1 | Gray between sweeps |

## Workflow

1. **Set monitor parameters**
   - Measure physical dimensions
   - Measure viewing distance
   - Measure refresh rate

2. **Configure stimulus parameters**
   - Bar width
   - Square size
   - Luminance range

3. **Generate library**
   - Click "Generate"
   - Wait for GPU generation
   - Preview results

4. **Save library** (optional)
   - Save for future reuse
   - Load before next acquisition

5. **Proceed to acquisition**
   - Library is held in memory
   - Frame counts are known
   - Ready for presentation

## Technical Notes

### Memory Usage

For 600 frames at 1920x1080 RGB:
- Uncompressed: 600 × 1920 × 1080 × 3 × 4 bytes = ~15 GB
- Compressed (npz): ~2-3 GB
- In GPU memory: ~15 GB during generation
- In RAM: ~15 GB during acquisition

### Generation Time

Depends on:
- GPU capability (CUDA > CPU)
- Number of frames
- Resolution
- Spherical projection complexity

Typical: 3-10 seconds on modern GPU

### Quality Checks

Before accepting generated stimulus:
- [ ] Frame count matches expected
- [ ] Visual preview looks correct
- [ ] Smooth motion (no jumps)
- [ ] Full screen coverage
- [ ] Checkerboard pattern clear
