# Phase 0: Scientific Correctness & Validation

**Status**: Current Phase
**Goal**: Make it WORK correctly according to published scientific methods
**Priority**: Correctness over architecture or optimization

## Overview

Phase 0 focuses exclusively on ensuring all components behave correctly according to published scientific methods. No optimization, no architectural decisions - just correct implementation.

## Success Criteria

1. Stimulus generation validated against Marshel et al. 2011
2. Analysis validated against Garrett et al. 2014
3. All required functionality implemented
4. Can reproduce published results

## Work Breakdown

### 1. Scientific Validation

#### 1.1 Stimulus Generation (Marshel et al. 2011)
- [ ] Extract all equations from paper
- [ ] Document spherical projection mathematics
- [ ] Verify implementation matches equations
- [ ] Validate visual angle calculations
- [ ] Validate stimulus parameters
- [ ] Visual and quantitative validation

**Deliverables**:
- Completed `docs/scientific/MARSHEL_2011_VALIDATION.md`
- Completed `docs/scientific/SPHERICAL_PROJECTION.md`
- Test suite for stimulus generation

#### 1.2 Analysis Methodology (Garrett et al. 2014)
- [ ] Extract all equations and methodology from paper
- [ ] Verify phase extraction matches paper
- [ ] Verify retinotopy calculation matches paper
- [ ] Verify VFS calculation matches paper
- [ ] Test with known data

**Deliverables**:
- Completed `docs/scientific/GARRETT_2014_VALIDATION.md`
- Test suite for analysis

### 2. Missing Core Functionality

#### 2.1 FOV Rectangle Calculation
**Importance**: Critical - defines valid stimulus region

Tasks:
- [ ] Determine correct mouse eye FOV parameters
- [ ] Derive calculation methodology
- [ ] Implement rectangle calculation
- [ ] Modify stimulus generation to clip to FOV
- [ ] Add visual indication in preview
- [ ] Add configuration support

**Deliverables**:
- Completed `docs/scientific/FOV_CALCULATIONS.md`
- Implementation in `stimulus_generation.py`
- Configuration parameter in `isi_config.json`

#### 2.2 Missing Analysis Methods (from Garrett et al. 2014)

**Phase 0 Subset** (implement foundational methods only):
- [ ] Visual field patches (from VFS)
- [ ] Morphological operations
- [ ] Boundary detection
- [ ] Eccentricity maps
- [ ] Polar angle maps

**Deferred to Later** (build on foundation):
- Contour maps
- Patch centers/borders refinement
- Cortical magnification
- Cross-experiment analysis
- Clustering
- Statistical tests
- Full area analysis

**Deliverables**:
- Implementation in `analysis.py`
- Documentation of each method
- Validation against paper

### 3. Behavioral Bug Fixes

#### 3.1 Timing Drift
- [ ] Diagnose root cause
- [ ] Quantify magnitude and pattern
- [ ] Implement fix
- [ ] Validate timing accuracy

#### 3.2 Frame Continuity
- [ ] Verify no dropped frames during acquisition
- [ ] Validate frame numbering
- [ ] Test under various conditions

#### 3.3 Hardware Timestamps
- [ ] Validate timestamp accuracy
- [ ] Verify synchronization between camera and stimulus
- [ ] Document timestamp format and interpretation

**Deliverables**:
- Timing validation tests
- Documentation of timing guarantees

### 4. Additional Features

#### 4.1 MP4 Export
**Purpose**: Visualize and validate stimulus

- [ ] Implement export function
- [ ] Match configured frame rate
- [ ] Add to stimulus generation workflow

**Deliverables**:
- Export functionality in `stimulus_generation.py`
- Usage documentation

## Implementation Order

### Sprint 1: Scientific Foundation
1. Extract and document Marshel 2011 equations
2. Extract and document Garrett 2014 equations
3. Create validation test framework

### Sprint 2: Stimulus Validation & FOV
1. Validate current stimulus generation
2. Implement FOV rectangle calculation
3. Update stimulus generation to use FOV

### Sprint 3: Analysis Validation
1. Validate current analysis methods
2. Fix any discrepancies with paper

### Sprint 4: Missing Analysis Methods
1. Implement visual field patches
2. Implement morphological operations
3. Implement boundary detection
4. Implement eccentricity and polar angle maps

### Sprint 5: Bug Fixes
1. Diagnose and fix timing drift
2. Validate frame continuity
3. Validate timestamps

### Sprint 6: Testing & Validation
1. End-to-end testing
2. Reproduce published results
3. Documentation updates

## MCP Goals (Minimum Complete Product)

Phase 0 establishes the foundation for MCP by ensuring:
- All methods from reference papers are implemented
- Implementation is scientifically correct
- Results can be validated against published work

## Out of Scope for Phase 0

The following are explicitly NOT part of Phase 0:
- Performance optimization (Phase 7)
- Memory optimization (Phase 7)
- I/O optimization (Phase 7)
- Threading architecture decisions (Phase 1)
- Data format decisions (Phase 1)
- Extensibility architecture design (Phase 1)
- Hardware abstraction (Phase 5)
- GUI development (Phase 2)
- Packaging (Phase 6)
- Code refactoring for modularity (Phase 1)
- Code cleanup/polish (Phase 4, 9)

Focus exclusively on correctness. Everything else is deferred.

**See**: `ROADMAP.md` for complete phase progression including alpha releases.

## Testing Strategy

### Unit Tests
- Mathematical functions (projections, angles, etc.)
- Individual analysis methods

### Integration Tests
- Full stimulus generation pipeline
- Full analysis pipeline

### Validation Tests
- Compare against published papers
- Reproduce known results

### Regression Tests
- Ensure fixes don't break existing functionality

## Documentation Requirements

All Phase 0 work must be documented:
- Update scientific validation documents with findings
- Document any deviations from papers (with justification)
- Update TODO.md as tasks complete
- Update CHANGELOG.md with changes

## Definition of Done

Phase 0 is complete when:
1. All scientific validation documents are complete with equations
2. Implementation verified to match papers
3. All FOV functionality implemented
4. Foundational analysis methods implemented
5. Behavioral bugs fixed
6. Can reproduce key results from papers
7. Test suite covers all correctness requirements

Only then do we proceed to Phase 1 (architecture decisions).
