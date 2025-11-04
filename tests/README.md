# Tests

Test suite for KimLabISI (to be implemented).

## Test Categories

### Unit Tests

Test individual components:
- `test_camera.py` - Camera capture and timestamp handling
- `test_stimulus.py` - Stimulus generation algorithms
- `test_analysis.py` - Analysis pipeline algorithms
- `test_storage.py` - HDF5 save/load
- `test_config.py` - Configuration validation

### Integration Tests

Test component interactions:
- `test_acquisition.py` - Full acquisition workflow
- `test_timestamp_matching.py` - Camera/stimulus synchronization
- `test_end_to_end.py` - Complete workflow (generation → acquisition → analysis)

### Validation Tests

Test against reference data:
- `test_matlab_validation.py` - Compare to MATLAB reference implementation
- `test_timing_accuracy.py` - Verify timestamp precision
- `test_frame_guarantee.py` - Verify zero dropped frames

## Running Tests

```bash
pytest tests/
```

## Test Data

Reference data and expected outputs will be stored in `tests/data/`.

## Coverage Goals

- Unit tests: > 80% coverage
- Integration tests: All critical workflows
- Validation tests: Perfect correlation with MATLAB (r > 0.99)

## TODO

- [ ] Implement unit tests
- [ ] Implement integration tests
- [ ] Create reference test data
- [ ] Set up continuous integration
- [ ] Add performance benchmarks
