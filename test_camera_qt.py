"""
Test camera with Qt threading to isolate segfault.
"""
import cv2
import time
import sys
from PyQt6.QtCore import QThread, pyqtSignal, QObject
from PyQt6.QtWidgets import QApplication

class CameraTest(QThread):
    frame_captured = pyqtSignal(int, str)  # frame_num, info

    def __init__(self):
        super().__init__()
        self.running = False
        self.capturing = False

    def run(self):
        self.running = True
        print("Camera thread starting...")

        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            print("ERROR: Could not open camera")
            return

        print("Camera opened in thread")
        self.capturing = True

        frame_count = 0
        while self.running and frame_count < 20:
            if not self.capturing:
                time.sleep(0.1)
                continue

            ret, frame = cap.read()
            if not ret:
                print(f"FAILED to read frame {frame_count}")
                break

            info = f"shape={frame.shape}, dtype={frame.dtype}"
            self.frame_captured.emit(frame_count, info)
            frame_count += 1
            time.sleep(0.05)  # 20 FPS

        cap.release()
        print(f"Camera thread stopped. Captured {frame_count} frames")

    def stop(self):
        self.running = False

def on_frame(frame_num, info):
    print(f"  Frame {frame_num}: {info}")

print("Testing camera with Qt threading...")
print(f"OpenCV version: {cv2.__version__}")

app = QApplication(sys.argv)

camera = CameraTest()
camera.frame_captured.connect(on_frame)
camera.start()

# Wait for thread to finish
camera.wait()

print("\nTest complete!")
sys.exit(0)
