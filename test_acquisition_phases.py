"""
Test acquisition phase execution.

Verifies that all phases execute correctly without early termination.
"""

import sys
import logging
import numpy as np
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from isi.config import ISIConfig
from isi.stimulus import StimulusGenerator, StimulusLibrary, StimulusThread
from isi.acquisition import Acquisition

# Mock camera thread for testing
class MockCameraThread:
    def __init__(self):
        self.frames = []
        self.timestamps = []
        self.capturing = False

    def start_capture(self):
        self.capturing = True
        logging.info("Mock camera: Started capture")

    def stop_capture(self):
        self.capturing = False
        logging.info("Mock camera: Stopped capture")

    def get_all_frames(self):
        # Return mock frames
        return np.zeros((100, 480, 640), dtype=np.uint8)

    def get_frame_timestamps(self):
        # Return mock timestamps
        return np.arange(100) * 0.033


def test_acquisition_phases():
    """Test that acquisition executes all phases"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    # Load config
    config = ISIConfig.load(Path("isi_config.json"))

    # Create minimal mock stimulus library
    logging.info("Creating mock stimulus library...")
    library = StimulusLibrary()

    # Create small dummy frames (10x10 pixels, 100 LR frames, 60 TB frames)
    library.LR = np.random.randint(0, 255, (100, 10, 10), dtype=np.uint8)
    library.TB = np.random.randint(0, 255, (60, 10, 10), dtype=np.uint8)
    library.angles_LR = np.linspace(-60, 60, 100, dtype=np.float32)
    library.angles_TB = np.linspace(34, -34, 60, dtype=np.float32)

    # Create mock camera
    camera = MockCameraThread()

    # Create stimulus thread (no window for testing)
    stimulus_thread = StimulusThread(
        library=library,
        target_fps=120.0,
        stimulus_window=None  # Software timing
    )

    # Create acquisition with minimal cycles for testing
    config.acquisition.num_cycles = 1  # Just 1 cycle instead of 10
    config.acquisition.directions = ["LR", "RL"]  # Just 2 directions

    acquisition = Acquisition(
        camera_thread=camera,
        stimulus_thread=stimulus_thread,
        stimulus_library=library,
        config=config
    )

    # Build sequence
    logging.info("Building acquisition sequence...")
    acquisition.build_sequence()

    expected_phases = len(acquisition.phases)
    logging.info(f"Sequence built: {expected_phases} phases")

    # Expected structure:
    # 1. Initial baseline
    # 2-3. LR sweep + between
    # 4-5. RL sweep + between (no between after last)
    # 6. Final baseline
    # Total: 5 phases (baseline, LR, between, RL, baseline)

    # Track phase execution
    phases_executed = []

    # Monkey-patch the execute methods to track execution
    original_baseline = acquisition._execute_baseline
    original_sweep = acquisition._execute_sweep
    original_between = acquisition._execute_between

    def track_baseline(phase):
        phases_executed.append(f"baseline_{phase.name}")
        logging.info(f"  Executing: {phase.name}")
        # Don't actually present frames (too slow)
        # original_baseline(phase)

    def track_sweep(phase):
        phases_executed.append(f"sweep_{phase.direction}")
        logging.info(f"  Executing: {phase.name}")
        # Don't actually present frames (too slow)
        # original_sweep(phase)

    def track_between(phase):
        phases_executed.append(f"between_{phase.name}")
        logging.info(f"  Executing: {phase.name}")
        # Don't actually present frames (too slow)
        # original_between(phase)

    acquisition._execute_baseline = track_baseline
    acquisition._execute_sweep = track_sweep
    acquisition._execute_between = track_between

    # Run acquisition (fast since we're not actually presenting)
    logging.info("Running acquisition...")
    acquisition.run()

    # Verify results
    logging.info(f"\nPhases executed: {len(phases_executed)}/{expected_phases}")
    for i, phase in enumerate(phases_executed, 1):
        logging.info(f"  {i}. {phase}")

    if len(phases_executed) == expected_phases:
        logging.info("\n✅ SUCCESS: All phases executed!")
        return True
    else:
        logging.error(f"\n❌ FAILURE: Only {len(phases_executed)}/{expected_phases} phases executed")
        logging.error("Missing phases:")
        for phase in acquisition.phases:
            if f"{phase.phase_type}_{phase.name if phase.phase_type != 'sweep' else phase.direction}" not in phases_executed:
                logging.error(f"  - {phase.name}")
        return False


if __name__ == "__main__":
    success = test_acquisition_phases()
    sys.exit(0 if success else 1)
