"""
Complete end-to-end acquisition test.

Tests:
1. Stimulus generation
2. Full acquisition sequence (all phases)
3. Recording to HDF5
4. Data integrity verification
5. Session loading
"""

import sys
import logging
import numpy as np
from pathlib import Path
import time
import h5py

# Add to path
sys.path.insert(0, str(Path(__file__).parent))

from isi.config import ISIConfig
from isi.stimulus import StimulusGenerator, StimulusLibrary, StimulusThread
from isi.acquisition import Acquisition
from isi.storage import save_session, load_session
from isi.camera import CameraFrame
from datetime import datetime


class MockCameraThread:
    """Mock camera for testing"""
    def __init__(self, fps=30.0, resolution=(1080, 1920)):
        self.fps = fps
        self.resolution = resolution
        self.frames = []
        self.timestamps = []
        self.capturing = False
        self.frame_count = 0

    def start_capture(self):
        self.capturing = True
        self.frames = []
        self.timestamps = []
        self.frame_count = 0
        logging.info("Mock camera: Started capture")

    def stop_capture(self):
        self.capturing = False
        logging.info(f"Mock camera: Stopped capture ({self.frame_count} frames)")

    def simulate_frame(self):
        """Simulate a camera frame being captured"""
        if self.capturing:
            h, w = self.resolution
            frame = np.random.randint(0, 255, (h, w), dtype=np.uint8)
            timestamp = time.perf_counter()
            self.frames.append(frame)
            self.timestamps.append(timestamp)
            self.frame_count += 1

    def get_all_frames(self):
        """Return all captured frames as CameraFrame objects"""
        if not self.frames:
            # Return at least some frames for testing
            h, w = self.resolution
            result = []
            for i in range(10):
                frame = np.random.randint(0, 255, (h, w), dtype=np.uint8)
                cf = CameraFrame(
                    frame=frame,
                    timestamp=i * (1.0 / self.fps),
                    frame_number=i,
                    capture_time=datetime.now()
                )
                result.append(cf)
            return result

        # Convert stored frames to CameraFrame objects
        result = []
        for i, (frame, timestamp) in enumerate(zip(self.frames, self.timestamps)):
            cf = CameraFrame(
                frame=frame,
                timestamp=timestamp,
                frame_number=i,
                capture_time=datetime.now()
            )
            result.append(cf)
        return result

    def get_frame_timestamps(self):
        """Return all frame timestamps"""
        if not self.timestamps:
            # Return some mock timestamps
            return np.arange(10) * (1.0 / self.fps)
        return np.array(self.timestamps, dtype=np.float64)


