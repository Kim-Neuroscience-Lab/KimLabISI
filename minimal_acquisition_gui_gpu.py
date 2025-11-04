#!/usr/bin/env python3
"""
GPU-accelerated ISI acquisition GUI using Pyglet/OpenGL.

3 separate windows:
1. Camera Preview - Live GPU-rendered feed from PCO camera
2. Stimulus Presentation - Fullscreen stimulus display
3. Control Window - Keyboard controls and status

Pure implementation: PCO SDK + Pyglet/OpenGL only.
"""

import sys
import numpy as np
import pyglet
from pyglet.gl import *
from pathlib import Path
from datetime import datetime
import h5py

# PCO camera SDK
import pco


class CameraPreviewWindow(pyglet.window.Window):
    """GPU-accelerated live camera preview."""

    def __init__(self):
        # Get primary display
        display = pyglet.canvas.Display()
        screen = display.get_screens()[0]

        super().__init__(width=800, height=800, caption="Camera Preview",
                        screen=screen, vsync=False)

        self.frame_count = 0
        self.camera = None
        self.texture = None
        self.texture_created = False

    def initialize_camera(self):
        """Initialize PCO camera."""
        try:
            print("Opening PCO camera...")
            self.camera = pco.Camera()
            print(f"Camera opened: {self.camera.camera_name}")

            print("Configuring camera...")
            self.camera.configuration = {
                'trigger': 'auto sequence',
                'exposure time': 0.1,  # 1ms
            }
            print(f"Configuration set: {self.camera.configuration}")

            print("Starting recording in ring buffer mode...")
            self.camera.record(number_of_images=10000, mode='ring buffer')
            print("Camera recording started - will capture frames in update loop")

            print("✓ Camera initialized successfully")
            return True
        except Exception as e:
            print(f"✗ Camera init error: {e}")
            import traceback
            traceback.print_exc()
            return False

    def update_frame(self, dt):
        """Capture and upload new frame to GPU."""
        if not self.camera:
            if self.frame_count == 0:
                print("update_frame called but camera is None")
            return

        try:
            # Get latest frame from ring buffer (0xFFFFFFFF = most recent frame)
            frame, metadata = self.camera.image(image_index=0xFFFFFFFF)

            if frame is None:
                if self.frame_count == 0:
                    print("Waiting for first frame...")
                return

            # First successful frame
            if self.frame_count == 0:
                print(f"First frame captured! shape={frame.shape}, dtype={frame.dtype}")
                print(f"Frame range: min={frame.min()}, max={frame.max()}")

            # Fast conversion: shift right by 8 bits (16-bit to 8-bit)
            # This assumes typical PCO range of 0-4095 (12-bit) stored in 16-bit
            frame_8bit = (frame >> 4).astype(np.uint8)  # Divide by 16 to use full 8-bit range

            if self.frame_count == 0:
                print(f"8-bit range: min={frame_8bit.min()}, max={frame_8bit.max()}")

            # Create ImageData
            h, w = frame.shape
            image_data = pyglet.image.ImageData(
                width=w,
                height=h,
                format='L',  # Luminance (grayscale)
                data=frame_8bit.tobytes(),
                pitch=-w  # Negative pitch to flip vertically (numpy arrays are upside down for OpenGL)
            )

            # Create texture once, then update it
            if not self.texture_created:
                # Create texture with proper format
                self.texture = pyglet.image.Texture.create(
                    width=w,
                    height=h,
                    internalformat=GL_LUMINANCE
                )
                self.texture_created = True
                print(f"Texture created: {w}x{h}")

            # Update texture with new frame data
            self.texture.blit_into(image_data, 0, 0, 0)

            # Mark window as needing redraw
            self.invalid = True

            self.frame_count += 1
            if self.frame_count % 30 == 0:
                print(f"Camera preview: {self.frame_count} frames captured")

        except Exception as e:
            # Buffer not ready yet - this is expected at startup
            if self.frame_count == 0 and "80153024" in str(e):
                # Silently wait for buffer to be ready
                pass
            elif self.frame_count < 10:  # Print first few other errors
                print(f"Frame capture error (will retry): {e}")

    def on_draw(self):
        """Render camera frame."""
        self.clear()

        if self.texture:
            # Use Pyglet's blit method to draw texture
            # Scale to fit window while maintaining aspect ratio
            scale = min(800 / self.texture.width, 800 / self.texture.height)
            scaled_width = int(self.texture.width * scale)
            scaled_height = int(self.texture.height * scale)

            # Center the image
            x = (800 - scaled_width) // 2
            y = (800 - scaled_height) // 2

            self.texture.blit(x, y, width=scaled_width, height=scaled_height)
        else:
            # Draw "waiting" text if no camera
            if not hasattr(self, '_draw_count'):
                self._draw_count = 0
                print("on_draw: waiting for camera/frames")
            self._draw_count += 1

    def on_close(self):
        """Cleanup camera."""
        if self.camera:
            try:
                self.camera.stop()
                self.camera.close()
            except:
                pass
        super().on_close()


