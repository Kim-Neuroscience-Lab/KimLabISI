"""
Simple camera test to isolate segfault issue.
"""
import cv2
import time
import numpy as np

print("Testing OpenCV camera access...")
print(f"OpenCV version: {cv2.__version__}")

# Try to open camera
cap = cv2.VideoCapture(0)
if not cap.isOpened():
    print("ERROR: Could not open camera")
    exit(1)

print("Camera opened successfully")

# Get camera info
width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
fps = cap.get(cv2.CAP_PROP_FPS)
backend = cap.getBackendName()

print(f"Camera info:")
print(f"  Resolution: {width}x{height}")
print(f"  FPS: {fps}")
print(f"  Backend: {backend}")

# Try to read frames
print("\nTrying to read 10 frames...")
for i in range(10):
    ret, frame = cap.read()
    if not ret:
        print(f"  Frame {i}: FAILED to read")
        break

    print(f"  Frame {i}: OK - shape {frame.shape}, dtype {frame.dtype}")
    time.sleep(0.1)

cap.release()
print("\nTest complete!")
