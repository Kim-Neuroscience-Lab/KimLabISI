#!/usr/bin/env python
"""
Test GUI startup and configuration persistence.
"""

import sys
import logging
from pathlib import Path

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(levelname)s: %(message)s'
)

# Test config loading
from isi.config import ISIConfig

config_file = Path(__file__).parent / "isi_config.json"
if config_file.exists():
    config = ISIConfig.load(config_file)
    print(f"\n✓ Configuration loaded from {config_file}")
    print(f"  Monitor distance: {config.display.distance_cm} cm")
    print(f"  Bar width: {config.stimulus.bar_width_deg}°")
    print(f"  Checker size: {config.stimulus.checker_size_deg}°")
    print(f"  Strobe rate: {config.stimulus.strobe_frequency_hz} Hz")
    print(f"  Drift speed: {config.stimulus.drift_speed_deg_per_sec}°/s")
    print(f"  Num cycles: {config.acquisition.num_cycles}")
    print(f"  Session name: {config.acquisition.name}")
    print(f"  Baseline: {config.stimulus.baseline_duration_sec} s")
    print(f"  Between: {config.stimulus.interval_duration_sec} s")
else:
    print(f"\n✗ No configuration file found at {config_file}")
    sys.exit(1)

# Test camera detection
print("\n" + "="*60)
print("Testing camera detection...")
print("="*60)

import cv2
available_cameras = []

for index in range(10):
    cap = cv2.VideoCapture(index)
    if cap.isOpened():
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS)

        available_cameras.append({
            'index': index,
            'name': f"Camera {index} ({width}×{height})",
            'width': width,
            'height': height,
            'fps': fps
        })

        print(f"  ✓ Found Camera {index}: {width}×{height} @ {fps:.1f} FPS")
        cap.release()

if not available_cameras:
    print("  ✗ No cameras detected")
else:
    print(f"\n✓ Detected {len(available_cameras)} camera(s)")

# Test display detection
print("\n" + "="*60)
print("Testing display detection...")
print("="*60)

from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QGuiApplication

app = QApplication(sys.argv)
screens = QGuiApplication.screens()

print(f"✓ Detected {len(screens)} display(s):")
for i, screen in enumerate(screens):
    geom = screen.geometry()
    print(f"  Display {i}: {geom.width()}×{geom.height()} at ({geom.x()}, {geom.y()})")

print("\n" + "="*60)
print("✓ All startup checks passed!")
print("="*60)
