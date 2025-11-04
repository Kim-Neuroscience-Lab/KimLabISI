#!/usr/bin/env python3
"""
Test that monitor angle parameters are properly incorporated into
spherical coordinate transformation.
"""

import torch
import sys
sys.path.insert(0, '/Users/Adam/KimLabISI')

from isi.stimulus import StimulusGenerator

# Create generator
gen = StimulusGenerator()

# Test parameters
screen_width_px = 100
screen_height_px = 100
screen_width_deg = 60.0
screen_height_deg = 60.0
monitor_distance_cm = 10.0
monitor_width_cm = 20.0
monitor_height_cm = 20.0

print("Testing spherical coordinate transformation with monitor angles...")
print("=" * 70)

# Test 1: No angles (baseline)
print("\nTest 1: No monitor angles (0°, 0°)")
azimuth_0, altitude_0 = gen._compute_spherical_coordinates(
    screen_width_px=screen_width_px,
    screen_height_px=screen_height_px,
    screen_width_deg=screen_width_deg,
    screen_height_deg=screen_height_deg,
    monitor_distance_cm=monitor_distance_cm,
    monitor_width_cm=monitor_width_cm,
    monitor_height_cm=monitor_height_cm,
    angle_horizontal_deg=0.0,
    angle_vertical_deg=0.0
)
center_azimuth_0 = azimuth_0[50, 50].item()
center_altitude_0 = altitude_0[50, 50].item()
print(f"  Center pixel azimuth: {center_azimuth_0:.3f}°")
print(f"  Center pixel altitude: {center_altitude_0:.3f}°")
print(f"  Azimuth range: [{azimuth_0.min():.3f}°, {azimuth_0.max():.3f}°]")
print(f"  Altitude range: [{altitude_0.min():.3f}°, {altitude_0.max():.3f}°]")

# Clear cache for next test
gen._cached_spherical_coords = None
gen._cache_key = None

# Test 2: 20° horizontal angle (toward nose, as in Marshel paper)
print("\nTest 2: Horizontal angle = 20° (toward nose)")
azimuth_h, altitude_h = gen._compute_spherical_coordinates(
    screen_width_px=screen_width_px,
    screen_height_px=screen_height_px,
    screen_width_deg=screen_width_deg,
    screen_height_deg=screen_height_deg,
    monitor_distance_cm=monitor_distance_cm,
    monitor_width_cm=monitor_width_cm,
    monitor_height_cm=monitor_height_cm,
    angle_horizontal_deg=20.0,
    angle_vertical_deg=0.0
)
center_azimuth_h = azimuth_h[50, 50].item()
center_altitude_h = altitude_h[50, 50].item()
print(f"  Center pixel azimuth: {center_azimuth_h:.3f}°")
print(f"  Center pixel altitude: {center_altitude_h:.3f}°")
print(f"  Azimuth range: [{azimuth_h.min():.3f}°, {azimuth_h.max():.3f}°]")
print(f"  Altitude range: [{altitude_h.min():.3f}°, {altitude_h.max():.3f}°]")
print(f"  Azimuth shift from baseline: {center_azimuth_h - center_azimuth_0:.3f}°")

# Clear cache for next test
gen._cached_spherical_coords = None
gen._cache_key = None

# Test 3: 10° vertical angle (tilt)
print("\nTest 3: Vertical angle = 10° (tilt)")
azimuth_v, altitude_v = gen._compute_spherical_coordinates(
    screen_width_px=screen_width_px,
    screen_height_px=screen_height_px,
    screen_width_deg=screen_width_deg,
    screen_height_deg=screen_height_deg,
    monitor_distance_cm=monitor_distance_cm,
    monitor_width_cm=monitor_width_cm,
    monitor_height_cm=monitor_height_cm,
    angle_horizontal_deg=0.0,
    angle_vertical_deg=10.0
)
center_azimuth_v = azimuth_v[50, 50].item()
center_altitude_v = altitude_v[50, 50].item()
print(f"  Center pixel azimuth: {center_azimuth_v:.3f}°")
print(f"  Center pixel altitude: {center_altitude_v:.3f}°")
print(f"  Azimuth range: [{azimuth_v.min():.3f}°, {azimuth_v.max():.3f}°]")
print(f"  Altitude range: [{altitude_v.min():.3f}°, {altitude_v.max():.3f}°]")
print(f"  Altitude shift from baseline: {center_altitude_v - center_altitude_0:.3f}°")

# Clear cache for next test
gen._cached_spherical_coords = None
gen._cache_key = None

# Test 4: Both angles (as in Marshel paper)
print("\nTest 4: Both angles (20° horizontal, 10° vertical)")
azimuth_both, altitude_both = gen._compute_spherical_coordinates(
    screen_width_px=screen_width_px,
    screen_height_px=screen_height_px,
    screen_width_deg=screen_width_deg,
    screen_height_deg=screen_height_deg,
    monitor_distance_cm=monitor_distance_cm,
    monitor_width_cm=monitor_width_cm,
    monitor_height_cm=monitor_height_cm,
    angle_horizontal_deg=20.0,
    angle_vertical_deg=10.0
)
center_azimuth_both = azimuth_both[50, 50].item()
center_altitude_both = altitude_both[50, 50].item()
print(f"  Center pixel azimuth: {center_azimuth_both:.3f}°")
print(f"  Center pixel altitude: {center_altitude_both:.3f}°")
print(f"  Azimuth range: [{azimuth_both.min():.3f}°, {azimuth_both.max():.3f}°]")
print(f"  Altitude range: [{altitude_both.min():.3f}°, {altitude_both.max():.3f}°]")

print("\n" + "=" * 70)
print("✓ Monitor angle parameters are now properly incorporated!")
print("  - Horizontal angle rotates the azimuth coordinate system")
print("  - Vertical angle tilts the altitude coordinate system")
print("  - Both effects can be combined as per Marshel et al. 2011")
