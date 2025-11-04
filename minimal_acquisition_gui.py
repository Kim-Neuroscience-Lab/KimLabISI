#!/usr/bin/env python3
"""
Minimal GUI for ISI acquisition with live camera preview.

Features:
- Live PCO camera preview for focusing
- Record button to start acquisition
- Cycles selector
- Status display during recording
"""

import sys
import threading
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from datetime import datetime
import numpy as np
from PIL import Image, ImageTk
import pco

# Add backend to path
backend_path = Path(__file__).parent / "apps" / "backend" / "src"
sys.path.insert(0, str(backend_path))


class AcquisitionGUI:
    """Minimal GUI for ISI acquisition with camera preview."""

    def __init__(self, root):
        self.root = root
        self.root.title("ISI Acquisition - Camera Preview")
        self.root.geometry("1200x700")

        # State
        self.camera = None
        self.preview_running = False
        self.recording = False
        self.current_frame = None
        self.status_text = "Initializing..."

        # Create UI
        self._create_ui()

        # Initialize camera
        self.root.after(100, self._initialize_camera)

        # Handle window close
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _create_ui(self):
        """Create the GUI layout."""
        # Main container
        main_frame = tk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # Left side: Camera preview (fixed size)
        preview_frame = tk.LabelFrame(main_frame, text="Camera Preview (for focusing)", padx=10, pady=10)
        preview_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        # Fixed size canvas for preview
        self.preview_canvas = tk.Canvas(preview_frame, width=800, height=600, bg="black", highlightthickness=0)
        self.preview_canvas.pack()

        # We'll draw the image directly on the canvas
        self.preview_image_id = None

        # Right side: Controls
        control_frame = tk.LabelFrame(main_frame, text="Acquisition Controls", padx=10, pady=10)
        control_frame.grid(row=0, column=1, sticky="nsew")

        # Cycles selector
        tk.Label(control_frame, text="Number of cycles per direction:", font=("Arial", 10, "bold")).pack(anchor="w", pady=(0, 5))
        self.cycles_var = tk.IntVar(value=1)
        cycles_frame = tk.Frame(control_frame)
        cycles_frame.pack(anchor="w", pady=(0, 20))
        for cycles in [1, 5, 10, 15, 20]:
            tk.Radiobutton(cycles_frame, text=str(cycles), variable=self.cycles_var, value=cycles).pack(side=tk.LEFT, padx=5)

        # Record button
        self.record_button = tk.Button(
            control_frame,
            text="START RECORDING",
            font=("Arial", 14, "bold"),
            bg="#4CAF50",
            fg="white",
            height=2,
            width=20,
            command=self._start_recording
        )
        self.record_button.pack(pady=20)

        # Status display
        tk.Label(control_frame, text="Status:", font=("Arial", 10, "bold")).pack(anchor="w", pady=(20, 5))
        self.status_label = tk.Label(
            control_frame,
            text="Initializing...",
            font=("Arial", 10),
            justify=tk.LEFT,
            wraplength=300,
            bg="#f0f0f0",
            anchor="w"
        )
        self.status_label.pack(fill=tk.X, pady=(0, 10))

        # Progress bar
        self.progress = ttk.Progressbar(control_frame, mode='indeterminate')
        self.progress.pack(fill=tk.X, pady=(10, 0))

        # Info labels
        info_frame = tk.Frame(control_frame)
        info_frame.pack(fill=tk.X, pady=(20, 0))
        tk.Label(info_frame, text="Stimulus Library:", font=("Arial", 9, "bold")).pack(anchor="w")
        self.stim_info_label = tk.Label(info_frame, text="Not loaded", font=("Arial", 8), justify=tk.LEFT, anchor="w")
        self.stim_info_label.pack(anchor="w", padx=(10, 0))

        # Configure grid weights
        main_frame.columnconfigure(0, weight=3)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(0, weight=1)

    def _initialize_camera(self):
        """Initialize PCO camera directly."""
        try:
            # Open PCO camera
            self.camera = pco.Camera()

            # Configure for live preview (use 1ms exposure)
            self.camera.configuration = {
                'trigger': 'auto sequence',
                'exposure time': 1,  # 1ms exposure
            }

            # Start recording
            self.camera.record()

            self._update_status("Camera ready: PCO\nAdjust focus, then click START RECORDING")

            # Check stimulus library
            self._check_stimulus_library()

            # Start preview thread
            self.preview_running = True
            preview_thread = threading.Thread(target=self._preview_loop, daemon=True)
            preview_thread.start()

            # Start GUI update timer (must run on main thread)
            self._schedule_preview_update()

        except Exception as e:
            import traceback
            self._update_status(f"ERROR initializing camera:\n{str(e)}")
            self.record_button.config(state=tk.DISABLED)
            print(f"Full error:\n{traceback.format_exc()}")

    def _check_stimulus_library(self):
        """Check if stimulus library exists."""
        stim_dir = Path(__file__).parent / "minimal_stimulus_library"
        if stim_dir.exists():
            files = list(stim_dir.glob("*.npz"))
            if len(files) == 4:
                self.stim_info_label.config(text="4 directions loaded (LR, RL, TB, BT)")
            else:
                self.stim_info_label.config(text=f"WARNING: {len(files)}/4 directions found", fg="orange")
        else:
            self.stim_info_label.config(text="ERROR: Run minimal_generate_stimulus.py first!", fg="red")

    def _preview_loop(self):
        """Continuously capture camera frames (runs in background thread)."""
        frame_count = 0
        while self.preview_running:
            try:
                if self.camera and not self.recording:
                    # Get latest frame from PCO camera
                    frame, metadata = self.camera.image(image_index=0xFFFFFFFF)

                    # Debug: Print frame info occasionally
                    frame_count += 1
                    if frame_count % 30 == 0:  # Every 30 frames (~2 seconds)
                        print(f"Preview: Captured frame {frame_count}, shape={frame.shape}, dtype={frame.dtype}")

                    # Store the frame (don't update GUI from background thread!)
                    self.current_frame = frame

            except Exception as e:
                print(f"Preview error: {e}")

            # Slow down preview to ~15 FPS
            import time
            time.sleep(0.066)  # ~66ms = 15 FPS

    def _schedule_preview_update(self):
        """Schedule periodic preview updates on the main thread."""
        if self.preview_running:
            # Update display if we have a new frame
            if self.current_frame is not None:
                if not hasattr(self, '_update_count'):
                    self._update_count = 0
                self._update_count += 1
                if self._update_count % 30 == 0:  # Every 30 updates (~1 second)
                    print(f"GUI: Update #{self._update_count}, frame id={id(self.current_frame)}")
                self._update_preview(self.current_frame)

            # Schedule next update (~30 FPS for smooth display)
            self.root.after(33, self._schedule_preview_update)

    def _update_preview(self, frame):
        """Update the preview display with a new frame (called from main thread)."""
        try:
            # Convert 16-bit PCO image to 8-bit for display with proper normalization
            if frame.dtype == np.uint16:
                # Normalize to full 8-bit range for better visibility
                frame_min = frame.min()
                frame_max = frame.max()
                if frame_max > frame_min:
                    # Scale to 0-255 range
                    frame_norm = ((frame - frame_min) / (frame_max - frame_min) * 255).astype(np.uint8)
                else:
                    # Fallback if uniform image
                    frame_norm = (frame >> 8).astype(np.uint8)

                if not hasattr(self, '_debug_printed'):
                    print(f"Display: 16-bit range [{frame_min}, {frame_max}] -> 8-bit [0, 255]")
                    print(f"Display: 8-bit stats after conversion: min={frame_norm.min()}, max={frame_norm.max()}")
            else:
                frame_norm = frame

            # Downsample for display (large frames are slow)
            h, w = frame_norm.shape
            scale = min(800 / w, 600 / h)
            new_w, new_h = int(w * scale), int(h * scale)

            if not hasattr(self, '_debug_printed'):
                print(f"Display: Original size={frame.shape}, scaled to {new_w}x{new_h}, scale={scale:.2f}")
                self._debug_printed = True

            # Convert to PIL Image and resize
            img = Image.fromarray(frame_norm, mode='L')  # 'L' = grayscale
            img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

            # Convert to PhotoImage
            photo = ImageTk.PhotoImage(img)

            # Draw directly on canvas (delete old image and create new one)
            if self.preview_image_id is not None:
                self.preview_canvas.delete(self.preview_image_id)

            # Center the image on the canvas
            x_center = 400  # 800/2
            y_center = 300  # 600/2
            self.preview_image_id = self.preview_canvas.create_image(x_center, y_center, image=photo, anchor="center")

            # Keep reference to prevent garbage collection
            self.preview_canvas.image = photo

        except Exception as e:
            import traceback
            print(f"Display error: {e}")
            print(traceback.format_exc())

    def _update_status(self, text):
        """Update status label."""
        self.status_text = text
        if hasattr(self, 'status_label'):
            self.status_label.config(text=text)

    def _start_recording(self):
        """Start the acquisition sequence."""
        if self.recording:
            return

        num_cycles = self.cycles_var.get()

        # Disable button
        self.record_button.config(state=tk.DISABLED, bg="#cccccc")
        self.recording = True
        self.progress.start()

        # Run acquisition in background thread
        acq_thread = threading.Thread(target=self._run_acquisition, args=(num_cycles,), daemon=True)
        acq_thread.start()

    def _run_acquisition(self, num_cycles):
        """Run the full acquisition sequence using PCO SDK directly."""
        import h5py
        import json

        try:
            self._update_status(f"Starting acquisition: {num_cycles} cycles per direction...")

            # Create output directory
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_dir = Path(__file__).parent / f"minimal_acquisition_{timestamp}"
            output_dir.mkdir(exist_ok=True)

            # Load stimulus library
            stim_dir = Path(__file__).parent / "minimal_stimulus_library"
            directions = ["LR", "RL", "TB", "BT"]

            # Configure camera for acquisition (higher exposure for actual data)
            self.camera.stop()
            self.camera.configuration = {
                'trigger': 'auto sequence',
                'exposure time': 1,  # 1ms exposure
            }
            self.camera.record(number_of_images=10000, mode='ring buffer')

            # Run acquisition for each direction
            for direction in directions:
                self._update_status(f"Direction: {direction}\nLoading stimulus...")

                # Load stimulus
                stim_file = stim_dir / f"{direction}.npz"
                stim_data = np.load(stim_file)
                frames = stim_data['frames']
                angles = stim_data['angles']

                # Collect camera frames
                camera_frames = []
                camera_timestamps = []

                for cycle in range(num_cycles):
                    self._update_status(f"Direction: {direction}\nCycle {cycle+1}/{num_cycles}")

                    # Display stimulus frames (simplified - just capture camera)
                    for frame_idx in range(len(frames)):
                        # Capture camera frame
                        cam_frame, cam_metadata = self.camera.image(image_index=0xFFFFFFFF)
                        camera_frames.append(cam_frame)

                        # Get timestamp from metadata
                        timestamp_us = int(cam_metadata.get('timestamp', 0) * 1_000_000)
                        camera_timestamps.append(timestamp_us)

                # Stop and save
                self._update_status(f"Direction: {direction}\nSaving data...")

                # Save camera data
                h5_path = output_dir / f"{direction}_camera.h5"
                with h5py.File(h5_path, 'w') as f:
                    f.create_dataset('frames', data=np.stack(camera_frames), compression='gzip')
                    f.create_dataset('timestamps', data=np.array(camera_timestamps, dtype=np.int64))
                    f.attrs['direction'] = direction
                    f.attrs['num_cycles'] = num_cycles

            self.camera.stop()
            self.camera.record()  # Restart for preview

            self._update_status(f"Acquisition complete!\nData saved to:\n{output_dir.name}")

        except Exception as e:
            import traceback
            self._update_status(f"ERROR during acquisition:\n{str(e)}")
            print(f"Full error:\n{traceback.format_exc()}")

        finally:
            # Re-enable button
            self.recording = False
            self.progress.stop()
            self.root.after(100, lambda: self.record_button.config(state=tk.NORMAL, bg="#4CAF50"))

    def _on_close(self):
        """Handle window close."""
        self.preview_running = False

        # Give preview thread time to stop
        import time
        time.sleep(0.2)

        if self.camera:
            try:
                # Stop recording and close camera
                self.camera.stop()
                self.camera.close()
            except Exception as e:
                print(f"Camera cleanup warning: {e}")

        self.root.destroy()


def main():
    root = tk.Tk()
    app = AcquisitionGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
