#!/usr/bin/env python3
"""
Minimal stimulus generation script for ISI experiments.

Pre-generates all 4 directions (LR, RL, TB, BT) using GPU-accelerated rendering
with spherical coordinate transformation for scientific accuracy.

Uses existing PyTorch-based stimulus generator from backend.
"""

import sys
import json
import numpy as np
from pathlib import Path

# Add backend to path
backend_src_path = Path(__file__).resolve().parent / "apps" / "backend" / "src"
sys.path.insert(0, str(backend_src_path))

from parameters.manager import ParameterManager
from stimulus.generator import StimulusGenerator

def main():
    print("=" * 70)
    print("MINIMAL ISI STIMULUS GENERATION")
    print("=" * 70)

    # Load configuration
    param_manager = ParameterManager()

    # Display configuration
    print("\nConfiguration:")
    stimulus_params = param_manager.get_parameter_group("stimulus")
    monitor_params = param_manager.get_parameter_group("monitor")

    print(f"  Bar width: {stimulus_params['bar_width_deg']}°")
    print(f"  Checker size: {stimulus_params['checker_size_deg']}°")
    print(f"  Drift speed: {stimulus_params['drift_speed_deg_per_sec']}°/s")
    print(f"  Contrast: {stimulus_params['contrast']}")
    print(f"  Strobe rate: {stimulus_params['strobe_rate_hz']} Hz")
    print(f"\n  Monitor: {monitor_params['monitor_width_px']}x{monitor_params['monitor_height_px']} @ {monitor_params['monitor_fps']} fps")
    print(f"  Distance: {monitor_params['monitor_distance_cm']} cm")
    print(f"  Physical size: {monitor_params['monitor_width_cm']}x{monitor_params['monitor_height_cm']} cm")
    print(f"  Lateral angle: {monitor_params['monitor_lateral_angle_deg']}°")
    print(f"  Tilt angle: {monitor_params['monitor_tilt_angle_deg']}°")

    # Create output directory in project root
    project_root = Path(__file__).resolve().parent
    output_dir = project_root / "minimal_stimulus_library"
    output_dir.mkdir(exist_ok=True)

    # Initialize stimulus generator
    print("\nInitializing GPU-accelerated stimulus generator...")
    generator = StimulusGenerator(param_manager=param_manager)

    # Generate all 4 directions
    directions = ["LR", "RL", "TB", "BT"]

    print(f"\nGenerating {len(directions)} directions with spherical transform...")
    print("-" * 70)

    for direction in directions:
        print(f"\nDirection: {direction}")

        # Get dataset info (angles, duration, etc.)
        info = generator.get_dataset_info(direction)

        print(f"  Start angle: {info['start_angle']:.1f}°")
        print(f"  End angle: {info['end_angle']:.1f}°")
        print(f"  Total frames: {info['total_frames']}")
        print(f"  Duration: {info['duration_sec']:.2f}s")
        print(f"  Generating frames (GPU-accelerated with spherical transform)...")

        # Generate sweep (all frames for one cycle)
        frames, angles = generator.generate_sweep(direction, output_format="grayscale")

        # Save as compressed numpy arrays
        output_file = output_dir / f"{direction}.npz"
        np.savez_compressed(
            output_file,
            frames=np.array(frames, dtype=np.uint8),
            angles=np.array(angles, dtype=np.float32)
        )

        # Save metadata
        metadata = {
            "direction": direction,
            "num_frames": len(frames),
            "start_angle": float(info['start_angle']),
            "end_angle": float(info['end_angle']),
            "duration_sec": float(info['duration_sec']),
            "fps": int(monitor_params['monitor_fps']),
            "stimulus_params": stimulus_params,
            "monitor_params": monitor_params,
            "spherical_transform": True,  # Critical: includes spherical correction
        }

        metadata_file = output_dir / f"{direction}_metadata.json"
        with open(metadata_file, "w") as f:
            json.dump(metadata, f, indent=2)

        print(f"  [OK] Saved: {output_file.name} ({len(frames)} frames, {info['duration_sec']:.2f}s)")
        print(f"  [OK] Metadata: {metadata_file.name}")

    print("\n" + "=" * 70)
    print(f"GENERATION COMPLETE: {len(directions)} directions saved to {output_dir}")
    print("=" * 70)
    print("\nNext step: Run minimal_run_acquisition.py [num_cycles] to acquire data")
    print("Example: python minimal_run_acquisition.py 10")

if __name__ == "__main__":
    main()
