"""
Camera capture thread with hardware timestamp acquisition.

Key requirements:
- ZERO dropped frames (log and abort if any frame is dropped)
- Hardware timestamps from camera
- Continuous capture in background thread
- Ring buffer for frame storage
"""

from PyQt6.QtCore import QThread, pyqtSignal
import cv2
import numpy as np
import logging
from collections import deque
from typing import Optional, List, Tuple
from dataclasses import dataclass
from datetime import datetime


@dataclass
class CameraFrame:
    """Single camera frame with metadata"""
    frame: np.ndarray
    timestamp: float  # Hardware timestamp in seconds
    frame_number: int
    capture_time: datetime


class CameraThread(QThread):
    """
    Background thread for continuous camera capture.

    Signals:
        frame_ready: Emitted for each captured frame (for preview)
        frame_dropped: Emitted if a frame is dropped (CRITICAL ERROR)
        camera_error: Emitted on camera errors
    """

    frame_ready = pyqtSignal(np.ndarray, float, int)  # frame, timestamp, frame_num (for recording)
    preview_ready = pyqtSignal(np.ndarray, float, int)  # RGB preview frame (throttled, no conversion)
    frame_dropped = pyqtSignal(int)  # frame_number where drop occurred
    camera_error = pyqtSignal(str)  # error message

    def __init__(self, device_index: int = 0, use_hardware_timestamps: bool = True):
        super().__init__()
        self.device_index = device_index
        self.use_hardware_timestamps = use_hardware_timestamps

        # Ring buffer for preview (last 4 seconds at 30 fps)
        self.buffer_capacity = 120
        self.frame_buffer: deque[CameraFrame] = deque(maxlen=self.buffer_capacity)

        # Full recording buffer (all frames during acquisition)
        self.recording_buffer: List[CameraFrame] = []

        # Capture state
        self.running = False
        self.capturing = False
        self.cap: Optional[cv2.VideoCapture] = None
        self.frame_count = 0
        self.hardware_timestamps_available = False

    def run(self):
        """
        Main capture loop.

        Runs continuously, capturing frames and storing in ring buffer.
        Releases GIL during cv2.VideoCapture.read() call.
        """
        self.running = True

        # Set thread priority (must be called after thread is running)
        self.setPriority(QThread.Priority.HighestPriority)

        logging.info(f"Camera thread started on device {self.device_index}")

        try:
            # Open camera
            self.cap = cv2.VideoCapture(self.device_index)
            if not self.cap.isOpened():
                error_msg = f"Failed to open camera {self.device_index}"
                logging.error(error_msg)
                self.camera_error.emit(error_msg)
                return

            # Camera capture architecture:
            # - Capture frames in camera's native format (typically RGB)
            # - Store frames as-is (no conversion in critical path)
            # - Conversion to grayscale happens in analysis pipeline (offline, non-time-critical)
            # This ensures zero overhead on the time-critical capture path
            logging.info(f"Camera opened successfully")
            logging.info(f"  Frames will be captured in native format (typically RGB)")
            logging.info(f"  Grayscale conversion happens during analysis (offline)")

            # Try to enable hardware timestamps
            self.hardware_timestamps_available = False
            if self.use_hardware_timestamps:
                # Try different methods to enable hardware timestamps
                # Method 1: Try CAP_PROP_POS_MSEC (some cameras support this)
                try:
                    # This is camera/backend dependent
                    # For now, we'll use software timestamps with a warning
                    logging.warning("Hardware timestamp detection not yet implemented for this camera")
                    logging.warning("Using high-precision software timestamps")
                    self.hardware_timestamps_available = False
                except Exception as e:
                    logging.warning(f"Could not enable hardware timestamps: {e}")
                    self.hardware_timestamps_available = False

            # Main capture loop
            while self.running:
                if not self.capturing:
                    self.msleep(10)  # Sleep while not capturing
                    continue

                # Capture frame (releases GIL)
                ret, frame = self.cap.read()

                if not ret:
                    # CRITICAL: Frame was dropped
                    logging.critical(f"DROPPED FRAME at frame {self.frame_count}")
                    self.frame_dropped.emit(self.frame_count)
                    # Continue trying to capture (don't abort here, let acquisition decide)
                    continue

                # Accept frames in native format (RGB or grayscale)
                # No conversion happens here - keeps critical path fast
                # Analysis pipeline will convert to grayscale when needed

                # Get high-precision timestamp
                capture_time = datetime.now()

                # Try to get hardware timestamp if available
                if self.hardware_timestamps_available:
                    # Camera-specific hardware timestamp acquisition
                    # This would be implemented based on camera SDK
                    timestamp = self.cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
                else:
                    # Use high-precision software timestamp
                    import time
                    timestamp = time.perf_counter()

                # Create camera frame
                camera_frame = CameraFrame(
                    frame=frame.copy(),
                    timestamp=timestamp,
                    frame_number=self.frame_count,
                    capture_time=capture_time
                )

                # Store in ring buffer (for preview)
                self.frame_buffer.append(camera_frame)

                # Also store in recording buffer (for full acquisition)
                self.recording_buffer.append(camera_frame)

                # Emit signal for recording (full RGB frame for every frame)
                self.frame_ready.emit(frame, timestamp, self.frame_count)

                # Emit preview signal (throttled, RGB as-is, for GUI display)
                # Throttle to ~5 FPS (every 6th frame at 30 FPS)
                # No conversion - Qt can display RGB directly
                if self.frame_count % 6 == 0:
                    self.preview_ready.emit(frame, timestamp, self.frame_count)

                # Debug logging for first few frames
                if self.frame_count < 5:
                    logging.info(f"Camera thread: emitted frame {self.frame_count}, shape={frame.shape}")

                self.frame_count += 1

        except Exception as e:
            error_msg = f"Camera capture error: {str(e)}"
            logging.error(error_msg)
            self.camera_error.emit(error_msg)

        finally:
            # Clean up
            if self.cap is not None:
                self.cap.release()
            logging.info("Camera thread stopped")

    def start_capture(self):
        """Start capturing frames"""
        self.capturing = True
        self.frame_count = 0
        self.frame_buffer.clear()
        self.recording_buffer.clear()
        logging.info("Capture started")

    def stop_capture(self):
        """Stop capturing frames"""
        self.capturing = False
        logging.info(f"Capture stopped. Total frames: {self.frame_count}")
        logging.info(f"Recording buffer contains: {len(self.recording_buffer)} frames")

    def stop(self):
        """Stop the thread"""
        self.running = False
        self.wait()

    def get_all_frames(self) -> List[CameraFrame]:
        """
        Get all captured frames from recording buffer.

        Returns:
            List of CameraFrame objects
        """
        return self.recording_buffer

    def get_frame_timestamps(self) -> np.ndarray:
        """Get array of all frame timestamps from recording"""
        return np.array([f.timestamp for f in self.recording_buffer])

    def get_frames_array(self) -> np.ndarray:
        """Get all recorded frames as numpy array"""
        if not self.recording_buffer:
            return np.array([])
        return np.stack([f.frame for f in self.recording_buffer])


def enumerate_cameras(max_check: int = 5) -> List[int]:
    """
    Enumerate available cameras.

    Args:
        max_check: Maximum number of device indices to check

    Returns:
        List of available camera indices
    """
    available = []
    for i in range(max_check):
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            available.append(i)
            cap.release()
    return available


def get_camera_info(device_index: int) -> dict:
    """
    Get camera information.

    Args:
        device_index: Camera device index

    Returns:
        Dictionary with camera properties
    """
    cap = cv2.VideoCapture(device_index)
    if not cap.isOpened():
        return {}

    info = {
        'width': int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        'height': int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        'fps': cap.get(cv2.CAP_PROP_FPS),
        'backend': cap.getBackendName(),
    }

    cap.release()
    return info
