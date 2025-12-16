"""
Stimulus Preview - Preview pre-generated stimulus before acquisition.

Loads from stimulus_library/ and displays at acquisition frame rate.
Shows EXACTLY what acquisition will present.
"""

import time
import numpy as np
import glfw
from OpenGL import GL
import h5py
import json
from pathlib import Path
import logging

logging.basicConfig(level=logging.INFO, format='%(message)s')


class StimulusPresenter:
    """Bare-metal OpenGL VSync presentation - identical to acquisition.py."""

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
            raise RuntimeError(f"Monitor {monitor_index} not found. Available: {len(monitors)}")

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
        glfw.window_hint(glfw.FOCUSED, False)
        glfw.window_hint(glfw.FOCUS_ON_SHOW, False)
        glfw.window_hint(glfw.AUTO_ICONIFY, False)
        glfw.window_hint(glfw.DECORATED, False)

        self.window = glfw.create_window(
            window_width, window_height,
            "Stimulus Preview", None, None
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

        glfw.set_input_mode(self.window, glfw.CURSOR, glfw.CURSOR_NORMAL)

        glfw.make_context_current(self.window)
        glfw.swap_interval(swap_interval)

        self.swap_interval = swap_interval
        self.refresh_rate = mode.refresh_rate
        self.flip_horizontal = flip_horizontal
        self._setup_gl()

        effective_fps = mode.refresh_rate / swap_interval
        logging.info(f"OpenGL window: {window_width}x{window_height} @ {mode.refresh_rate}Hz")
        logging.info(f"swap_interval={swap_interval} -> effective {effective_fps:.1f} fps")

    def _setup_gl(self):
        """Setup OpenGL rendering pipeline."""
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

        self.texture = GL.glGenTextures(1)
        GL.glBindVertexArray(0)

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

    def present_sweep(self, frames: np.ndarray, allow_skip=True):
        """
        Present pre-generated stimulus frames - identical to acquisition.py.

        Args:
            frames: Pre-generated frames array (num_frames, height, width) uint8
            allow_skip: If True, ESC key skips to next direction

        Returns:
            (frames_displayed, was_skipped, elapsed_time)
        """
        num_frames = len(frames)

        # Ensure GL state is ready (only sets up once, keeps state bound)
        self._ensure_gl_ready()

        # Get frame dimensions
        height, width = frames[0].shape

        # CRITICAL PATH - Display pre-generated frames (minimal overhead)
        start_time = time.perf_counter()
        frames_displayed = 0
        was_skipped = False

        for i in range(num_frames):
            # Check for skip (only poll events, minimal overhead)
            glfw.poll_events()
            if allow_skip and glfw.get_key(self.window, glfw.KEY_ESCAPE) == glfw.PRESS:
                was_skipped = True
                break

            if glfw.window_should_close(self.window):
                break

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
            glfw.swap_buffers(self.window)  # VSync waits here

            frames_displayed += 1

        elapsed = time.perf_counter() - start_time

        # Show black frame at end of sweep to signal transition
        # This ensures clean visual between sweeps
        GL.glClear(GL.GL_COLOR_BUFFER_BIT)
        glfw.swap_buffers(self.window)

        # Don't unbind GL state - keep it ready for next sweep
        return frames_displayed, was_skipped, elapsed

    def show_black(self, duration_sec):
        """Show black screen for specified duration (for baseline/intervals)."""
        GL.glClearColor(0.0, 0.0, 0.0, 1.0)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT)
        glfw.swap_buffers(self.window)

        start = time.perf_counter()
        while time.perf_counter() - start < duration_sec:
            glfw.poll_events()
            if glfw.window_should_close(self.window):
                return False
            if glfw.get_key(self.window, glfw.KEY_ESCAPE) == glfw.PRESS:
                return False
            time.sleep(0.01)
        return True

    def wait_for_key_release(self, key):
        """Wait for a key to be released."""
        while glfw.get_key(self.window, key) == glfw.PRESS:
            glfw.poll_events()
            if glfw.window_should_close(self.window):
                return False
            time.sleep(0.01)  # Don't spin too fast
        return True

    def is_running(self):
        """Check if window is still open."""
        return not glfw.window_should_close(self.window)

    def cleanup(self):
        """Cleanup resources."""
        glfw.terminate()


