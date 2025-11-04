#!/usr/bin/env python3
"""
Test the performance impact of scale_factor on stimulus generation.
"""

import time
import sys
sys.path.insert(0, '/Users/Adam/KimLabISI')

from isi.stimulus import StimulusGenerator

# Test parameters
screen_width_deg = 120.0
screen_height_deg = 70.0
monitor_distance_cm = 10.0
monitor_width_cm = 30.0
monitor_height_cm = 20.0
bar_width_deg = 20.0
drift_speed = 9.0
fps = 120.0
step_size_deg = drift_speed / fps

gen = StimulusGenerator()

print("Testing scale_factor performance impact...")
print("=" * 70)

# Test different scale factors
scale_factors = [1.0, 0.75, 0.5, 0.25]
base_width_px = 1728
base_height_px = 1117

for scale_factor in scale_factors:
    screen_width_px = int(base_width_px * scale_factor)
    screen_height_px = int(base_height_px * scale_factor)

    print(f"\nScale factor: {scale_factor:.2f} ({screen_width_px}x{screen_height_px} px)")

    # Clear cache
    gen._cached_spherical_coords = None
    gen._cache_key = None

    start = time.time()
    frames, angles = gen.generate_sweep(  # Now returns (frames, angles)
        direction="LR",
        bar_width_deg=bar_width_deg,
        screen_width_deg=screen_width_deg,
        screen_height_deg=screen_height_deg,
        step_size_deg=step_size_deg,
        screen_width_px=screen_width_px,
        screen_height_px=screen_height_px,
        monitor_distance_cm=monitor_distance_cm,
        monitor_width_cm=monitor_width_cm,
        monitor_height_cm=monitor_height_cm,
        square_size_px=25,
        luminance_min=0.0,
        luminance_max=1.0,
        background_luminance=0.0,
        angle_horizontal_deg=0.0,
        angle_vertical_deg=0.0
    )
    elapsed = time.time() - start

    num_frames = frames.shape[0]
    mem_mb = frames.nbytes / (1024 * 1024)

    print(f"  Generated {num_frames} frames in {elapsed:.2f}s ({elapsed/num_frames*1000:.1f}ms/frame)")
    print(f"  Memory: {mem_mb:.1f} MB ({mem_mb/num_frames:.2f} MB/frame)")
    print(f"  Frame shape: {frames.shape} (grayscale)")

    if scale_factor == 1.0:
        baseline_time = elapsed
        baseline_mem = mem_mb
    else:
        speedup = baseline_time / elapsed
        mem_savings = (1 - mem_mb / baseline_mem) * 100
        print(f"  Speedup: {speedup:.2f}x faster, {mem_savings:.1f}% less memory")

print("\n" + "=" * 70)
print("Recommendation:")
print("  - scale_factor=1.0: Full quality, slower generation")
print("  - scale_factor=0.5: Good quality, faster, less memory")
print("  - scale_factor=0.25: Lower quality, fastest, minimal memory")
print("\nNote:")
print("  - All frames are single-channel grayscale (3x smaller than RGB)")
print("  - Frames will be upscaled during GPU presentation if needed")
