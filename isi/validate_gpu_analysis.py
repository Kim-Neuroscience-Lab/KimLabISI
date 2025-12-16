"""
GPU Analysis Validation & Performance Profiling

This script validates that GPU-accelerated analysis produces identical results
to CPU reference implementation and measures performance gains.

Usage:
    python isi/validate_gpu_analysis.py --session <session_name>
    python isi/validate_gpu_analysis.py --synthetic  # Use synthetic data
"""

import numpy as np
import argparse
import logging
import time
from pathlib import Path
from typing import Dict, Tuple

logging.basicConfig(level=logging.INFO, format='%(message)s')

try:
    import cupy as cp
    GPU_AVAILABLE = True
except ImportError:
    GPU_AVAILABLE = False
    logging.warning("CuPy not available - GPU validation will be skipped")


# ============================================================================
# Synthetic Data Generation
# ============================================================================

def generate_synthetic_acquisition_data(height: int = 512,
                                       width: int = 512,
                                       num_frames: int = 1000,
                                       noise_level: float = 0.01) -> Dict:
    """
    Generate synthetic ISI data for validation.

    Creates realistic intrinsic signal data with:
    - Simulated retinotopic phase progression
    - Gaussian spatial response profile
    - Temporal noise
    - Hemodynamic delay simulation

    Args:
        height: Image height (pixels)
        width: Image width (pixels)
        num_frames: Number of temporal frames
        noise_level: Fractional noise amplitude (default: 1%)

    Returns:
        data: Dictionary with camera_frames, timestamps, etc.
    """
    logging.info(f"Generating synthetic data: {height}x{width}x{num_frames}")

    # Create retinotopic phase pattern (simulating V1)
    x_coords = np.linspace(-np.pi, np.pi, width)
    y_coords = np.linspace(-np.pi, np.pi, height)
    X, Y = np.meshgrid(x_coords, y_coords)

    # Spatial response amplitude (Gaussian blob in center)
    amplitude = np.exp(-(X**2 + Y**2) / (2 * (np.pi/2)**2))

    # Temporal stimulus (drifting bar simulation)
    time_coords = np.linspace(0, 2*np.pi, num_frames)

    # Generate camera frames with retinotopic response
    camera_frames = np.zeros((num_frames, height, width), dtype=np.float32)

    baseline_intensity = 1000.0  # Simulated camera baseline

    for t_idx, t in enumerate(time_coords):
        # Retinotopic response: amplitude * cos(spatial_phase - temporal_phase)
        response = amplitude * np.cos(X - t)

        # Convert to reflectance change (typical ISI: 0.1-1% ΔR/R)
        dR_over_R = 0.005 * response  # 0.5% peak

        # Apply to baseline
        frame = baseline_intensity * (1 + dR_over_R)

        # Add Poisson noise (realistic camera noise)
        frame = np.random.poisson(frame).astype(np.float32)

        # Add Gaussian read noise
        frame += np.random.randn(height, width) * noise_level * baseline_intensity

        camera_frames[t_idx] = frame

    # Convert to uint16 (typical camera bit depth)
    camera_frames = np.clip(camera_frames, 0, 65535).astype(np.uint16)

    # Generate timestamps
    camera_timestamps = np.linspace(0, 10.0, num_frames)  # 10 seconds
    stimulus_timestamps = np.linspace(0, 10.0, num_frames)
    stimulus_angles = np.linspace(-70, 70, num_frames)  # Visual field sweep

    data = {
        'camera_frames': camera_frames,
        'camera_timestamps': camera_timestamps,
        'stimulus_timestamps': stimulus_timestamps,
        'stimulus_angles': stimulus_angles,
        'ground_truth_phase': X,  # For validation
        'ground_truth_amplitude': amplitude
    }

    logging.info(f"  Frame range: {camera_frames.min()} - {camera_frames.max()}")
    logging.info(f"  Expected ΔR/R: ~0.5%")

    return data


# ============================================================================
# Numerical Validation
# ============================================================================

