# Project Roadmap

## Overview

Development follows a structured progression: correctness → modularity → GUI → verification → abstraction → packaging → optimization → publication → release.

Two alpha releases provide feedback checkpoints before v1.0.

---

## Phase 0: Scientific Correctness

**Goal**: Get it right - implement all methods correctly according to published papers.

**Status**: Current Phase

### Success Criteria
- Stimulus generation validated against Marshel et al. 2011
- Analysis validated against Garrett et al. 2014
- All required analysis methods implemented (complete pipeline from papers)
- Can reproduce published results
- Behavior is scientifically correct

### Key Activities
- Extract equations from papers
- Validate implementation against papers
- Implement missing functionality (FOV rectangle, missing analysis methods)
- Fix behavioral bugs (timing drift, synchronization)
- Scientific validation with ground truth data

**See**: `PHASE_0_CORRECTNESS.md` for detailed plan

---

## Phase 1: Modularization + Extensibility Architecture

**Goal**: Restructure workflows as modules that can be orchestrated by GUI, with architecture supporting future extensibility.

**Status**: Future (after Phase 0 complete)

### Approach
- Take working, correct implementations from Phase 0
- Refactor each workflow into clean modules:
  - Stimulus generation module
  - Acquisition module
  - Analysis module
  - Session management module
- Design module interfaces for GUI coordination
- **Design for extensibility** (implement extensibility in Phase 10+):
  - Interface definitions for plugins
  - Loose coupling between components
  - Event/messaging system
  - Dependency injection patterns
- Maintain scientific correctness while refactoring

### Architecture Decisions (Made During This Phase)
Currently undecided and deferred to Phase 1:
- Threading architecture
- Data storage format
- Memory management strategy
- Module communication approach
- GPU acceleration strategy
- Extensibility architecture (designed, not fully implemented)

**See**: `OPEN_QUESTIONS.md` for items to evaluate

---

## Phase 2: MVP GUI

**Goal**: Build minimal viable product GUI to coordinate workflows.

**Status**: Future (after Phase 1 complete)

### Features
- Coordinate full workflow (stimulus → acquisition → analysis)
- Basic controls and status display
- Session management
- Parameter configuration
- Results visualization

### Constraints
- Functional, not polished
- Focus on workflow coordination
- Minimal UI - just what's needed to work

**Note**: Web-based GUI is ruled out

---

## Phase 3: Verification & Testing

**Goal**: Verify everything works correctly with scientifically acceptable performance.

**Status**: Future (after Phase 2 complete)

### MVP Goals (Minimum Viable Product)
- All methods from reference papers implemented (from Phase 0)
- Performance within scientifically valid limits
- Complete end-to-end workflow functional via GUI
- Thoroughly tested
- Ready for friendly users (internal alpha)

### Testing Activities
- End-to-end workflow testing
- Performance validation (meets scientific requirements)
- Correctness verification
- Edge case testing
- User acceptance testing (internal)

---

## Phase 4: Initial Cleanup

**Goal**: Tidy up development artifacts, prepare for internal release.

**Status**: Future (after Phase 3 complete)

### Activities
- Remove development artifacts
- Clean up temporary code
- Organize codebase structure
- Update documentation to match reality
- Remove deprecated code
- **Not polish** - just tidying to make it presentable

### Output
Ready for Internal Alpha Release

---

## 🔵 INTERNAL ALPHA RELEASE

**After Phase 4 completion**

### Audience
- Kim Lab members
- Close collaborators
- Users with PCO cameras
- Controlled, friendly user base

### What's Included
- ✓ Scientifically correct implementation
- ✓ Working GUI
- ✓ Tested and verified
- ✓ Cleaned up codebase
- ✗ PCO camera only (not hardware agnostic yet)
- ✗ Manual installation required
- ✗ Not optimized (but scientifically valid)

### Purpose
- Get real-world user feedback
- Validate GUI usability
- Find issues before broader release
- Enable collaborator experiments

---

## Phase 5: Hardware Abstraction

**Goal**: Support multiple camera vendors and hardware configurations.

**Status**: Future (after Phase 4 complete)

### Objectives
- Abstract camera interface
- Support multiple camera vendors (Basler, FLIR, Thorlabs, etc.)
- Plugin system for cameras
- Hardware auto-detection where possible
- Vendor-independent workflow

### Current State
- PCO camera-specific implementation
- Needs abstraction layer

### Why Before Packaging
- Package the abstracted version, not PCO-specific code
- Other labs need their camera support
- Avoids re-packaging after abstraction changes

---

## Phase 6: Packaging & Accessibility

**Goal**: Make installation easy and cross-platform.

**Status**: Future (after Phase 5 complete)

### Objectives
- Easy installation process
- Cross-platform support (Windows, Linux, macOS)
- Minimal setup required
- Clear installation documentation
- Handle dependencies automatically
- Works with multiple camera vendors

