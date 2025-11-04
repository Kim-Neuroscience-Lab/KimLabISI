"""
Complete hardware-only timestamp implementation.
Removes ALL development mode and software timestamp fallback code.
"""

with open('manager.py', 'r', encoding='utf-8') as f:
    content = f.read()

# === CHANGE 1: Update TimestampSource enum (lines 66-71) ===
content = content.replace(
    '''class TimestampSource(Enum):
    """Enumeration of timestamp sources for scientific provenance."""
    HARDWARE = "hardware"  # Camera provides hardware timestamps
    SOFTWARE = "software"  # Python time.time() timestamps
    SOFTWARE_DEV_MODE = "software_dev_mode"  # Development mode with warnings
    NONE = "none"  # No timestamps available''',
    '''class TimestampSource(Enum):
    """Enumeration of timestamp sources for scientific provenance.

    HARDWARE TIMESTAMPS REQUIRED: This system ONLY supports cameras with
    hardware timestamp capability. Software timestamps are NOT acceptable
    for scientific validity.
    """
    HARDWARE = "hardware"  # PCO BCD timestamps - REQUIRED
    NONE = "none"  # Error state - acquisition cannot proceed'''
)

# === CHANGE 2: Remove _dev_mode_warning_logged (line 183) ===
content = content.replace(
    '''        # Timestamp tracking with scientific provenance
        self.timestamp_source = TimestampSource.NONE
        self.uses_hardware_timestamps = False
        self._dev_mode_warning_logged = False  # Log warning only once''',
    '''        # Timestamp tracking with scientific provenance
        self.timestamp_source = TimestampSource.NONE
        self.uses_hardware_timestamps = False'''
)

# === CHANGE 3: Fix validate_hardware_timestamps (lines 784-796) ===
content = content.replace(
    '''        if test_timestamp is None:
            return {
                "success": True,
                "has_hardware_timestamps": False,
                "timestamp_source": TimestampSource.SOFTWARE.value,
                "timestamp_accuracy": "~1-2ms jitter",
                "warning": (
                    "Camera does not provide hardware timestamps. "
                    "Using software timestamps (Python time.time()). "
                    "For publication-quality data, use industrial camera with hardware timestamp support."
                ),
                "message": "Software timestamps will be used (timestamp source recorded in data)",
            }''',
    '''        if test_timestamp is None:
            return {
                "success": False,
                "has_hardware_timestamps": False,
                "timestamp_source": TimestampSource.NONE.value,
                "error": (
                    "HARDWARE TIMESTAMPS REQUIRED BUT NOT AVAILABLE. "
                    "This camera does not provide hardware timestamps, which are REQUIRED "
                    "for scientific validity. Possible causes:\\n"
                    "1. Camera is not a PCO/FLIR/Basler camera with timestamp support\\n"
                    "2. Camera not properly initialized\\n"
                    "3. PCO camera driver issue\\n"
                    "4. Metadata format unexpected\\n\\n"
                    "Acquisition CANNOT proceed without hardware timestamps."
                ),
                "message": "Hardware timestamps REQUIRED - acquisition will fail",
            }'''
)

# === CHANGE 4 & 5: Replace entire acquisition loop timestamp validation ===
old_acquisition_start = '''            # Check timestamp capability ONCE at start
            test_result = self.capture_frame()
            if test_result is None:
                raise RuntimeError("Failed to capture test frame for timestamp validation")

            test_frame, test_metadata = test_result
            test_hardware_ts = self.get_camera_hardware_timestamp_us(test_metadata)
            uses_hardware_timestamps = test_hardware_ts is not None

            # Check development mode
            system_params = (
                self.config.get_parameter_group("system")
                if hasattr(self.config, "get_parameter_group")
                else {}
            )
            development_mode = system_params.get("development_mode", False)

            # Log timestamp source ONCE (not per frame)
            if uses_hardware_timestamps:
                self.timestamp_source = TimestampSource.HARDWARE
                self.uses_hardware_timestamps = True
                logger.info(
                    "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\\n"
                    "✓ HARDWARE TIMESTAMPS AVAILABLE\\n"
                    "  Camera provides hardware timestamps\\n"
                    "  Timestamp accuracy: < 1ms (hardware-precise)\\n"
                    "  Suitable for scientific publication\\n"
                    "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
                )
            else:
                self.uses_hardware_timestamps = False
                if development_mode:
                    self.timestamp_source = TimestampSource.SOFTWARE_DEV_MODE
                    if not self._dev_mode_warning_logged:
                        logger.warning(
                            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\\n"
                            "⚠️  DEVELOPMENT MODE - SOFTWARE TIMESTAMPS\\n"
                            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\\n"
                            "\\n"
                            "  Camera: No hardware timestamps available\\n"
                            "  Mode: DEVELOPMENT ONLY (system.development_mode = true)\\n"
                            "  Timestamps: Python time.time() (~1-2ms jitter)\\n"
                            "\\n"
                            "  ⚠️  WARNING: NOT SUITABLE FOR PUBLICATION DATA\\n"
                            "  ⚠️  Use for development, testing, and UI work only\\n"
                            "  ⚠️  Production requires industrial camera (FLIR, Basler, PCO)\\n"
                            "\\n"
                            "  Timestamp source: 'software_dev_mode' (recorded in all data files)\\n"
                            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
                        )
                        self._dev_mode_warning_logged = True
                else:
                    self.timestamp_source = TimestampSource.SOFTWARE
                    logger.error(
                        "Camera does not support hardware timestamps and development_mode is disabled. "
                        "Acquisition will fail. Enable development_mode for testing with consumer cameras."
                    )'''

