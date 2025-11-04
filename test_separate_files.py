#!/usr/bin/env python3
"""
Test saving and loading stimulus library as separate files per direction.
"""

import sys
sys.path.insert(0, '/Users/Adam/KimLabISI')

import numpy as np
from pathlib import Path
from isi.stimulus import StimulusLibrary
import tempfile
import logging

logging.basicConfig(level=logging.INFO)

print("Testing separate file save/load for stimulus library...")
print("=" * 70)

# Create test data (small frames for quick test) - GRAYSCALE
print("\n1. Creating test stimulus library...")
lr_frames = np.random.rand(100, 50, 50).astype(np.float32)  # Single-channel
tb_frames = np.random.rand(80, 50, 50).astype(np.float32)   # Single-channel

# Create angle arrays
lr_angles = np.linspace(-60, 60, 100).astype(np.float32)
tb_angles = np.linspace(35, -35, 80).astype(np.float32)

library = StimulusLibrary(LR=lr_frames, TB=tb_frames, LR_angles=lr_angles, TB_angles=tb_angles)
print(f"   LR: {library.LR.shape} ({library.LR.nbytes / 1024 / 1024:.2f} MB)")
print(f"   TB: {library.TB.shape} ({library.TB.nbytes / 1024 / 1024:.2f} MB)")

# Create temporary directory for test
with tempfile.TemporaryDirectory() as tmpdir:
    base_path = Path(tmpdir) / "test_stimulus"

    print(f"\n2. Saving to separate files...")
    print(f"   Base path: {base_path}")

    lr_path, tb_path = library.save(base_path)

    print(f"   Created files:")
    print(f"     - {lr_path.name} ({lr_path.stat().st_size / 1024:.1f} KB)")
    print(f"     - {tb_path.name} ({tb_path.stat().st_size / 1024:.1f} KB)")

    # Verify files exist
    assert lr_path.exists(), f"LR file not created: {lr_path}"
    assert tb_path.exists(), f"TB file not created: {tb_path}"
    print(f"   ✓ Both files created successfully")

    print(f"\n3. Loading from base path...")
    loaded_library = StimulusLibrary.load(base_path)

    print(f"   Loaded:")
    print(f"     LR: {loaded_library.LR.shape}")
    print(f"     TB: {loaded_library.TB.shape}")

    # Verify data integrity
    print(f"\n4. Verifying data integrity...")
    lr_match = np.allclose(library.LR, loaded_library.LR)
    tb_match = np.allclose(library.TB, loaded_library.TB)

    print(f"   LR frames match: {lr_match}")
    print(f"   TB frames match: {tb_match}")

    assert lr_match, "LR frames do not match!"
    assert tb_match, "TB frames do not match!"
    print(f"   ✓ All data verified successfully")

    # Test loading from LR file directly
    print(f"\n5. Testing load from LR file path...")
    loaded_from_lr = StimulusLibrary.load(lr_path)
    assert np.allclose(library.LR, loaded_from_lr.LR), "Load from LR path failed"
    assert np.allclose(library.TB, loaded_from_lr.TB), "Load from LR path failed"
    print(f"   ✓ Loading from LR file works")

    # Test loading from TB file directly
    print(f"\n6. Testing load from TB file path...")
    loaded_from_tb = StimulusLibrary.load(tb_path)
    assert np.allclose(library.LR, loaded_from_tb.LR), "Load from TB path failed"
    assert np.allclose(library.TB, loaded_from_tb.TB), "Load from TB path failed"
    print(f"   ✓ Loading from TB file works")

    # Test that RL and BT are correct reversals
    print(f"\n7. Testing direction reversals (RL, BT)...")
    rl_frames = loaded_library.get_direction_frames("RL")
    bt_frames = loaded_library.get_direction_frames("BT")

    assert np.allclose(rl_frames, library.LR[::-1]), "RL is not reversed LR"
    assert np.allclose(bt_frames, library.TB[::-1]), "BT is not reversed TB"
    print(f"   ✓ RL and BT correctly derived from reversals")

print("\n" + "=" * 70)
print("✓ All tests passed!")
print("\nSummary:")
print("  - Stimulus library saves as separate _LR.npz and _TB.npz files")
print("  - Each file contains a single cycle of that direction")
print("  - Loading works from base path or either direction file")
print("  - RL and BT are derived by reversing LR and TB at runtime")
print("  - No data loss during save/load cycle")
