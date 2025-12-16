"""
Analysis - FFT-based phase map generation from camera + stimulus timestamps.

Computes retinotopic phase maps using Fourier analysis of intrinsic signal responses.

Stage 1 Implementation:
- Load acquisition data from session directory
- Compute phase maps for each direction
- Combine opposing directions (LR+RL, TB+BT)
- Compute visual field sign (VFS) map
- Generate publication figures
- Save results to HDF5
"""

import numpy as np
import h5py
import json
import argparse
from pathlib import Path
import logging
from scipy import signal
from scipy.ndimage import gaussian_filter, sobel
import matplotlib
matplotlib.use('Agg')  # Non-interactive backend
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from tqdm import tqdm

# GPU acceleration support (optional)
try:
    import cupy as cp
    GPU_AVAILABLE = True
    logging.basicConfig(level=logging.INFO, format='%(message)s')
    # Log detailed GPU info
    device = cp.cuda.Device(0)
    props = cp.cuda.runtime.getDeviceProperties(device.id)
    free_mem, total_mem = device.mem_info
    logging.info(f"GPU acceleration available: {props['name'].decode()}")
    logging.info(f"  CUDA cores: {props['multiProcessorCount']} SMs")
    logging.info(f"  Memory: {free_mem/1e9:.1f}GB free / {total_mem/1e9:.1f}GB total")
except ImportError:
    cp = None
    GPU_AVAILABLE = False
    logging.basicConfig(level=logging.INFO, format='%(message)s')
    logging.info("GPU acceleration not available (CPU mode)")


def interpolate_stimulus_angles(camera_timestamps, stimulus_timestamps, stimulus_angles):
    """
    Interpolate stimulus angle at each camera frame timestamp.

    Handles asynchronous acquisition - camera and stimulus run independently.
    """
    # Linear interpolation
    interpolated_angles = np.interp(camera_timestamps, stimulus_timestamps, stimulus_angles)
    return interpolated_angles


