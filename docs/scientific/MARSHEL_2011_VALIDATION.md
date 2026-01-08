# Marshel et al. 2011 - Stimulus Generation Validation

**Reference**: Marshel, J.H., Garrett, M.E., Nauhaus, I., & Callaway, E.M. (2011). Functional specialization of seven mouse visual cortical areas. *Neuron*.

**Status**: TO BE COMPLETED - Requires extracting equations and parameters from paper

## Overview

Validates that stimulus generation implementation matches the methodology described in Marshel et al. 2011.

## Monitor Setup (From Paper)

From Marshel et al. 2011 Supplemental Methods:

> The screen was positioned so that the perpendicular bisector was 28 centimeters from the bottom of the screen, centered on the screen left to right (34 centimeters on each side), and 10 cm from the eye. This positioning of the monitor, in conjunction with the spherical stimulus correction described below, accurately simulated a hemispherical display around the mouse. This results in a stimulus that maintains constant spatial frequency at all locations. Furthermore, a distance of 10 cm between the eye and the stimulus is beyond the theoretical point of 'infinite focus' of the mouse eye (Remtulla and Hallett, 1985; Green et al., 1980; de la Cera et al., 2006), leading to similar focus at all points on the screen.

> Drifting bar and drifting grating stimuli were displayed on a gamma-corrected, large LCD display (68 x 121 cm, 120 Hz monitor, stimulus presented at 60Hz), rotated in 'portrait' mode such that the monitor was taller than it was wide, with the stimulus subtending 153 degrees of visual space along the vertical axis and 147 degrees along the horizontal axis. This results in a stimulus that is larger than the extent of the entire known visual hemifield of the mouse, which is estimated to be at most 110 degrees vertical, 140 degrees horizontal (Wagor et al., 1980).

> The perpendicular bisector of the eye was defined as the origin of the line perpendicular to the screen that intersected with the center of the mouse's eye. This point defined 0° altitude and 0° azimuth of the stimulus.

> The screen was placed at an angle of 20° relative to the animal around its dorsoventral axis such that the screen was pointed slightly inward toward the animal's nose. Since the eyes of the mouse point slightly inward towards the nose, this positioning ensures that the stimulus is approximately parallel to the retina, and properly stimulates the vertical meridian. The screen was also tilted to match the tilt of the animal relative to its normal position around its anteroposterior axis resulting from the angled placement of the recording chamber. For example, if the recording chamber was angled 20° from the normal horizontal plane of the mouse (as was necessary to access far lateral extrastriate areas), resulting in a corresponding tilt of the head when the chamber was held horizontal in the frame, the screen was also tilted 20° to ensure that the stimulus was parallel to the retina. Thus, in this configuration 0° altitude is defined as the plane passing through the center of the eyes parallel to the ground, even after the rotation is applied to the animal's head and the screen. It is important to note that the mouse's eyes are rotated slightly in the skull, so this definition of 0° altitude is not the center of the retina. Instead, we approximated the horizontal meridian to be approximately 20° altitude in this configuration. Thus 20° vertical (altitude) eccentricity should be considered the horizontal meridian in the retinotopic maps presented in this study.

## Spherical Projection

### Mathematical Derivation

**TO DO**: Extract equations from Marshel et al. 2011 Supplemental Methods section on spherical projection.

Key equations needed:
- [ ] 3D coordinate transformation
- [ ] Rotation matrices for monitor angles
- [ ] Spherical projection formula
- [ ] Mapping back to monitor plane

### Implementation Validation

**TO DO**: Compare implementation in `stimulus_generation.py` line-by-line with paper equations.

Checklist:
- [ ] Coordinate system matches paper
- [ ] Rotation angles applied correctly
- [ ] Projection formula matches
- [ ] Visual angles calculated correctly

## Visual Angle Calculations

### Pixels per Degree

**TO DO**: Extract and validate formula for converting monitor dimensions to visual angles.

Expected formula components:
- Monitor physical dimensions (cm)
- Monitor pixel dimensions
- Distance from eye (cm)
- Trigonometric relationship

### FOV Coverage

**TO DO**: Validate that our FOV calculations match the 153° vertical × 147° horizontal coverage described in paper.

## Stimulus Parameters

### Bar Width
- **Paper value**: [TO DO - extract from paper]
- **Implementation**: Configurable via `bar_width_deg` parameter
- **Validation**: [ ] Matches paper

### Checker Size
- **Paper value**: [TO DO - extract from paper]
- **Implementation**: Configurable via `checker_size_deg` parameter
- **Validation**: [ ] Matches paper

### Drift Speed
- **Paper value**: [TO DO - extract from paper]
- **Implementation**: Configurable via `drift_speed_deg_per_sec` parameter
- **Validation**: [ ] Matches paper

### Strobe Frequency
- **Paper value**: [TO DO - extract from paper]
- **Implementation**: Configurable via `strobe_frequency_hz` parameter
- **Validation**: [ ] Counter-phase strobing implemented correctly

## Validation Checklist

- [ ] Monitor setup parameters match paper
- [ ] Spherical projection mathematics verified
- [ ] Visual angle calculations verified
- [ ] Stimulus parameters match paper
- [ ] Can reproduce example stimulus from paper
- [ ] Visual inspection confirms correct appearance

## Notes

- Paper used 68 × 121 cm monitor; our implementation should handle arbitrary monitor sizes
- Paper used 60 Hz stimulus presentation; our implementation should handle configurable frame rates
- Implementation uses configurable parameters to allow different experimental setups while maintaining same mathematical framework