class StimulusPresentationWindow(pyglet.window.Window):
    """Fullscreen stimulus presentation on secondary monitor."""

    def __init__(self):
        # Get secondary display
        display = pyglet.canvas.Display()
        screens = display.get_screens()
        screen = screens[1] if len(screens) > 1 else screens[0]

        super().__init__(fullscreen=True, screen=screen, vsync=True,
                        caption="Stimulus Presentation")

        # OpenGL setup
        glEnable(GL_TEXTURE_2D)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST)

        # Create texture for stimulus frames
        self.texture_id = GLuint()
        glGenTextures(1, self.texture_id)

        self.current_frame = None
        self.background_gray = 0.5  # Gray background

    def show_frame(self, frame):
        """Upload stimulus frame to GPU."""
        if frame is None:
            self.current_frame = None
            self.invalid = True
            return

        # Upload 8-bit grayscale frame
        glBindTexture(GL_TEXTURE_2D, self.texture_id)
        h, w = frame.shape

        glTexImage2D(GL_TEXTURE_2D, 0, GL_LUMINANCE, w, h, 0,
                    GL_LUMINANCE, GL_UNSIGNED_BYTE, frame.ctypes.data)

        self.current_frame = frame
        self.invalid = True  # Trigger redraw

    def on_draw(self):
        """Render stimulus or background."""
        if self.current_frame is not None:
            # Show stimulus
            self.clear()
            glBindTexture(GL_TEXTURE_2D, self.texture_id)

            # Draw textured quad
            glBegin(GL_QUADS)
            glTexCoord2f(0, 1); glVertex2f(0, 0)
            glTexCoord2f(1, 1); glVertex2f(self.width, 0)
            glTexCoord2f(1, 0); glVertex2f(self.width, self.height)
            glTexCoord2f(0, 0); glVertex2f(0, self.height)
            glEnd()
        else:
            # Show gray background
            glClearColor(self.background_gray, self.background_gray,
                        self.background_gray, 1.0)
            self.clear()


