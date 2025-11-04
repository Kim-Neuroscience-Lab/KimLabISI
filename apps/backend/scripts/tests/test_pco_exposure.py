#!/usr/bin/env python3
"""
Standalone test to diagnose PCO camera exposure setting issues.

This script tests PCO camera configuration without running the full application.
It will help us understand why exposure settings are being rejected.

Usage:
    cd apps/backend
    poetry run python scripts/tests/test_pco_exposure.py
"""

import sys
import logging

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_pco_camera_configuration():
    """Test PCO camera configuration and exposure setting."""

    try:
        import pco
        logger.info("✓ PCO library imported successfully")
    except ImportError as e:
        logger.error(f"✗ PCO library not available: {e}")
        logger.error("Install with: pip install pco")
        return False

    logger.info("\n" + "=" * 70)
    logger.info("PCO CAMERA CONFIGURATION TEST")
    logger.info("=" * 70 + "\n")

    # Test 1: Open camera
    logger.info("Test 1: Opening PCO camera...")
    try:
        cam = pco.Camera()
        logger.info(f"✓ Camera opened: {cam.camera_name} (Serial: {cam.camera_serial})")
    except Exception as e:
        logger.error(f"✗ Failed to open camera: {e}")
        return False

    # Test 2: Read current configuration
    logger.info("\nTest 2: Reading current configuration...")
    try:
        config = cam.configuration
        logger.info(f"✓ Configuration read successfully")
        logger.info(f"\n  Available keys ({len(config)} total):")
        for key in sorted(config.keys()):
            logger.info(f"    - {key}")

        # Log timing-related settings
        logger.info("\n  Timing-related settings:")
        timing_keys = ['exposure time', 'delay time', 'frame rate', 'timebase',
                       'timestamp mode', 'acquire mode', 'trigger mode', 'pixel rate']
        for key in timing_keys:
            if key in config:
                value = config[key]
                logger.info(f"    {key:20s}: {value}")
            else:
                logger.info(f"    {key:20s}: [NOT FOUND]")

    except Exception as e:
        logger.error(f"✗ Failed to read configuration: {e}")
        return False

    # Test 3: Check camera description/limits
    logger.info("\nTest 3: Checking camera description/limits...")
    try:
        if hasattr(cam, 'description'):
            desc = cam.description
            logger.info(f"✓ Description available ({len(desc)} entries)")

            # Look for exposure-related limits
            logger.info("\n  Exposure-related limits:")
            limit_keys = ['exposure time', 'delay time', 'timebase']
            for key in limit_keys:
                if key in desc:
                    logger.info(f"    {key:20s}: {desc[key]}")
                else:
                    logger.info(f"    {key:20s}: [NOT FOUND]")
        else:
            logger.warning("✗ Camera.description attribute not available")
    except Exception as e:
        logger.warning(f"✗ Could not access description: {e}")

    # Test 4: Try to read current exposure
    logger.info("\nTest 4: Reading current exposure setting...")
    try:
        if 'exposure time' in config:
            current_exposure_us = config['exposure time']
            current_exposure_ms = current_exposure_us / 1000.0
            logger.info(f"✓ Current exposure: {current_exposure_us} µs ({current_exposure_ms} ms)")
        else:
            logger.warning("✗ 'exposure time' not found in configuration")
    except Exception as e:
        logger.error(f"✗ Failed to read exposure: {e}")

    # Test 5: Disable auto exposure first (THE FIX!)
    logger.info("\nTest 5: Disabling auto exposure...")
    try:
        cam.configuration = {'auto exposure': ['off', 0, 0]}
        logger.info("✓ Auto exposure disabled successfully")
    except Exception as e:
        logger.error(f"✗ Failed to disable auto exposure: {e}")
        return False

    # Test 6: Verify auto exposure was actually disabled
    logger.info("\nTest 6: Verifying auto exposure state...")
    try:
        config_after = cam.configuration
        auto_exp_after = config_after.get('auto exposure', 'UNKNOWN')
        logger.info(f"  Auto exposure setting: {auto_exp_after}")
        if auto_exp_after[0] == 'off':
            logger.info("  ✓ Auto exposure is OFF")
        else:
            logger.error(f"  ✗ Auto exposure is still {auto_exp_after[0]}!")
    except Exception as e:
        logger.error(f"  ✗ Could not verify: {e}")

    # Test 7: Try exposure values in MILLISECONDS (not microseconds!)
    logger.info("\nTest 7: Testing exposure in MILLISECONDS...")
    # Current exposure is ~0.01ms, try values around that
    test_exposures_ms = [0.01, 0.05, 0.1, 0.5, 1.0, 5.0, 10.0]

    for exposure_ms in test_exposures_ms:
        logger.info(f"\n  Attempting to set exposure to {exposure_ms} ms (passing value as-is)...")
        try:
            # Try passing milliseconds directly (not converting to microseconds)
            cam.configuration = {'exposure time': exposure_ms}

            # Read back to verify
            new_config = cam.configuration
            actual_exposure = new_config.get('exposure time', 'UNKNOWN')

            if actual_exposure == exposure_ms or abs(actual_exposure - exposure_ms) < 0.001:
                logger.info(f"  ✓ SUCCESS: Exposure set to {actual_exposure} ms")
                logger.info(f"    → This value WORKS!")
                break
            else:
                logger.warning(f"  ⚠ Set {exposure_ms} ms but camera reports {actual_exposure} ms")
                break

        except Exception as e:
            logger.error(f"  ✗ FAILED: {e}")
            # Continue to next value
    else:
        logger.error("\n  ✗ All test values FAILED")

    # Test 8: Try reading all configuration as JSON
    logger.info("\nTest 8: Full configuration dump...")
    try:
        import json
        logger.info("\n  Complete configuration:")
        # Convert any non-serializable values to strings
        config_serializable = {}
        for k, v in config.items():
            try:
                json.dumps(v)
                config_serializable[k] = v
            except:
                config_serializable[k] = str(v)

        logger.info(json.dumps(config_serializable, indent=2))
    except Exception as e:
        logger.warning(f"✗ Could not serialize configuration: {e}")

    # Cleanup
    logger.info("\n" + "=" * 70)
    logger.info("Closing camera...")
    try:
        cam.close()
        logger.info("✓ Camera closed successfully")
    except Exception as e:
        logger.error(f"✗ Error closing camera: {e}")

    logger.info("=" * 70)
    logger.info("TEST COMPLETE")
    logger.info("=" * 70 + "\n")

    return True


if __name__ == "__main__":
    logger.info("Starting PCO camera exposure test...\n")

    try:
        success = test_pco_camera_configuration()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        logger.info("\nTest interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        sys.exit(1)
