# Spherical Projection - Mathematical Derivation

**Status**: TO BE COMPLETED - Requires extracting full mathematical derivation from Marshel et al. 2011

## Overview

Detailed mathematical derivation of the spherical projection used to correct visual stimuli for the curved surface of the mouse retina.

## Purpose

The spherical projection ensures:
1. Constant spatial frequency across all retinal locations
2. Accurate representation of visual angles
3. Compensation for flat monitor vs curved retina geometry

## Coordinate Systems

### Screen Coordinates
**TO DO**: Define coordinate system used for flat monitor.
- Origin:
- Axes:
- Units:

### Spherical Coordinates
**TO DO**: Define spherical coordinate system.
- Azimuth (horizontal angle):
- Altitude/Elevation (vertical angle):
- Radius:

### Transformation
**TO DO**: Extract transformation equations from paper.

## Monitor Positioning

### Distance
- Distance from eye: 10 cm (Marshel et al. 2011)
- Justification: Beyond "infinite focus" for mouse eye

### Angles
**TO DO**: Extract and explain angle parameters.
- Horizontal angle (toward nose):
- Vertical angle (tilt):
- Purpose of each angle

## Mathematical Derivation

### Step 1: Screen Point to 3D Coordinates
**TO DO**: Extract equations.

Given screen position (x, y):
- Convert to 3D Cartesian coordinates
- Account for monitor distance
- Equations: [TO BE FILLED]

### Step 2: Apply Rotations
**TO DO**: Extract rotation matrices.

Rotation matrices for monitor angles:
- Horizontal rotation:
- Vertical rotation:
- Combined transformation:

### Step 3: Project to Sphere
**TO DO**: Extract spherical projection equations.

Project 3D point onto sphere:
- Normalization:
- Radius:
- Result:

### Step 4: Convert to Angular Coordinates
**TO DO**: Extract conversion formulas.

Convert projected point to azimuth and altitude:
- Azimuth formula:
- Altitude formula:

### Step 5: Inverse Mapping
**TO DO**: Extract inverse mapping for generating stimulus.

For stimulus generation, we need the inverse:
Given desired azimuth and altitude, which screen pixel?

## Implementation Notes

### Current Implementation
Location: `stimulus_generation.py`, `_compute_projection_mapping()` method

**TO DO**: Verify implementation matches derived equations.

### Numerical Considerations
- Precision requirements
- Edge cases (poles, wraparound)
- Numerical stability

## Validation

### Visual Inspection
- [ ] Checkerboard appears uniform across retina
- [ ] No distortion at edges
- [ ] Spatial frequency constant

### Quantitative
- [ ] Measure visual angles at multiple screen locations
- [ ] Verify constant spatial frequency
- [ ] Compare to paper's reported coverage (153° × 147°)

## References

See MARSHEL_2011_VALIDATION.md for full paper reference and additional context.
