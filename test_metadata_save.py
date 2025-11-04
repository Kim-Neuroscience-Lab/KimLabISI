#!/usr/bin/env python3
"""
Test that frame indices, angles, and generation parameters are saved and loaded correctly.
"""

import sys
sys.path.insert(0, '/Users/Adam/KimLabISI')

import numpy as np
from pathlib import Path
from isi.stimulus import StimulusLibrary
import tempfile
import logging

logging.basicConfig(level=logging.INFO)

print("Testing metadata save/load for stimulus library...")
print("=" * 70)

# Create test data with realistic angles - GRAYSCALE
print("\n1. Creating test stimulus library with metadata...")
num_lr_frames = 100
num_tb_frames = 80

lr_frames = np.random.rand(num_lr_frames, 50, 50).astype(np.float32)  # Single-channel
tb_frames = np.random.rand(num_tb_frames, 50, 50).astype(np.float32)  # Single-channel

# Create realistic angle arrays (LR: azimuth, TB: altitude)
lr_angles = np.linspace(-60, 60, num_lr_frames).astype(np.float32)  # -60° to +60° azimuth
tb_angles = np.linspace(35, -35, num_tb_frames).astype(np.float32)  # +35° to -35° altitude (top to bottom)

# Create generation parameters
generation_params = {
    'bar_width_deg': 20.0,
    'checker_size_deg': 25.0,
    'drift_speed_deg_per_sec': 9.0,
    'step_size_deg': 0.075,
    'screen_width_deg': 120.0,
    'screen_height_deg': 70.0,
    'screen_width_px': 1728,
    'screen_height_px': 1117,
    'monitor_distance_cm': 10.0,
    'monitor_width_cm': 30.0,
    'monitor_height_cm': 20.0,
    'angle_horizontal_deg': 20.0,
    'angle_vertical_deg': 30.0,
    'scale_factor': 1.0,
    'display_fps': 120.0,
}

library = StimulusLibrary(
    LR=lr_frames,
    TB=tb_frames,
    LR_angles=lr_angles,
    TB_angles=tb_angles,
    generation_params=generation_params
)

print(f"   LR: {library.LR.shape}, angles: {lr_angles[0]:.2f}° to {lr_angles[-1]:.2f}°")
print(f"   TB: {library.TB.shape}, angles: {tb_angles[0]:.2f}° to {tb_angles[-1]:.2f}°")
print(f"   Generation params: {len(generation_params)} parameters")

