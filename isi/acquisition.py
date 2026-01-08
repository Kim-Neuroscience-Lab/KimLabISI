"""
Acquisition - Bare-metal VSync stimulus presentation + camera capture.

NO Qt, NO GUI, NO event loop - just OpenGL + camera for zero timing overhead.
"""

import time
import sys
import numpy as np
import glfw
from OpenGL import GL
import h5py
import json
from pathlib import Path
import logging
import argparse
from datetime import datetime
from dataclasses import dataclass
from typing import List, Optional
import threading
import queue

# Add parent directory to path to import stimulus_generation
sys.path.insert(0, str(Path(__file__).parent))
from stimulus_generation import StimulusParams

import pco

logging.basicConfig(level=logging.INFO, format='%(message)s')

# Suppress verbose PCO SDK logging (only show warnings/errors)
logging.getLogger('pco').setLevel(logging.WARNING)


@dataclass
class CameraFrame:
    """Single camera frame with hardware timestamp."""
    frame: np.ndarray
    timestamp: float  # Hardware timestamp in seconds since midnight
    frame_number: int
    metadata: dict


class CameraFrameReader(threading.Thread):
    """
    Background thread that continuously reads frames from PCO camera buffer.

    This prevents buffer overflow by draining frames during stimulus presentation,
    ensuring we capture ALL frames regardless of acquisition duration.

    Thread-safe design:
    - Uses queue.Queue for thread-safe frame storage
    - Uses threading.Event for shutdown signaling
    - Only reads frames (camera recording controlled by main thread)
    """

    def __init__(self, camera: 'PCOCamera'):
        super().__init__(daemon=True)
        self.camera = camera
        self.frames: queue.Queue = queue.Queue()
        self.stop_event = threading.Event()
        self.error: Optional[Exception] = None
        self.frames_read = 0

    def run(self):
        """Background thread main loop - continuously reads available frames."""
        logging.info("Camera frame reader thread started")

        try:
            while not self.stop_event.is_set():
                # Check if frames are available (non-blocking)
                try:
                    status = self.camera.cam.rec.get_status()
                    num_available = status.get('dwProcImgCount', 0)

                    if num_available > 0:
                        # Read one frame
                        image, metadata = self.camera.cam.image()

                        # Extract hardware timestamp from BCD format
                        timestamp_bcd = metadata.get('timestamp bcd', {})
                        hour = timestamp_bcd.get('hour', 0)
                        minute = timestamp_bcd.get('minute', 0)
                        second = timestamp_bcd.get('second', 0.0)
                        timestamp = hour * 3600 + minute * 60 + second

                        # Get frame number
                        frame_number = metadata.get('recorder image number', 0)

                        # Store frame in queue (thread-safe)
                        frame = CameraFrame(
                            frame=image.copy(),  # Important: copy to prevent buffer reuse issues
                            timestamp=timestamp,
                            frame_number=frame_number,
                            metadata=metadata
                        )
                        self.frames.put(frame)
                        self.frames_read += 1

                        # Log progress periodically (every 100 frames)
                        if self.frames_read % 100 == 0:
                            logging.debug(f"Camera reader: {self.frames_read} frames captured")
                    else:
                        # No frames available, sleep briefly to avoid busy-waiting
                        time.sleep(0.001)  # 1ms sleep

                except Exception as e:
                    logging.error(f"Error reading frame in background thread: {e}")
                    self.error = e
                    break

        except Exception as e:
            logging.error(f"Fatal error in camera reader thread: {e}")
            self.error = e
        finally:
            logging.info(f"Camera frame reader thread stopped ({self.frames_read} frames captured)")

    def stop_and_get_frames(self) -> List[CameraFrame]:
        """
        Stop the reader thread and return all captured frames.

        Returns:
            List of CameraFrame objects in capture order
        """
        # Signal thread to stop
        self.stop_event.set()

        # Wait for thread to finish (with timeout)
        self.join(timeout=5.0)
        if self.is_alive():
            logging.warning("Camera reader thread did not stop cleanly")

        # Collect all frames from queue
        frames = []
        while not self.frames.empty():
            try:
                frames.append(self.frames.get_nowait())
            except queue.Empty:
                break

        # Check for errors
        if self.error:
            logging.error(f"Camera reader encountered error: {self.error}")

        # Verify frame continuity
        if frames:
            frame_numbers = [f.frame_number for f in frames]
            gaps = []
            for i in range(len(frame_numbers) - 1):
                expected_next = frame_numbers[i] + 1
                actual_next = frame_numbers[i + 1]
                if actual_next != expected_next:
                    gaps.append((frame_numbers[i], frame_numbers[i + 1]))

            if gaps:
                logging.error(f"FRAME DISCONTINUITY DETECTED - {len(gaps)} gaps found:")
                for prev, next_num in gaps[:5]:  # Show first 5 gaps
                    logging.error(f"  Gap: frame {prev} -> {next_num} (missing {next_num - prev - 1} frames)")
                if len(gaps) > 5:
                    logging.error(f"  ... and {len(gaps) - 5} more gaps")
            else:
                logging.info(f"Frame continuity verified: {len(frames)} frames, no gaps")

        return frames


