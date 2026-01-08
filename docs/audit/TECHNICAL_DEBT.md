# Technical Debt

Known technical debt and issues to address.

**Last Updated**: 2026-01-08

## Phase 0 Issues (Correctness)

### Scientific Validation Not Complete
- **Issue**: Implementation not validated against published papers
- **Impact**: Unknown if results are scientifically correct
- **Priority**: Critical
- **Status**: Phase 0 work in progress

### Missing Analysis Methods
- **Issue**: Many methods from Garrett et al. 2014 not implemented
- **Impact**: Cannot perform complete analysis workflow
- **Priority**: High
- **Status**: Phase 0 work planned
- **Details**: See `docs/scientific/GARRETT_2014_VALIDATION.md`

### FOV Rectangle Not Implemented
- **Issue**: Stimulus generated across entire screen, not clipped to mouse FOV
- **Impact**: May stimulate outside valid visual field
- **Priority**: High
- **Status**: Phase 0 work planned

### Timing Drift
- **Issue**: Timing drift present during acquisition
- **Impact**: May affect synchronization accuracy
- **Priority**: High
- **Status**: Phase 0 investigation needed

## Phase 1 Issues (Architecture) - Deferred

### No Hardware Abstraction
- **Issue**: PCO camera-specific implementation
- **Impact**: Cannot support other cameras
- **Priority**: Medium
- **Status**: Phase 1 work

### Threading Model Not Finalized
- **Issue**: Current threading model is provisional
- **Impact**: May need to be redesigned
- **Priority**: Medium
- **Status**: Phase 1 evaluation needed

### Data Format Not Finalized
- **Issue**: HDF5 chosen without full evaluation
- **Impact**: May not be optimal
- **Priority**: Medium
- **Status**: Phase 1 evaluation needed

### No Type Hints
- **Issue**: Code lacks type annotations
- **Impact**: Reduced code clarity, no static type checking
- **Priority**: Low
- **Status**: Future work

## Phase 2 Issues (Performance) - Deferred

See `docs/performance/BOTTLENECK_ANALYSIS.md`

## Legacy Code

### Deprecated Files
**TO DO**: Identify deprecated code in codebase and list here.

Candidate locations:
- `.archive/` directory (appears to contain old implementations)

**Action**: Audit and document what can be safely removed.

## Code Quality

### Inconsistent Logging
- Some modules use detailed logging, others minimal
- No consistent logging format

### Mixed GPU Libraries
- Both CuPy and PyTorch used
- Unclear when to use which

### Documentation Gaps
- Many functions lack docstrings
- Complex algorithms not explained

## Process Improvements Needed

### Testing
- No automated test suite
- Manual testing only
- Need unit tests, integration tests, validation tests

### Code Review
- No formal code review process
- Need to establish review standards

### Documentation
- User documentation minimal
- API documentation incomplete

## Priority Order

**Phase 0** (correctness issues only):
1. Scientific validation
2. Missing analysis methods
3. FOV rectangle
4. Timing drift

**Future** (Phase 1+):
Everything else deferred until Phase 0 complete.
