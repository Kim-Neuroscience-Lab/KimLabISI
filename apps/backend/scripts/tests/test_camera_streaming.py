#!/usr/bin/env python3
"""
Quick diagnostic to check if camera is streaming and capturing frames.

This tests if the camera manager can successfully capture frames in a loop,
which is what happens during continuous preview.

Usage:
    cd apps/backend
    poetry run python scripts/tests/test_camera_streaming.py
"""

import sys
import logging
import time

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_camera_streaming():
    """Test if camera can stream frames continuously."""

    logger.info("\n" + "=" * 70)
    logger.info("CAMERA STREAMING DIAGNOSTIC")
    logger.info("=" * 70 + "\n")

    try:
        import pco
        logger.info("✓ PCO library available")
    except ImportError as e:
        logger.error(f"✗ PCO library not available: {e}")
        return False

    cam = None
    recording_started = False
    successful_frames = 0
    failed_frames = 0

    try:
        # Open camera
        logger.info("Opening PCO camera...")
        cam = pco.Camera()
        logger.info(f"✓ Camera opened: {cam.camera_name}")

        # Set exposure (without disabling auto exposure)
        logger.info("\nSetting exposure to 1.0 ms...")
        try:
            cam.configuration = {'exposure time': 1.0}
            logger.info("✓ Exposure set successfully")
        except Exception as e:
            logger.error(f"✗ Failed to set exposure: {e}")
            return False

        # Start recording in ring buffer mode
        logger.info("\nStarting recording (ring buffer mode)...")
        try:
            cam.record(number_of_images=100, mode='ring buffer')
            recording_started = True
            logger.info("✓ Recording started successfully")

            # Wait for camera to start capturing
            time.sleep(0.2)
        except Exception as e:
            logger.error(f"✗ Failed to start recording: {e}")
            return False

        # Try to capture frames continuously (like the acquisition loop does)
        logger.info("\nCapturing frames continuously for 5 seconds...")
        logger.info("(This simulates what happens during preview/acquisition)")

        start_time = time.time()
        frame_times = []

        while time.time() - start_time < 5.0:
            try:
                frame, metadata = cam.image()

                if frame is not None:
                    successful_frames += 1
                    current_time = time.time() - start_time
                    frame_times.append(current_time)

                    # Log every 10th frame to avoid spam
                    if successful_frames % 10 == 0:
                        logger.info(f"  ✓ Frame {successful_frames}: shape={frame.shape}, time={current_time:.2f}s")
                else:
                    failed_frames += 1
                    logger.warning(f"  ✗ Got None frame")

            except Exception as e:
                failed_frames += 1
                # Only log first few errors to avoid spam
                if failed_frames <= 3:
                    logger.error(f"  ✗ Frame capture failed: {e}")
                elif failed_frames == 4:
                    logger.error(f"  ... (suppressing further errors)")

            # Small delay to not overwhelm the camera
            time.sleep(0.03)  # ~30 FPS

        # Report results
        logger.info("\n" + "=" * 70)
        logger.info("RESULTS")
        logger.info("=" * 70)
        logger.info(f"Duration: 5.0 seconds")
        logger.info(f"Successful frames: {successful_frames}")
        logger.info(f"Failed frames: {failed_frames}")

        if successful_frames > 0:
            avg_fps = successful_frames / 5.0
            logger.info(f"Average FPS: {avg_fps:.1f}")
            logger.info(f"\n✓ Camera IS streaming successfully!")

            if failed_frames > 0:
                failure_rate = (failed_frames / (successful_frames + failed_frames)) * 100
                logger.warning(f"⚠ Warning: {failure_rate:.1f}% frame capture failures")
                if failure_rate > 50:
                    logger.error("✗ High failure rate - camera may have issues")
                    return False
        else:
            logger.error(f"\n✗ NO FRAMES CAPTURED - camera is NOT streaming!")
            return False

        # Cleanup
        logger.info("\n" + "=" * 70)
        logger.info("Cleaning up...")
        try:
            if recording_started:
                cam.stop()
                logger.info("✓ Recording stopped")
        except Exception as e:
            logger.warning(f"Error stopping recording: {e}")

        try:
            cam.close()
            logger.info("✓ Camera closed")
        except Exception as e:
            logger.warning(f"Error closing camera: {e}")

        logger.info("=" * 70)
        logger.info("\n✓ DIAGNOSTIC COMPLETE")

        return successful_frames > 0

    except Exception as e:
        logger.error(f"\n✗ Fatal error: {e}", exc_info=True)
        return False

    finally:
        # Ensure cleanup
        if cam is not None:
            try:
                if recording_started:
                    cam.stop()
            except:
                pass
            try:
                cam.close()
            except:
                pass


if __name__ == "__main__":
    try:
        success = test_camera_streaming()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        logger.info("\nTest interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)