class PCOCamera:
    """Bare-metal PCO camera capture (no Qt, no threads)."""

    def __init__(self):
        """Initialize PCO camera."""
        self.cam: Optional[pco.Camera] = None
        self.recording = False

    def open(self, binning: int = 1):
        """
        Open camera and configure for acquisition.

        Args:
            binning: Hardware binning factor (1, 2, 4, or 8). Must be supported by camera.

        Raises:
            RuntimeError: If camera fails to open or binning not supported.
        """
        logging.info("Opening PCO camera...")

        try:
            self.cam = pco.Camera()

            # Get camera info
            camera_info = self.cam.sdk.get_camera_name()
            logging.info(f"  Camera: {camera_info.get('camera name', 'Unknown')}")

            sensor_format = self.cam.sdk.get_sensor_format()
            sensor_width = sensor_format.get('max horizontal resolution', 2048)
            sensor_height = sensor_format.get('max vertical resolution', 2048)
            logging.info(f"  Sensor: {sensor_width}x{sensor_height}")

            # Validate and apply binning
            if binning > 1:
                description = self.cam.description
                binning_h = description.get('binning horz vec', [1])
                binning_v = description.get('binning vert vec', [1])

                if binning not in binning_h:
                    raise RuntimeError(
                        f"Horizontal binning {binning}x not supported. "
                        f"Available: {binning_h}"
                    )
                if binning not in binning_v:
                    raise RuntimeError(
                        f"Vertical binning {binning}x not supported. "
                        f"Available: {binning_v}"
                    )

                # Calculate effective resolution
                effective_width = sensor_width // binning
                effective_height = sensor_height // binning

                # Set binning with ROI in effective (post-binning) coordinate space
                # PCO requires ROI to match effective resolution when binning is used
                self.cam.configuration = {
                    'binning': (binning, binning),
                    'roi': (1, 1, effective_width, effective_height)
                }

                logging.info(f"  Binning: {binning}x{binning}")
                logging.info(f"  Effective resolution: {effective_width}x{effective_height}")
            else:
                logging.info(f"  Binning: none (full resolution {sensor_width}x{sensor_height})")

            # Set trigger mode to auto (free-running)
            self.cam.sdk.set_trigger_mode('auto sequence')
            logging.info("  Trigger mode: auto sequence")

            logging.info("PCO camera ready")

        except Exception as e:
            raise RuntimeError(f"Failed to open PCO camera: {e}")

    def set_exposure(self, exposure_us: float):
        """
        Set camera exposure time.

        Args:
            exposure_us: Exposure time in microseconds
        """
        if self.cam is None:
            raise RuntimeError("Camera not opened")

        try:
            self.cam.sdk.set_delay_exposure_time(0, 'us', int(exposure_us), 'us')

            # Read back actual exposure to confirm
            exposure_info = self.cam.sdk.get_delay_exposure_time()
            actual_exposure = exposure_info.get('exposure time in us',
                             exposure_info.get('exposure', exposure_us))
            logging.info(f"  Exposure set: {actual_exposure/1000:.2f} ms")

        except Exception as e:
            logging.warning(f"  Could not set exposure: {e}")

    def start_recording(self, buffer_size: int = 100):
        """
        Start recording in FIFO mode.

        FIFO mode: Camera stores frames in internal buffer, we read continuously.
        Buffer only needs to handle read delays since CameraFrameReader runs in background.

        Args:
            buffer_size: Number of frames in camera's internal FIFO buffer.
                        100 frames @ 2048x2048 @ 16-bit = ~800MB, safe for PCO cameras.
        """
        if self.cam is None:
            raise RuntimeError("Camera not opened")

        logging.info(f"Starting camera recording (FIFO mode, buffer={buffer_size} frames)...")
        self.cam.record(mode="fifo", number_of_images=buffer_size)

        # Wait for first frame to be available
        max_wait = 5.0
        start_wait = time.time()
        while time.time() - start_wait < max_wait:
            status = self.cam.rec.get_status()
            if status['dwProcImgCount'] > 0:
                break
            time.sleep(0.01)

        if status['dwProcImgCount'] == 0:
            raise RuntimeError("Timeout waiting for first camera frame")

        self.recording = True
        logging.info("Camera recording started")

    def stop_recording(self):
        """Stop recording."""
        if self.cam is not None:
            try:
                self.cam.stop()
                self.recording = False
                logging.info("Camera recording stopped")
            except Exception as e:
                logging.warning(f"Error stopping camera: {e}")

    def close(self):
        """Close camera."""
        if self.cam is not None:
            try:
                self.cam.close()
                logging.info("PCO camera closed")
            except Exception as e:
                logging.warning(f"Error closing camera: {e}")
            finally:
                self.cam = None