### Approaches to Evaluate
- Poetry packaging
- Conda distribution
- Docker containers
- Standalone executables
- Platform-specific installers

### Output
Ready for Public Alpha Release

---

## 🟢 PUBLIC ALPHA RELEASE

**After Phase 6 completion**

### Audience
- Broader neuroscience community
- Other ISI labs
- Users with various camera hardware
- Public early adopters

### What's Included
- ✓ Scientifically correct
- ✓ Working GUI
- ✓ Multi-camera support
- ✓ Easy installation
- ✓ Cross-platform
- ✗ Not optimized (but scientifically valid performance)

### Purpose
- Community feedback
- Real-world testing with diverse hardware
- Find edge cases
- Build user base before v1.0
- Validate hardware abstraction quality

### Expectations
- Clearly labeled as "alpha"
- Performance adequate but not optimized
- May have rough edges
- Active development ongoing

---

## Phase 7: Performance Optimization

**Goal**: Optimize beyond scientific validity requirements.

**Status**: Future (after Phase 6 complete)

### Focus Areas
- Faster than required (not just "fast enough")
- Memory optimization
- GPU utilization optimization
- I/O optimization
- Analysis pipeline optimization

### Why After Hardware Abstraction
- Optimize for all cameras, not just PCO
- Architecture is stable
- Abstraction layer won't change performance characteristics

**See**: `../performance/BOTTLENECK_ANALYSIS.md` for known issues

---

## Phase 8: Benchmarking for Publication

**Goal**: Compare performance against previous methods in preparation for publication.

**Status**: Future (after Phase 7 complete)

### Activities
- Benchmark against existing ISI software
- Compare performance metrics
- Document improvements
- Prepare performance data for publication
- Create comparison figures
- Validate scientific claims

### Purpose
Publication of the software platform

---

## Phase 9: Polish & Documentation

**Goal**: Final polish for version 1.0 release.

**Status**: Future (after Phase 8 complete)

### Activities
- Final code cleanup
- Polish UI/UX
- Complete user documentation
- API documentation
- Tutorial videos/guides
- Final testing
- Prepare release materials

### Output
Ready for v1.0 Release

---

## 🟢 VERSION 1.0 RELEASE

**After Phase 9 completion**

### What's Included
- ✓ Scientifically validated
- ✓ Polished GUI
- ✓ Multi-camera support
- ✓ Easy installation
- ✓ Cross-platform
- ✓ Optimized performance
- ✓ Benchmarked against alternatives
- ✓ Complete documentation
- ✓ Publication-ready

### Milestone
Official v1.0 release to neuroscience community

---

## Phase 10+: Long-term Extensibility

**Goal**: Enable community extensions and long-term maintenance.

**Status**: Future (after v1.0 release)

### Extensibility Implementation
- Complete plugin system (architecture from Phase 1)
- Plugin API for new cameras
- Support for different monitor types
- Multiple GPU architectures
- Analysis method plugins
- Community contribution framework

### Infrastructure
- Plugin API documentation
- Extension guidelines
- Community contribution process
- Long-term maintenance model

---

## Current Focus

**We are in Phase 0**: Scientific Correctness & Validation

All architectural decisions, optimization, packaging, and extensibility are explicitly deferred until correctness is achieved.

---

## Phase Dependencies & Release Timeline

```
Phase 0: Correctness
    ↓
Phase 1: Modularization + Extensibility Architecture
    ↓
Phase 2: MVP GUI
    ↓
Phase 3: Verification
    ↓
Phase 4: Cleanup
    ↓
🔵 INTERNAL ALPHA (Kim Lab + collaborators)
    ↓
Phase 5: Hardware Abstraction
    ↓
Phase 6: Packaging
    ↓
🟢 PUBLIC ALPHA (Broader community)
    ↓
Phase 7: Optimization
    ↓
Phase 8: Benchmarking
    ↓
Phase 9: Polish
    ↓
🟢 VERSION 1.0 RELEASE
    ↓
Phase 10+: Extensibility & Maintenance
```

Each phase depends on the previous phase being complete. No skipping ahead.

Alpha releases provide feedback checkpoints before final optimization and release.

---

## Key Decisions

### Hardware Abstraction Before Packaging (Phases 5 → 6)
- Rationale: Package the abstracted version, not PCO-specific code
- Avoids re-packaging after abstraction
- Enables broader alpha testing

### Optimization After Abstraction (Phase 7 after 5)
- Rationale: Optimize for all cameras, not just one
- Architecture stable before optimization
- Avoids re-optimizing after abstraction changes

### Extensibility Architecture in Phase 1, Implementation in Phase 10+
- Rationale: Design for extensibility early, implement when stable
- Avoids retrofitting extensibility later
- Full plugin system only after v1.0 is stable