def compute_phase_map(dR_over_R, use_gpu=True):
    """
    Compute phase map using temporal phase at stimulus frequency.

    Following Kalatsky & Stryker (2003) methodology as cited in Garrett et al. (2014):
    "Retinotopic maps were measured by taking the temporal phase of response
    to a periodic drifting bar"

    Method:
    1. FFT of ΔR/R timeseries along time axis
    2. Extract phase at stimulus frequency (fundamental = 1 cycle per sweep)
    3. Phase directly encodes retinotopic position

    The stimulus (drifting bar) moves linearly across the visual field during
    one sweep, so the temporal phase of the neural response at the stimulus
    frequency directly encodes the retinotopic position of each pixel.

    Uses spatial chunking to fit large images in GPU memory.

    Args:
        dR_over_R: (height, width, num_frames) - fractional change in reflectance
                   Should be pre-computed as (R - R_baseline) / R_baseline
                   This is already zero-mean by definition.
        use_gpu: Use GPU acceleration if available

    Returns:
        phase_map: (height, width) - retinotopic phase in radians [-pi, pi]
        magnitude_map: (height, width) - response magnitude (normalized to [0, 1])
    """
    height, width, num_frames = dR_over_R.shape

    # Estimate memory per row (for chunking calculation)
    # Each row: width * num_frames * 8 bytes (complex64 FFT output)
    bytes_per_row = width * num_frames * 8

    if use_gpu and GPU_AVAILABLE:
        free_memory_gb = cp.cuda.Device(0).mem_info[0] / 1e9
        # Use 60% of available memory to leave room for intermediate results
        available_bytes = free_memory_gb * 0.6 * 1e9
        # Calculate how many rows we can process at once
        rows_per_chunk = max(1, int(available_bytes / bytes_per_row))
        rows_per_chunk = min(rows_per_chunk, height)  # Don't exceed image height

        num_chunks = (height + rows_per_chunk - 1) // rows_per_chunk
        logging.info(f"      Using GPU ({num_chunks} chunks, {rows_per_chunk} rows/chunk, {free_memory_gb:.1f}GB available)")

        # Process in chunks
        phase_map = np.zeros((height, width), dtype=np.float32)
        magnitude_map = np.zeros((height, width), dtype=np.float32)

        chunk_ranges = list(range(0, height, rows_per_chunk))
        for start_row in tqdm(chunk_ranges, desc="      FFT chunks", unit="chunk", leave=False):
            end_row = min(start_row + rows_per_chunk, height)

            # Transfer chunk to GPU
            chunk = cp.asarray(dR_over_R[start_row:end_row, :, :])

            # Note: ΔR/R is already zero-mean by definition, but we subtract mean
            # as a safety check to ensure DC component is removed for FFT
            chunk = chunk - cp.mean(chunk, axis=2, keepdims=True)

            # FFT along time axis
            fft_chunk = cp.fft.fft(chunk, axis=2)

            # Extract fundamental frequency (index 1)
            fundamental = fft_chunk[:, :, 1]

            # Phase and magnitude
            phase_chunk = cp.angle(fundamental)
            mag_chunk = cp.abs(fundamental)

            # Transfer back to CPU
            phase_map[start_row:end_row, :] = cp.asnumpy(phase_chunk)
            magnitude_map[start_row:end_row, :] = cp.asnumpy(mag_chunk)

            # Free GPU memory
            del chunk, fft_chunk, fundamental, phase_chunk, mag_chunk
            cp.get_default_memory_pool().free_all_blocks()

    else:
        logging.info(f"      Using CPU (vectorized)")

        # CPU path - process all at once
        # Note: ΔR/R is already zero-mean by definition, but we subtract mean
        # as a safety check to ensure DC component is removed for FFT
        dR_over_R_centered = dR_over_R - np.mean(dR_over_R, axis=2, keepdims=True)
        fft_pixels = np.fft.fft(dR_over_R_centered, axis=2)
        fundamental = fft_pixels[:, :, 1]
        phase_map = np.angle(fundamental).astype(np.float32)
        magnitude_map = np.abs(fundamental).astype(np.float32)

    # Normalize magnitude to [0, 1] for consistent thresholding
    mag_max = np.max(magnitude_map)
    if mag_max > 0:
        magnitude_map = magnitude_map / mag_max

    return phase_map, magnitude_map


def convert_phase_to_visual_field(phase_map, angle_min, angle_max):
    """
    Convert FFT phase (radians) to visual field position (degrees).

    Following Kalatsky & Stryker (2003):
    - Phase -π maps to angle_min (start of sweep)
    - Phase +π maps to angle_max (end of sweep)

    The stimulus (drifting bar) sweeps linearly across the visual field,
    so temporal phase directly encodes retinotopic position.

    Args:
        phase_map: (H, W) Phase in radians [-π, +π]
        angle_min: Visual angle at sweep start (degrees)
        angle_max: Visual angle at sweep end (degrees)

    Returns:
        vf_map: (H, W) Visual field position in degrees
    """
    angle_range = angle_max - angle_min
    angle_center = (angle_max + angle_min) / 2

    # Linear mapping: phase [-π, +π] → angle [min, max]
    vf_map = (phase_map / np.pi) * (angle_range / 2) + angle_center

    return vf_map


