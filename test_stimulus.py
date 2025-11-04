#!/usr/bin/env python3
"""
Test script for stimulus generation.

Tests GPU-accelerated checkerboard generation and spherical projection.
"""

import logging
import numpy as np
from pathlib import Path

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

from isi.stimulus import StimulusGenerator, StimulusLibrary

def test_stimulus_generation():
    """Test basic stimulus generation"""
    print("=" * 60)
    print("Testing Stimulus Generation")
    print("=" * 60)

    # Initialize generator
    generator = StimulusGenerator()
    print(f"\nUsing device: {generator.device}")

    # Test parameters (small for quick test)
    screen_width_px = 800
    screen_height_px = 600
    screen_width_deg = 90.0
    screen_height_deg = 67.5
    bar_width_deg = 20.0
    step_size_deg = 5.0  # Large step for quick test
    monitor_distance_cm = 15.0
    monitor_width_cm = 52.0
    monitor_height_cm = 32.0

    print(f"\nTest parameters:")
    print(f"  Screen: {screen_width_px}x{screen_height_px} px, {screen_width_deg}x{screen_height_deg} deg")
    print(f"  Bar width: {bar_width_deg} deg")
    print(f"  Step size: {step_size_deg} deg")
    print(f"  Monitor: {monitor_width_cm}x{monitor_height_cm} cm at {monitor_distance_cm} cm")

    # Expected number of frames
    expected_lr_frames = int(screen_width_deg / step_size_deg)
    expected_tb_frames = int(screen_height_deg / step_size_deg)
    print(f"\nExpected frames:")
    print(f"  LR: {expected_lr_frames}")
    print(f"  TB: {expected_tb_frames}")

    # Generate LR sweep
    print("\n" + "-" * 60)
    print("Generating LR sweep...")
    lr_frames = generator.generate_sweep(
        direction="LR",
        bar_width_deg=bar_width_deg,
        screen_width_deg=screen_width_deg,
        screen_height_deg=screen_height_deg,
        step_size_deg=step_size_deg,
        screen_width_px=screen_width_px,
        screen_height_px=screen_height_px,
        monitor_distance_cm=monitor_distance_cm,
        monitor_width_cm=monitor_width_cm,
        monitor_height_cm=monitor_height_cm,
        square_size_px=25,
        luminance_min=0.0,
        luminance_max=1.0,
        background_luminance=0.5
    )

    print(f"Generated LR sweep:")
    print(f"  Shape: {lr_frames.shape}")
    print(f"  Data type: {lr_frames.dtype}")
    print(f"  Min value: {lr_frames.min():.3f}")
    print(f"  Max value: {lr_frames.max():.3f}")
    print(f"  Mean value: {lr_frames.mean():.3f}")

    # Generate TB sweep
    print("\n" + "-" * 60)
    print("Generating TB sweep...")
    tb_frames = generator.generate_sweep(
        direction="TB",
        bar_width_deg=bar_width_deg,
        screen_width_deg=screen_width_deg,
        screen_height_deg=screen_height_deg,
        step_size_deg=step_size_deg,
        screen_width_px=screen_width_px,
        screen_height_px=screen_height_px,
        monitor_distance_cm=monitor_distance_cm,
        monitor_width_cm=monitor_width_cm,
        monitor_height_cm=monitor_height_cm,
        square_size_px=25,
        luminance_min=0.0,
        luminance_max=1.0,
        background_luminance=0.5
    )

    print(f"Generated TB sweep:")
    print(f"  Shape: {tb_frames.shape}")
    print(f"  Data type: {tb_frames.dtype}")
    print(f"  Min value: {tb_frames.min():.3f}")
    print(f"  Max value: {tb_frames.max():.3f}")
    print(f"  Mean value: {tb_frames.mean():.3f}")

    # Create library
    print("\n" + "-" * 60)
    print("Creating stimulus library...")
    library = StimulusLibrary(LR=lr_frames, TB=tb_frames)

    print(f"Library created:")
    print(f"  LR frames: {library.frames_per_sweep_LR}")
    print(f"  TB frames: {library.frames_per_sweep_TB}")

    # Test reversal
    rl_frames = library.get_direction_frames("RL")
    bt_frames = library.get_direction_frames("BT")
    print(f"  RL frames (reversed): {rl_frames.shape[0]}")
    print(f"  BT frames (reversed): {bt_frames.shape[0]}")

    # Verify reversal works correctly
    assert np.array_equal(rl_frames[0], lr_frames[-1]), "RL reversal failed!"
    assert np.array_equal(bt_frames[0], tb_frames[-1]), "BT reversal failed!"
    print("  ✓ Reversal verified")

    # Test save/load
    print("\n" + "-" * 60)
    print("Testing save/load...")
    save_path = Path("data/test_library.npz")
    save_path.parent.mkdir(exist_ok=True)

    library.save(save_path)
    print(f"  Saved to {save_path}")
    print(f"  File size: {save_path.stat().st_size / (1024*1024):.2f} MB")

    # Load and verify
    loaded_library = StimulusLibrary.load(save_path)
    print(f"  Loaded from {save_path}")
    print(f"  LR frames: {loaded_library.frames_per_sweep_LR}")
    print(f"  TB frames: {loaded_library.frames_per_sweep_TB}")

    # Verify data integrity
    assert np.array_equal(library.LR, loaded_library.LR), "LR data mismatch after load!"
    assert np.array_equal(library.TB, loaded_library.TB), "TB data mismatch after load!"
    print("  ✓ Save/load verified")

    # Cleanup
    save_path.unlink()
    print(f"  Cleaned up test file")

    print("\n" + "=" * 60)
    print("✓ All tests passed!")
    print("=" * 60)


if __name__ == "__main__":
    test_stimulus_generation()