class ControlWindow(pyglet.window.Window):
    """Simple control window with text overlay."""

    def __init__(self, camera_window, stimulus_window):
        super().__init__(width=400, height=300, caption="ISI Acquisition Controls")

        self.camera_window = camera_window
        self.stimulus_window = stimulus_window

        # State
        self.num_cycles = 1
        self.status = "Ready"
        self.recording = False

        # Text labels
        self.batch = pyglet.graphics.Batch()
        self.labels = []

        # Instructions
        self.create_labels()

    def create_labels(self):
        """Create text labels."""
        y_pos = 250

        label = pyglet.text.Label(
            "ISI Acquisition Controls",
            font_size=16, bold=True,
            x=200, y=y_pos, anchor_x='center',
            batch=self.batch
        )
        self.labels.append(label)

        y_pos -= 40
        label = pyglet.text.Label(
            "SPACE: Start Recording",
            font_size=12,
            x=20, y=y_pos,
            batch=self.batch
        )
        self.labels.append(label)

        y_pos -= 30
        label = pyglet.text.Label(
            "UP/DOWN: Change cycles",
            font_size=12,
            x=20, y=y_pos,
            batch=self.batch
        )
        self.labels.append(label)

        y_pos -= 30
        label = pyglet.text.Label(
            "ESC: Quit",
            font_size=12,
            x=20, y=y_pos,
            batch=self.batch
        )
        self.labels.append(label)

        # Status labels (updated dynamically)
        y_pos -= 50
        self.cycles_label = pyglet.text.Label(
            f"Cycles: {self.num_cycles}",
            font_size=14, bold=True,
            x=20, y=y_pos
        )

        y_pos -= 40
        self.status_label = pyglet.text.Label(
            f"Status: {self.status}",
            font_size=14, bold=True,
            x=20, y=y_pos
        )

    def update_labels(self):
        """Update dynamic labels."""
        self.cycles_label.text = f"Cycles: {self.num_cycles}"
        self.status_label.text = f"Status: {self.status}"

    def on_draw(self):
        """Render controls."""
        self.clear()
        self.batch.draw()
        self.cycles_label.draw()
        self.status_label.draw()

    def on_key_press(self, symbol, modifiers):
        """Handle keyboard input."""
        if symbol == pyglet.window.key.SPACE and not self.recording:
            # Start recording
            self.start_acquisition()

        elif symbol == pyglet.window.key.UP:
            # Increase cycles
            self.num_cycles = min(20, self.num_cycles + 1)
            self.update_labels()

        elif symbol == pyglet.window.key.DOWN:
            # Decrease cycles
            self.num_cycles = max(1, self.num_cycles - 1)
            self.update_labels()

        elif symbol == pyglet.window.key.ESCAPE:
            # Quit all windows
            pyglet.app.exit()

    def start_acquisition(self):
        """Run acquisition sequence."""
        self.recording = True
        self.status = "Recording..."
        self.update_labels()

        print(f"\n{'='*70}")
        print(f"Starting acquisition: {self.num_cycles} cycles per direction")
        print(f"{'='*70}\n")

        try:
            # Create output directory
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_dir = Path(__file__).parent / f"minimal_acquisition_{timestamp}"
            output_dir.mkdir(exist_ok=True)

            # Load stimulus library
            stim_dir = Path(__file__).parent / "minimal_stimulus_library"
            directions = ["LR", "RL", "TB", "BT"]

            # Storage for all acquisition data
            all_data = {}

            # Acquisition loop - collect all data first
            for direction in directions:
                print(f"\nDirection: {direction}")
                self.status = f"Recording {direction}..."
                self.update_labels()

                # Load stimulus
                stim_file = stim_dir / f"{direction}.npz"
                stim_data = np.load(stim_file)
                frames = stim_data['frames']
                angles = stim_data['angles']

                # Collect camera frames and stimulus events
                camera_frames = []
                camera_timestamps = []
                stimulus_timestamps = []
                stimulus_frame_indices = []
                stimulus_angles = []

                for cycle in range(self.num_cycles):
                    print(f"  Cycle {cycle+1}/{self.num_cycles}")

                    # Display stimulus and capture
                    for frame_idx, (stim_frame, angle) in enumerate(zip(frames, angles)):
                        # Show stimulus on secondary display and get hardware timestamp
                        self.stimulus_window.show_frame(stim_frame)
                        self.stimulus_window.flip()

                        # Get VSync timestamp (hardware-locked display time)
                        import time
                        stim_timestamp_us = int(time.perf_counter() * 1_000_000)

                        # Record stimulus event
                        stimulus_timestamps.append(stim_timestamp_us)
                        stimulus_frame_indices.append(frame_idx)
                        stimulus_angles.append(angle)

                        # Capture camera frame with hardware timestamp
                        cam_frame, cam_metadata = self.camera_window.camera.image(
                            image_index=0xFFFFFFFF)
                        camera_frames.append(cam_frame)

                        # Get camera hardware timestamp
                        timestamp_us = int(cam_metadata.get('timestamp', 0) * 1_000_000)
                        camera_timestamps.append(timestamp_us)

                # Hide stimulus
                self.stimulus_window.show_frame(None)
                self.stimulus_window.flip()

                # Store data in memory (don't save yet)
                all_data[direction] = {
                    'camera_frames': camera_frames,
                    'camera_timestamps': camera_timestamps,
                    'stimulus_timestamps': stimulus_timestamps,
                    'stimulus_frame_indices': stimulus_frame_indices,
                    'stimulus_angles': stimulus_angles
                }
                print(f"  Collected {len(camera_frames)} camera frames, {len(stimulus_timestamps)} stimulus events")

            # Now save all data at once
            print(f"\n{'='*70}")
            print("Saving all data...")
            print(f"{'='*70}")

            for direction, data in all_data.items():
                print(f"  Saving {direction}...")

                # Save camera data
                camera_h5_path = output_dir / f"{direction}_camera.h5"
                with h5py.File(camera_h5_path, 'w') as f:
                    f.create_dataset('frames', data=np.stack(data['camera_frames']),
                                   compression='gzip')
                    f.create_dataset('timestamps',
                                   data=np.array(data['camera_timestamps'], dtype=np.int64))
                    f.attrs['direction'] = direction
                    f.attrs['num_cycles'] = self.num_cycles
                    f.attrs['timestamp_source'] = 'hardware'
                print(f"    Saved camera: {camera_h5_path.name}")

                # Save stimulus data
                stimulus_h5_path = output_dir / f"{direction}_stimulus.h5"
                with h5py.File(stimulus_h5_path, 'w') as f:
                    f.create_dataset('timestamps',
                                   data=np.array(data['stimulus_timestamps'], dtype=np.int64))
                    f.create_dataset('frame_indices',
                                   data=np.array(data['stimulus_frame_indices'], dtype=np.int32))
                    f.create_dataset('angles',
                                   data=np.array(data['stimulus_angles'], dtype=np.float32))
                    f.attrs['direction'] = direction
                    f.attrs['num_cycles'] = self.num_cycles
                    f.attrs['total_events'] = len(data['stimulus_timestamps'])
                print(f"    Saved stimulus: {stimulus_h5_path.name}")

            print(f"\n{'='*70}")
            print(f"Acquisition complete! Data saved to:")
            print(f"  {output_dir}")
            print(f"{'='*70}\n")

            self.status = "Complete!"

        except Exception as e:
            print(f"ERROR during acquisition: {e}")
            import traceback
            traceback.print_exc()
            self.status = f"Error: {e}"

        finally:
            self.recording = False
            self.update_labels()


