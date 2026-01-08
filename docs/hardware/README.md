# Hardware Documentation

Vendor-provided documentation, manuals, and datasheets for hardware components.

## Camera

### PCO Camera Python SDK Manual
**File**: `pco_camera_manual.txt`

**Description**: Official documentation for the PCO Python SDK (pco-python package).

**Contents**:
- API reference
- Function descriptions
- Parameter specifications
- Usage examples

**Vendor**: PCO AG (Excelitas PCO GmbH)

**SDK Package**: `pco-python`

**Related Code**:
- `isi/acquisition.py` - Camera acquisition implementation
- `isi/camera_focus.py` - Camera preview and focus tool

---

## Additional Hardware

### Display
- Standard LCD/LED monitors with stable refresh rates
- No specific vendor documentation required
- Uses GLFW for hardware abstraction

### GPU
- NVIDIA GPUs with CUDA support
- Standard NVIDIA documentation applies
- PyTorch and CuPy handle GPU abstraction

---

## Notes

- Hardware documentation is provided by vendors
- Always refer to official vendor documentation for hardware-specific details
- This directory contains local copies for offline reference
- Check vendor websites for updated documentation