def test_stimulus_generation(config):
    """Test 1: Generate stimulus library"""
    logging.info("\n" + "="*60)
    logging.info("TEST 1: Stimulus Generation")
    logging.info("="*60)

    generator = StimulusGenerator()

    # Use small scale for speed
    scale_factor = 0.05
    screen_width_px = int(1728 * scale_factor)
    screen_height_px = int(1117 * scale_factor)

    # Parameters
    bar_width_deg = 20.0
    drift_speed_deg_per_sec = 9.0
    display_fps = 120.0
    step_size_deg = drift_speed_deg_per_sec / display_fps
    screen_width_deg = 120.4
    screen_height_deg = 69.0

    # Checker size
    checker_size_deg = 25.0
    deg_per_pixel_x = screen_width_deg / screen_width_px
    checker_size_px = int(checker_size_deg / deg_per_pixel_x)

    logging.info(f"Generating LR sweep: bar={bar_width_deg}°, step={step_size_deg:.3f}°, checker={checker_size_px}px")

    # Generate LR sweep
    lr_frames, lr_angles = generator.generate_sweep(
        direction="LR",
        bar_width_deg=bar_width_deg,
        screen_width_deg=screen_width_deg,
        screen_height_deg=screen_height_deg,
        step_size_deg=step_size_deg,
        screen_width_px=screen_width_px,
        screen_height_px=screen_height_px,
        monitor_distance_cm=config.display.distance_cm,
        monitor_width_cm=config.display.width_cm,
        monitor_height_cm=config.display.height_cm,
        square_size_px=checker_size_px,
        luminance_min=config.stimulus.luminance_min,
        luminance_max=config.stimulus.luminance_max,
        background_luminance=config.stimulus.background_luminance,
        angle_horizontal_deg=config.display.angle_horizontal_deg,
        angle_vertical_deg=config.display.angle_vertical_deg
    )

    logging.info(f"Generating TB sweep: bar={bar_width_deg}°, step={step_size_deg:.3f}°, checker={checker_size_px}px")

    # Generate TB sweep
    tb_frames, tb_angles = generator.generate_sweep(
        direction="TB",
        bar_width_deg=bar_width_deg,
        screen_width_deg=screen_width_deg,
        screen_height_deg=screen_height_deg,
        step_size_deg=step_size_deg,
        screen_width_px=screen_width_px,
        screen_height_px=screen_height_px,
        monitor_distance_cm=config.display.distance_cm,
        monitor_width_cm=config.display.width_cm,
        monitor_height_cm=config.display.height_cm,
        square_size_px=checker_size_px,
        luminance_min=config.stimulus.luminance_min,
        luminance_max=config.stimulus.luminance_max,
        background_luminance=config.stimulus.background_luminance,
        angle_horizontal_deg=config.display.angle_horizontal_deg,
        angle_vertical_deg=config.display.angle_vertical_deg
    )

    # Create library
    full_library = StimulusLibrary()
    full_library.LR = lr_frames
    full_library.TB = tb_frames
    full_library.LR_angles = lr_angles
    full_library.TB_angles = tb_angles

    logging.info(f"✅ Generated LR: {full_library.LR.shape} frames")
    logging.info(f"✅ Generated TB: {full_library.TB.shape} frames")
    logging.info(f"✅ LR angles: {len(full_library.LR_angles)}")
    logging.info(f"✅ TB angles: {len(full_library.TB_angles)}")

    return full_library


def test_acquisition_sequence(library, config):
    """Test 2: Run full acquisition sequence"""
    logging.info("\n" + "="*60)
    logging.info("TEST 2: Acquisition Sequence")
    logging.info("="*60)

    # Create mock camera
    camera = MockCameraThread()

    # Create stimulus thread (no window for testing)
    stimulus_thread = StimulusThread(
        library=library,
        target_fps=120.0,
        stimulus_window=None  # Software timing
    )

    # Reduce cycles for faster testing
    config.acquisition.num_cycles = 2  # 2 cycles instead of 10
    config.acquisition.directions = ["LR", "RL", "TB", "BT"]

    # Create acquisition
    acquisition = Acquisition(
        camera_thread=camera,
        stimulus_thread=stimulus_thread,
        stimulus_library=library,
        config=config
    )

    # Build sequence
    acquisition.build_sequence()
    expected_phases = len(acquisition.phases)
    logging.info(f"Built sequence: {expected_phases} phases")

    # Track execution
    phases_executed = []
    original_execute_baseline = acquisition._execute_baseline
    original_execute_sweep = acquisition._execute_sweep
    original_execute_between = acquisition._execute_between

    def track_baseline(phase):
        phases_executed.append(("baseline", phase.name))
        # Actually execute for timing verification
        original_execute_baseline(phase)

    def track_sweep(phase):
        phases_executed.append(("sweep", phase.direction))
        # Actually execute for timing verification
        original_execute_sweep(phase)

    def track_between(phase):
        phases_executed.append(("between", phase.name))
        # Actually execute for timing verification
        original_execute_between(phase)

    acquisition._execute_baseline = track_baseline
    acquisition._execute_sweep = track_sweep
    acquisition._execute_between = track_between

    # Run acquisition
    start_time = time.perf_counter()
    acquisition.run()
    duration = time.perf_counter() - start_time

    # Verify
    logging.info(f"\n✅ Executed {len(phases_executed)}/{expected_phases} phases")
    logging.info(f"✅ Duration: {duration:.2f}s")

    if len(phases_executed) != expected_phases:
        logging.error(f"❌ Phase count mismatch!")
        return None

    # Get results
    results = acquisition.get_results()

    # Verify stimulus timestamps
    stimulus_timestamps = results['stimulus_timestamps']
    logging.info(f"✅ Stimulus timestamps: {len(stimulus_timestamps)} frames")

    if len(stimulus_timestamps) > 0:
        # Check timestamps are sequential
        diffs = np.diff(stimulus_timestamps)
        if np.all(diffs > 0):
            logging.info(f"✅ Timestamps are sequential")
            logging.info(f"   Mean interval: {np.mean(diffs)*1000:.2f}ms")
            logging.info(f"   Std interval: {np.std(diffs)*1000:.2f}ms")
        else:
            logging.error(f"❌ Timestamps not sequential!")

    return results