def main():
    """Preview pre-generated stimulus."""

    # Load config
    config_path = Path("C:/Program Files/Kim-Neuroscience-Lab/KimLabISI/isi_config.json")
    with open(config_path, 'r') as f:
        config = json.load(f)

    monitor_index = config['display']['index']
    swap_interval = config['display']['target_fps_divisor']
    flip_horizontal = config['display']['inverted']
    resolution_width = config['display'].get('resolution_width')
    resolution_height = config['display'].get('resolution_height')

    logging.info("=" * 80)
    logging.info("STIMULUS PREVIEW")
    logging.info("=" * 80)
    logging.info(f"Config: monitor={monitor_index}, swap_interval={swap_interval}, flip={flip_horizontal}")
    if resolution_width and resolution_height:
        logging.info(f"Resolution: {resolution_width}x{resolution_height} (configured)")

    # Check stimulus library exists
    stimulus_library_dir = Path("C:/Program Files/Kim-Neuroscience-Lab/KimLabISI/stimulus_library")
    if not stimulus_library_dir.exists():
        logging.error("")
        logging.error("STIMULUS LIBRARY NOT FOUND!")
        logging.error(f"Expected: {stimulus_library_dir}")
        logging.error("")
        logging.error("Generate the stimulus library first:")
        logging.error("  poetry run python -m isi.stimulus_generation")
        logging.error("=" * 80)
        return

    # Load all directions from stimulus library
    directions = config['acquisition']['directions']
    num_cycles = config['acquisition']['num_cycles']
    baseline_sec = config['acquisition'].get('baseline_duration_sec', 0.0)
    between_sec = config['acquisition'].get('between_stimulus_interval_sec', 0.0)

    logging.info(f"Directions: {directions}")
    logging.info(f"Cycles per direction: {num_cycles}")
    logging.info(f"Baseline: {baseline_sec}s, Between: {between_sec}s")
    logging.info("")
    logging.info("Loading stimulus library...")

    stimulus_library = {}
    for direction in directions:
        stim_file = stimulus_library_dir / f"{direction}_frames.h5"
        if not stim_file.exists():
            logging.error(f"Missing: {stim_file}")
            logging.error("Run: poetry run python -m isi.stimulus_generation")
            return

        with h5py.File(stim_file, 'r') as f:
            stimulus_library[direction] = f['frames'][:]
        logging.info(f"  {direction}: {len(stimulus_library[direction])} frames")

    # Initialize presenter (identical to acquisition.py)
    logging.info("")
    presenter = StimulusPresenter(
        monitor_index=monitor_index,
        swap_interval=swap_interval,
        flip_horizontal=flip_horizontal,
        resolution_width=resolution_width,
        resolution_height=resolution_height
    )

    # Calculate expected timing
    sample_frames = stimulus_library[directions[0]]
    frames_per_direction = len(sample_frames)
    effective_fps = presenter.refresh_rate / swap_interval
    duration_per_direction = frames_per_direction / effective_fps
    total_directions = num_cycles * len(directions)
    total_duration = total_directions * duration_per_direction

    logging.info("")
    logging.info(f"Frames per direction: {frames_per_direction}")
    logging.info(f"Duration per direction: {duration_per_direction:.1f}s @ {effective_fps:.1f} fps")
    logging.info(f"Total: {total_directions} directions = {total_duration:.1f}s")
    logging.info("")
    logging.info("Press ESC to skip to next direction")
    logging.info("=" * 80)

    # Preview all directions (direction outer loop, cycle inner loop)
    direction_count = 0

    for direction in directions:
        logging.info(f"\n{'='*40}")
        logging.info(f"DIRECTION: {direction} ({num_cycles} cycles)")
        logging.info(f"{'='*40}")

        for cycle in range(num_cycles):
            direction_count += 1

            # Check if we should continue
            if not presenter.is_running():
                logging.info("Window closed - stopping")
                presenter.cleanup()
                return

            # Wait for ESC release from previous skip
            if not presenter.wait_for_key_release(glfw.KEY_ESCAPE):
                logging.info("Window closed - stopping")
                presenter.cleanup()
                return

            # Baseline period (black screen)
            if baseline_sec > 0:
                logging.info(f"  Baseline ({baseline_sec}s)...")
                presenter.show_black(baseline_sec)

            # Present this cycle
            logging.info(f"{direction} cycle {cycle + 1}/{num_cycles} [{direction_count}/{total_directions}]...")

            frames_displayed, was_skipped, elapsed = presenter.present_sweep(
                stimulus_library[direction],
                allow_skip=True
            )

            # Report results
            actual_fps = frames_displayed / elapsed if elapsed > 0 else 0
            if was_skipped:
                logging.info(f"  SKIPPED at {frames_displayed}/{frames_per_direction} frames")
            else:
                logging.info(f"  {frames_displayed} frames in {elapsed:.2f}s = {actual_fps:.1f} fps")

            # Between-stimulus interval (black screen)
            if between_sec > 0 and (cycle < num_cycles - 1 or direction != directions[-1]):
                logging.info(f"  Interval ({between_sec}s)...")
                presenter.show_black(between_sec)

    presenter.cleanup()

    logging.info("")
    logging.info("=" * 80)
    logging.info("Preview complete")
    logging.info("=" * 80)


if __name__ == "__main__":
    main()
