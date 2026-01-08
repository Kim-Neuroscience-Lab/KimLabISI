# Mouse Visual Field of View (FOV) Calculations

**Status**: TO BE IMPLEMENTED

## Overview

Calculate the rectangle on the monitor that corresponds to the mouse's actual visual field of view (FOV), and clip stimulus presentation to only this region.

## Mouse Eye FOV Parameters

### Horizontal FOV
**TO DO**: Determine correct value and source.
- Value: ? degrees
- Source/Reference: ?

### Vertical FOV
**TO DO**: Determine correct value and source.
- Value: ? degrees
- Source/Reference: ?

### Notes from Literature

From Marshel et al. 2011:
> The entire known visual hemifield of the mouse, which is estimated to be at most 110 degrees vertical, 140 degrees horizontal (Wagor et al., 1980).

**Questions**:
- Are these the values to use?
- Do we use the full hemifield or a subset?
- Does FOV vary by experimental setup?

## Rectangle Calculation

### Inputs
- Mouse eye position (x, y, z) relative to monitor
- Mouse eye orientation (angles)
- Monitor parameters (size, distance, angles)
- FOV parameters (horizontal, vertical)

### Calculation Steps

**TO DO**: Derive mathematical procedure.

1. Define the boundaries of the mouse FOV in spherical coordinates:
   - Azimuth range: [?, ?]
   - Altitude range: [?, ?]

2. Use inverse spherical projection to find corresponding screen coordinates

3. Determine bounding rectangle on screen

4. Handle edge cases (FOV extends beyond screen, etc.)

### Output
- Rectangle coordinates on monitor (x, y, width, height) in pixels
- This defines the region where stimulus should be presented

## Implementation Requirements

### Configuration
- How should FOV be specified? Options:
  - Per experiment (in config file)
  - Per animal (in session metadata)
  - Global default with override capability

**Decision needed**: User preference?

### Stimulus Generation
Modify `stimulus_generation.py` to:
- Accept FOV rectangle parameter
- Generate stimulus only within specified rectangle
- Black/gray outside FOV rectangle

### Stimulus Preview/Acquisition
- Visual indication of FOV boundary during preview
- Verify stimulus confined to FOV during acquisition

## Validation

- [ ] Calculate FOV rectangle for known parameters
- [ ] Visual inspection: boundary appears in expected location
- [ ] Verify stimulus only appears within boundary
- [ ] Compare to published experimental setups

## References

- Wagor et al., 1980 (mouse visual field measurements)
- Marshel et al., 2011 (experimental setup and FOV coverage)
- Additional references as identified
