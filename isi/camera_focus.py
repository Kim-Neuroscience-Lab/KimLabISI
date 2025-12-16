"""
Camera Focus - Live preview for camera focusing with VSync.

Uses GLFW + OpenGL with VSync for tear-free display.
Supports saving head ring circle parameters to session for later use in analysis.
"""

import numpy as np
import glfw
from OpenGL import GL
import pco
import logging
import time
import argparse
import json
import threading
from pathlib import Path
from typing import Optional

logging.basicConfig(level=logging.INFO, format='%(message)s')

# Suppress PCO camera SDK output
pco_logger = logging.getLogger('pco')
pco_logger.setLevel(logging.WARNING)


def read_exposure_us(cam):
    """Read current exposure time in microseconds from camera."""
    try:
        info = cam.sdk.get_delay_exposure_time()
        if 'exposure time in us' in info:
            return max(1000, info['exposure time in us'])
        elif 'exposure' in info:
            return max(1000, info['exposure'])
        else:
            logging.warning(f"Unknown exposure keys: {list(info.keys())}")
            return 10000  # 10ms default
    except Exception as e:
        logging.warning(f"Could not read exposure: {e}")
        return 10000


def set_exposure_us(cam, new_exposure_us):
    """
    Set camera exposure time. Returns actual exposure set.

    Tries to set without stopping first (faster). Falls back to stop/restart if needed.
    """
    new_exposure_us = max(1000, min(10000000, int(new_exposure_us)))

    try:
        # Try without stopping (faster, less lag)
        cam.sdk.set_delay_exposure_time(0, 'us', new_exposure_us, 'us')
    except:
        # Fall back to stop and restart
        try:
            cam.stop()
            cam.sdk.set_delay_exposure_time(0, 'us', new_exposure_us, 'us')
            cam.record(mode="ring buffer", number_of_images=8)
        except Exception as e:
            logging.error(f"Failed to set exposure: {e}")
            return read_exposure_us(cam)

    return read_exposure_us(cam)


class FocusFrameReader(threading.Thread):
    """
    Background thread that continuously reads frames from camera buffer.
    Keeps only the most recent frame for display (discards old frames).

    This prevents buffer overflow by draining frames faster than
    the display rate (60 FPS), regardless of camera frame rate.
    """

    def __init__(self, camera):
        super().__init__(daemon=True)
        self.camera = camera
        self.latest_frame: Optional[np.ndarray] = None
        self.frame_lock = threading.Lock()
        self.stop_event = threading.Event()
        self.error: Optional[Exception] = None
        self.frames_read = 0

    def run(self):
        """Continuously drain camera buffer, keeping only latest frame."""
        while not self.stop_event.is_set():
            try:
                status = self.camera.rec.get_status()
                frames_available = status.get('dwProcImgCount', 0)

                if frames_available == 0:
                    time.sleep(0.001)  # Brief sleep to avoid busy-waiting
                    continue

                # Drain ALL available frames, keep only the most recent
                image = None
                for _ in range(frames_available):
                    image, meta = self.camera.image()
                    self.frames_read += 1

                # Store latest frame (thread-safe)
                with self.frame_lock:
                    self.latest_frame = image.copy()

            except Exception as e:
                self.error = e
                break

    def get_latest_frame(self) -> Optional[np.ndarray]:
        """Get the most recent frame (thread-safe)."""
        with self.frame_lock:
            return self.latest_frame

    def stop(self):
        """Signal thread to stop."""
        self.stop_event.set()


