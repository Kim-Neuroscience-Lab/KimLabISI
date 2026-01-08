# KimLabISI Documentation

Documentation for the Kim Lab Intrinsic Signal Imaging (ISI) platform.

## Documentation Structure

### Planning (`planning/`)
Project planning, roadmap, and phase specifications.
- `ROADMAP.md` - Overall project roadmap
- `PHASE_0_CORRECTNESS.md` - Current phase: scientific correctness
- `OPEN_QUESTIONS.md` - Questions requiring evaluation
- `EVALUATION_CRITERIA.md` - How we evaluate alternatives

### Scientific (`scientific/`)
Scientific validation against published methods.
- `MARSHEL_2011_VALIDATION.md` - Stimulus generation validation
- `GARRETT_2014_VALIDATION.md` - Analysis methodology validation
- `SPHERICAL_PROJECTION.md` - Mathematical derivation
- `FOV_CALCULATIONS.md` - Mouse visual field calculations
- `REFERENCES.bib` - Bibliography

### References (`references/`)
External scientific literature (PDFs).
- `marshel_et_al_si.pdf` - Marshel et al. 2011 supplemental info
- `garrett_et_al_2014.pdf` - Garrett et al. 2014 paper

### Hardware (`hardware/`)
Vendor documentation and hardware manuals.
- `pco_camera_manual.txt` - PCO camera SDK documentation

### Architecture (`architecture/`)
System architecture documentation.
- `CURRENT_STATE.md` - Current implementation (subject to change)

### Performance (`performance/`)
Performance analysis and optimization tracking.
- `BOTTLENECK_ANALYSIS.md` - Known performance issues

### Audit (`audit/`)
Code quality, technical debt, and review tracking.
- `TECHNICAL_DEBT.md` - Known issues and debt
- `DEPRECATED_CODE.md` - Legacy code to remove

### ADRs (`adr/`)
Architecture Decision Records.
- No ADRs yet - will be created as architectural decisions are made

### Archive (`archive/`)
Old documentation from previous phases (reference only).

### API (`api/`)
API documentation (Phase 1+ work).

### User (`user/`)
End-user documentation (future work).

## Current Phase: Phase 0

**Goal**: Scientific Correctness & Validation

We are currently in Phase 0, focusing exclusively on ensuring correct behavior according to published scientific methods. This is the foundation for all subsequent phases.

**Complete Roadmap**: See `planning/ROADMAP.md` for the full 10-phase plan from correctness through v1.0 release and beyond.

**Current Phase Details**: See `planning/PHASE_0_CORRECTNESS.md` for detailed Phase 0 plan.

## Contributing to Documentation

- Update `TODO.md` as tasks complete
- Update `CHANGELOG.md` with significant changes
- Create ADRs when making architectural decisions
- Keep scientific validation documents up to date
- Document findings and deviations from papers

## Quick Reference

- **What are we doing now?** See `planning/PHASE_0_CORRECTNESS.md`
- **What needs to be done?** See `TODO.md`
- **What's undecided?** See `planning/OPEN_QUESTIONS.md`
- **Current implementation?** See `architecture/CURRENT_STATE.md`
- **Scientific validation?** See `scientific/` directory
- **Known issues?** See `audit/TECHNICAL_DEBT.md`

## Project-Wide Documents

- `TODO.md` - Project task tracking
- `CHANGELOG.md` - Version history and changes

## Archive

Old documentation from previous phases has been moved to `archive/` for historical reference.
