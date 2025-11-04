#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Test CameraManager timestamp extraction with PCO camera.

This test validates that the timestamp fix in camera/manager.py works correctly
when integrated with the full CameraManager class.
"""

import sys
import os
import time
import logging

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Add backend to path
backend_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..'))
sys.path.insert(0, os.path.join(backend_path, 'src'))

def test_camera_manager_timestamps():
    """Test CameraManager timestamp extraction."""
    print("=" * 70)
    print("CAMERA MANAGER TIMESTAMP TEST")
    print("=" * 70)

    # Import after path setup
    from camera.manager import CameraManager

    # Create camera manager (minimal dependencies - no config needed for this test)
    print("\n[1/5] Creating CameraManager...")
    try:
        camera_manager = CameraManager(
            config=None,  # Not needed for timestamp test
            ipc=None,  # Not needed for timestamp test
            shared_memory=None,  # Not needed for timestamp test
            synchronization_tracker=None  # Not needed for timestamp test
        )
        print("  CameraManager initialized")
    except Exception as e:
        print(f"  ERROR: Failed to create CameraManager: {e}")
        import traceback
        traceback.print_exc()
        return False

    # Detect cameras
    print("\n[2/5] Detecting cameras...")
    try:
        cameras = camera_manager.detect_cameras()
        if not cameras:
            print("  ERROR: No cameras detected")
            return False

        pco_camera = next((c for c in cameras if c.backend == "PCO SDK"), None)
        if not pco_camera:
            print("  ERROR: No PCO camera detected")
            print(f"  Available cameras: {[c.name for c in cameras]}")
            return False

        print(f"  Detected PCO camera: {pco_camera.name}")
        print(f"    Index: {pco_camera.index}")
        print(f"    Backend: {pco_camera.backend}")
    except Exception as e:
        print(f"  ERROR: Camera detection failed: {e}")
        import traceback
        traceback.print_exc()
        return False

    # Open PCO camera
    print("\n[3/5] Opening PCO camera...")
    try:
        success = camera_manager.open_camera(pco_camera.index)
        if not success:
            print("  ERROR: Failed to open camera")
            return False
        print("  Camera opened successfully")
    except Exception as e:
        print(f"  ERROR: Failed to open camera: {e}")
        import traceback
        traceback.print_exc()
        return False

    # Capture frames and test timestamp extraction
    print("\n[4/5] Testing timestamp extraction (10 frames)...")
    print("-" * 70)

    try:
        prev_timestamp_us = None
        intervals_ms = []
        errors = []

        for i in range(10):
            # Capture frame with metadata
            result = camera_manager.capture_frame()

            if result is None:
                errors.append(f"Frame {i+1}: capture_frame() returned None")
                continue

            frame, metadata = result

            # Extract timestamp
            timestamp_us = camera_manager.get_camera_hardware_timestamp_us(metadata)

            if timestamp_us is None:
                errors.append(f"Frame {i+1}: timestamp extraction returned None")
                continue

            # Calculate interval
            if prev_timestamp_us is not None:
                interval_us = timestamp_us - prev_timestamp_us
                interval_ms = interval_us / 1000.0
                intervals_ms.append(interval_ms)

                # Validate interval
                if interval_ms < 0.01:  # Less than 10 microseconds
                    errors.append(
                        f"Frame {i+1}: Interval too small ({interval_ms:.6f} ms) - "
                        f"timestamp bug still present!"
                    )
                elif interval_ms > 200:  # More than 200ms
                    errors.append(
                        f"Frame {i+1}: Interval too large ({interval_ms:.2f} ms) - "
                        f"possible frame drop"
                    )

                # Print status
                status = "OK" if 10 < interval_ms < 200 else "ERROR"
                print(f"  Frame {i+1:2d}: {timestamp_us:15d} μs | "
                      f"Interval: {interval_ms:6.2f} ms | {status}")
            else:
                print(f"  Frame {i+1:2d}: {timestamp_us:15d} μs | (first frame)")

            prev_timestamp_us = timestamp_us
            time.sleep(0.05)  # 50ms delay between captures

    except Exception as e:
        print(f"\n  ERROR during timestamp testing: {e}")
        import traceback
        traceback.print_exc()
        errors.append(str(e))
    finally:
        # Cleanup
        print("\n[5/5] Cleanup...")
        try:
            camera_manager.close_camera()
            print("  Camera closed")
        except Exception as e:
            print(f"  WARNING: Error closing camera: {e}")

    # Analysis
    print("\n" + "=" * 70)
    print("ANALYSIS")
    print("=" * 70)

    if errors:
        print(f"\nERRORS ({len(errors)}):")
        for error in errors:
            print(f"  - {error}")

    if intervals_ms:
        print(f"\nInterval Statistics ({len(intervals_ms)} frames):")
        print(f"  Min:  {min(intervals_ms):6.2f} ms")
        print(f"  Max:  {max(intervals_ms):6.2f} ms")
        print(f"  Mean: {sum(intervals_ms) / len(intervals_ms):6.2f} ms")

        # Check for timestamp bug
        if min(intervals_ms) < 0.01:
            print("\n✗ CRITICAL BUG: Timestamps show near-zero intervals!")
            print("  The timestamp extraction fix did NOT work.")
            return False
        else:
            print("\n✓ Timestamps valid (no near-zero intervals)")

    # Final verdict
    print("\n" + "=" * 70)
    if not errors and intervals_ms and min(intervals_ms) > 0.01:
        print("✓ TEST PASSED")
        print("  Camera timestamp extraction is working correctly")
        return True
    else:
        print("✗ TEST FAILED")
        print("  Camera timestamp extraction has issues")
        return False

if __name__ == "__main__":
    # Fix Windows console encoding
    if sys.platform == 'win32':
        os.system('chcp 65001 >nul')
        if hasattr(sys.stdout, 'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8')

    success = test_camera_manager_timestamps()
    sys.exit(0 if success else 1)