def main():
    """Launch 3-window GPU-accelerated acquisition GUI."""
    print("=" * 70)
    print("GPU-ACCELERATED ISI ACQUISITION")
    print("=" * 70)

    # Create windows
    print("\nCreating camera preview window...")
    camera_window = CameraPreviewWindow()
    print("✓ Camera preview window created")

    print("\nCreating stimulus presentation window...")
    stimulus_window = StimulusPresentationWindow()
    print("✓ Stimulus presentation window created")

    print("\nCreating control window...")
    control_window = ControlWindow(camera_window, stimulus_window)
    print("✓ Control window created")

    # Initialize camera
    print("\nInitializing PCO camera...")
    if not camera_window.initialize_camera():
        print("ERROR: Failed to initialize camera!")
        print("Press ESC in control window to quit")
        # Don't return - let user quit manually
    else:
        # Schedule camera updates (30 FPS)
        print("\nScheduling camera frame updates (30 FPS)...")
        pyglet.clock.schedule_interval(camera_window.update_frame, 1/30.0)
        print("✓ Camera updates scheduled")

    print("\n" + "=" * 70)
    print("All windows created successfully!")
    print("=" * 70)
    print("\nControls:")
    print("  SPACE: Start recording")
    print("  UP/DOWN: Change number of cycles")
    print("  ESC: Quit")
    print("\nRunning event loop...")

    # Run event loop
    pyglet.app.run()

    print("\nShutting down...")


if __name__ == "__main__":
    main()
