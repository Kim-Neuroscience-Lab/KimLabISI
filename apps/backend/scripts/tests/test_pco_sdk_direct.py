#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Test PCO SDK directly without CameraManager wrapper.

This test validates:
1. PCO SDK metadata structure
2. BCD timestamp format and fields
3. Timestamp conversion to microseconds
4. Frame interval calculation
"""

import pco
import time
import sys
import os
from pathlib import Path

# Fix Windows console encoding for Unicode symbols
if sys.platform == 'win32':
    os.system('chcp 65001 >nul')
    sys.stdout.reconfigure(encoding='utf-8')

def test_pco_sdk():
    """Test PCO SDK directly to understand metadata structure."""
    print("=" * 70)
    print("PCO SDK DIRECT TEST")
    print("=" * 70)

    # Initialize PCO camera
    print("\n[1/5] Initializing PCO camera...")
    try:
        cam = pco.Camera()
        print(f"✓ PCO Camera initialized")
        print(f"  Camera name: {cam.camera_name}")
        print(f"  Serial: {cam.camera_serial}")
    except Exception as e:
        print(f"✗ Failed to initialize PCO camera: {e}")
        return False

    # Get camera configuration
    print("\n[2/5] Reading camera configuration...")
    try:
        config = cam.configuration
        print(f"✓ Configuration keys: {list(config.keys())}")
        print(f"  Exposure time: {config.get('exposure time')} ms")
        print(f"  Trigger: {config.get('trigger')}")
        print(f"  ROI: {config.get('roi')}")
    except Exception as e:
        print(f"✗ Failed to read configuration: {e}")
        cam.close()
        return False

    # Start recording
    print("\n[3/5] Starting ring buffer recording...")
    try:
        cam.record(number_of_images=10, mode='ring buffer')
        print("✓ Recording started (ring buffer, 10 images)")
    except Exception as e:
        print(f"✗ Failed to start recording: {e}")
        cam.close()
        return False

    # Wait for buffer to fill
    print("\n[4/5] Waiting for buffer to fill...")
    time.sleep(2)

    # Capture frames and analyze metadata structure
    print("\n[5/5] Capturing frames and analyzing metadata...")
    print("-" * 70)

    prev_timestamp_us = None
    all_intervals_ms = []

    for i in range(5):
        try:
            frame, metadata = cam.image()

            print(f"\n--- Frame {i+1} ---")
            print(f"Frame shape: {frame.shape}")
            print(f"Frame dtype: {frame.dtype}")
            print(f"Metadata keys: {list(metadata.keys())}")

            # Analyze timestamp BCD structure
            if 'timestamp bcd' in metadata:
                ts_bcd = metadata['timestamp bcd']
                print(f"\nBCD timestamp structure:")
                print(f"  Type: {type(ts_bcd)}")
                print(f"  Keys: {list(ts_bcd.keys()) if isinstance(ts_bcd, dict) else 'N/A'}")
                print(f"  Full content: {ts_bcd}")

                # Extract fields
                hour = ts_bcd.get('hour', 0)
                minute = ts_bcd.get('minute', 0)
                second = ts_bcd.get('second', 0)
                microsecond = ts_bcd.get('microsecond', 0)

                print(f"\nExtracted BCD fields:")
                print(f"  hour: {hour} (type: {type(hour)})")
                print(f"  minute: {minute} (type: {type(minute)})")
                print(f"  second: {second} (type: {type(second)})")
                print(f"  microsecond: {microsecond} (type: {type(microsecond)})")

                # Convert to total microseconds since midnight
                timestamp_us = (
                    hour * 3600 * 1_000_000 +      # hours to microseconds
                    minute * 60 * 1_000_000 +      # minutes to microseconds
                    second * 1_000_000 +           # seconds to microseconds
                    microsecond                     # microseconds
                )

                print(f"\nConverted timestamp: {timestamp_us} μs")
                print(f"  = {timestamp_us / 1_000_000:.6f} seconds since midnight")

                # Calculate interval
                if prev_timestamp_us is not None:
                    interval_us = timestamp_us - prev_timestamp_us
                    interval_ms = interval_us / 1000.0
                    all_intervals_ms.append(interval_ms)
                    print(f"  Interval since last frame: {interval_ms:.2f} ms")

                    if interval_ms < 0.01:  # Less than 10 microseconds
                        print(f"  ⚠ WARNING: Interval too small! Possible timestamp bug.")

                prev_timestamp_us = timestamp_us
            else:
                print("✗ ERROR: No 'timestamp bcd' in metadata!")

            # Check for other timestamp fields
            if 'recorder image number' in metadata:
                print(f"\nRecorder image number: {metadata['recorder image number']}")

            time.sleep(0.05)  # 50ms delay between captures

        except Exception as e:
            print(f"\n✗ ERROR capturing frame {i+1}: {e}")
            import traceback
            traceback.print_exc()

    # Stop recording
    print("\n" + "=" * 70)
    print("STOPPING RECORDING")
    print("=" * 70)
    try:
        cam.close()
        print("✓ Camera closed")
    except Exception as e:
        print(f"✗ Error closing camera: {e}")

    # Summary statistics
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)

    if all_intervals_ms:
        print(f"Total intervals measured: {len(all_intervals_ms)}")
        print(f"  Min interval: {min(all_intervals_ms):.2f} ms")
        print(f"  Max interval: {max(all_intervals_ms):.2f} ms")
        print(f"  Mean interval: {sum(all_intervals_ms) / len(all_intervals_ms):.2f} ms")

        if min(all_intervals_ms) < 0.01:
            print("\n✗ CRITICAL BUG: Intervals are near-zero!")
            print("  This indicates timestamp conversion is broken.")
            return False
        else:
            print("\n✓ Timestamps appear valid (non-zero intervals)")
            return True
    else:
        print("\n✗ No intervals measured - test incomplete")
        return False

if __name__ == "__main__":
    success = test_pco_sdk()
    sys.exit(0 if success else 1)
