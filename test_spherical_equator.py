"""
Test to verify spherical equator is centered on screen.
"""

import sys
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).parent))

from isi.stimulus import StimulusGenerator
from isi.config import ISIConfig

# Load config
config = ISIConfig.load(Path("isi_config.json"))

# Create generator
generator = StimulusGenerator()

# Generate test coordinates
screen_width_px = 100
screen_height_px = 60
screen_width_deg = 120.4
screen_height_deg = 69.0

azimuth, altitude = generator._compute_spherical_coordinates(
    screen_width_px=screen_width_px,
    screen_height_px=screen_height_px,
    screen_width_deg=screen_width_deg,
    screen_height_deg=screen_height_deg,
    monitor_distance_cm=config.display.distance_cm,
    monitor_width_cm=config.display.width_cm,
    monitor_height_cm=config.display.height_cm,
    angle_horizontal_deg=config.display.angle_horizontal_deg,
    angle_vertical_deg=config.display.angle_vertical_deg
)

# Convert to numpy
azimuth_np = azimuth.cpu().numpy()
altitude_np = altitude.cpu().numpy()

print(f"Screen dimensions: {screen_width_px}×{screen_height_px} px")
print(f"Screen FOV: {screen_width_deg:.1f}° × {screen_height_deg:.1f}°")
print(f"\nAzimuth range: [{azimuth_np.min():.2f}°, {azimuth_np.max():.2f}°]")
print(f"Altitude range: [{altitude_np.min():.2f}°, {altitude_np.max():.2f}°]")

# Check center pixel
center_y = screen_height_px // 2
center_x = screen_width_px // 2
print(f"\nCenter pixel ({center_x}, {center_y}):")
print(f"  Azimuth: {azimuth_np[center_y, center_x]:.2f}°")
print(f"  Altitude: {altitude_np[center_y, center_x]:.2f}°")

# Find where altitude = 0 (equator)
equator_row = np.argmin(np.abs(altitude_np[:, center_x]))
print(f"\nEquator (altitude ≈ 0°) is at row {equator_row} (center is row {center_y})")
print(f"  Altitude at equator row: {altitude_np[equator_row, center_x]:.4f}°")

# Visualize
fig, axes = plt.subplots(1, 3, figsize=(15, 4))

# Plot azimuth
im1 = axes[0].imshow(azimuth_np, cmap='RdBu_r', aspect='auto')
axes[0].set_title('Azimuth (degrees)')
axes[0].axhline(y=center_y, color='green', linestyle='--', label='Screen center')
axes[0].axhline(y=equator_row, color='yellow', linestyle='--', label='Equator (alt=0)')
axes[0].legend()
plt.colorbar(im1, ax=axes[0])

# Plot altitude
im2 = axes[1].imshow(altitude_np, cmap='RdBu_r', aspect='auto')
axes[1].set_title('Altitude (degrees)')
axes[1].axhline(y=center_y, color='green', linestyle='--', label='Screen center')
axes[1].axhline(y=equator_row, color='yellow', linestyle='--', label='Equator (alt=0)')
axes[1].legend()
plt.colorbar(im2, ax=axes[1])

# Plot altitude along vertical center line
axes[2].plot(altitude_np[:, center_x], range(screen_height_px), 'b-', linewidth=2)
axes[2].axvline(x=0, color='red', linestyle='--', label='Equator (alt=0)')
axes[2].axhline(y=center_y, color='green', linestyle='--', label='Screen center')
axes[2].set_xlabel('Altitude (degrees)')
axes[2].set_ylabel('Screen row (pixels)')
axes[2].set_title('Altitude along vertical center')
axes[2].grid(True, alpha=0.3)
axes[2].legend()
axes[2].invert_yaxis()

plt.tight_layout()
plt.savefig('spherical_equator_test.png', dpi=150, bbox_inches='tight')
print(f"\nVisualization saved to: spherical_equator_test.png")

# Summary
if abs(equator_row - center_y) < 2:
    print("\n✅ CORRECT: Equator is centered on screen")
else:
    print(f"\n❌ ERROR: Equator is at row {equator_row}, but screen center is row {center_y}")
    print(f"   Offset: {equator_row - center_y} pixels")
