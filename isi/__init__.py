"""
KimLabISI - Intrinsic Signal Imaging for Retinotopic Mapping

A barebones pure-Python implementation for visual retinotopy experiments.

Key Features:
- GPU-accelerated stimulus generation (PyTorch)
- Hardware-timestamped camera acquisition (OpenCV)
- Independent camera and stimulus threads
- Frame-based timing (not time-based)
- Fourier analysis for retinotopic mapping
- Post-hoc timestamp synchronization

Scientific Validity:
- Hardware timestamps for camera and stimulus
- VSync-locked stimulus presentation
- Zero dropped frames guarantee
- Complete data provenance in HDF5
"""

__version__ = "2.0.0"
__author__ = "Kim Lab"
