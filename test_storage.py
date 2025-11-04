#!/usr/bin/env python3
"""
Test script for HDF5 storage.

Tests saving and loading session data with full metadata.
"""

import logging
import numpy as np
from pathlib import Path

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

from isi.storage import save_session, load_session
from isi.camera import CameraFrame
from isi.config import ISIConfig, DisplayConfig, StimulusConfig, CameraConfig, AcquisitionConfig
from datetime import datetime

def test_hdf5_storage():
    """Test HDF5 save and load"""
    print("=" * 60)
    print("Testing HDF5 Storage")
    print("=" * 60)

    # Create test data
    print("\nCreating test data...")

    # Create fake camera frames
    num_frames = 10
    frame_shape = (480, 640, 3)
    camera_frames = []
    for i in range(num_frames):
        frame = np.random.randint(0, 256, frame_shape, dtype=np.uint8)
        camera_frame = CameraFrame(
            frame=frame,
            timestamp=i * 0.033,  # 30 FPS
            frame_number=i,
            capture_time=datetime.now()
        )
        camera_frames.append(camera_frame)

    print(f"  Created {num_frames} camera frames, shape: {frame_shape}")

    # Create fake stimulus data
    num_stimulus_frames = 20
    stimulus_timestamps = np.linspace(0, 1.0, num_stimulus_frames)
    stimulus_angles = np.linspace(0, 360, num_stimulus_frames)

    print(f"  Created {num_stimulus_frames} stimulus frames")

    # Create configuration
    config = ISIConfig(
        display=DisplayConfig(
            distance_cm=15.0,
            width_cm=52.0,
            height_cm=32.0,
            fps_measured=60.0
        ),
        stimulus=StimulusConfig(
            bar_width_deg=20.0,
            background_luminance=0.5
        ),
        camera=CameraConfig(
            index=0,
            use_hardware_timestamps=False
        ),
        acquisition=AcquisitionConfig(
            num_cycles=3,
            name="test_session"
        )
    )

    print(f"  Created configuration")

    # Test save
    print("\n" + "-" * 60)
    print("Testing save...")
    save_path = Path("data/test_session.h5")
    save_path.parent.mkdir(exist_ok=True)

    save_session(
        save_path=save_path,
        camera_frames=camera_frames,
        stimulus_timestamps=stimulus_timestamps,
        stimulus_angles=stimulus_angles,
        config=config,
        metadata={'test_key': 'test_value'}
    )

    print(f"  Saved to {save_path}")
    print(f"  File size: {save_path.stat().st_size / (1024*1024):.2f} MB")

    # Test load
    print("\n" + "-" * 60)
    print("Testing load...")

    loaded_data = load_session(save_path)

    print(f"  Loaded from {save_path}")
    print(f"  Camera frames: {loaded_data['camera_frames'].shape}")
    print(f"  Camera timestamps: {len(loaded_data['camera_timestamps'])}")
    print(f"  Stimulus timestamps: {len(loaded_data['stimulus_timestamps'])}")
    print(f"  Stimulus angles: {len(loaded_data['stimulus_angles'])}")

    # Validate data integrity
    print("\n" + "-" * 60)
    print("Validating data integrity...")

    # Check camera frames
    original_frames = np.stack([cf.frame for cf in camera_frames])
    assert np.array_equal(original_frames, loaded_data['camera_frames']), "Camera frames mismatch!"
    print("  ✓ Camera frames match")

    # Check timestamps
    original_timestamps = np.array([cf.timestamp for cf in camera_frames])
    assert np.allclose(original_timestamps, loaded_data['camera_timestamps']), "Camera timestamps mismatch!"
    print("  ✓ Camera timestamps match")

    # Check stimulus data
    assert np.allclose(stimulus_timestamps, loaded_data['stimulus_timestamps']), "Stimulus timestamps mismatch!"
    assert np.allclose(stimulus_angles, loaded_data['stimulus_angles']), "Stimulus angles mismatch!"
    print("  ✓ Stimulus data matches")

    # Check metadata
    metadata = loaded_data['metadata']
    assert metadata['num_camera_frames'] == num_frames
    assert metadata['num_stimulus_frames'] == num_stimulus_frames
    print("  ✓ Metadata matches")

    # Cleanup
    save_path.unlink()
    print(f"\n  Cleaned up test file")

    print("\n" + "=" * 60)
    print("✓ All storage tests passed!")
    print("=" * 60)


if __name__ == "__main__":
    test_hdf5_storage()
