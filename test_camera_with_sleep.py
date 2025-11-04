"""
Test camera with Qt threading AND blocking sleep (like present_background).
"""
import cv2
import time
import sys
from PyQt6.QtCore import QThread, pyqtSignal, QCoreApplication

class CameraTest(QThread):
    frame_captured = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self.running = False
        self.capturing = False
        self.frame_count = 0

    def run(self):
        self.running = True
        print("Camera thread starting...")

        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            print("ERROR: Could not open camera")
            return

        print("Camera opened in thread")
        self.capturing = True

        while self.running and self.frame_count < 100:
            if not self.capturing:
                time.sleep(0.1)
                continue

            ret, frame = cap.read()
            if not ret:
                print(f"FAILED to read frame {self.frame_count}")
                break

            # Emit signal (like the real camera thread)
            self.frame_captured.emit(self.frame_count)
            self.frame_count += 1
            time.sleep(0.016)  # ~60 FPS

        cap.release()
        print(f"Camera thread stopped. Captured {self.frame_count} frames")

    def stop(self):
        self.running = False

    def start_capture(self):
        self.capturing = True
        self.frame_count = 0

class AcquisitionTest(QThread):
    """Simulates the acquisition thread"""

    def __init__(self):
        super().__init__()

    def run(self):
        print("\nAcquisition thread starting...")
        print("Simulating baseline (sleeping in loop like present_background)...")

        # Simulate 600 frames at 60 FPS (like 5 second baseline)
        num_frames = 60  # Reduced for testing
        frame_interval = 1.0 / 60.0

        for i in range(num_frames):
            time.sleep(frame_interval)
            if i % 10 == 0:
                print(f"  Baseline frame {i}/{num_frames}")

        print("Baseline complete!")

def on_frame(frame_num):
    if frame_num % 20 == 0:
        print(f"  Camera captured frame {frame_num}")

print("Testing camera + acquisition with Qt threading...")
print(f"OpenCV version: {cv2.__version__}")

app = QCoreApplication(sys.argv)

# Create camera thread
camera = CameraTest()
camera.frame_captured.connect(on_frame)
camera.start()

# Wait a bit for camera to start
time.sleep(0.5)

# Start capture (like acquisition does)
camera.start_capture()
print("Camera capture started")

# Create acquisition thread (simulates present_background blocking)
acquisition = AcquisitionTest()
acquisition.start()

# Wait for acquisition to finish
acquisition.wait()
print("\nAcquisition finished")

# Stop camera
camera.stop()
camera.wait()

print("\nTest complete!")
sys.exit(0)
