# Open Questions

Questions requiring research, evaluation, and decision-making. Organized by phase.

## Phase 0 Questions (Scientific/Behavioral)

### FOV Rectangle Implementation
- **Q**: What are the correct mouse eye FOV parameters to use?
  - Horizontal FOV?
  - Vertical FOV?
  - Source/reference?
- **Q**: How should FOV rectangle be configured?
  - Per experiment?
  - Per animal?
  - Global default with override?

### Scientific Validation
- **Q**: What constitutes "validated" for each component?
- **Q**: Do we have ground truth data to validate against?
- **Q**: What are acceptable tolerances for numerical comparisons?

### Timing and Synchronization
- **Q**: What is the magnitude and pattern of current timing drift?
- **Q**: What are the root causes?
- **Q**: What level of timing precision is required scientifically?

## Phase 1 Questions (Modularization + Extensibility Architecture) - Deferred

### Threading Architecture
- **Status**: Undecided
- **Current**: GLFW on main thread, camera reader on background thread
- **Question**: Is this the right threading model?
- **Evaluation needed**: Research alternatives, prototype, benchmark

### Data Storage Format
- **Status**: Undecided
- **Current**: HDF5 with gzip compression
- **Question**: Is HDF5 optimal for our use case?
- **Alternatives**: zarr, custom binary, memory-mapped files
- **Evaluation needed**: Benchmark I/O performance with typical dataset sizes

### GPU Acceleration Strategy
- **Status**: Undecided
- **Current**: Mix of CuPy and PyTorch
- **Question**: What is the optimal GPU approach?
- **Evaluation needed**: When to use CuPy vs PyTorch vs custom CUDA kernels

### Memory Management
- **Status**: Undecided
- **Current**: Load entire datasets into RAM
- **Issue**: RAM is current bottleneck
- **Question**: What memory management strategy to use?
- **Alternatives**: Streaming, chunked processing, memory-mapped arrays, GPU-direct

### GUI Framework
- **Status**: Undecided
- **Current**: No GUI (CLI only)
- **Ruled out**: Web-based
- **Question**: What GUI framework to use?
- **Evaluation needed**: Research options, prototype

### Extensibility Architecture
- **Status**: Undecided
- **Question**: How to design for extensibility?
- **Considerations**:
  - Interface definitions for plugins
  - Loose coupling patterns
  - Event/messaging system
  - Dependency injection
- **Note**: Design in Phase 1, full implementation in Phase 10+

## Phase 2 Questions (MVP GUI) - Deferred

### GUI Framework
- **Status**: Undecided
- **Ruled out**: Web-based
- **Question**: What GUI framework to use?
- **Evaluation needed**: After Phase 1 modularization complete

## Phase 5 Questions (Hardware Abstraction) - Deferred

### Camera Abstraction Design
- **Question**: How to abstract camera interface?
- **Question**: What cameras to support? (Basler, FLIR, Thorlabs, etc.)
- **Question**: Plugin system design?
- **Evaluation needed**: Research how other labs handle multiple camera vendors

## Phase 6 Questions (Packaging) - Deferred

### Installation & Distribution
- **Question**: What packaging approach?
- **Alternatives**: Poetry, conda, Docker, standalone executable
- **Cross-platform**: Windows, Linux, macOS support
- **Note**: Package the hardware-abstracted version (after Phase 5)

## Phase 7+ Questions (Optimization & Beyond) - Deferred

To be determined after Phase 6 packaging is complete.