def process_direction(camera_frames, camera_timestamps, stimulus_timestamps, stimulus_angles, direction, use_gpu=True):
    """
    Process one sweep direction with optional GPU acceleration.

    Implements proper intrinsic signal imaging analysis:
    1. Compute ΔR/R (fractional change in reflectance)
    2. FFT to extract phase at stimulus frequency
    3. Phase encodes retinotopic position

    Returns:
        phase_map: (H, W) Phase in radians [-π, +π]
        magnitude_map: (H, W) Response magnitude (normalized)
        angle_min: Visual field angle at sweep start (degrees)
        angle_max: Visual field angle at sweep end (degrees)
    """
    num_frames, height, width = camera_frames.shape

    logging.info(f"  {direction}:")
    logging.info(f"    Camera frames: {num_frames}")
    logging.info(f"    Image size: {height}x{width} = {height*width:,} pixels")
    logging.info(f"    Stimulus samples: {len(stimulus_timestamps)}")
    logging.info(f"    Frame dtype: {camera_frames.dtype}, range: {camera_frames.min()}-{camera_frames.max()}")

    # Extract visual field coverage from stimulus angles
    angle_min = float(np.min(stimulus_angles))
    angle_max = float(np.max(stimulus_angles))
    logging.info(f"    Visual field coverage: {angle_min:.2f}° to {angle_max:.2f}°")

    # Interpolate stimulus angles at camera timestamps (for validation/logging)
    interpolated_angles = interpolate_stimulus_angles(
        camera_timestamps, stimulus_timestamps, stimulus_angles
    )
    logging.info(f"    Interpolated angle range: {interpolated_angles.min():.2f}° to {interpolated_angles.max():.2f}°")

    # Compute ΔR/R (fractional change in reflectance)
    # This is the standard preprocessing for intrinsic signal imaging
    # ΔR/R = (R(t) - R_baseline) / R_baseline
    if use_gpu and GPU_AVAILABLE:
        try:
            from isi.analysis_gpu_optimized import compute_dR_over_R_gpu
            dR_over_R = compute_dR_over_R_gpu(camera_frames, use_gpu=True)
        except Exception as e:
            logging.warning(f"    GPU ΔR/R failed, falling back to CPU: {e}")
            use_gpu = False  # Fall through to CPU path

    if not (use_gpu and GPU_AVAILABLE):
        logging.info(f"    Computing ΔR/R on CPU...")
        # Reshape: (num_frames, height, width) -> (height, width, num_frames)
        pixel_timeseries = np.transpose(camera_frames, (1, 2, 0))
        pixel_timeseries = pixel_timeseries.astype(np.float64)

        baseline = np.mean(pixel_timeseries, axis=2, keepdims=True)
        epsilon = np.finfo(np.float64).eps * np.max(baseline)
        baseline = np.maximum(baseline, epsilon)

        dR_over_R = (pixel_timeseries - baseline) / baseline

        # Log ΔR/R statistics
        dR_range = np.percentile(dR_over_R, [1, 99])
        logging.info(f"    ΔR/R range (1-99%): {dR_range[0]*100:.3f}% to {dR_range[1]*100:.3f}%")

        dR_over_R = dR_over_R.astype(np.float32)

    # Compute phase map (vectorized, with optional GPU acceleration)
    logging.info(f"    Computing phase map from ΔR/R...")
    import time
    start_time = time.time()

    phase_map, magnitude_map = compute_phase_map(dR_over_R, use_gpu=use_gpu)

    elapsed = time.time() - start_time
    logging.info(f"    Completed in {elapsed:.2f}s ({height*width*num_frames/elapsed/1e6:.1f} Mpixel-frames/sec)")
    logging.info(f"    Phase map range: {np.degrees(phase_map.min()):.2f}° to {np.degrees(phase_map.max()):.2f}°")
    logging.info(f"    Magnitude range: {magnitude_map.min():.4f} to {magnitude_map.max():.4f}")

    return phase_map, magnitude_map, angle_min, angle_max


def combine_cycles(phase_maps_list, magnitude_maps_list):
    """
    Combine phase maps from multiple cycles using circular statistics.

    Args:
        phase_maps_list: List of phase maps (each is height x width)
        magnitude_maps_list: List of magnitude maps

    Returns:
        combined_phase_map: Phase map averaged across cycles
        combined_magnitude_map: Mean magnitude map
    """
    # Convert phase maps to complex vectors
    complex_maps = [mag * np.exp(1j * phase)
                    for phase, mag in zip(phase_maps_list, magnitude_maps_list)]

    # Average complex vectors
    mean_complex = np.mean(complex_maps, axis=0)

    # Extract phase and magnitude
    combined_phase_map = np.angle(mean_complex)
    combined_magnitude_map = np.abs(mean_complex)

    return combined_phase_map, combined_magnitude_map