class CameraPreviewGL:
    """
    OpenGL-based camera preview with VSync for tear-free display.

    Uses simple single-texture upload with VSync synchronization,
    matching the proven pattern from stimulus_preview.py and acquisition.py.
    VSync via swap_interval(1) naturally paces the render loop.
    """

    def __init__(self, width=2048, height=2048, window_size=(800, 800), monitor_index=0):
        """
        Initialize GLFW window with VSync for tear-free display.

        Args:
            width: Camera frame width
            height: Camera frame height
            window_size: Display window size (width, height)
            monitor_index: 0 = primary (user-facing), 1+ = secondary monitors
        """
        if not glfw.init():
            raise RuntimeError("Failed to initialize GLFW")

        # Get monitor info
        monitors = glfw.get_monitors()
        if monitor_index >= len(monitors):
            monitor_index = 0  # Fall back to primary

        self.monitor = monitors[monitor_index]
        mode = glfw.get_video_mode(self.monitor)
        self.refresh_rate = mode.refresh_rate

        # Window hints for double buffering
        glfw.window_hint(glfw.DOUBLEBUFFER, True)
        glfw.window_hint(glfw.RESIZABLE, True)
        glfw.window_hint(glfw.FOCUSED, True)

        # Create window
        self.window = glfw.create_window(
            window_size[0], window_size[1],
            "Camera Focus - Press 'q' to quit, 's' to save anatomical image",
            None, None
        )

        if not self.window:
            glfw.terminate()
            raise RuntimeError("Failed to create GLFW window")

        glfw.make_context_current(self.window)

        # ENABLE VSYNC
        glfw.swap_interval(1)

        # Store dimensions
        self.frame_width = width
        self.frame_height = height

        # Setup OpenGL rendering
        self._setup_gl()

        # Circle overlay state
        self.circle_visible = True
        self.circle_center = [width // 2, height // 2]  # Image coordinates
        self.circle_radius = 400
        self.circle_dragging = False
        self.drag_offset = [0, 0]

        # Interaction state
        self.interaction_mode = 'exposure'  # 'exposure' or 'circle'
        self.scroll_direction = None  # For exposure adjustment
        self.should_close = False
        self.save_requested = False

        # Setup callbacks
        self._setup_callbacks()

        logging.info(f"Display: {window_size[0]}x{window_size[1]} @ {self.refresh_rate}Hz (VSync)")

    def _setup_gl(self):
        """Setup OpenGL rendering pipeline with single texture (simple, proven approach)."""
        GL.glClearColor(0.0, 0.0, 0.0, 1.0)

        # Fullscreen quad vertices (position + texcoord)
        # Flip Y for camera (camera top = screen top)
        vertices = np.array([
            -1.0, -1.0, 0.0, 1.0,  # Bottom-left
             1.0, -1.0, 1.0, 1.0,  # Bottom-right
             1.0,  1.0, 1.0, 0.0,  # Top-right
            -1.0,  1.0, 0.0, 0.0   # Top-left
        ], dtype=np.float32)

        indices = np.array([0, 1, 2, 0, 2, 3], dtype=np.uint32)

        # VAO/VBO setup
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

        # Compile shaders
        self.program = self._compile_shaders()

        # Single texture for camera frames (simple approach that works)
        self.texture = GL.glGenTextures(1)
        GL.glBindTexture(GL.GL_TEXTURE_2D, self.texture)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE)

        GL.glBindVertexArray(0)

    def _compile_shaders(self):
        """Compile grayscale display shaders with circle overlay."""
        vertex_src = """
        #version 330 core
        layout(location=0) in vec2 pos;
        layout(location=1) in vec2 tex;
        out vec2 TexCoord;
        void main() {
            gl_Position = vec4(pos, 0.0, 1.0);
            TexCoord = tex;
        }
        """

        # Fragment shader with circle overlay
        fragment_src = """
        #version 330 core
        in vec2 TexCoord;
        out vec4 FragColor;
        uniform sampler2D texSampler;
        uniform vec2 circleCenter;  // Normalized 0-1
        uniform float circleRadius; // Normalized 0-1
        uniform bool circleVisible;
        uniform vec3 circleColor;
        uniform float aspectRatio;  // window width / height

        void main() {
            float gray = texture(texSampler, TexCoord).r;
            vec3 color = vec3(gray);

            if (circleVisible) {
                // Calculate distance in normalized space
                float dx = (TexCoord.x - circleCenter.x);
                float dy = (TexCoord.y - circleCenter.y);
                float dist = sqrt(dx*dx + dy*dy);

                // Draw circle outline (2 pixel thickness in normalized space)
                float lineWidth = 0.003;
                if (abs(dist - circleRadius) < lineWidth) {
                    color = circleColor;
                }

                // Draw crosshair at center
                float crossSize = 0.015;
                float crossWidth = 0.002;
                if ((abs(dx) < crossSize && abs(dy) < crossWidth) ||
                    (abs(dy) < crossSize && abs(dx) < crossWidth)) {
                    color = circleColor;
                }
            }

            FragColor = vec4(color, 1.0);
        }
        """

        # Compile vertex shader
        vertex = GL.glCreateShader(GL.GL_VERTEX_SHADER)
        GL.glShaderSource(vertex, vertex_src)
        GL.glCompileShader(vertex)

        # Check compilation
        if not GL.glGetShaderiv(vertex, GL.GL_COMPILE_STATUS):
            error = GL.glGetShaderInfoLog(vertex).decode()
            raise RuntimeError(f"Vertex shader compilation failed: {error}")

        # Compile fragment shader
        fragment = GL.glCreateShader(GL.GL_FRAGMENT_SHADER)
        GL.glShaderSource(fragment, fragment_src)
        GL.glCompileShader(fragment)

        # Check compilation
        if not GL.glGetShaderiv(fragment, GL.GL_COMPILE_STATUS):
            error = GL.glGetShaderInfoLog(fragment).decode()
            raise RuntimeError(f"Fragment shader compilation failed: {error}")

        # Link program
        program = GL.glCreateProgram()
        GL.glAttachShader(program, vertex)
        GL.glAttachShader(program, fragment)
        GL.glLinkProgram(program)

        # Check linking
        if not GL.glGetProgramiv(program, GL.GL_LINK_STATUS):
            error = GL.glGetProgramInfoLog(program).decode()
            raise RuntimeError(f"Shader program linking failed: {error}")

        GL.glDeleteShader(vertex)
        GL.glDeleteShader(fragment)

        # Get uniform locations
        self.uniform_circle_center = GL.glGetUniformLocation(program, "circleCenter")
        self.uniform_circle_radius = GL.glGetUniformLocation(program, "circleRadius")
        self.uniform_circle_visible = GL.glGetUniformLocation(program, "circleVisible")
        self.uniform_circle_color = GL.glGetUniformLocation(program, "circleColor")
        self.uniform_aspect_ratio = GL.glGetUniformLocation(program, "aspectRatio")

        return program

    def _setup_callbacks(self):
        """Setup GLFW input callbacks."""
        glfw.set_key_callback(self.window, self._key_callback)
        glfw.set_mouse_button_callback(self.window, self._mouse_button_callback)
        glfw.set_cursor_pos_callback(self.window, self._cursor_pos_callback)
        glfw.set_scroll_callback(self.window, self._scroll_callback)

    def _key_callback(self, window, key, scancode, action, mods):
        """Handle keyboard input."""
        if action != glfw.PRESS:
            return

        if key == glfw.KEY_Q or key == glfw.KEY_ESCAPE:
            self.should_close = True
        elif key == glfw.KEY_S:
            self.save_requested = True
        elif key == glfw.KEY_C:
            self.circle_visible = not self.circle_visible
        elif key == glfw.KEY_M:
            self.interaction_mode = 'circle' if self.interaction_mode == 'exposure' else 'exposure'
        elif key == glfw.KEY_EQUAL or key == glfw.KEY_KP_ADD:  # + key
            self.circle_radius = min(self.circle_radius + 20, 2000)
        elif key == glfw.KEY_MINUS or key == glfw.KEY_KP_SUBTRACT:  # - key
            self.circle_radius = max(self.circle_radius - 20, 50)
        elif key == glfw.KEY_LEFT_BRACKET:  # [ key - decrease exposure
            self.scroll_direction = 'down'
        elif key == glfw.KEY_RIGHT_BRACKET:  # ] key - increase exposure
            self.scroll_direction = 'up'

    def _mouse_button_callback(self, window, button, action, mods):
        """Handle mouse button events."""
        if not self.circle_visible:
            return

        if button == glfw.MOUSE_BUTTON_LEFT:
            if action == glfw.PRESS:
                # Check if click is inside circle
                x, y = glfw.get_cursor_pos(window)
                img_x, img_y = self._window_to_image_coords(x, y)

                cx, cy = self.circle_center
                dist = np.sqrt((img_x - cx)**2 + (img_y - cy)**2)

                if dist <= self.circle_radius:
                    self.circle_dragging = True
                    self.drag_offset = [img_x - cx, img_y - cy]
            else:
                self.circle_dragging = False

    def _cursor_pos_callback(self, window, x, y):
        """Handle mouse movement."""
        if self.circle_dragging:
            img_x, img_y = self._window_to_image_coords(x, y)
            self.circle_center = [
                img_x - self.drag_offset[0],
                img_y - self.drag_offset[1]
            ]

    def _scroll_callback(self, window, xoffset, yoffset):
        """Handle scroll wheel."""
        if self.interaction_mode == 'circle':
            # Adjust circle radius
            if yoffset > 0:
                self.circle_radius = min(self.circle_radius + 20, 2000)
            else:
                self.circle_radius = max(self.circle_radius - 20, 50)
        else:
            # Queue exposure adjustment for main loop
            self.scroll_direction = 'up' if yoffset > 0 else 'down'

    def _window_to_image_coords(self, win_x, win_y):
        """Convert window coordinates to image coordinates."""
        win_width, win_height = glfw.get_window_size(self.window)

        # Normalize to 0-1
        norm_x = win_x / win_width
        norm_y = win_y / win_height

        # Convert to image coordinates
        img_x = norm_x * self.frame_width
        img_y = norm_y * self.frame_height

        return img_x, img_y

    def _update_uniforms(self, win_width, win_height):
        """Update shader uniforms for circle overlay."""
        # Convert circle center from image coords to normalized 0-1
        norm_cx = self.circle_center[0] / self.frame_width
        norm_cy = self.circle_center[1] / self.frame_height
        norm_radius = self.circle_radius / self.frame_width  # Use width for radius

        GL.glUniform2f(self.uniform_circle_center, norm_cx, norm_cy)
        GL.glUniform1f(self.uniform_circle_radius, norm_radius)
        GL.glUniform1i(self.uniform_circle_visible, 1 if self.circle_visible else 0)
        GL.glUniform1f(self.uniform_aspect_ratio, win_width / win_height if win_height > 0 else 1.0)

        # Circle color based on state
        if self.circle_dragging:
            GL.glUniform3f(self.uniform_circle_color, 1.0, 1.0, 0.0)  # Yellow when dragging
        else:
            GL.glUniform3f(self.uniform_circle_color, 0.0, 1.0, 1.0)  # Cyan normally

    def _update_title(self, fps, exposure_us):
        """Update window title with current info."""
        mode_str = "EXP" if self.interaction_mode == 'exposure' else "CIRCLE"
        title = f"Camera Focus | FPS: {fps:.1f} | Exp: {exposure_us/1000:.1f}ms | Mode: {mode_str} | {self.refresh_rate}Hz VSync"
        if self.circle_visible:
            title += f" | Circle: r={int(self.circle_radius)}px"
        glfw.set_window_title(self.window, title)

    def render_frame(self, frame_16bit, fps=0.0, exposure_us=0):
        """
        Render camera frame with VSync for tear-free display.

        Uses simple single-texture upload with VSync synchronization,
        matching the proven pattern from stimulus_preview.py.

        Args:
            frame_16bit: Camera frame (uint16)
            fps: Current FPS for display
            exposure_us: Current exposure in microseconds

        Returns:
            True if window is still open, False if should close
        """
        if glfw.window_should_close(self.window) or self.should_close:
            return False

        # Convert 16-bit to 8-bit using bit-shift (fast)
        if frame_16bit.dtype == np.uint16:
            frame_8bit = (frame_16bit >> 8).astype(np.uint8)
        else:
            frame_8bit = frame_16bit.astype(np.uint8)

        # Ensure contiguous memory layout
        if not frame_8bit.flags['C_CONTIGUOUS']:
            frame_8bit = np.ascontiguousarray(frame_8bit)

        # Setup rendering
        win_width, win_height = glfw.get_window_size(self.window)
        GL.glViewport(0, 0, win_width, win_height)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT)
        GL.glUseProgram(self.program)
        GL.glBindVertexArray(self.vao)
        GL.glBindTexture(GL.GL_TEXTURE_2D, self.texture)

        # Simple direct upload (proven to work in stimulus_preview.py)
        GL.glTexImage2D(
            GL.GL_TEXTURE_2D, 0, GL.GL_R8,
            self.frame_width, self.frame_height, 0,
            GL.GL_RED, GL.GL_UNSIGNED_BYTE, frame_8bit
        )

        # Update uniforms (circle overlay, etc.)
        self._update_uniforms(win_width, win_height)

        # Draw
        GL.glDrawElements(GL.GL_TRIANGLES, 6, GL.GL_UNSIGNED_INT, None)

        # Swap buffers - VSync waits here naturally
        glfw.swap_buffers(self.window)
        glfw.poll_events()

        # Update window title
        self._update_title(fps, exposure_us)

        return True

    def cleanup(self):
        """Cleanup OpenGL resources."""
        if hasattr(self, 'texture'):
            GL.glDeleteTextures(1, [self.texture])
        if hasattr(self, 'program'):
            GL.glDeleteProgram(self.program)
        if hasattr(self, 'vao'):
            GL.glDeleteVertexArrays(1, [self.vao])
        glfw.terminate()


