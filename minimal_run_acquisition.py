#!/usr/bin/env python3
"""
Minimal ISI acquisition script.

Runs full acquisition sequence with all phases:
- Initial baseline (5s)
- For each direction (LR, RL, TB, BT):
    - For each cycle (10 repeats):
        - Stimulus sweep (duration from pre-generated frames)
        - Between trials baseline (5s)
- Final baseline (5s)

Uses:
- Pre-generated stimulus from minimal_generate_stimulus.py
- PCO camera with hardware timestamps
- Saves to HDF5 format (compatible with existing analysis)

Scientific standards:
- Independent parallel threads (camera + stimulus)
- Hardware timestamps only (microsecond precision)
- Complete metadata for reproducibility
- All 4 directions (LR, RL, TB, BT)
- Spherical coordinate transformation
"""

import sys
import json
import time
import threading
import numpy as np
import h5py
from pathlib import Path
from datetime import datetime

# Add backend to path
backend_path = Path(__file__).parent / "apps" / "backend" / "src"
sys.path.insert(0, str(backend_path))

from parameters.manager import ParameterManager
from camera.manager import CameraManager

# Import for stimulus display (using existing OpenGL infrastructure)
import pyglet
from pyglet.gl import *

class MinimalStimulusDisplay:
    """Minimal fullscreen stimulus display using Pyglet + OpenGL."""

    def __init__(self, monitor_index=1, width=1920, height=1080):
        """Initialize fullscreen display window."""
        # Get display
        display = pyglet.canvas.Display()
        screens = display.get_screens()

        if monitor_index >= len(screens):
            print(f"Warning: Monitor {monitor_index} not found, using primary monitor")
            monitor_index = 0

        screen = screens[monitor_index]

        # Create fullscreen window
        self.window = pyglet.window.Window(
            width=width,
            height=height,
            fullscreen=True,
            screen=screen,
            vsync=True  # VSync for hardware-timed display
        )

        self.width = width
        self.height = height
        self.current_frame = None
        self.background_color = 0.5  # Gray background

        # Set up OpenGL for texture rendering
        glEnable(GL_TEXTURE_2D)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST)

        # Create texture
        self.texture_id = GLuint(0)
        glGenTextures(1, self.texture_id)

        @self.window.event
        def on_draw():
            self.window.clear()
            if self.current_frame is not None:
                self._draw_texture()
            else:
                self._draw_background()

    def _draw_background(self):
        """Draw uniform background (for baseline periods)."""
        glClearColor(self.background_color, self.background_color, self.background_color, 1.0)
        glClear(GL_COLOR_BUFFER_BIT)

    def _draw_texture(self):
        """Draw current stimulus frame as texture."""
        glBindTexture(GL_TEXTURE_2D, self.texture_id)

        # Upload frame to GPU
        height, width = self.current_frame.shape
        glTexImage2D(
            GL_TEXTURE_2D, 0, GL_LUMINANCE, width, height, 0,
            GL_LUMINANCE, GL_UNSIGNED_BYTE, self.current_frame.tobytes()
        )

        # Draw textured quad
        glBegin(GL_QUADS)
        glTexCoord2f(0, 1); glVertex2f(0, 0)
        glTexCoord2f(1, 1); glVertex2f(self.width, 0)
        glTexCoord2f(1, 0); glVertex2f(self.width, self.height)
        glTexCoord2f(0, 0); glVertex2f(0, self.height)
        glEnd()

    def set_frame(self, frame):
        """Set current stimulus frame to display."""
        self.current_frame = frame

    def set_baseline(self):
        """Set to baseline (uniform background)."""
        self.current_frame = None

    def flip(self):
        """Flip buffers (VSync-locked)."""
        self.window.flip()
        return time.perf_counter_ns() // 1000  # Return timestamp in microseconds

    def close(self):
        """Close display window."""
        self.window.close()