class StimulusPresenter:
    """Bare-metal OpenGL VSync presentation."""

    def __init__(self, monitor_index=1, swap_interval=1, flip_horizontal=False,
                 resolution_width=None, resolution_height=None):
        """
        Initialize GLFW window.

        Args:
            monitor_index: Target monitor (0=primary, 1=secondary)
            swap_interval: VSync interval (frames to skip)
            flip_horizontal: Flip stimulus horizontally (for rear projection)
            resolution_width: Optional explicit width (None = use monitor native)
            resolution_height: Optional explicit height (None = use monitor native)
        """
        if not glfw.init():
            raise RuntimeError("Failed to initialize GLFW")

        monitors = glfw.get_monitors()
        if monitor_index >= len(monitors):
            raise RuntimeError(f"Monitor {monitor_index} not found")

        monitor = monitors[monitor_index]
        mode = glfw.get_video_mode(monitor)

        # Use explicit resolution if provided, else monitor native
        if resolution_width and resolution_height:
            window_width = resolution_width
            window_height = resolution_height
        else:
            window_width = mode.size.width
            window_height = mode.size.height

        glfw.window_hint(glfw.DOUBLEBUFFER, True)
        glfw.window_hint(glfw.REFRESH_RATE, mode.refresh_rate)
        glfw.window_hint(glfw.FOCUSED, False)  # Don't steal focus
        glfw.window_hint(glfw.FOCUS_ON_SHOW, False)  # Don't focus when shown
        glfw.window_hint(glfw.AUTO_ICONIFY, False)  # Don't minimize when losing focus
        glfw.window_hint(glfw.DECORATED, False)  # Borderless window

        # Create borderless window (not fullscreen) to avoid cursor teleportation
        self.window = glfw.create_window(
            window_width, window_height,
            "Stimulus", None, None  # None for monitor = windowed mode
        )

        if not self.window:
            glfw.terminate()
            raise RuntimeError("Failed to create GLFW window")

        # Position window - center on monitor if using different resolution
        monitor_pos = glfw.get_monitor_pos(monitor)
        if resolution_width and resolution_height:
            # Center the window on the monitor
            offset_x = (mode.size.width - window_width) // 2
            offset_y = (mode.size.height - window_height) // 2
            glfw.set_window_pos(self.window, monitor_pos[0] + offset_x, monitor_pos[1] + offset_y)
        else:
            glfw.set_window_pos(self.window, monitor_pos[0], monitor_pos[1])

        # Ensure window doesn't grab focus or cursor
        glfw.set_input_mode(self.window, glfw.CURSOR, glfw.CURSOR_NORMAL)

        glfw.make_context_current(self.window)
        glfw.swap_interval(swap_interval)

        self.flip_horizontal = flip_horizontal
        self._setup_gl()

        logging.info(f"OpenGL window: {window_width}x{window_height} @ {mode.refresh_rate}Hz, swap_interval={swap_interval}")

    def _setup_gl(self):
        """Setup OpenGL rendering pipeline."""
        # Fullscreen quad
        vertices = np.array([
            -1.0, -1.0,  0.0, 0.0,
             1.0, -1.0,  1.0, 0.0,
             1.0,  1.0,  1.0, 1.0,
            -1.0,  1.0,  0.0, 1.0
        ], dtype=np.float32)

        indices = np.array([0, 1, 2, 0, 2, 3], dtype=np.uint32)

        self.vao = GL.glGenVertexArrays(1)
        GL.glBindVertexArray(self.vao)

        vbo = GL.glGenBuffers(1)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, vbo)
        GL.glBufferData(GL.GL_ARRAY_BUFFER, vertices.nbytes, vertices, GL.GL_STATIC_DRAW)

        ebo = GL.glGenBuffers(1)
        GL.glBindBuffer(GL.GL_ELEMENT_ARRAY_BUFFER, ebo)
        GL.glBufferData(GL.GL_ELEMENT_ARRAY_BUFFER, indices.nbytes, indices, GL.GL_STATIC_DRAW)

        GL.glVertexAttribPointer(0, 2, GL.GL_FLOAT, GL.GL_FALSE, 16, None)
        GL.glEnableVertexAttribArray(0)
        GL.glVertexAttribPointer(1, 2, GL.GL_FLOAT, GL.GL_FALSE, 16, GL.ctypes.c_void_p(8))
        GL.glEnableVertexAttribArray(1)

        # Compile shaders (using single 2D texture, not texture array)
        vertex_shader = """
        #version 330 core
        layout (location = 0) in vec2 position;
        layout (location = 1) in vec2 texCoord;
        out vec2 TexCoord;
        void main() {
            gl_Position = vec4(position, 0.0, 1.0);
            TexCoord = texCoord;
        }
        """

        fragment_shader = """
        #version 330 core
        in vec2 TexCoord;
        out vec4 FragColor;
        uniform sampler2D texture1;
        uniform bool flipHorizontal;
        void main() {
            vec2 coord = TexCoord;
            if (flipHorizontal) {
                coord.x = 1.0 - coord.x;
            }
            float gray = texture(texture1, coord).r;
            FragColor = vec4(gray, gray, gray, 1.0);
        }
        """

        self.shader_program = self._compile_shader(vertex_shader, fragment_shader)

        GL.glUseProgram(self.shader_program)
        self.uniform_texture = GL.glGetUniformLocation(self.shader_program, "texture1")
        uniform_flip = GL.glGetUniformLocation(self.shader_program, "flipHorizontal")
        GL.glUniform1i(uniform_flip, 1 if self.flip_horizontal else 0)
        GL.glUseProgram(0)

        # Create single 2D texture (will be updated each frame)
        self.texture = GL.glGenTextures(1)

        GL.glBindVertexArray(0)

    def _ensure_gl_ready(self):
        """Ensure GL state is ready for rendering (called once, state kept bound)."""
        if hasattr(self, '_gl_ready') and self._gl_ready:
            return

        GL.glClearColor(0.0, 0.0, 0.0, 1.0)
        GL.glUseProgram(self.shader_program)
        GL.glActiveTexture(GL.GL_TEXTURE0)
        GL.glBindTexture(GL.GL_TEXTURE_2D, self.texture)
        GL.glUniform1i(self.uniform_texture, 0)
        GL.glBindVertexArray(self.vao)

        # Set texture parameters once
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE)

        self._gl_ready = True

    def _compile_shader(self, vertex_src, fragment_src):
        """Compile shader program."""
        vertex = GL.glCreateShader(GL.GL_VERTEX_SHADER)
        GL.glShaderSource(vertex, vertex_src)
        GL.glCompileShader(vertex)

        fragment = GL.glCreateShader(GL.GL_FRAGMENT_SHADER)
        GL.glShaderSource(fragment, fragment_src)
        GL.glCompileShader(fragment)

        program = GL.glCreateProgram()
        GL.glAttachShader(program, vertex)
        GL.glAttachShader(program, fragment)
        GL.glLinkProgram(program)

        GL.glDeleteShader(vertex)
        GL.glDeleteShader(fragment)

        return program

    def present_sweep(self, frames: np.ndarray, angles: np.ndarray):
        """
        Present pre-generated stimulus frames.

        Args:
            frames: Pre-generated frames array (num_frames, height, width) uint8
            angles: Angle for each frame (num_frames,)

        Returns:
            timestamps: Presentation timestamp for each frame
        """
        num_frames = len(frames)
        timestamps = np.empty(num_frames, dtype=np.float64)

        # Ensure GL state is ready (only sets up once, keeps state bound)
        self._ensure_gl_ready()

        # Validate window size only on first call
        if not hasattr(self, '_size_validated'):
            height, width = frames[0].shape
            win_width, win_height = glfw.get_window_size(self.window)
            if width != win_width or height != win_height:
                raise RuntimeError(
                    f"Frame size mismatch! Window: {win_width}x{win_height}, Frame: {width}x{height}. "
                    f"Frames must match window size exactly (no scaling/stretching allowed). "
                    f"Regenerate stimulus library at correct resolution."
                )
            self._size_validated = True

        # Get frame dimensions
        height, width = frames[0].shape

        # CRITICAL PATH - Display pre-generated frames (minimal overhead)
        for i in range(num_frames):
            frame = np.ascontiguousarray(frames[i])

            # Upload frame to texture
            GL.glTexImage2D(
                GL.GL_TEXTURE_2D, 0, GL.GL_R8,
                width, height, 0,
                GL.GL_RED, GL.GL_UNSIGNED_BYTE, frame
            )

            # Render
            GL.glClear(GL.GL_COLOR_BUFFER_BIT)
            GL.glDrawElements(GL.GL_TRIANGLES, 6, GL.GL_UNSIGNED_INT, None)
            glfw.swap_buffers(self.window)
            glfw.poll_events()
            timestamps[i] = time.perf_counter()

        # Don't unbind GL state - keep it ready for next sweep
        return timestamps

    def cleanup(self):
        """Cleanup resources."""
        glfw.terminate()


