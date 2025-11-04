#!/usr/bin/env python3
"""
Test script for camera capture.

Tests camera enumeration, continuous capture, and timestamp acquisition.
"""

import logging
import time
import sys
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QTimer

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

from isi.camera import CameraThread, enumerate_cameras, get_camera_info

def test_camera_enumeration():
    """Test camera enumeration"""
    print("=" * 60)
    print("Testing Camera Enumeration")
    print("=" * 60)

    cameras = enumerate_cameras()
    print(f"\nFound {len(cameras)} camera(s): {cameras}")

    for cam_id in cameras:
        info = get_camera_info(cam_id)
        print(f"\nCamera {cam_id}:")
        for key, value in info.items():
            print(f"  {key}: {value}")

    return cameras


def test_camera_capture(device_index: int = 0, duration_sec: float = 3.0):
    """Test camera capture for a short duration"""
    print("\n" + "=" * 60)
    print(f"Testing Camera Capture (device {device_index})")
    print("=" * 60)

    # Need QApplication for QThread
    app = QApplication(sys.argv)

    # Create camera thread
    camera = CameraThread(device_index=device_index, use_hardware_timestamps=True)

    # Track captured frames
    frame_count = [0]
    dropped_frames = []

    def on_frame_ready(frame, timestamp, frame_num):
        frame_count[0] += 1
        if frame_count[0] % 10 == 0:  # Print every 10th frame
            print(f"  Frame {frame_num}: {frame.shape}, ts={timestamp:.6f}")

    def on_frame_dropped(frame_num):
        dropped_frames.append(frame_num)
        print(f"  WARNING: Frame {frame_num} dropped!")

    # Connect signals
    camera.frame_ready.connect(on_frame_ready)
    camera.frame_dropped.connect(on_frame_dropped)

    # Start camera thread
    print(f"\nStarting camera thread...")
    camera.start()
    time.sleep(0.5)  # Let thread initialize

    # Start capture
    print(f"Starting capture for {duration_sec} seconds...")
    camera.start_capture()

    # Run for specified duration
    start_time = time.time()
    while time.time() - start_time < duration_sec:
        app.processEvents()  # Process Qt events
        time.sleep(0.01)

    # Stop capture
    camera.stop_capture()
    print(f"\nCapture stopped")

    # Get results
    all_frames = camera.get_all_frames()
    timestamps = camera.get_frame_timestamps()

    print(f"\nResults:")
    print(f"  Total frames captured: {len(all_frames)}")
    print(f"  Frames dropped: {len(dropped_frames)}")

    if len(all_frames) > 0:
        print(f"  Frame shape: {all_frames[0].frame.shape}")
        print(f"  Timestamp range: {timestamps[0]:.6f} to {timestamps[-1]:.6f}")
        print(f"  Duration: {timestamps[-1] - timestamps[0]:.3f} seconds")

        # Calculate FPS
        if len(timestamps) > 1:
            intervals = timestamps[1:] - timestamps[:-1]
            mean_interval = intervals.mean()
            fps = 1.0 / mean_interval
            std_interval = intervals.std()
            print(f"  Mean frame interval: {mean_interval*1000:.2f} ms")
            print(f"  Std frame interval: {std_interval*1000:.2f} ms")
            print(f"  Effective FPS: {fps:.2f}")

            # Check for gaps (dropped frames)
            max_interval = intervals.max()
            if max_interval > mean_interval * 1.5:
                print(f"  WARNING: Large gap detected: {max_interval*1000:.2f} ms")

    # Stop thread
    camera.stop()
    camera.wait()

    # Return results for validation
    return {
        'frames_captured': len(all_frames),
        'frames_dropped': len(dropped_frames),
        'timestamps': timestamps
    }


if __name__ == "__main__":
    print("KimLabISI Camera Test")
    print()

    # Test 1: Enumerate cameras
    cameras = test_camera_enumeration()

    if len(cameras) == 0:
        print("\nNo cameras found! Test cannot continue.")
        print("Please connect a camera and try again.")
        sys.exit(1)

    # Test 2: Capture from first camera
    device_id = cameras[0]
    results = test_camera_capture(device_id, duration_sec=3.0)

    # Validation
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)

    if results['frames_captured'] > 0:
        print("✓ Camera capture working")

    if results['frames_dropped'] == 0:
        print("✓ Zero dropped frames")
    else:
        print(f"✗ Dropped {results['frames_dropped']} frames")

    if len(results['timestamps']) > 1:
        intervals = results['timestamps'][1:] - results['timestamps'][:-1]
        if intervals.std() < 0.01:  # Less than 10ms jitter
            print("✓ Stable frame timing")
        else:
            print(f"⚠ Frame timing jitter: {intervals.std()*1000:.2f} ms")

    print("\n" + "=" * 60)
    print("✓ Camera tests complete!")
    print("=" * 60)