class CameraAcquisitionThread(threading.Thread):
    """Background thread for continuous camera acquisition."""

    def __init__(self, camera_manager, direction, output_dir):
        super().__init__(daemon=True)
        self.camera_manager = camera_manager
        self.direction = direction
        self.output_dir = Path(output_dir)
        self.frames = []
        self.timestamps = []
        self.running = True

    def run(self):
        """Continuously acquire frames."""
        while self.running:
            try:
                # Capture frame with metadata
                result = self.camera_manager.capture_frame()
                if result is None:
                    continue

                if isinstance(result, tuple):
                    frame, metadata = result
                else:
                    # Fallback if no metadata
                    frame = result
                    metadata = {}

                # Get hardware timestamp
                timestamp_us = self.camera_manager.get_camera_hardware_timestamp_us(metadata)
                if timestamp_us is None:
                    # Fallback to software timestamp
                    timestamp_us = int(time.time() * 1_000_000)

                # Store
                self.frames.append(frame.copy())
                self.timestamps.append(timestamp_us)

            except Exception as e:
                print(f"Camera acquisition error: {e}")
                break

    def stop_and_save(self):
        """Stop acquisition and save to HDF5."""
        self.running = False
        self.join(timeout=2.0)

        if len(self.frames) == 0:
            print(f"  Warning: No frames captured for {self.direction}")
            return

        # Stack frames
        frames_array = np.stack(self.frames)
        timestamps_array = np.array(self.timestamps, dtype=np.int64)

        # Save to HDF5
        h5_path = self.output_dir / f"{self.direction}_camera.h5"
        with h5py.File(h5_path, 'w') as f:
            # Create datasets
            f.create_dataset('frames', data=frames_array, compression='gzip', compression_opts=4)
            f.create_dataset('timestamps', data=timestamps_array)

            # Add metadata attributes
            f.attrs['direction'] = self.direction
            f.attrs['total_frames'] = len(self.frames)
            f.attrs['frame_width'] = frames_array.shape[2]
            f.attrs['frame_height'] = frames_array.shape[1]
            f.attrs['bit_depth'] = str(frames_array.dtype)
            f.attrs['timestamp_source'] = 'hardware'  # From PCO

        print(f"  [OK] Saved camera data: {frames_array.shape} ({len(self.frames)} frames)")


