# Session Management Architecture

**Status:** Design Complete - Implementation Planned for Post-Stage 1
**Created:** 2025-11-26
**Purpose:** FAIR-compliant scientific data management for ISI experiments

---

## Overview

This document describes the comprehensive session management system designed for KimLabISI. This system implements FAIR principles (Findable, Accessible, Interoperable, Reusable) for neuroscience data management.

**Implementation Status:** NOT YET IMPLEMENTED - This is the design specification.

---

## Session Directory Structure

```
sessions/
└── {session_id}/                          # e.g., mouse_M137_P60_20251126_143022/
    ├── session.yaml                       # Master session metadata (human-readable)
    ├── session.lock                       # Lock file (prevents concurrent access)
    ├── README.txt                         # Auto-generated human-readable summary
    ├── CITATION.txt                       # How to cite this session
    ├── LICENSE.txt                        # Data license (CC-BY, etc.)
    │
    ├── metadata/                          # All metadata (version controlled)
    │   ├── session_info.json             # Basic session metadata
    │   ├── animal_info.json              # Subject metadata
    │   ├── experimenter_info.json        # Who performed experiment
    │   ├── hardware_info.json            # Equipment serial numbers, versions
    │   ├── software_versions.json        # Git commit, package versions
    │   ├── data_provenance.json          # Complete processing history
    │   └── checksums.json                # SHA256 hashes for data integrity
    │
    ├── preparation/                       # Pre-acquisition setup
    │   ├── preparation_params.json       # Camera settings, monitor geometry
    │   ├── head_ring.png                 # Circle overlay from camera_focus.py
    │   ├── anatomy_reference.png         # High-res anatomy image
    │   ├── camera_calibration.json       # Exposure, ROI, bit depth
    │   ├── monitor_geometry.json         # Size, distance, tilt, lateral angle
    │   └── notes.txt                     # Free-form experimenter notes
    │
    ├── stimulus/                          # Generated stimuli
    │   ├── stimulus_params.json          # Generation parameters
    │   ├── stimulus_metadata.json        # Generation timestamp, GPU info
    │   ├── library/                      # HDF5 stimulus datasets
    │   │   ├── LR_stimulus.h5            # Left-Right sweep
    │   │   ├── RL_stimulus.h5            # Right-Left sweep
    │   │   ├── TB_stimulus.h5            # Top-Bottom sweep
    │   │   └── BT_stimulus.h5            # Bottom-Top sweep
    │   └── previews/                     # MP4 previews
    │       ├── LR_preview.mp4
    │       ├── RL_preview.mp4
    │       ├── TB_preview.mp4
    │       └── BT_preview.mp4
    │
    ├── acquisition/                       # Raw acquisition data
    │   ├── acquisition_params.json       # Cycles, baseline, intervals
    │   ├── synchronization.json          # Timing metadata
    │   ├── quality_metrics.json          # Frame drops, timing violations
    │   │
    │   ├── raw/                          # Large binary data
    │   │   ├── camera_frames.h5          # Raw camera data (10-50 GB)
    │   │   └── stimulus_presentation.h5  # Stimulus timing log
    │   │
    │   └── exports/                      # User-friendly exports
    │       ├── LR_camera_recording.mp4
    │       ├── RL_camera_recording.mp4
    │       ├── TB_camera_recording.mp4
    │       ├── BT_camera_recording.mp4
    │       ├── LR_stimulus_presented.mp4
    │       ├── RL_stimulus_presented.mp4
    │       ├── TB_stimulus_presented.mp4
    │       └── BT_stimulus_presented.mp4
    │
    ├── analysis/                          # Analysis outputs
    │   ├── analysis_params.json          # Analysis parameters used
    │   ├── analysis_log.txt              # Processing log
    │   │
    │   ├── intermediate/                 # Intermediate results (HDF5)
    │   │   ├── phase_maps.h5             # Per-direction phase/magnitude
    │   │   └── fft_maps.h5               # FFT intermediate results
    │   │
    │   ├── results/                      # Final results (HDF5 + exports)
    │   │   ├── retinotopy.h5             # Combined retinotopy maps
    │   │   ├── visual_field_sign.h5      # VFS maps
    │   │   └── boundaries.h5             # Area boundaries
    │   │
    │   ├── quality/                      # Quality metrics
    │   │   ├── snr_metrics.json
    │   │   ├── coverage_metrics.json
    │   │   ├── coherence_stats.json
    │   │   └── quality_report.txt
    │   │
    │   └── figures/                      # Publication-quality figures
    │       ├── anatomy.png
    │       ├── anatomy.pdf
    │       ├── horizontal_retinotopy.png
    │       ├── horizontal_retinotopy.pdf
    │       ├── vertical_retinotopy.png
    │       ├── vertical_retinotopy.pdf
    │       ├── vfs_raw.png
    │       ├── vfs_statistical.png
    │       ├── boundaries_overlay.png
    │       ├── composite_figure.png
    │       └── debug/
    │
    └── exports/                           # Shareable archive
        ├── session_portable.zip          # Complete session archive
        ├── figures_only.zip              # Just publication figures
        └── export_manifest.json
```

---

## File Naming Conventions