def analyze_timing(timestamps, name=""):
    """Analyze timing quality."""
    intervals = np.diff(timestamps)
    mean_interval = np.mean(intervals)
    jitter_ms = np.std(intervals) * 1000
    max_drift_ms = np.max(np.abs(intervals - mean_interval)) * 1000
    fps = 1.0 / mean_interval

    if jitter_ms < 0.5:
        quality = "EXCELLENT"
    elif jitter_ms < 2.0:
        quality = "GOOD"
    elif jitter_ms < 10.0:
        quality = "FAIR"
    else:
        quality = "POOR"

    logging.info(f"{name}: {fps:.1f} Hz, jitter {jitter_ms:.3f}ms, drift {max_drift_ms:.2f}ms - {quality}")

    return {
        'fps': fps,
        'jitter_ms': jitter_ms,
        'max_drift_ms': max_drift_ms,
        'quality': quality
    }


def main(session_dir=None):
    """
    Run acquisition with independent camera and stimulus.

    Camera runs at native FPS, stimulus runs VSync'd.
    Post-hoc synchronization via hardware timestamps.

    Args:
        session_dir: Optional session directory to save data in organized structure
    """

    # Load config
    config_path = Path("C:/Program Files/Kim-Neuroscience-Lab/KimLabISI/isi_config.json")
    with open(config_path, 'r') as f:
        config = json.load(f)

    # Load session for camera settings
    session = None
    if session_dir:
        from isi.session_minimal import MinimalSession
        session = MinimalSession(session_dir)
        logging.info(f"Session: {session_dir}")

    # Get monitor index from config
    monitor_index = config['display']['index']
    fps_divisor = config['display']['target_fps_divisor']

    # Auto-detect monitor properties and create params
    # Only user-configurable settings come from config file
    params = StimulusParams.from_monitor(
        monitor_index=monitor_index,
        monitor_distance_cm=config['display']['distance_cm'],
        angle_horizontal_deg=config['display']['angle_horizontal_deg'],
        angle_vertical_deg=config['display']['angle_vertical_deg'],
        bar_width_deg=config['stimulus']['bar_width_deg'],
        checker_size_deg=config['stimulus']['checker_size_deg'],
        drift_speed_deg_per_sec=config['stimulus']['drift_speed_deg_per_sec'],
        strobe_frequency_hz=config['stimulus']['strobe_frequency_hz'],
        scale_factor=config['display'].get('scale_factor', 1.0)
    )

    # Apply FPS divisor (e.g., divisor=2 means 180Hz -> 90Hz effective)
    params.display_fps = params.display_fps / fps_divisor
    logging.info(f"  Effective FPS: {params.display_fps:.1f} Hz (divisor={fps_divisor})")

    # Initialize camera with binning from config
    camera = PCOCamera()
    binning = config['camera'].get('binning', 1)
    camera.open(binning=binning)

    # Apply camera settings from session (exposure from camera_focus calibration)
    if session:
        camera_settings = session.get_camera_settings()
        if camera_settings and 'exposure_us' in camera_settings:
            camera.set_exposure(camera_settings['exposure_us'])
            logging.info(f"  Applied exposure from session: {camera_settings['exposure_us']/1000:.2f} ms")
        else:
            logging.warning("  No camera settings found in session - using camera defaults")
            logging.warning("  Run camera_focus.py first to calibrate exposure!")
    else:
        logging.warning("  No session provided - using camera defaults")

    # Initialize presenter
    monitor_index = config['display']['index']
    swap_interval = config['display']['target_fps_divisor']
    flip_horizontal = config['display']['inverted']
    resolution_width = config['display'].get('resolution_width')
    resolution_height = config['display'].get('resolution_height')

    presenter = StimulusPresenter(
        monitor_index=monitor_index,
        swap_interval=swap_interval,
        flip_horizontal=flip_horizontal,
        resolution_width=resolution_width,
        resolution_height=resolution_height
    )

    # Load stimulus library (must be pre-generated)
    stimulus_library_dir = Path("C:/Program Files/Kim-Neuroscience-Lab/KimLabISI/stimulus_library")
    if not stimulus_library_dir.exists():
        logging.error("=" * 80)
        logging.error("STIMULUS LIBRARY NOT FOUND!")
        logging.error("=" * 80)
        logging.error(f"Expected location: {stimulus_library_dir}")
        logging.error("")
        logging.error("Generate the stimulus library first:")
        logging.error("  poetry run python -m isi.stimulus_generation")
        logging.error("=" * 80)
        camera.close()
        presenter.cleanup()
        return

    # Load all directions from stimulus library
    logging.info("Loading stimulus library...")
    stimulus_library = {}
    for direction in config['acquisition']['directions']:
        stim_file = stimulus_library_dir / f"{direction}_frames.h5"
        if not stim_file.exists():
            logging.error(f"Missing stimulus file: {stim_file}")
            logging.error("Run: poetry run python -m isi.stimulus_generation")
            camera.close()
            presenter.cleanup()
            return

        with h5py.File(stim_file, 'r') as f:
            stimulus_library[direction] = {
                'frames': f['frames'][:],  # Load into memory
                'angles': f['angles'][:]
            }
        logging.info(f"  {direction}: {len(stimulus_library[direction]['frames'])} frames loaded")

    # Run acquisition
    logging.info("=" * 80)
    logging.info("ACQUISITION (Pre-generated Stimulus + Camera)")
    logging.info("=" * 80)

    stimulus_data = {}
    camera_data = {}

    # Calculate total acquisition duration for camera buffer sizing
    total_directions = config['acquisition']['num_cycles'] * len(config['acquisition']['directions'])
    sample_frames = stimulus_library[config['acquisition']['directions'][0]]['frames']
    frames_per_direction = len(sample_frames)
    total_stimulus_duration = total_directions * frames_per_direction / params.display_fps

    # Camera buffer size - keep small for PCO internal memory limits
    # FIFO mode: camera stores frames in internal buffer, we read continuously
    # Buffer should be large enough to handle read delays but small enough to fit in camera RAM
    # PCO panda at 2048x2048 @ 16-bit = 8MB/frame, internal RAM is limited
    camera_buffer_size = 100  # ~800MB, safe for most PCO cameras

    logging.info(f"Total acquisition: {total_directions} directions, ~{total_stimulus_duration:.1f}s")
    logging.info(f"Camera buffer: {camera_buffer_size} frames (FIFO mode)")

    # Start camera ONCE for entire acquisition
    try:
        camera.start_recording(buffer_size=camera_buffer_size)
    except Exception as e:
        logging.error(f"Failed to start camera: {e}")
        camera.close()
        presenter.cleanup()
        return

    # Start background frame reader thread (runs throughout acquisition)
    reader = CameraFrameReader(camera)
    reader.start()

    # Present all stimuli (camera runs continuously in background)
    # Direction outer loop, cycle inner loop - all cycles of each direction contiguously
    num_cycles = config['acquisition']['num_cycles']
    directions = config['acquisition']['directions']

    for direction in directions:
        logging.info(f"\n{'='*40}")
        logging.info(f"DIRECTION: {direction} ({num_cycles} cycles)")
        logging.info(f"{'='*40}")

        # Get pre-generated frames for this direction
        frames = stimulus_library[direction]['frames']
        angles = stimulus_library[direction]['angles']
        num_frames = len(frames)
        stimulus_duration_sec = num_frames / params.display_fps

        for cycle in range(num_cycles):
            logging.info(f"\n{direction} cycle {cycle+1}/{num_cycles} - {num_frames} frames ({stimulus_duration_sec:.1f}s)")

            # Record start time
            start_time = time.perf_counter()

            # Present stimulus (camera reader continues in background)
            logging.info("  Presenting stimulus...")
            timestamps = presenter.present_sweep(frames, angles)

            # Record end time
            end_time = time.perf_counter()

            # Store stimulus data with timing bounds
            key = f"{direction}_cycle{cycle+1}"
            stimulus_data[key] = {
                'timestamps': timestamps,
                'angles': angles,
                'direction': direction,
                'cycle': cycle + 1,
                'start_time': start_time,
                'end_time': end_time
            }

            # Analyze stimulus timing
            analyze_timing(timestamps, f"  Stimulus")

    # Stop camera recording AFTER all stimuli complete
    camera.stop_recording()

    # Stop reader thread and get ALL captured frames
    logging.info("\nCollecting camera frames...")
    all_camera_frames = reader.stop_and_get_frames()
    logging.info(f"Total camera frames captured: {len(all_camera_frames)}")

    # Segment camera frames by direction using stimulus timestamps
    if all_camera_frames:
        # Get reference time (first stimulus start)
        first_key = list(stimulus_data.keys())[0]
        reference_time = stimulus_data[first_key]['start_time']

        # Convert camera hardware timestamps to relative time
        # Camera timestamps are seconds since midnight, stimulus timestamps are perf_counter
        # We'll match by relative timing within each sweep

        for key, stim_data in stimulus_data.items():
            stim_start = stim_data['start_time']
            stim_end = stim_data['end_time']

            # Find camera frames within this time window
            # Use relative offset from reference
            stim_start_rel = stim_start - reference_time
            stim_end_rel = stim_end - reference_time

            # Camera timestamps are hardware timestamps (seconds since midnight)
            # Calculate offset from first camera frame
            if all_camera_frames:
                cam_reference = all_camera_frames[0].timestamp

                matching_frames = []
                for frame in all_camera_frames:
                    cam_rel = frame.timestamp - cam_reference
                    if stim_start_rel <= cam_rel <= stim_end_rel:
                        matching_frames.append(frame)

                if matching_frames:
                    camera_data[key] = {
                        'frames': np.stack([f.frame for f in matching_frames]),
                        'timestamps': np.array([f.timestamp for f in matching_frames]),
                        'frame_numbers': np.array([f.frame_number for f in matching_frames]),
                        'direction': stim_data['direction']
                    }
                    logging.info(f"  {key}: {len(matching_frames)} camera frames")

    # Cleanup
    if camera is not None:
        camera.close()
    presenter.cleanup()

    # Save data
    logging.info("\n" + "=" * 80)
    logging.info("Saving acquisition data...")

    if session_dir:
        # Save to session directory in analysis-compatible format
        from isi.session_minimal import MinimalSession

        session = MinimalSession(session_dir)
        acq_dir = session.get_acquisition_dir()

        # Save camera frames (separate file)
        # Use LZF compression - much faster than gzip with reasonable compression
        if camera_data:
            camera_h5 = acq_dir / "camera_frames.h5"
            logging.info(f"  Saving camera frames to {camera_h5}...")

            with h5py.File(camera_h5, 'w') as f:
                for key, data in camera_data.items():
                    num_frames = len(data['frames'])
                    logging.info(f"    {key}: {num_frames} frames...")

                    grp = f.create_group(key)
                    # LZF is ~10-20x faster than gzip for image data
                    grp.create_dataset('frames', data=data['frames'], compression='lzf')
                    grp.create_dataset('timestamps', data=data['timestamps'])
                    grp.create_dataset('frame_numbers', data=data['frame_numbers'])
                    grp.attrs['direction'] = data['direction']

                # Save metadata
                f.attrs['acquired_at'] = datetime.now().isoformat()
                f.attrs['config'] = json.dumps(config)

            logging.info(f"  Camera data saved: {camera_h5}")

        # Save stimulus presentation log (separate file)
        stimulus_h5 = acq_dir / "stimulus_presentation.h5"
        with h5py.File(stimulus_h5, 'w') as f:
            for key, data in stimulus_data.items():
                grp = f.create_group(key)
                grp.create_dataset('timestamps', data=data['timestamps'])
                grp.create_dataset('angles', data=data['angles'])
                grp.attrs['direction'] = data['direction']

            # Save metadata
            f.attrs['acquired_at'] = datetime.now().isoformat()
            f.attrs['config'] = json.dumps(config)

        logging.info(f"  Stimulus log: {stimulus_h5}")

        # Save acquisition parameters to session
        session.set_acquisition_params({
            'num_cycles': config['acquisition']['num_cycles'],
            'baseline_duration_sec': config['acquisition']['baseline_duration_sec'],
            'between_stimulus_interval_sec': config['acquisition']['between_stimulus_interval_sec'],
            'directions': list(stimulus_data.keys())
        })

        logging.info(f"  Session: {session_dir}")

    else:
        # Legacy: Save to single H5 file
        output_dir = Path("C:/Program Files/Kim-Neuroscience-Lab/KimLabISI/data")
        output_dir.mkdir(exist_ok=True)

        timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        session_name = config['acquisition'].get('name', 'session')
        output_file = output_dir / f"{session_name}_{timestamp_str}.h5"

        with h5py.File(output_file, 'w') as f:
            # Save stimulus data
            for key, data in stimulus_data.items():
                f.create_dataset(f'stimulus/timestamps/{key}', data=data['timestamps'])
                f.create_dataset(f'stimulus/angles/{key}', data=data['angles'])
                f[f'stimulus/direction/{key}'] = data['direction']

            # Save camera data
            if camera_data:
                for key, data in camera_data.items():
                    f.create_dataset(f'camera/frames/{key}', data=data['frames'])
                    f.create_dataset(f'camera/timestamps/{key}', data=data['timestamps'])
                    f.create_dataset(f'camera/frame_numbers/{key}', data=data['frame_numbers'])

            # Save config
            f.attrs['config'] = json.dumps(config)
            f.attrs['acquisition_time'] = timestamp_str

        logging.info(f"  Saved to {output_file}")

    logging.info("=" * 80)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run ISI acquisition")
    parser.add_argument("--session", type=str, help="Session directory to save acquisition data")
    args = parser.parse_args()

    main(session_dir=args.session)