def combine_opposing_directions(phase_forward, phase_reverse, mag_forward, mag_reverse,
                                 angle_min, angle_max, use_gpu=True):
    """
    Combine opposing sweep directions (e.g., LR + RL) in phase space.

    Reverse sweeps have opposite phase progression, so we flip the phase
    before combining using circular statistics. This cancels hemodynamic
    delay artifacts since the delay has opposite phase effect for opposite
    sweep directions.

    The combination is done in phase (radian) space to preserve the
    hemodynamic delay cancellation property. The angle_min/max are passed
    through for later conversion to visual field degrees.

    Args:
        phase_forward: Phase from forward sweep (e.g., LR) [H, W] radians
        phase_reverse: Phase from reverse sweep (e.g., RL) [H, W] radians
        mag_forward: Magnitude from forward sweep [H, W]
        mag_reverse: Magnitude from reverse sweep [H, W]
        angle_min: Visual field angle at sweep start (degrees)
        angle_max: Visual field angle at sweep end (degrees)
        use_gpu: Use GPU acceleration if available (default: True)

    Returns:
        combined_phase: Combined phase map [H, W] radians
        combined_magnitude: Combined magnitude map [H, W]
        angle_min: Visual field angle at sweep start (passed through)
        angle_max: Visual field angle at sweep end (passed through)
    """
    # Try GPU-accelerated version
    if use_gpu and GPU_AVAILABLE:
        try:
            from isi.analysis_gpu_optimized import combine_opposing_directions_gpu
            return combine_opposing_directions_gpu(
                phase_forward, phase_reverse, mag_forward, mag_reverse,
                angle_min, angle_max, use_gpu=True
            )
        except Exception as e:
            logging.warning(f"GPU combine_opposing_directions failed, using CPU: {e}")

    # CPU fallback
    phase_reverse_flipped = -phase_reverse
    complex_forward = mag_forward * np.exp(1j * phase_forward)
    complex_reverse = mag_reverse * np.exp(1j * phase_reverse_flipped)

    complex_mean = (complex_forward + complex_reverse) / 2

    combined_phase = np.angle(complex_mean)
    combined_magnitude = np.abs(complex_mean)

    return combined_phase, combined_magnitude, angle_min, angle_max


def compute_vfs_map(azimuth_map, elevation_map, smoothing_sigma=3.0, use_gpu=True):
    """
    Compute visual field sign (VFS) from retinotopy gradients.

    VFS = sign(det(Jacobian)) = sign(dAz/dx * dEl/dy - dAz/dy * dEl/dx)

    Positive VFS (+1): Non-mirror-reversed representation (V1, AL, RL, A)
    Negative VFS (-1): Mirror-reversed representation (LM, PM, LI, P)

    Note: VFS uses np.sign() of the Jacobian determinant. Since sign is
    independent of gradient scale, VFS works correctly with either radians
    or degrees as input units.

    Args:
        azimuth_map: Azimuth retinotopy [H, W] (degrees or radians)
        elevation_map: Elevation retinotopy [H, W] (degrees or radians)
        smoothing_sigma: Gaussian smoothing before gradient (reduces noise)
        use_gpu: Use GPU acceleration if available (default: True)

    Returns:
        vfs_map: Visual field sign [H, W], values in {-1, 0, +1}
    """
    # Try GPU-accelerated version first
    if use_gpu and GPU_AVAILABLE:
        try:
            from isi.analysis_gpu_optimized import compute_vfs_map_gpu
            return compute_vfs_map_gpu(azimuth_map, elevation_map, smoothing_sigma, use_gpu=True)
        except Exception as e:
            logging.warning(f"GPU VFS computation failed, falling back to CPU: {e}")

    # CPU fallback - use scipy.ndimage
    az_smooth = gaussian_filter(azimuth_map, sigma=smoothing_sigma)
    el_smooth = gaussian_filter(elevation_map, sigma=smoothing_sigma)

    # Compute gradients using Sobel operator
    dAz_dx = sobel(az_smooth, axis=1)  # x is axis 1 (columns)
    dAz_dy = sobel(az_smooth, axis=0)  # y is axis 0 (rows)
    dEl_dx = sobel(el_smooth, axis=1)
    dEl_dy = sobel(el_smooth, axis=0)

    # Jacobian determinant
    jacobian = dAz_dx * dEl_dy - dAz_dy * dEl_dx

    # Sign map
    vfs = np.sign(jacobian)

    return vfs