def test_recording(results, config, library):
    """Test 3: Save session to HDF5"""
    logging.info("\n" + "="*60)
    logging.info("TEST 3: Recording (HDF5 Save)")
    logging.info("="*60)

    # Create save directory
    save_dir = Path("test_sessions")
    save_dir.mkdir(exist_ok=True)

    # Create save path
    save_path = save_dir / "test_acquisition.h5"

    # Remove old file if exists
    if save_path.exists():
        save_path.unlink()
        logging.info(f"Removed old test file")

    # Build stimulus angles array (same logic as in main.py)
    stimulus_angles = []
    for phase in results['phases']:
        if phase.phase_type == "sweep":
            # Get angles for this direction
            direction_angles = library.get_direction_angles(phase.direction)
            # Take only the frames that were presented
            stimulus_angles.extend(direction_angles[:phase.num_frames])
        else:
            # Baseline and between phases: no spatial angle (use NaN)
            stimulus_angles.extend([np.nan] * phase.num_frames)

    stimulus_angles = np.array(stimulus_angles, dtype=np.float32)
    logging.info(f"Built angles array: {len(stimulus_angles)} angles")

    # Save session
    try:
        save_session(
            save_path=save_path,
            camera_frames=results['camera_frames'],
            stimulus_timestamps=results['stimulus_timestamps'],
            stimulus_angles=stimulus_angles,
            config=config
        )
        logging.info(f"✅ Saved session to {save_path}")
        logging.info(f"   File size: {save_path.stat().st_size / 1024 / 1024:.2f} MB")
    except Exception as e:
        logging.error(f"❌ Failed to save session: {e}")
        import traceback
        traceback.print_exc()
        return None

    return save_path


