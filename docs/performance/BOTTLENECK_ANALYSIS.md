# Performance Bottleneck Analysis

**Note**: This documents known performance issues. Performance optimization is Phase 2 work (after Phase 0 correctness and Phase 1 architecture).

**Last Updated**: 2026-01-08

## System Specifications

- **GPU**: NVIDIA GeForce RTX 4070 (12GB VRAM)
- **RAM**: 34.1GB
- **Python**: 3.10

## Known Bottlenecks

### 1. RAM Bottleneck (Critical)

**Issue**: Analysis pipeline runs out of memory or becomes extremely slow.

**Symptoms**:
- Full acquisition session analysis could take hours (currently)
- Trend suggests could take days with all analysis methods added
- RAM consumption grows with dataset size

**Current Implementation**:
- Loads entire dataset into RAM
- Processes all frames at once for each direction

**Root Cause**:
- No streaming or chunked processing
- Entire dataset must fit in memory

**Status**: Phase 2 work (deferred)

**Potential Solutions** (to evaluate in Phase 1/2):
- Chunked processing
- Memory-mapped arrays
- Streaming analysis
- GPU-direct transfer (camera → GPU without CPU RAM)

### 2. Data I/O Performance

**Issue**: Slow loading and saving of data.

**Current Implementation**:
- HDF5 with gzip compression
- Sequential reads/writes

**Symptoms**:
- Long load times at start of analysis
- Slow data saving during acquisition

**Status**: Phase 2 work (deferred)

**Potential Solutions** (to evaluate in Phase 1/2):
- Different compression (lz4, blosc)
- Different format (zarr)
- Parallel I/O
- Async I/O during acquisition

### 3. GPU Underutilization

**Issue**: GPU not fully utilized during analysis.

**Observations**:
- GPU acceleration implemented but still slow
- May have CPU bottlenecks preventing GPU saturation

**Status**: Phase 2 work (requires profiling)

**Investigation needed**:
- Profile GPU utilization during analysis
- Identify CPU-GPU transfer bottlenecks
- Identify CPU preprocessing bottlenecks

### 4. Acquisition Unresponsiveness

**Issue**: Program unresponsive during acquisition.

**Symptoms**:
- Cannot interact with program during recording
- Cannot stop acquisition gracefully

**Root Cause**:
- Main thread blocked by acquisition loop
- No GUI event handling during acquisition

**Status**: Phase 1 work (architecture-dependent)

**Notes**:
- Fix depends on threading model decision
- May require architectural changes

## Profiling Data

**TO BE COLLECTED**: Detailed profiling results with:
- Typical dataset characteristics
- Time breakdown by operation
- CPU/GPU/I/O utilization
- Memory usage patterns

## Optimization Strategy (Phase 2)

1. Profile Phase 1 architecture with correct Phase 0 implementation
2. Identify actual bottlenecks (don't assume)
3. Optimize hot paths first
4. Benchmark improvements
5. Document optimizations

## Non-Issues

### Stimulus Generation
Current stimulus generation performance is acceptable. The LR/RL, TB/BT optimization (generating only 2 directions instead of 4) would be a nice-to-have but not critical.
