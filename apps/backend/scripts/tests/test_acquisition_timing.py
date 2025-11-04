#!/usr/bin/env python3
"""Test camera acquisition loop timing and frame intervals."""

import sys
import time
from pathlib import Path
from collections import deque

# Add backend to path
backend_path = Path(__file__).parent.parent.parent / "src"
sys.path.insert(0, str(backend_path))

from camera.manager import CameraManager
from config import Config

def test_acquisition_timing():
    """Test acquisition loop timing over 5 seconds."""
    print("=" * 60)
    print("Test: Camera Acquisition Timing (5 second capture)")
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

        # Capture frames for 5 seconds
        timestamps = []
        frame_numbers = []
        intervals_ms = []
        zero_interval_count = 0

        start_time = time.perf_counter()
        frame_count = 0

        print("\nCapturing frames for 5 seconds...")
        print("Frame | HW Timestamp (μs) | Interval (ms) | Status")
        print("-" * 60)

        while time.perf_counter() - start_time < 5.0:
            frame_data = camera_manager.capture_frame()

            if frame_data is None:
                continue

            if isinstance(frame_data, tuple):
                frame, metadata = frame_data
            else:
                print(f"ERROR: capture_frame() returned {type(frame_data)}, expected tuple")
                return False

            # Extract hardware timestamp
            hw_timestamp = camera_manager.get_camera_hardware_timestamp_us(metadata)

            if hw_timestamp is None:
                print(f"Frame {frame_count}: WARNING - No hardware timestamp")
                continue

            timestamps.append(hw_timestamp)
            frame_numbers.append(frame_count)
            frame_count += 1

            # Calculate interval
            if len(timestamps) > 1:
                interval_ms = (timestamps[-1] - timestamps[-2]) / 1000.0
                intervals_ms.append(interval_ms)

                # Check for zero interval
                if interval_ms == 0.0:
                    zero_interval_count += 1
                    status = "✗ ZERO INTERVAL"
                elif interval_ms < 20.0 or interval_ms > 50.0:
                    status = "✗ OUT OF RANGE"
                else:
                    status = "✓"

                # Print every 10th frame to avoid spam
                if frame_count % 10 == 0:
                    print(f"{frame_count:5d} | {hw_timestamp:17d} | {interval_ms:13.2f} | {status}")
            else:
                print(f"{frame_count:5d} | {hw_timestamp:17d} | {'N/A':>13} | First frame")

            time.sleep(0.001)  # Minimal delay

        print("-" * 60)

        # Analysis
        print("\n" + "=" * 60)
        print("Results Analysis:")
        print("=" * 60)

        total_frames = len(timestamps)
        elapsed_time = time.perf_counter() - start_time

        print(f"\nCapture Statistics:")
        print(f"  Total frames captured: {total_frames}")
        print(f"  Elapsed time: {elapsed_time:.2f}s")
        print(f"  Average FPS: {total_frames / elapsed_time:.2f}")
        print(f"  Expected FPS: 30")

        if not intervals_ms:
            print("\nFAIL: No intervals calculated (less than 2 frames)")
            return False

        print(f"\nInterval Statistics:")
        avg_interval = sum(intervals_ms) / len(intervals_ms)
        min_interval = min(intervals_ms)
        max_interval = max(intervals_ms)

        print(f"  Average interval: {avg_interval:.2f}ms (expected: ~33.33ms)")
        print(f"  Min interval: {min_interval:.2f}ms")
        print(f"  Max interval: {max_interval:.2f}ms")
        print(f"  Zero intervals: {zero_interval_count} ({100.0 * zero_interval_count / len(intervals_ms):.1f}%)")

        # Check for issues
        issues = []

        if zero_interval_count > 0:
            issues.append(f"CRITICAL: {zero_interval_count} zero intervals detected")

        if len(set(timestamps)) != len(timestamps):
            duplicate_count = len(timestamps) - len(set(timestamps))
            issues.append(f"CRITICAL: {duplicate_count} duplicate timestamps")

        if avg_interval < 20.0 or avg_interval > 50.0:
            issues.append(f"WARNING: Average interval {avg_interval:.2f}ms out of expected range")

        expected_frames = int(elapsed_time * 30)
        frame_loss_pct = 100.0 * (expected_frames - total_frames) / expected_frames
        if frame_loss_pct > 5.0:
            issues.append(f"WARNING: {frame_loss_pct:.1f}% frame loss")

        if issues:
            print("\n" + "=" * 60)
            print("ISSUES DETECTED:")
            print("=" * 60)
            for issue in issues:
                print(f"  • {issue}")
            return False
        else:
            print("\n" + "=" * 60)
            print("PASS: Acquisition timing working correctly")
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
    success = test_acquisition_timing()
    sys.exit(0 if success else 1)