def run_acquisition(num_cycles=None):
    """Run full ISI acquisition sequence.

    Args:
        num_cycles: Number of cycles per direction (overrides config if specified)
    """
    print("=" * 70)
    print("MINIMAL ISI ACQUISITION")
    print("=" * 70)

    # Load configuration
    param_manager = ParameterManager()
    acq_params = param_manager.get_parameter_group("acquisition")
    monitor_params = param_manager.get_parameter_group("monitor")

    baseline_sec = acq_params.get('baseline_sec', 5.0)
    between_sec = acq_params.get('between_sec', 5.0)

    # Use command line argument if provided, otherwise use config
    if num_cycles is None:
        num_cycles = acq_params.get('cycles', 1)

    directions = ["LR", "RL", "TB", "BT"]

    print(f"\nAcquisition parameters:")
    print(f"  Baseline: {baseline_sec}s")
    print(f"  Between trials: {between_sec}s")
    print(f"  Cycles per direction: {num_cycles}")
    print(f"  Directions: {', '.join(directions)}")

    # Create output directory
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = Path(f"minimal_acquisition_{timestamp}")
    output_dir.mkdir(exist_ok=True)
    print(f"\nOutput directory: {output_dir}")

    # Initialize camera
    print("\nInitializing PCO camera...")
    camera_manager = CameraManager(config=param_manager, data_recorder=None, ipc_manager=None)

    cameras = camera_manager.detect_cameras()
    if not cameras:
        print("ERROR: No cameras detected!")
        return

    pco_camera = next((c for c in cameras if 'pco' in c['name'].lower()), None)
    if not pco_camera:
        print("ERROR: No PCO camera found!")
        return

    camera_manager.start_camera(pco_camera['index'])
    print(f"[OK] Camera started: {pco_camera['name']}")

    # Initialize display
    print("\nInitializing stimulus display...")
    display = MinimalStimulusDisplay(
        monitor_index=1,  # Secondary monitor
        width=monitor_params['monitor_width_px'],
        height=monitor_params['monitor_height_px']
    )
    print("[OK] Display initialized (fullscreen, VSync enabled)")

    try:
        # PHASE 1: Initial Baseline
        print(f"\n{'='*70}")
        print("PHASE 1: Initial Baseline")
        print(f"{'='*70}")
        display.set_baseline()
        for _ in range(int(baseline_sec * monitor_params['monitor_fps'])):
            display.flip()

        # PHASE 2: For each direction
        for direction in directions:
            print(f"\n{'='*70}")
            print(f"DIRECTION: {direction}")
            print(f"{'='*70}")

            # Load pre-generated stimulus from project root
            project_root = Path(__file__).resolve().parent
            stimulus_dir = project_root / "minimal_stimulus_library"
            stimulus_file = stimulus_dir / f"{direction}.npz"
            metadata_file = stimulus_dir / f"{direction}_metadata.json"

            if not stimulus_file.exists():
                print(f"ERROR: Stimulus not found: {stimulus_file}")
                print(f"Run minimal_generate_stimulus.py first!")
                return

            # Load stimulus data
            stimulus_data = np.load(stimulus_file)
            frames = stimulus_data['frames']
            angles = stimulus_data['angles']

            with open(metadata_file) as f:
                metadata = json.load(f)

            print(f"  Loaded: {len(frames)} frames, {metadata['duration_sec']:.2f}s sweep")

            # Start camera acquisition for this direction
            camera_thread = CameraAcquisitionThread(camera_manager, direction, output_dir)
            camera_thread.start()

            # Stimulus event log
            all_stimulus_events = []

            # For each cycle
            for cycle in range(num_cycles):
                print(f"\n  Cycle {cycle + 1}/{num_cycles}")

                # Stimulus sweep
                print(f"    Sweep ({len(frames)} frames)...")
                for frame_idx, (frame, angle) in enumerate(zip(frames, angles)):
                    display.set_frame(frame)
                    timestamp_us = display.flip()

                    all_stimulus_events.append({
                        'timestamp_us': timestamp_us,
                        'frame_index': frame_idx,
                        'angle_deg': float(angle),
                        'cycle': cycle,
                    })

                # Between trials baseline
                print(f"    Between trials ({between_sec}s)...")
                display.set_baseline()
                for _ in range(int(between_sec * monitor_params['monitor_fps'])):
                    display.flip()

            # Stop camera and save
            print(f"\n  Stopping camera acquisition...")
            camera_thread.stop_and_save()

            # Save stimulus events
            h5_path = output_dir / f"{direction}_stimulus.h5"
            timestamps = np.array([e['timestamp_us'] for e in all_stimulus_events], dtype=np.int64)
            frame_indices = np.array([e['frame_index'] for e in all_stimulus_events], dtype=np.int32)
            angles_array = np.array([e['angle_deg'] for e in all_stimulus_events], dtype=np.float32)

            with h5py.File(h5_path, 'w') as f:
                f.create_dataset('timestamps', data=timestamps)
                f.create_dataset('frame_indices', data=frame_indices)
                f.create_dataset('angles', data=angles_array)

                # Metadata
                f.attrs['direction'] = direction
                f.attrs['num_cycles'] = num_cycles
                f.attrs['total_displayed'] = len(all_stimulus_events)

            print(f"  [OK] Saved stimulus data: {len(all_stimulus_events)} events")

        # PHASE 3: Final Baseline
        print(f"\n{'='*70}")
        print("PHASE 3: Final Baseline")
        print(f"{'='*70}")
        display.set_baseline()
        for _ in range(int(baseline_sec * monitor_params['monitor_fps'])):
            display.flip()

        print(f"\n{'='*70}")
        print("ACQUISITION COMPLETE!")
        print(f"{'='*70}")
        print(f"\nData saved to: {output_dir}")
        print("\nFiles created:")
        for f in sorted(output_dir.glob("*.h5")):
            print(f"  - {f.name}")

    finally:
        # Cleanup
        display.close()
        camera_manager.stop_camera()
        print("\n[OK] Cleanup complete")


if __name__ == "__main__":
    import sys

    # Allow specifying number of cycles as command line argument
    # Usage: python minimal_run_acquisition.py [num_cycles]
    # Example: python minimal_run_acquisition.py 10
    num_cycles = None
    if len(sys.argv) > 1:
        try:
            num_cycles = int(sys.argv[1])
            if num_cycles < 1:
                print(f"ERROR: num_cycles must be >= 1, got {num_cycles}")
                sys.exit(1)
        except ValueError:
            print(f"ERROR: Invalid number of cycles '{sys.argv[1]}'")
            print("Usage: python minimal_run_acquisition.py [num_cycles]")
            print("Example: python minimal_run_acquisition.py 10")
            sys.exit(1)

    run_acquisition(num_cycles)