# Create temporary directory for test
with tempfile.TemporaryDirectory() as tmpdir:
    base_path = Path(tmpdir) / "test_stimulus"

    print(f"\n2. Saving with metadata...")
    lr_path, tb_path = library.save(base_path)

    print(f"   Files created:")
    print(f"     - {lr_path.name}")
    print(f"     - {tb_path.name}")

    # Inspect file contents
    print(f"\n3. Inspecting saved file contents...")
    lr_data = np.load(lr_path, allow_pickle=True)
    tb_data = np.load(tb_path, allow_pickle=True)

    print(f"   LR file contains:")
    for key in lr_data.files:
        item = lr_data[key]
        if isinstance(item, np.ndarray):
            print(f"     - {key}: shape={item.shape}, dtype={item.dtype}")
        else:
            print(f"     - {key}: {type(item)}")

    print(f"   TB file contains:")
    for key in tb_data.files:
        item = tb_data[key]
        if isinstance(item, np.ndarray):
            print(f"     - {key}: shape={item.shape}, dtype={item.dtype}")
        else:
            print(f"     - {key}: {type(item)}")

    print(f"\n4. Loading with metadata...")
    loaded_library = StimulusLibrary.load(base_path)

    # Verify frames
    print(f"\n5. Verifying frames...")
    assert np.allclose(library.LR, loaded_library.LR), "LR frames do not match"
    assert np.allclose(library.TB, loaded_library.TB), "TB frames do not match"
    print(f"   ✓ Frames match")

    # Verify angles
    print(f"\n6. Verifying angles...")
    assert loaded_library.LR_angles is not None, "LR angles not loaded"
    assert loaded_library.TB_angles is not None, "TB angles not loaded"
    assert np.allclose(library.LR_angles, loaded_library.LR_angles), "LR angles do not match"
    assert np.allclose(library.TB_angles, loaded_library.TB_angles), "TB angles do not match"
    print(f"   ✓ LR angles: {loaded_library.LR_angles[0]:.2f}° to {loaded_library.LR_angles[-1]:.2f}°")
    print(f"   ✓ TB angles: {loaded_library.TB_angles[0]:.2f}° to {loaded_library.TB_angles[-1]:.2f}°")

    # Verify generation parameters
    print(f"\n7. Verifying generation parameters...")
    assert loaded_library.generation_params is not None, "Generation params not loaded"
    for key, value in generation_params.items():
        assert key in loaded_library.generation_params, f"Parameter {key} missing"
        loaded_value = loaded_library.generation_params[key]
        if isinstance(value, float):
            assert np.isclose(value, loaded_value), f"Parameter {key} mismatch: {value} != {loaded_value}"
        else:
            assert value == loaded_value, f"Parameter {key} mismatch: {value} != {loaded_value}"
    print(f"   ✓ All {len(generation_params)} parameters verified")

    # Test reversed directions (RL and BT)
    print(f"\n8. Testing reversed direction angles...")
    rl_frames = loaded_library.get_direction_frames("RL")
    rl_angles = loaded_library.get_direction_angles("RL")
    bt_frames = loaded_library.get_direction_frames("BT")
    bt_angles = loaded_library.get_direction_angles("BT")

    # Verify RL is reversed LR
    assert np.allclose(rl_frames, loaded_library.LR[::-1]), "RL frames not reversed"
    assert np.allclose(rl_angles, loaded_library.LR_angles[::-1]), "RL angles not reversed"
    print(f"   ✓ RL: angles reversed from {rl_angles[0]:.2f}° to {rl_angles[-1]:.2f}°")

    # Verify BT is reversed TB
    assert np.allclose(bt_frames, loaded_library.TB[::-1]), "BT frames not reversed"
    assert np.allclose(bt_angles, loaded_library.TB_angles[::-1]), "BT angles not reversed"
    print(f"   ✓ BT: angles reversed from {bt_angles[0]:.2f}° to {bt_angles[-1]:.2f}°")

    # Verify frame-to-angle correspondence
    print(f"\n9. Verifying frame-to-angle correspondence...")
    print(f"   LR:")
    print(f"     Frame 0   → {loaded_library.LR_angles[0]:.2f}° (leftmost)")
    print(f"     Frame {num_lr_frames-1}  → {loaded_library.LR_angles[-1]:.2f}° (rightmost)")
    print(f"   RL (reversed):")
    print(f"     Frame 0   → {rl_angles[0]:.2f}° (rightmost)")
    print(f"     Frame {num_lr_frames-1}  → {rl_angles[-1]:.2f}° (leftmost)")
    print(f"   TB:")
    print(f"     Frame 0   → {loaded_library.TB_angles[0]:.2f}° (topmost)")
    print(f"     Frame {num_tb_frames-1}  → {loaded_library.TB_angles[-1]:.2f}° (bottommost)")
    print(f"   BT (reversed):")
    print(f"     Frame 0   → {bt_angles[0]:.2f}° (bottommost)")
    print(f"     Frame {num_tb_frames-1}  → {bt_angles[-1]:.2f}° (topmost)")

print("\n" + "=" * 70)
print("✓ All metadata tests passed!")
print("\nSummary:")
print("  ✓ Frame indices saved implicitly (0 to N-1)")
print("  ✓ Stimulus angles saved for each frame")
print("  ✓ Generation parameters saved for reproducibility")
print("  ✓ Reversed directions (RL, BT) have correctly reversed angles")
print("  ✓ Frame-to-angle correspondence maintained")
print("\nCRITICAL: This metadata is essential for Fourier analysis!")
print("  - Each frame index maps to a specific stimulus angle")
print("  - Analysis pipeline can now correlate pixel responses with stimulus position")