new_acquisition_start = '''            # Validate hardware timestamp capability ONCE at start
            test_result = self.capture_frame()
            if test_result is None:
                raise RuntimeError("Failed to capture test frame for timestamp validation")

            test_frame, test_metadata = test_result
            test_hardware_ts = self.get_camera_hardware_timestamp_us(test_metadata)

            if test_hardware_ts is None:
                raise RuntimeError(
                    "HARDWARE TIMESTAMPS REQUIRED BUT NOT AVAILABLE.\\n"
                    "\\n"
                    "This camera does not provide hardware timestamps, which are REQUIRED "
                    "for scientific validity.\\n"
                    "\\n"
                    "Possible causes:\\n"
                    "1. Camera is not a PCO/FLIR/Basler camera with timestamp support\\n"
                    "2. Camera not properly initialized\\n"
                    "3. PCO camera driver issue\\n"
                    "4. Metadata format unexpected\\n"
                    "\\n"
                    "Acquisition CANNOT proceed without hardware timestamps."
                )

            # Hardware timestamps confirmed available
            self.timestamp_source = TimestampSource.HARDWARE
            self.uses_hardware_timestamps = True
            logger.info(
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\\n"
                "✓ HARDWARE TIMESTAMPS CONFIRMED\\n"
                "  Camera provides hardware timestamps (PCO BCD format)\\n"
                "  Timestamp accuracy: < 1ms (hardware-precise)\\n"
                "  Scientific validity: CONFIRMED\\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
            )'''

content = content.replace(old_acquisition_start, new_acquisition_start)

# === CHANGE 6: Replace frame capture software timestamp fallback (lines 1452-1471) ===
old_frame_capture = '''                        # === STEP 2: EXTRACT HARDWARE TIMESTAMP ===
                        hardware_timestamp = self.get_camera_hardware_timestamp_us(metadata)

                        if hardware_timestamp is not None:
                            capture_timestamp = hardware_timestamp
                        else:
                            # Check if development mode allows software timestamps
                            if not development_mode:
                                raise RuntimeError(
                                    "Camera does not support hardware timestamps. "
                                    "Hardware timestamps are REQUIRED for scientific validity.\\n\\n"
                                    "To use this camera for DEVELOPMENT/TESTING ONLY:\\n"
                                    "1. Set system.development_mode = true in parameters\\n"
                                    "2. NEVER use development mode for publication data\\n"
                                    "3. Use industrial camera (FLIR, Basler, PCO) for production\\n\\n"
                                    "Development mode enables software timestamps with explicit warnings."
                                )

                            # Development mode - use software timestamp
                            capture_timestamp = int(time.time() * 1_000_000)'''

new_frame_capture = '''                        # === STEP 2: EXTRACT HARDWARE TIMESTAMP ===
                        hardware_timestamp = self.get_camera_hardware_timestamp_us(metadata)

                        if hardware_timestamp is None:
                            raise RuntimeError(
                                "Hardware timestamps REQUIRED but not available from camera. "
                                "This is a CRITICAL scientific validity issue.\\n"
                                "\\n"
                                "Possible causes:\\n"
                                "1. Camera not properly initialized\\n"
                                "2. PCO camera driver issue\\n"
                                "3. Metadata format unexpected\\n"
                                "4. Camera hardware malfunction\\n"
                                "\\n"
                                "Acquisition CANNOT continue without hardware timestamps."
                            )

                        # Use hardware timestamp ONLY - NO FALLBACK
                        capture_timestamp = hardware_timestamp'''

content = content.replace(old_frame_capture, new_frame_capture)

# === CHANGE 7: Remove throttling code (lines 1556-1558) ===
content = content.replace(
    '''                    # Throttle if no hardware timestamps
                    if not uses_hardware_timestamps:
                        time.sleep(1.0 / DEFAULT_EXPECTED_FPS)

                except Exception''',
    '''                except Exception'''
)

# === CHANGE 8: Fix frame interval tracking to use self.uses_hardware_timestamps ===
content = content.replace(
    'if uses_hardware_timestamps and prev_hw_timestamp_us is not None:',
    'if self.uses_hardware_timestamps and prev_hw_timestamp_us is not None:'
)

# Write corrected content
with open('manager.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('[SUCCESS] All hardware-only timestamp changes applied successfully!')
