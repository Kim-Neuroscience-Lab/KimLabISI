#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Direct test of PCO camera timestamp extraction without full infrastructure."""

import sys
import time
from pathlib import Path

# Fix Windows console encoding for Unicode
if sys.platform == 'win32':
    import codecs
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
    sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')

# Add backend to path
backend_path = Path(__file__).parent.parent.parent / "src"
sys.path.insert(0, str(backend_path))

import cv2

# Try to import PCO SDK
try:
    import pco
    PCO_AVAILABLE = True
except ImportError:
    PCO_AVAILABLE = False
    print("WARNING: PCO SDK not available, will test OpenCV only")


def test_opencv_capture():
    """Test basic OpenCV frame capture and metadata."""
    print("=" * 60)
    print("Test: OpenCV Frame Capture with Metadata")
    print("=" * 60)

    # Try to open camera
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)

    if not cap.isOpened():
        print("ERROR: Could not open camera with OpenCV")
        return False

    camera_name = cap.getBackendName()
    print(f"\n✓ Opened camera: Backend={camera_name}")

    # Get some properties
    width = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
    height = cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    fps = cap.get(cv2.CAP_PROP_FPS)

    print(f"  Resolution: {int(width)}x{int(height)}")
    print(f"  FPS: {fps}")

    # Capture 10 frames and check for metadata
    print("\nCapturing 10 frames to check metadata...")
    print("Frame | Success | Shape | Has Timestamp | Metadata Keys")
    print("-" * 70)

    timestamps = []

    for i in range(10):
        ret, frame = cap.read()

        if not ret:
            print(f"{i+1:5d} | {'NO':7s} | N/A | N/A | N/A")
            continue

        # Check for frame metadata
        # Note: OpenCV frame metadata is limited, PCO timestamps need SDK access
        frame_shape = frame.shape

        # Try to get timestamp from frame properties (not usually available)
        timestamp = cap.get(cv2.CAP_PROP_POS_MSEC)

        print(f"{i+1:5d} | {'YES':7s} | {str(frame_shape):15s} | {timestamp:13.2f} | Limited")

        if timestamp > 0:
            timestamps.append(timestamp)

        time.sleep(0.05)

    cap.release()

    print("\n" + "=" * 60)
    print("OpenCV Capture Results:")
    print("=" * 60)

    if timestamps:
        print(f"✓ Captured {len(timestamps)} frames with position timestamps")
        print("  Note: CAP_PROP_POS_MSEC is playback position, not hardware timestamp")
    else:
        print("✗ No timestamps from CAP_PROP_POS_MSEC")

    print("\n⚠ OpenCV does NOT provide hardware timestamps")
    print("⚠ Need to access PCO SDK directly for BCD timestamps")

    return True


def test_pco_sdk_direct():
    """Test PCO SDK direct access for hardware timestamps."""
    if not PCO_AVAILABLE:
        print("\n" + "=" * 60)
        print("PCO SDK NOT AVAILABLE - Cannot test hardware timestamps")
        print("=" * 60)
        return False

    print("\n" + "=" * 60)
    print("Test: PCO SDK Direct Hardware Timestamp Access")
    print("=" * 60)

    try:
        # Initialize PCO camera
        camera = pco.Camera()

        print(f"\n✓ PCO Camera initialized")
        camera_info = camera.sdk.get_camera_type()
        print(f"  Camera type: {camera_info.get('camera type', 'unknown')}")
        print(f"  Serial number: {camera_info.get('serial number', 'unknown')}")

        # Set to trigger mode
        camera.default_configuration()
        camera.configuration = {'trigger': 'auto sequence'}

        print("✓ Camera configured for auto sequence")

        # Record some images with metadata
        print("\nRecording 10 images with metadata...")

        images, metadatas = camera.record(number_of_images=10, mode='sequence')

        print(f"✓ Recorded {len(images)} images")
        print(f"✓ Got {len(metadatas)} metadata entries")

        # Check metadata structure
        print("\nAnalyzing metadata structure...")
        print("Image | Metadata Keys")
        print("-" * 60)

        for i, metadata in enumerate(metadatas[:5]):  # Show first 5
            keys = list(metadata.keys()) if isinstance(metadata, dict) else 'Not a dict'
            print(f"{i+1:5d} | {keys}")

        # Try to extract timestamps
        print("\nExtracting timestamps...")
        print("Image | Timestamp Field | Value")
        print("-" * 60)

        timestamps = []
        for i, metadata in enumerate(metadatas):
            # Try different possible timestamp fields
            timestamp_fields = ['timestamp', 'time_stamp', 'bcd_timestamp', 'image_time', 'counter']

            found_timestamp = None
            found_field = None

            if isinstance(metadata, dict):
                for field in timestamp_fields:
                    if field in metadata:
                        found_timestamp = metadata[field]
                        found_field = field
                        break

            if found_timestamp is not None:
                print(f"{i+1:5d} | {found_field:15s} | {found_timestamp}")
                timestamps.append(found_timestamp)
            else:
                print(f"{i+1:5d} | NONE | N/A")

        # Validate timestamps
        print("\n" + "=" * 60)
        print("Timestamp Validation:")
        print("=" * 60)

        if not timestamps:
            print("FAIL: No timestamps extracted from metadata")
            print("Available metadata keys:", metadata.keys() if isinstance(metadatas[0], dict) else 'N/A')
            return False

        print(f"✓ Extracted {len(timestamps)} timestamps")

        # Check if timestamps are unique
        if len(set(timestamps)) != len(timestamps):
            print(f"FAIL: Timestamps not unique: {len(set(timestamps))}/{len(timestamps)}")
            return False

        print("✓ All timestamps unique")

        # Check if monotonically increasing
        for i in range(1, len(timestamps)):
            if timestamps[i] <= timestamps[i-1]:
                print(f"FAIL: Timestamps not increasing at position {i}")
                return False

        print("✓ Timestamps monotonically increasing")

        print("\n" + "=" * 60)
        print("PASS: PCO SDK hardware timestamps working")
        print("=" * 60)

        return True

    except Exception as e:
        print(f"\nERROR: PCO SDK test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        try:
            camera.close()
            print("\n✓ Camera closed")
        except:
            pass


def main():
    """Run all tests."""
    print("PCO Camera Hardware Timestamp Test Suite")
    print("=" * 60)

    # Test 1: OpenCV capture (will show limitations)
    opencv_result = test_opencv_capture()

    # Test 2: PCO SDK direct access
    pco_result = test_pco_sdk_direct()

    print("\n" + "=" * 60)
    print("OVERALL TEST RESULTS:")
    print("=" * 60)
    print(f"OpenCV capture: {'PASS' if opencv_result else 'FAIL'}")
    print(f"PCO SDK direct: {'PASS' if pco_result else 'FAIL (or unavailable)'}")

    if not pco_result:
        print("\n⚠ CRITICAL FINDING:")
        print("  Hardware timestamps require direct PCO SDK access")
        print("  OpenCV VideoCapture does NOT expose PCO metadata")
        print("  Current CameraManager implementation may be missing this")

    return opencv_result and pco_result


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
