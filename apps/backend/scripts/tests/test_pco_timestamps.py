#!/usr/bin/env python3
"""Test PCO camera hardware timestamp extraction."""

import sys
import time
from pathlib import Path

# Add backend to path
backend_path = Path(__file__).parent.parent.parent / "src"
sys.path.insert(0, str(backend_path))

from camera.manager import CameraManager
from config import Config

def test_pco_timestamp_extraction():
    """Test that PCO timestamps are extracted and incrementing."""
    print("=" * 60)
    print("Test: PCO Hardware Timestamp Extraction")
    print("=" * 60)

    # Initialize camera manager
    config = Config()
    camera_manager = CameraManager(config=config, data_recorder=None, ipc_manager=None)

    try:
        # Detect and start camera
        cameras = camera_manager.detect_cameras()
        if not cameras:
            print("ERROR: No cameras detected")
            return False

        pco_cameras = [c for c in cameras if 'pco' in c['name'].lower()]
        if not pco_cameras:
            print("ERROR: No PCO camera detected")
            print(f"Available cameras: {cameras}")
            return False

        print(f"\n✓ Found PCO camera: {pco_cameras[0]['name']}")

        # Start camera
        camera_manager.start_camera(pco_cameras[0]['index'])
        print("✓ Camera started")

        # Capture 10 frames and check timestamps
        timestamps = []
        frames_captured = 0

        print("\nCapturing 10 frames to test timestamps...")
        for i in range(10):
            frame_data = camera_manager.capture_frame()

            if frame_data is None:
                print(f"ERROR: Frame {i+1} capture returned None")
                continue

            # Check if tuple or just frame
            if isinstance(frame_data, tuple):
                frame, metadata = frame_data
            else:
                print(f"ERROR: capture_frame() returned {type(frame_data)}, expected tuple")
                return False

            # Extract hardware timestamp
            hw_timestamp = camera_manager.get_camera_hardware_timestamp_us(metadata)

            if hw_timestamp is None:
                print(f"ERROR: Frame {i+1} has no hardware timestamp")
                print(f"  Metadata type: {type(metadata)}")
                print(f"  Metadata keys: {metadata.keys() if hasattr(metadata, 'keys') else 'N/A'}")
                print(f"  Metadata content: {metadata}")
                return False

            timestamps.append(hw_timestamp)
            frames_captured += 1

            # Print timestamp info
            if len(timestamps) > 1:
                interval_ms = (timestamps[-1] - timestamps[-2]) / 1000.0
                status = "✓" if 20.0 < interval_ms < 50.0 else "✗"
                print(f"Frame {i+1}: timestamp={hw_timestamp} μs (Δ={interval_ms:.2f}ms) {status}")
            else:
                print(f"Frame {i+1}: timestamp={hw_timestamp} μs")

            time.sleep(0.05)  # Small delay between captures

        # Validate timestamps
        print("\n" + "=" * 60)
        print("Validation:")
        print("=" * 60)

        if frames_captured < 10:
            print(f"FAIL: Only captured {frames_captured}/10 frames")
            return False

        # Check all timestamps are unique
        if len(set(timestamps)) != len(timestamps):
            print("FAIL: Timestamps are not unique (some duplicates)")
            print(f"Unique timestamps: {len(set(timestamps))}/{len(timestamps)}")
            duplicate_count = len(timestamps) - len(set(timestamps))
            print(f"Number of duplicates: {duplicate_count}")
            return False

        print(f"✓ All timestamps unique ({len(timestamps)} frames)")

        # Check timestamps are monotonically increasing
        for i in range(1, len(timestamps)):
            if timestamps[i] <= timestamps[i-1]:
                print(f"FAIL: Timestamp {i} not increasing: {timestamps[i-1]} -> {timestamps[i]}")
                return False

        print("✓ Timestamps monotonically increasing")

        # Check intervals are reasonable (20-50ms for 30 FPS)
        intervals_ms = [(timestamps[i] - timestamps[i-1]) / 1000.0 for i in range(1, len(timestamps))]
        avg_interval = sum(intervals_ms) / len(intervals_ms)
        min_interval = min(intervals_ms)
        max_interval = max(intervals_ms)

        print(f"✓ Average interval: {avg_interval:.2f}ms")
        print(f"  Min interval: {min_interval:.2f}ms")
        print(f"  Max interval: {max_interval:.2f}ms")

        if not (20.0 < avg_interval < 50.0):
            print(f"FAIL: Average interval {avg_interval:.2f}ms not in expected range (20-50ms)")
            return False

        print("✓ Intervals within expected range")

        print("\n" + "=" * 60)
        print("PASS: PCO hardware timestamp extraction working correctly")
        print("=" * 60)
        return True

    except Exception as e:
        print(f"\nERROR: Test failed with exception: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        camera_manager.stop_camera()
        print("\n✓ Camera stopped")

if __name__ == "__main__":
    success = test_pco_timestamp_extraction()
    sys.exit(0 if success else 1)