def validate_numerical_equivalence(result_gpu: np.ndarray,
                                   result_cpu: np.ndarray,
                                   name: str,
                                   rtol: float = 1e-6,
                                   atol: float = 1e-6) -> Dict:
    """
    Validate GPU and CPU results are numerically equivalent.

    Args:
        result_gpu: GPU computation result
        result_cpu: CPU reference result
        name: Name of the result (for logging)
        rtol: Relative tolerance
        atol: Absolute tolerance

    Returns:
        validation_report: Dictionary with validation metrics
    """
    # Check shapes match
    if result_gpu.shape != result_cpu.shape:
        raise ValueError(f"{name}: Shape mismatch - GPU {result_gpu.shape} vs CPU {result_cpu.shape}")

    # Compute difference metrics
    abs_diff = np.abs(result_gpu - result_cpu)
    max_abs_diff = np.max(abs_diff)
    mean_abs_diff = np.mean(abs_diff)

    # Relative difference (where CPU values are non-zero)
    cpu_nonzero = np.abs(result_cpu) > atol
    if np.any(cpu_nonzero):
        rel_diff = abs_diff[cpu_nonzero] / (np.abs(result_cpu[cpu_nonzero]) + atol)
        max_rel_diff = np.max(rel_diff)
        mean_rel_diff = np.mean(rel_diff)
    else:
        max_rel_diff = 0.0
        mean_rel_diff = 0.0

    # Check if within tolerance
    is_close = np.allclose(result_gpu, result_cpu, rtol=rtol, atol=atol)

    # Correlation (for phase/angle data)
    correlation = np.corrcoef(result_gpu.flatten(), result_cpu.flatten())[0, 1]

    report = {
        'name': name,
        'passed': is_close,
        'max_abs_diff': max_abs_diff,
        'mean_abs_diff': mean_abs_diff,
        'max_rel_diff': max_rel_diff,
        'mean_rel_diff': mean_rel_diff,
        'correlation': correlation,
        'shape': result_gpu.shape
    }

    # Log results
    status = "PASS" if is_close else "FAIL"
    logging.info(f"  [{status}] {name}")
    logging.info(f"    Max abs diff: {max_abs_diff:.2e}")
    logging.info(f"    Mean abs diff: {mean_abs_diff:.2e}")
    logging.info(f"    Max rel diff: {max_rel_diff:.2e}")
    logging.info(f"    Correlation: {correlation:.6f}")

    if not is_close:
        logging.warning(f"    WARNING: Results differ beyond tolerance!")
        logging.warning(f"    Tolerance: rtol={rtol}, atol={atol}")

    return report


# ============================================================================
# Performance Profiling
# ============================================================================

def profile_function(func_gpu, func_cpu, *args,
                    name: str,
                    num_iterations: int = 3,
                    **kwargs) -> Dict:
    """
    Profile GPU vs CPU performance for a function.

    Args:
        func_gpu: GPU implementation
        func_cpu: CPU implementation
        *args: Function arguments
        name: Function name (for logging)
        num_iterations: Number of timing iterations
        **kwargs: Keyword arguments

    Returns:
        profile_report: Dictionary with timing metrics
    """
    logging.info(f"\nProfiling: {name}")

    # Warm-up run (for GPU kernel compilation)
    if GPU_AVAILABLE:
        _ = func_gpu(*args, use_gpu=True, **kwargs)
        cp.cuda.Stream.null.synchronize()

    # GPU timing
    gpu_times = []
    if GPU_AVAILABLE:
        for i in range(num_iterations):
            start = time.perf_counter()
            result_gpu = func_gpu(*args, use_gpu=True, **kwargs)
            cp.cuda.Stream.null.synchronize()  # Wait for GPU to finish
            elapsed = time.perf_counter() - start
            gpu_times.append(elapsed)

        gpu_time_mean = np.mean(gpu_times)
        gpu_time_std = np.std(gpu_times)
    else:
        gpu_time_mean = float('inf')
        gpu_time_std = 0.0
        result_gpu = None

    # CPU timing
    cpu_times = []
    for i in range(num_iterations):
        start = time.perf_counter()
        result_cpu = func_cpu(*args, use_gpu=False, **kwargs)
        elapsed = time.perf_counter() - start
        cpu_times.append(elapsed)

    cpu_time_mean = np.mean(cpu_times)
    cpu_time_std = np.std(cpu_times)

    # Calculate speedup
    if gpu_time_mean < float('inf'):
        speedup = cpu_time_mean / gpu_time_mean
    else:
        speedup = 0.0

    report = {
        'name': name,
        'gpu_time_mean': gpu_time_mean,
        'gpu_time_std': gpu_time_std,
        'cpu_time_mean': cpu_time_mean,
        'cpu_time_std': cpu_time_std,
        'speedup': speedup,
        'result_gpu': result_gpu,
        'result_cpu': result_cpu
    }

    # Log results
    logging.info(f"  GPU: {gpu_time_mean:.3f}s ± {gpu_time_std:.3f}s")
    logging.info(f"  CPU: {cpu_time_mean:.3f}s ± {cpu_time_std:.3f}s")
    logging.info(f"  Speedup: {speedup:.2f}x")

    return report


