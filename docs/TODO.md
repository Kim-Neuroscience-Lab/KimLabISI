# Project TODO

## Phase 0: Scientific Correctness & Validation (Current)

### Critical - Scientific Validation
- [ ] Validate stimulus generation against Marshel et al. 2011
  - [ ] Verify spherical projection mathematics
  - [ ] Verify visual angle calculations
  - [ ] Verify bar sweep parameters
- [ ] Validate analysis against Garrett et al. 2014
  - [ ] Verify phase extraction methodology
  - [ ] Verify retinotopy map generation
  - [ ] Verify VFS computation

### Critical - Missing Functionality
- [ ] Implement FOV rectangle calculation
  - [ ] Define mouse eye FOV parameters
  - [ ] Calculate rectangle boundary on monitor
  - [ ] Implement stimulus clipping to FOV bounds
- [ ] Implement missing analysis methods from Garrett et al. 2014
  - [ ] Visual field patches (from VFS)
  - [ ] Morphological operations
  - [ ] Boundary detection
  - [ ] Contour maps
  - [ ] Patch centers/borders
  - [ ] Eccentricity maps
  - [ ] Polar angle maps
  - [ ] Cortical magnification
  - [ ] Cross-experiment analysis
  - [ ] Clustering
  - [ ] Visual area identification
  - [ ] Area analysis
  - [ ] Visual field coverage
  - [ ] Magnification vs eccentricity

### High Priority - Behavioral Issues
- [ ] Diagnose and fix timing drift
- [ ] Validate frame continuity
- [ ] Validate hardware timestamp accuracy
- [ ] Validate stimulus-camera synchronization

### Medium Priority - Additional Features
- [ ] MP4 export for stimulus visualization

## Phase 1: Modularization + Extensibility Architecture (Future)
Deferred until Phase 0 complete.
- Refactor workflows into clean modules
- Design module interfaces for GUI coordination
- Design extensibility architecture (interfaces, loose coupling, events)
- Make architecture decisions (threading, data format, memory management, GPU strategy)

## Phase 2: MVP GUI (Future)
Deferred until Phase 1 complete.
- Build minimal viable product GUI
- Workflow coordination
- Basic controls and visualization

## Phase 3: Verification & Testing (Future)
Deferred until Phase 2 complete.
- Achieve MVP goals (all methods from papers)
- Performance within scientifically valid limits
- Thorough testing
- User acceptance testing (internal)

## Phase 4: Initial Cleanup (Future)
Deferred until Phase 3 complete.
- Remove development artifacts
- Tidy codebase
- Prepare for Internal Alpha Release

## 🔵 Internal Alpha Release
After Phase 4 complete. Kim Lab + close collaborators.

## Phase 5: Hardware Abstraction (Future)
Deferred until Phase 4 complete.
- Abstract camera interface
- Support multiple camera vendors
- Plugin system for cameras

## Phase 6: Packaging & Accessibility (Future)
Deferred until Phase 5 complete.
- Easy installation
- Cross-platform support
- Package the hardware-abstracted version

## 🟢 Public Alpha Release
After Phase 6 complete. Broader neuroscience community.

## Phase 7: Performance Optimization (Future)
Deferred until Phase 6 complete.
- Memory optimization
- GPU optimization
- I/O optimization
- Analysis pipeline optimization

## Phase 8: Benchmarking for Publication (Future)
Deferred until Phase 7 complete.
- Benchmark against existing ISI software
- Prepare publication materials

## Phase 9: Polish & Documentation (Future)
Deferred until Phase 8 complete.
- Final polish
- Complete documentation
- Prepare for v1.0

## 🟢 Version 1.0 Release
After Phase 9 complete.

## Phase 10+: Extensibility & Maintenance (Future)
Deferred until v1.0 released.
- Implement full plugin system
- Community extensions
- Long-term maintenance

## Documentation
- [ ] Complete CURRENT_STATE.md
- [ ] Complete OPEN_QUESTIONS.md
- [ ] Complete scientific validation documents