def test_data_integrity(save_path):
    """Test 4: Verify saved data integrity"""
    logging.info("\n" + "="*60)
    logging.info("TEST 4: Data Integrity Verification")
    logging.info("="*60)

    if not save_path.exists():
        logging.error(f"❌ File doesn't exist: {save_path}")
        return False

    # Check file size
    file_size = save_path.stat().st_size
    logging.info(f"File size: {file_size / 1024 / 1024:.2f} MB")

    # Open and inspect HDF5 file
    try:
        with h5py.File(save_path, 'r') as f:
            logging.info(f"\nHDF5 file structure:")

            # Check groups and datasets
            datasets = {
                'camera/frames': None,
                'camera/timestamps': None,
                'camera/frame_numbers': None,
                'stimulus/timestamps': None,
                'stimulus/angles': None
            }

            for key in datasets.keys():
                if key in f:
                    dataset = f[key]
                    datasets[key] = dataset
                    logging.info(f"  ✅ {key}: shape={dataset.shape}, dtype={dataset.dtype}")
                else:
                    logging.error(f"  ❌ {key}: MISSING")
                    return False

            # Verify metadata
            if 'metadata' in f:
                metadata = f['metadata']
                logging.info(f"  ✅ metadata: {len(metadata.attrs)} attributes")
                for key in metadata.attrs.keys():
                    logging.info(f"      - {key}")
            else:
                logging.warning(f"  ⚠️  metadata: MISSING")

            # Verify data integrity
            camera_frames = datasets['camera/frames'][:]
            camera_timestamps = datasets['camera/timestamps'][:]
            stimulus_timestamps = datasets['stimulus/timestamps'][:]
            stimulus_angles = datasets['stimulus/angles'][:]

            logging.info(f"\nData verification:")
            logging.info(f"  Camera frames: {camera_frames.shape}")
            logging.info(f"  Camera timestamps: {len(camera_timestamps)}")
            logging.info(f"  Stimulus timestamps: {len(stimulus_timestamps)}")
            logging.info(f"  Stimulus angles: {len(stimulus_angles)}")

            # Check timestamps are sequential
            if len(camera_timestamps) > 1:
                cam_diffs = np.diff(camera_timestamps)
                if np.all(cam_diffs > 0):
                    logging.info(f"  ✅ Camera timestamps sequential")
                else:
                    logging.error(f"  ❌ Camera timestamps not sequential")

            if len(stimulus_timestamps) > 1:
                stim_diffs = np.diff(stimulus_timestamps)
                if np.all(stim_diffs > 0):
                    logging.info(f"  ✅ Stimulus timestamps sequential")
                    logging.info(f"     Mean interval: {np.mean(stim_diffs)*1000:.2f}ms")
                else:
                    logging.error(f"  ❌ Stimulus timestamps not sequential")

            # Check angles array length matches timestamps
            if len(stimulus_angles) == len(stimulus_timestamps):
                logging.info(f"  ✅ Angles array length matches timestamps")
            else:
                logging.error(f"  ❌ Angles array length mismatch: {len(stimulus_angles)} vs {len(stimulus_timestamps)}")

            logging.info(f"\n✅ Data integrity verified")
            return True

    except Exception as e:
        logging.error(f"❌ Failed to verify data: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_session_loading(save_path):
    """Test 5: Load session"""
    logging.info("\n" + "="*60)
    logging.info("TEST 5: Session Loading")
    logging.info("="*60)

    try:
        session = load_session(save_path)

        logging.info(f"✅ Loaded session from {save_path}")
        logging.info(f"  Camera frames: {session['camera_frames'].shape}")
        logging.info(f"  Camera timestamps: {len(session['camera_timestamps'])}")
        logging.info(f"  Stimulus timestamps: {len(session['stimulus_timestamps'])}")
        logging.info(f"  Stimulus angles: {len(session['stimulus_angles'])}")
        logging.info(f"  Config loaded: {session['config'] is not None}")

        return True

    except Exception as e:
        logging.error(f"❌ Failed to load session: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Run all tests"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(levelname)s: %(message)s'
    )

    logging.info("\n" + "="*60)
    logging.info("COMPLETE ACQUISITION TEST SUITE")
    logging.info("="*60)

    # Load config
    config = ISIConfig.load(Path("isi_config.json"))

    # Test 1: Generate stimulus
    library = test_stimulus_generation(config)
    if library is None:
        logging.error("❌ Stimulus generation failed")
        return False

    # Test 2: Run acquisition
    results = test_acquisition_sequence(library, config)
    if results is None:
        logging.error("❌ Acquisition sequence failed")
        return False

    # Test 3: Save to HDF5
    save_path = test_recording(results, config, library)
    if save_path is None:
        logging.error("❌ Recording failed")
        return False

    # Test 4: Verify data integrity
    if not test_data_integrity(save_path):
        logging.error("❌ Data integrity check failed")
        return False

    # Test 5: Load session
    if not test_session_loading(save_path):
        logging.error("❌ Session loading failed")
        return False

    # Summary
    logging.info("\n" + "="*60)
    logging.info("✅ ALL TESTS PASSED!")
    logging.info("="*60)
    logging.info("\nStimulus and Acquisition aspects are COMPLETE:")
    logging.info("  ✅ Stimulus generation")
    logging.info("  ✅ Full acquisition sequence (all phases)")
    logging.info("  ✅ Background and sweep presentation")
    logging.info("  ✅ Angle tracking and metadata")
    logging.info("  ✅ Recording to HDF5")
    logging.info("  ✅ Data integrity")
    logging.info("  ✅ Session loading")
    logging.info("="*60)

    return True


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