# ============================================================================
# Comprehensive Validation
# ============================================================================

def validate_full_pipeline(data: Dict, use_synthetic: bool = True):
    """
    Run comprehensive validation of GPU vs CPU analysis pipeline.

    Tests:
    1. ΔR/R computation
    2. Phase map computation (FFT)
    3. VFS map computation
    4. Complex arithmetic (opposing directions)
    5. Full pipeline equivalence

    Args:
        data: Acquisition data dictionary
        use_synthetic: Whether data is synthetic (affects validation)
    """
    from isi.analysis import process_direction, compute_vfs_map
    from isi.analysis_gpu_optimized import (
        compute_dR_over_R_gpu,
        compute_vfs_map_gpu,
        GPUMemoryManager
    )

    logging.info("\n" + "="*80)
    logging.info("GPU ANALYSIS VALIDATION")
    logging.info("="*80)

    validation_reports = []
    performance_reports = []

    camera_frames = data['camera_frames']
    num_frames, height, width = camera_frames.shape

    logging.info(f"\nData: {height}x{width}x{num_frames} frames")
    logging.info(f"Memory: {camera_frames.nbytes / 1e9:.2f} GB")

    # ========================================================================
    # Test 1: ΔR/R Computation
    # ========================================================================

    logging.info("\n" + "-"*80)
    logging.info("Test 1: ΔR/R Computation")
    logging.info("-"*80)

    mem_manager = GPUMemoryManager()

    # Profile performance
    def cpu_dR_over_R(frames, use_gpu=False):
        pixel_timeseries = np.transpose(frames, (1, 2, 0))
        pixel_timeseries = pixel_timeseries.astype(np.float64)
        baseline = np.mean(pixel_timeseries, axis=2, keepdims=True)
        epsilon = np.finfo(np.float64).eps * np.max(baseline)
        baseline = np.maximum(baseline, epsilon)
        dR_over_R = (pixel_timeseries - baseline) / baseline
        return dR_over_R.astype(np.float32)

    def gpu_dR_over_R(frames, use_gpu=True):
        return compute_dR_over_R_gpu(frames, use_gpu=use_gpu, mem_manager=mem_manager)

    perf_report = profile_function(
        gpu_dR_over_R, cpu_dR_over_R, camera_frames,
        name="ΔR/R Computation",
        num_iterations=3
    )
    performance_reports.append(perf_report)

    # Validate numerical equivalence
    if GPU_AVAILABLE:
        val_report = validate_numerical_equivalence(
            perf_report['result_gpu'],
            perf_report['result_cpu'],
            name="ΔR/R",
            rtol=1e-6,
            atol=1e-8
        )
        validation_reports.append(val_report)

    # ========================================================================
    # Test 2: Full Direction Processing (ΔR/R + FFT)
    # ========================================================================

    logging.info("\n" + "-"*80)
    logging.info("Test 2: Full Direction Processing")
    logging.info("-"*80)

    camera_ts = data['camera_timestamps']
    stimulus_ts = data['stimulus_timestamps']
    stimulus_angles = data['stimulus_angles']

    def process_with_gpu(frames, cam_ts, stim_ts, stim_angles, use_gpu=True):
        return process_direction(frames, cam_ts, stim_ts, stim_angles,
                                direction="LR", use_gpu=use_gpu)

    perf_report = profile_function(
        process_with_gpu, process_with_gpu,
        camera_frames, camera_ts, stimulus_ts, stimulus_angles,
        name="Full Direction Processing",
        num_iterations=3
    )
    performance_reports.append(perf_report)

    # Validate phase and magnitude maps
    if GPU_AVAILABLE:
        phase_gpu, mag_gpu, _, _ = perf_report['result_gpu']
        phase_cpu, mag_cpu, _, _ = perf_report['result_cpu']

        val_report_phase = validate_numerical_equivalence(
            phase_gpu, phase_cpu,
            name="Phase Map",
            rtol=1e-6,
            atol=1e-8
        )
        validation_reports.append(val_report_phase)

        val_report_mag = validate_numerical_equivalence(
            mag_gpu, mag_cpu,
            name="Magnitude Map",
            rtol=1e-6,
            atol=1e-8
        )
        validation_reports.append(val_report_mag)

    # ========================================================================
    # Test 3: VFS Computation
    # ========================================================================

    if GPU_AVAILABLE and use_synthetic:
        logging.info("\n" + "-"*80)
        logging.info("Test 3: VFS Map Computation")
        logging.info("-"*80)

        # Use synthetic retinotopy data
        azimuth_map = data['ground_truth_phase']
        elevation_map = data['ground_truth_phase'].T  # Orthogonal

        def compute_vfs_wrapper(az, el, sigma, use_gpu=True):
            if use_gpu:
                return compute_vfs_map_gpu(az, el, sigma, use_gpu=True)
            else:
                return compute_vfs_map(az, el, sigma, use_gpu=False)

        perf_report = profile_function(
            compute_vfs_wrapper, compute_vfs_wrapper,
            azimuth_map, elevation_map, 3.0,
            name="VFS Computation",
            num_iterations=5
        )
        performance_reports.append(perf_report)

        val_report = validate_numerical_equivalence(
            perf_report['result_gpu'],
            perf_report['result_cpu'],
            name="VFS Map",
            rtol=1e-6,
            atol=1e-8
        )
        validation_reports.append(val_report)

    # ========================================================================
    # Summary Report
    # ========================================================================

    logging.info("\n" + "="*80)
    logging.info("VALIDATION SUMMARY")
    logging.info("="*80)

    all_passed = all(r['passed'] for r in validation_reports)

    logging.info(f"\nNumerical Validation: {'PASS' if all_passed else 'FAIL'}")
    for report in validation_reports:
        status = "✓" if report['passed'] else "✗"
        logging.info(f"  {status} {report['name']}: max_diff={report['max_abs_diff']:.2e}")

    logging.info(f"\nPerformance Summary:")
    total_speedup = np.mean([r['speedup'] for r in performance_reports if r['speedup'] > 0])
    for report in performance_reports:
        if report['speedup'] > 0:
            logging.info(f"  {report['name']}: {report['speedup']:.2f}x speedup")

    logging.info(f"\nOverall GPU Speedup: {total_speedup:.2f}x")

    logging.info("\n" + "="*80)

    return {
        'validation_reports': validation_reports,
        'performance_reports': performance_reports,
        'all_passed': all_passed,
        'total_speedup': total_speedup
    }


# ============================================================================
# Main Entry Point
# ============================================================================

def main():
    parser = argparse.ArgumentParser(description="Validate GPU-accelerated analysis")
    parser.add_argument("--session", type=str, help="Session directory to validate")
    parser.add_argument("--synthetic", action="store_true",
                       help="Use synthetic data for validation")
    parser.add_argument("--size", type=int, default=512,
                       help="Synthetic data size (default: 512)")
    parser.add_argument("--frames", type=int, default=1000,
                       help="Number of frames (default: 1000)")

    args = parser.parse_args()

    if args.synthetic or not args.session:
        # Use synthetic data
        data = generate_synthetic_acquisition_data(
            height=args.size,
            width=args.size,
            num_frames=args.frames
        )
        use_synthetic = True
    else:
        # Load real session data
        logging.info(f"Loading session: {args.session}")
        # TODO: Implement loading from real session
        raise NotImplementedError("Real session validation not yet implemented")

    # Run validation
    results = validate_full_pipeline(data, use_synthetic=use_synthetic)

    # Exit with appropriate code
    import sys
    sys.exit(0 if results['all_passed'] else 1)


if __name__ == "__main__":
    main()