def generate_analysis_figures(results, output_dir):
    """
    Generate analysis figures for Stage 1.

    Creates:
    - Individual direction phase/magnitude maps
    - Combined retinotopy maps (azimuth, elevation)
    - VFS map
    - Composite overview figure

    Args:
        results: Dictionary with analysis results
        output_dir: Directory to save figures
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. Individual direction maps (for debugging)
    available_directions = [d for d in ['LR', 'RL', 'TB', 'BT'] if d in results]
    for direction in tqdm(available_directions, desc="  Direction figures", unit="fig", leave=False):
        fig, axes = plt.subplots(1, 2, figsize=(10, 4))

        im0 = axes[0].imshow(results[direction]['phase'], cmap='twilight',
                            vmin=-np.pi, vmax=np.pi)
        axes[0].set_title(f'{direction} Phase Map')
        axes[0].axis('off')
        plt.colorbar(im0, ax=axes[0], label='Phase (radians)')

        im1 = axes[1].imshow(results[direction]['magnitude'], cmap='hot')
        axes[1].set_title(f'{direction} Magnitude')
        axes[1].axis('off')
        plt.colorbar(im1, ax=axes[1], label='Magnitude')

        plt.tight_layout()
        plt.savefig(output_dir / f'{direction}_phase_magnitude.png', dpi=150, bbox_inches='tight')
        plt.close()

    # 2. Retinotopy maps (in visual field degrees)
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    # Get angle ranges for proper scaling
    az_range = results.get('azimuth_range', (-70, 70))
    el_range = results.get('elevation_range', (-60, 60))

    im0 = axes[0].imshow(results['azimuth'], cmap='twilight',
                         vmin=az_range[0], vmax=az_range[1])
    axes[0].set_title('Azimuth (Horizontal Retinotopy)')
    axes[0].axis('off')
    plt.colorbar(im0, ax=axes[0], label='Azimuth (degrees)')

    im1 = axes[1].imshow(results['elevation'], cmap='twilight',
                         vmin=el_range[0], vmax=el_range[1])
    axes[1].set_title('Elevation (Vertical Retinotopy)')
    axes[1].axis('off')
    plt.colorbar(im1, ax=axes[1], label='Elevation (degrees)')

    plt.tight_layout()
    plt.savefig(output_dir / 'retinotopy_maps.png', dpi=150, bbox_inches='tight')
    plt.close()

    # 3. VFS map
    fig, ax = plt.subplots(figsize=(8, 7))
    im = ax.imshow(results['vfs'], cmap='RdBu_r', vmin=-1, vmax=1)
    ax.set_title('Visual Field Sign Map')
    ax.axis('off')
    cbar = plt.colorbar(im, ax=ax, ticks=[-1, 0, 1])
    cbar.set_label('VFS')
    cbar.ax.set_yticklabels(['Mirror (-1)', 'Zero', 'Normal (+1)'])

    plt.tight_layout()
    plt.savefig(output_dir / 'vfs_map.png', dpi=150, bbox_inches='tight')
    plt.close()

    # 4. Composite overview
    fig = plt.figure(figsize=(16, 12))
    gs = GridSpec(3, 3, figure=fig)

    # Row 1: Horizontal directions
    if 'LR' in results:
        ax1 = fig.add_subplot(gs[0, 0])
        ax1.imshow(results['LR']['phase'], cmap='twilight', vmin=-np.pi, vmax=np.pi)
        ax1.set_title('LR Phase')
        ax1.axis('off')

    if 'RL' in results:
        ax2 = fig.add_subplot(gs[0, 1])
        ax2.imshow(results['RL']['phase'], cmap='twilight', vmin=-np.pi, vmax=np.pi)
        ax2.set_title('RL Phase')
        ax2.axis('off')

    ax3 = fig.add_subplot(gs[0, 2])
    ax3.imshow(results['magnitude'], cmap='hot')
    ax3.set_title('Response Magnitude')
    ax3.axis('off')

    # Row 2: Vertical directions
    if 'TB' in results:
        ax4 = fig.add_subplot(gs[1, 0])
        ax4.imshow(results['TB']['phase'], cmap='twilight', vmin=-np.pi, vmax=np.pi)
        ax4.set_title('TB Phase')
        ax4.axis('off')

    if 'BT' in results:
        ax5 = fig.add_subplot(gs[1, 1])
        ax5.imshow(results['BT']['phase'], cmap='twilight', vmin=-np.pi, vmax=np.pi)
        ax5.set_title('BT Phase')
        ax5.axis('off')

    # Row 3: Combined results (in visual field degrees)
    az_range = results.get('azimuth_range', (-70, 70))
    el_range = results.get('elevation_range', (-60, 60))

    ax6 = fig.add_subplot(gs[2, 0])
    ax6.imshow(results['azimuth'], cmap='twilight', vmin=az_range[0], vmax=az_range[1])
    ax6.set_title('Azimuth (degrees)')
    ax6.axis('off')

    ax7 = fig.add_subplot(gs[2, 1])
    ax7.imshow(results['elevation'], cmap='twilight', vmin=el_range[0], vmax=el_range[1])
    ax7.set_title('Elevation (degrees)')
    ax7.axis('off')

    ax8 = fig.add_subplot(gs[2, 2])
    ax8.imshow(results['vfs'], cmap='RdBu_r', vmin=-1, vmax=1)
    ax8.set_title('Visual Field Sign')
    ax8.axis('off')

    plt.tight_layout()
    plt.savefig(output_dir / 'composite_overview.png', dpi=150, bbox_inches='tight')
    plt.close()

    logging.info(f"  Figures saved to {output_dir}")


def analyze_session(session_dir, params=None, use_gpu=True):
    """
    Complete analysis workflow for Stage 1.

    Loads acquisition data from session directory, computes phase maps,
    combines directions, computes VFS, generates figures.

    Args:
        session_dir: Session directory containing acquisition data (can be full path
                    or just session name - will look in data/sessions/)
        params: Optional analysis parameters dict
        use_gpu: Use GPU acceleration if available (default: True)

    Returns:
        results: Dictionary with all analysis results
    """
    from isi.session_minimal import MinimalSession

    session_dir = Path(session_dir)

    # If just a session name (not a full path), look in data/sessions/
    if not session_dir.exists():
        default_sessions_dir = Path("C:/Program Files/Kim-Neuroscience-Lab/KimLabISI/data/sessions")
        candidate = default_sessions_dir / session_dir.name
        if candidate.exists():
            session_dir = candidate
            logging.info(f"Found session in: {session_dir}")

    session = MinimalSession(session_dir)
    acq_dir = session.get_acquisition_dir()
    analysis_dir = session.get_analysis_dir()
    figures_dir = session.get_figures_dir()

    # Default parameters
    if params is None:
        params = {
            'coherence_threshold': 0.35,
            'magnitude_threshold': 0.05,
            'smoothing_sigma': 3.0
        }

    logging.info("=" * 80)
    logging.info("ANALYSIS")
    logging.info("=" * 80)
    logging.info(f"Session: {session_dir.name}")
    logging.info("")

    # Check for acquisition data
    camera_h5 = acq_dir / "camera_frames.h5"
    stimulus_h5 = acq_dir / "stimulus_presentation.h5"

    if not camera_h5.exists():
        raise FileNotFoundError(f"Camera data not found: {camera_h5}")
    if not stimulus_h5.exists():
        raise FileNotFoundError(f"Stimulus data not found: {stimulus_h5}")

    logging.info("Loading acquisition data...")

    results = {}

    # Process each direction
    directions = ['LR', 'RL', 'TB', 'BT']
    direction_pbar = tqdm(directions, desc="Processing directions", unit="dir")
    for direction in direction_pbar:
        direction_pbar.set_description(f"Processing {direction}")

        try:
            with h5py.File(camera_h5, 'r') as cf, h5py.File(stimulus_h5, 'r') as sf:
                # Find all cycles for this direction (e.g., LR_cycle1, LR_cycle2, ...)
                camera_cycles = [k for k in cf.keys() if k.startswith(f"{direction}_cycle")]
                stimulus_cycles = [k for k in sf.keys() if k.startswith(f"{direction}_cycle")]

                if not camera_cycles or not stimulus_cycles:
                    logging.warning(f"  {direction} data not found in acquisition files, skipping")
                    continue

                # Sort to ensure correct order
                camera_cycles.sort()
                stimulus_cycles.sort()

                # Concatenate all cycles for this direction
                all_camera_frames = []
                all_camera_ts = []
                all_stimulus_ts = []
                all_stimulus_angles = []

                cycle_pairs = list(zip(camera_cycles, stimulus_cycles))
                for cam_key, stim_key in tqdm(cycle_pairs, desc=f"  Loading {direction} cycles",
                                               unit="cycle", leave=False):
                    all_camera_frames.append(cf[cam_key]['frames'][:])
                    all_camera_ts.append(cf[cam_key]['timestamps'][:])
                    all_stimulus_ts.append(sf[stim_key]['timestamps'][:])
                    all_stimulus_angles.append(sf[stim_key]['angles'][:])

                # Concatenate along first axis (frames)
                camera_frames = np.concatenate(all_camera_frames, axis=0)
                camera_ts = np.concatenate(all_camera_ts, axis=0)
                stimulus_ts = np.concatenate(all_stimulus_ts, axis=0)
                stimulus_angles = np.concatenate(all_stimulus_angles, axis=0)

                logging.info(f"  Total: {len(camera_frames)} camera frames, {len(stimulus_ts)} stimulus frames")

            # Process direction (with GPU acceleration if available)
            phase, magnitude, angle_min, angle_max = process_direction(
                camera_frames, camera_ts, stimulus_ts, stimulus_angles, direction, use_gpu=use_gpu
            )

            results[direction] = {
                'phase': phase,
                'magnitude': magnitude,
                'angle_min': angle_min,
                'angle_max': angle_max
            }

        except Exception as e:
            logging.warning(f"  Error processing {direction}: {e}")
            continue

    if not results:
        raise RuntimeError("No direction data found in acquisition files")

    logging.info("\nCombining directions into retinotopy maps...")

    # Combine horizontal (LR + RL) in phase space
    if 'LR' in results and 'RL' in results:
        azimuth_phase, mag_h, az_min, az_max = combine_opposing_directions(
            results['LR']['phase'], results['RL']['phase'],
            results['LR']['magnitude'], results['RL']['magnitude'],
            results['LR']['angle_min'], results['LR']['angle_max'],
            use_gpu=use_gpu
        )
        logging.info("  Horizontal retinotopy (LR + RL) combined" + (" (GPU)" if use_gpu and GPU_AVAILABLE else " (CPU)"))
    else:
        raise RuntimeError("Missing LR or RL data for horizontal retinotopy")

    # Combine vertical (TB + BT) in phase space
    if 'TB' in results and 'BT' in results:
        elevation_phase, mag_v, el_min, el_max = combine_opposing_directions(
            results['TB']['phase'], results['BT']['phase'],
            results['TB']['magnitude'], results['BT']['magnitude'],
            results['TB']['angle_min'], results['TB']['angle_max'],
            use_gpu=use_gpu
        )
        logging.info("  Vertical retinotopy (TB + BT) combined" + (" (GPU)" if use_gpu and GPU_AVAILABLE else " (CPU)"))
    else:
        raise RuntimeError("Missing TB or BT data for vertical retinotopy")

    # Convert combined phase maps to visual field degrees
    logging.info("\nConverting to visual field coordinates...")
    azimuth = convert_phase_to_visual_field(azimuth_phase, az_min, az_max)
    elevation = convert_phase_to_visual_field(elevation_phase, el_min, el_max)
    logging.info(f"  Azimuth range: {azimuth.min():.1f}° to {azimuth.max():.1f}°")
    logging.info(f"  Elevation range: {elevation.min():.1f}° to {elevation.max():.1f}°")

    # Average magnitude across all directions
    magnitude = np.mean([mag_h, mag_v], axis=0)

    logging.info("\nComputing visual field sign...")
    vfs = compute_vfs_map(azimuth, elevation, params['smoothing_sigma'], use_gpu=use_gpu)
    logging.info(f"  VFS range: {vfs.min():.0f} to {vfs.max():.0f}")

    # Add to results (store both phase and visual field versions)
    results['azimuth_phase'] = azimuth_phase  # radians
    results['azimuth'] = azimuth              # degrees
    results['azimuth_range'] = (az_min, az_max)
    results['elevation_phase'] = elevation_phase  # radians
    results['elevation'] = elevation              # degrees
    results['elevation_range'] = (el_min, el_max)
    results['vfs'] = vfs
    results['magnitude'] = magnitude

    logging.info("\nSaving results...")

    # Save to HDF5
    results_h5 = analysis_dir / "retinotopy_results.h5"
    with h5py.File(results_h5, 'w') as f:
        # Individual directions (phase in radians + angle range)
        for direction in ['LR', 'RL', 'TB', 'BT']:
            if direction in results:
                grp = f.create_group(direction)
                grp.create_dataset('phase_radians', data=results[direction]['phase'])
                grp.create_dataset('magnitude', data=results[direction]['magnitude'])
                grp.attrs['angle_min'] = results[direction]['angle_min']
                grp.attrs['angle_max'] = results[direction]['angle_max']

        # Combined results (both phase and visual field versions)
        f.create_dataset('azimuth_phase', data=azimuth_phase)
        f.create_dataset('azimuth', data=azimuth)
        f.attrs['azimuth_range'] = results['azimuth_range']

        f.create_dataset('elevation_phase', data=elevation_phase)
        f.create_dataset('elevation', data=elevation)
        f.attrs['elevation_range'] = results['elevation_range']

        f.create_dataset('vfs', data=vfs)
        f.create_dataset('magnitude', data=magnitude)

        # Save parameters and version
        f.attrs['analysis_params'] = json.dumps(params)
        from datetime import datetime
        f.attrs['analyzed_at'] = datetime.now().isoformat()
        f.attrs['analysis_version'] = '2.0'  # With visual field conversion
        f.attrs['units'] = 'degrees'  # Visual field maps are in degrees

    logging.info(f"  Results: {results_h5}")

    # Generate figures
    logging.info("\nGenerating figures...")
    generate_analysis_figures(results, figures_dir)

    # Save analysis parameters to session
    session.set_analysis_params(params)

    logging.info("\n" + "=" * 80)
    logging.info("Analysis complete!")
    logging.info(f"  Session: {session_dir}")
    logging.info(f"  Results: {results_h5}")
    logging.info(f"  Figures: {figures_dir}")
    logging.info("=" * 80 + "\n")

    return results


def main():
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description="Analyze ISI acquisition data")
    parser.add_argument("--session", type=str, required=True,
                       help="Session directory containing acquisition data")
    parser.add_argument("--coherence-threshold", type=float, default=0.35,
                       help="Coherence threshold for filtering (default: 0.35)")
    parser.add_argument("--magnitude-threshold", type=float, default=0.05,
                       help="Magnitude threshold for filtering (default: 0.05)")
    parser.add_argument("--smoothing-sigma", type=float, default=3.0,
                       help="Gaussian smoothing sigma for VFS computation (default: 3.0)")
    parser.add_argument("--no-gpu", action="store_true",
                       help="Disable GPU acceleration (use CPU only)")

    args = parser.parse_args()

    params = {
        'coherence_threshold': args.coherence_threshold,
        'magnitude_threshold': args.magnitude_threshold,
        'smoothing_sigma': args.smoothing_sigma
    }

    analyze_session(args.session, params, use_gpu=not args.no_gpu)


if __name__ == "__main__":
    main()