### Session IDs
- Format: `{species}_{animalID}_{age}_{date}_{time}_{optional_note}`
- Example: `mouse_M137_P60_20251126_143022_V1mapping`
- Example: `mouse_M137_P60_20251126_143022` (minimal)

### Timestamps
- ISO 8601: `2025-11-26T14:30:22.123456Z`
- Filenames: `YYYYMMDD_HHMMSS`
- JSON: Full ISO format with microseconds

### Direction Labels
- `LR`: Left-to-Right (azimuth 0°)
- `RL`: Right-to-Left (azimuth 180°)
- `TB`: Top-to-Bottom (elevation 90°)
- `BT`: Bottom-to-Top (elevation 270°)

### File Extensions
- Raw data: `.h5` (HDF5)
- Metadata: `.json` (machine), `.yaml` (human)
- Figures: `.png` (300+ DPI), `.pdf` (vector)
- Videos: `.mp4` (H.264)
- Logs: `.txt`
- Archives: `.zip`

---

## Metadata Schemas

### session.yaml (Master Metadata)

Human-readable YAML containing:
- Session identification
- Animal information
- Experimental context
- Hardware configuration
- Software versions
- Processing history
- Data integrity checksums
- Citations and licenses

See `docs/metadata_schemas.md` for complete examples.

---

## Python API Design

### Core Classes

```python
from isi.session import ISISession, SessionConfig

# Create session
config = SessionConfig(
    animal_id="M137",
    age="P60",
    experimenter="Jane Doe",
    genotype="Emx1-Cre"
)
session = ISISession.create(config)

# Save data at each stage
session.save_preparation_data(...)
session.save_stimulus(...)
session.save_acquisition(...)
session.analyze()

# Export
session.export_figures(dpi=300)
session.export_videos()
session.create_portable_archive()
```

### Integration with Existing Scripts

The session management system wraps around existing standalone scripts:

```python
# stimulus_generation.py can work standalone OR with session
def main(session=None):
    params = StimulusParams(...)
    generator = StimulusGenerator(params)
    library = generator.generate_library()

    if session:
        # Save to session
        for direction, frames in library.items():
            session.save_stimulus(direction, frames, asdict(params))
    else:
        # Save to current directory (original behavior)
        save_stimulus_library(library)
```

---

## Implementation Phases

### Phase 1: Core Session Management (Post-Stage 1)
- Implement `ISISession` class
- Create directory structure
- Metadata generation
- Provenance tracking

### Phase 2: Integration
- Update existing scripts to accept optional session parameter
- Maintain standalone functionality
- Add session-aware save/load functions

### Phase 3: Export Capabilities
- Video export (MP4)
- Figure generation (PNG/PDF)
- Portable archives (ZIP)

### Phase 4: Validation
- Checksum verification
- Pipeline validation
- Quality metrics

---

## FAIR Principles Compliance

### Findable
- Unique session IDs
- Structured metadata
- Searchable JSON/YAML

### Accessible
- Standard file formats (HDF5, JSON, PNG, MP4)
- Human-readable documentation
- Portable archives

### Interoperable
- Schema versioning
- Standard neuroscience formats
- Clear documentation

### Reusable
- Complete provenance
- Software versions
- Git commit tracking
- Checksums for integrity

---

## Standards Alignment

### Considered Standards

1. **BIDS (Brain Imaging Data Structure)**
   - Primarily for MRI/fMRI
   - Not directly applicable to ISI
   - Borrowed: Directory structure, metadata principles

2. **NWB (Neurodata Without Borders)**
   - For neurophysiology
   - Could export to NWB format as optional feature
   - Borrowed: Provenance tracking, hardware metadata

3. **OME (Open Microscopy Environment)**
   - For microscopy
   - Most relevant for imaging
   - Borrowed: Image metadata, hardware tracking

### Custom Adaptations

ISI has unique requirements:
- Spherical stimulus geometry
- VSync timing precision
- Fourier-based analysis
- Multiple sweep directions

Therefore: Custom schema + alignment with standards where relevant

---

## Future Enhancements

### Optional NWB Export
```python
session.export_to_nwb()
```

### Database Integration
- SQLite for session catalog
- Search/filter sessions
- Quick statistics

### Web Viewer
- Browser-based session viewer
- No software installation required
- Share via URL

### Automated Quality Control
- Frame-by-frame analysis
- Motion detection
- SNR computation
- Automated flagging

---

## References

- **FAIR Principles**: Wilkinson et al. (2016). Sci Data 3:160018
- **BIDS**: Gorgolewski et al. (2016). Sci Data 3:160044
- **NWB**: Rübel et al. (2022). eLife 11:e78362
- **OME**: Goldberg et al. (2005). Genome Biol 6:R47

---

## Notes for Implementation

### Priority Items
1. Session directory creation
2. Metadata generation (YAML/JSON)
3. Provenance tracking
4. HDF5 data organization

### Can Wait
1. Video export (nice-to-have)
2. NWB export (optional)
3. Web viewer (future)
4. Database (future)

### Integration Strategy
- Start with minimal session wrapper
- Keep existing scripts working standalone
- Gradually add session features
- Don't break current workflow

---

**Last Updated:** 2025-11-26
**Status:** Design specification - awaiting implementation
**Next Step:** Complete Stage 1, then implement this system
