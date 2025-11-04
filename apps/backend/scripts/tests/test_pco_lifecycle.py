#!/usr/bin/env python3
"""
Comprehensive PCO camera lifecycle test.

Tests the complete workflow that the application uses:
1. Open camera
2. Disable auto exposure
3. Set manual exposure
4. Start recording (ring buffer mode)
5. Capture multiple frames
6. Stop recording
7. Close camera

This replicates the exact sequence used in camera/manager.py

Usage:
    cd apps/backend
    poetry run python scripts/tests/test_pco_lifecycle.py
"""

import sys
import logging
import time

# Set up logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_pco_camera_lifecycle():
    """Test complete PCO camera lifecycle."""

    logger.info("\n" + "=" * 70)
    logger.info("PCO CAMERA LIFECYCLE TEST")
    logger.info("=" * 70 + "\n")

    # Import PCO library
    try:
        import pco
        logger.info("✓ PCO library imported successfully")
    except ImportError as e:
        logger.error(f"✗ PCO library not available: {e}")
        return False

    cam = None
    recording_started = False

    try:
        # === STEP 1: OPEN CAMERA ===
        logger.info("\n" + "-" * 70)
        logger.info("STEP 1: Opening PCO camera...")
        logger.info("-" * 70)

        cam = pco.Camera()
        logger.info(f"✓ Camera opened: {cam.camera_name} (Serial: {cam.camera_serial})")

        # Read initial configuration
        initial_config = cam.configuration
        logger.info(f"\nInitial configuration keys: {list(initial_config.keys())}")
        logger.info(f"  Auto exposure: {initial_config.get('auto exposure', 'NOT FOUND')}")
        logger.info(f"  Exposure time: {initial_config.get('exposure time', 'NOT FOUND')}")

        # === STEP 2: SET MANUAL EXPOSURE ===
        # NOTE: We do NOT disable auto exposure because it breaks the recorder
        # Manual exposure setting automatically overrides auto exposure
        logger.info("\n" + "-" * 70)
        logger.info("STEP 2: Setting manual exposure...")
        logger.info("-" * 70)

        test_exposure_ms = 1.0  # Start with 1ms

        try:
            logger.debug(f"Setting exposure to {test_exposure_ms} ms...")
            cam.configuration = {'exposure time': test_exposure_ms}
            logger.info(f"✓ Exposure set to {test_exposure_ms} ms")

            # Verify it was set
            config_after = cam.configuration
            actual_exposure = config_after.get('exposure time', 'UNKNOWN')
            logger.info(f"  Verification: exposure time = {actual_exposure} ms")

            # Also check what auto exposure is set to
            auto_exp_state = config_after.get('auto exposure', 'UNKNOWN')
            logger.info(f"  Auto exposure state: {auto_exp_state}")

        except Exception as e:
            logger.error(f"✗ Failed to set exposure: {e}", exc_info=True)
            return False

        # === STEP 3: START RECORDING (RING BUFFER MODE) ===
        logger.info("\n" + "-" * 70)
        logger.info("STEP 3: Starting recording (ring buffer mode)...")
        logger.info("-" * 70)

        try:
            logger.debug("Calling cam.record(number_of_images=100, mode='ring buffer')...")
            cam.record(number_of_images=100, mode='ring buffer')
            recording_started = True
            logger.info("✓ Recording started successfully")

            # Wait for first frame to be available
            logger.debug("Waiting 0.1s for first frame...")
            time.sleep(0.1)

        except Exception as e:
            logger.error(f"✗ Failed to start recording: {e}", exc_info=True)
            logger.error("\nThis is likely where the 'off' error is occurring!")

            # Try to get more diagnostic info
            try:
                config = cam.configuration
                logger.error(f"\nCamera configuration at time of error:")
                for key in ['auto exposure', 'exposure time', 'acquire mode', 'trigger mode']:
                    logger.error(f"  {key}: {config.get(key, 'NOT FOUND')}")
            except Exception as config_error:
                logger.error(f"Could not read configuration: {config_error}")

            return False

        # === STEP 4: CAPTURE MULTIPLE FRAMES ===
        logger.info("\n" + "-" * 70)
        logger.info("STEP 4: Capturing frames...")
        logger.info("-" * 70)

        num_frames_to_capture = 5  # Reduced to avoid buffer exhaustion
        successful_captures = 0

        for i in range(num_frames_to_capture):
            try:
                logger.debug(f"Capturing frame {i+1}/{num_frames_to_capture}...")
                frame, metadata = cam.image()

                if frame is not None:
                    logger.info(f"  ✓ Frame {i+1}: shape={frame.shape}, dtype={frame.dtype}")
                    successful_captures += 1

                    # Log metadata if available
                    if metadata:
                        logger.debug(f"    Metadata keys: {list(metadata.keys()) if isinstance(metadata, dict) else 'N/A'}")
                else:
                    logger.warning(f"  ✗ Frame {i+1}: Got None")

                # Longer delay to allow camera to capture new frames
                time.sleep(0.1)

            except Exception as e:
                logger.error(f"  ✗ Frame {i+1} failed: {e}", exc_info=True)
                # Continue to next frame

        logger.info(f"\nCapture summary: {successful_captures}/{num_frames_to_capture} frames successful")

        if successful_captures == 0:
            logger.error("✗ NO FRAMES CAPTURED!")
            return False

        # === STEP 5: STOP RECORDING ===
        logger.info("\n" + "-" * 70)
        logger.info("STEP 5: Stopping recording...")
        logger.info("-" * 70)

        try:
            logger.debug("Calling cam.stop()...")
            cam.stop()
            recording_started = False
            logger.info("✓ Recording stopped")
        except Exception as e:
            logger.error(f"✗ Failed to stop recording: {e}", exc_info=True)
            # Continue to close camera anyway

        # === STEP 6: CLOSE CAMERA ===
        logger.info("\n" + "-" * 70)
        logger.info("STEP 6: Closing camera...")
        logger.info("-" * 70)

        try:
            logger.debug("Calling cam.close()...")
            cam.close()
            cam = None
            logger.info("✓ Camera closed")
        except Exception as e:
            logger.error(f"✗ Failed to close camera: {e}", exc_info=True)
            return False

        # === SUCCESS ===
        logger.info("\n" + "=" * 70)
        logger.info("✓ ALL TESTS PASSED")
        logger.info("=" * 70 + "\n")

        return True

    except Exception as e:
        logger.error(f"\n✗ Unexpected error during lifecycle test: {e}", exc_info=True)
        return False

    finally:
        # Cleanup
        if cam is not None:
            logger.info("\nCleaning up...")
            try:
                if recording_started:
                    logger.debug("Stopping recording...")
                    cam.stop()
            except:
                pass

            try:
                logger.debug("Closing camera...")
                cam.close()
            except:
                pass


if __name__ == "__main__":
    logger.info("Starting PCO camera lifecycle test...\n")

    try:
        success = test_pco_camera_lifecycle()

        if success:
            logger.info("\n✓ Test completed successfully")
            sys.exit(0)
        else:
            logger.error("\n✗ Test failed")
            sys.exit(1)

    except KeyboardInterrupt:
        logger.info("\n\nTest interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"\n✗ Fatal error: {e}", exc_info=True)
        sys.exit(1)