def main(session_dir=None):
    """
    Display live camera feed for focusing.

    Args:
        session_dir: Optional session directory to save head ring parameters
    """

    logging.info("=" * 80)
    logging.info("CAMERA FOCUS")
    logging.info("=" * 80)

    # Load previous session settings if they exist
    previous_head_ring = None
    previous_exposure_us = None

    if session_dir:
        logging.info(f"Session: {session_dir}")
        try:
            from isi.session_minimal import MinimalSession
            session = MinimalSession(session_dir)

            # Load previous head ring settings
            previous_head_ring = session.get_head_ring()
            if previous_head_ring:
                logging.info(f"  Previous head ring: center=({previous_head_ring['center_x']}, {previous_head_ring['center_y']}), radius={previous_head_ring['radius']}")

            # Load previous camera settings
            camera_settings = session.get_camera_settings()
            if camera_settings and 'exposure_us' in camera_settings:
                previous_exposure_us = camera_settings['exposure_us']
                logging.info(f"  Previous exposure: {previous_exposure_us/1000:.1f} ms")

        except Exception as e:
            logging.warning(f"Could not load previous settings: {e}")

    # Load config for binning setting
    config_path = Path("C:/Program Files/Kim-Neuroscience-Lab/KimLabISI/isi_config.json")
    with open(config_path, 'r') as f:
        config = json.load(f)
    binning = config['camera'].get('binning', 1)

    logging.info("Opening PCO camera...")

    preview = None
    cam = None

    try:
        # Open camera
        cam = pco.Camera()

        # Get camera info
        camera_info = cam.sdk.get_camera_name()
        sensor_format = cam.sdk.get_sensor_format()

        # Get sensor dimensions
        sensor_width = sensor_format.get('max horizontal resolution', 2048)
        sensor_height = sensor_format.get('max vertical resolution', 2048)

        logging.info(f"Camera: {camera_info.get('camera name', 'Unknown')}")
        logging.info(f"Sensor: {sensor_width}x{sensor_height}")

        # Validate and apply binning
        if binning > 1:
            description = cam.description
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
            cam.configuration = {
                'binning': (binning, binning),
                'roi': (1, 1, effective_width, effective_height)
            }

            logging.info(f"Binning: {binning}x{binning}")
            logging.info(f"Effective resolution: {effective_width}x{effective_height}")

            # Update sensor dimensions to effective resolution
            sensor_width = effective_width
            sensor_height = effective_height
        else:
            logging.info(f"Binning: none (full resolution)")

        # Set trigger mode to auto (free-running)
        cam.sdk.set_trigger_mode('auto sequence')

        # Start recording in FIFO mode - ensures complete frames (no mid-write tearing)
        # Small buffer since we drain continuously
        cam.record(mode="fifo", number_of_images=16)
        logging.info("Trigger mode: auto sequence (free-running)")
        logging.info("Recording mode: FIFO (complete frames only)")
        logging.info("Starting live preview...")

        # Wait for first frame
        max_wait = 5.0
        start_wait = time.time()
        while time.time() - start_wait < max_wait:
            status = cam.rec.get_status()
            if status['dwProcImgCount'] > 0:
                break
            time.sleep(0.01)

        if status['dwProcImgCount'] == 0:
            raise RuntimeError("Timeout waiting for first frame")

        # Set initial exposure - use previous if available, else 1ms default
        initial_exposure = previous_exposure_us if previous_exposure_us else 1000
        current_exposure_us = set_exposure_us(cam, initial_exposure)
        logging.info(f"Initial exposure: {current_exposure_us/1000:.1f} ms")

        # Initialize OpenGL preview window
        # monitor_index=0 = primary monitor (user-facing)
        preview = CameraPreviewGL(
            width=sensor_width,
            height=sensor_height,
            window_size=(800, 800),
            monitor_index=0
        )

        # Apply previous head ring settings if available
        if previous_head_ring:
            preview.circle_center = [previous_head_ring['center_x'], previous_head_ring['center_y']]
            preview.circle_radius = previous_head_ring['radius']
            preview.circle_visible = True
            logging.info("Loaded previous head ring position")

        logging.info("Live preview started (GLFW + OpenGL with PBO double-buffering)")
        logging.info("=" * 80)
        logging.info("Controls:")
        logging.info("  q/ESC - Quit")
        logging.info("  s     - Save anatomical image")
        logging.info("  c     - Toggle circle overlay")
        logging.info("  m     - Switch mode (exposure/circle)")
        logging.info("  +/-   - Adjust circle radius")
        logging.info("  [/]   - Adjust exposure")
        logging.info("  Scroll- Adjust exposure (EXP mode) or radius (CIRCLE mode)")
        logging.info("  Drag  - Move circle")
        logging.info("=" * 80)

        frame_count = 0
        fps_start = time.time()
        current_fps = 0.0

        # Store last frame for saving
        last_frame = None

        # Start background frame reader to continuously drain camera buffer
        frame_reader = FocusFrameReader(cam)
        frame_reader.start()
        logging.info("Background frame reader started")

        while True:
            try:
                # Get latest frame from background reader
                image = frame_reader.get_latest_frame()

                if image is None:
                    # No frame yet, poll events and continue
                    glfw.poll_events()
                    if glfw.window_should_close(preview.window):
                        break
                    time.sleep(0.001)
                    continue

                # Check for reader errors
                if frame_reader.error is not None:
                    logging.error(f"Frame reader error: {frame_reader.error}")
                    break

                last_frame = image

                # Calculate FPS
                frame_count += 1
                elapsed = time.time() - fps_start
                if elapsed >= 1.0:
                    current_fps = frame_count / elapsed
                    frame_count = 0
                    fps_start = time.time()

                # Render frame with PBO double-buffering
                if not preview.render_frame(image, current_fps, current_exposure_us):
                    logging.info("Window closed")
                    break

                # Handle save request
                if preview.save_requested:
                    preview.save_requested = False
                    if session_dir:
                        from isi.session_minimal import MinimalSession
                        session = MinimalSession(session_dir)
                        filepath = Path(session_dir) / "anatomical.png"
                    else:
                        filepath = Path("anatomical.png")

                    filepath.parent.mkdir(parents=True, exist_ok=True)

                    # Use OpenCV just for saving (not display)
                    import cv2
                    success = cv2.imwrite(str(filepath), last_frame)
                    if success:
                        logging.info(f"Saved anatomical image: {filepath.absolute()}")
                    else:
                        logging.error(f"Failed to save anatomical image: {filepath}")

                # Handle exposure adjustment from scroll/keyboard
                if preview.scroll_direction is not None:
                    delta = max(1000, int(current_exposure_us * 0.1))
                    if preview.scroll_direction == 'up':
                        current_exposure_us = set_exposure_us(cam, current_exposure_us + delta)
                    else:
                        current_exposure_us = set_exposure_us(cam, current_exposure_us - delta)
                    preview.scroll_direction = None

            except Exception as e:
                logging.error(f"Frame capture error: {e}")
                continue

        # Cleanup - stop frame reader first, then close camera
        frame_reader.stop()
        frame_reader.join(timeout=2.0)
        logging.info(f"Frame reader stopped ({frame_reader.frames_read} frames read)")

        if preview:
            preview.cleanup()
        if cam:
            cam.close()

        logging.info("=" * 80)
        logging.info("Camera focus complete")
        logging.info("=" * 80)

        # Log and optionally save head ring parameters
        if preview and preview.circle_visible:
            cx, cy = preview.circle_center
            radius = preview.circle_radius

            logging.info("")
            logging.info(f"Head Ring Parameters:")
            logging.info(f"  Center: ({int(cx)}, {int(cy)}) pixels")
            logging.info(f"  Radius: {int(radius)} pixels")

            if session_dir:
                save = input("Save head ring to session? (y/n): ").strip().lower()
                if save == 'y':
                    from isi.session_minimal import MinimalSession
                    session = MinimalSession(session_dir)
                    session.set_head_ring(int(cx), int(cy), int(radius))
                    session.set_camera_settings(exposure_us=current_exposure_us)
                    logging.info(f"Saved to {session_dir}")
                else:
                    logging.info("Not saved")
            else:
                logging.info("  (No session directory provided)")
            logging.info("")

    except Exception as e:
        logging.error(f"Camera error: {e}")
        if preview:
            preview.cleanup()
        if cam:
            try:
                cam.close()
            except:
                pass
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Camera focus with live preview")
    parser.add_argument("--session", type=str, help="Session directory to save head ring parameters")
    args = parser.parse_args()

    main(session_dir=args.session)
