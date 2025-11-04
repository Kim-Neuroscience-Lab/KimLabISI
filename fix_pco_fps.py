#!/usr/bin/env python3
"""Fix PCO camera FPS configuration."""

with open("apps/backend/src/camera/manager.py", "r", encoding='utf-8') as f:
    content = f.read()

# Find and replace the exposure configuration section
old_code = '''                # Set exposure time from parameters if available
                if self.config and hasattr(self.config, 'get_parameter_group'):
                    camera_params = self.config.get_parameter_group("camera")
                    exposure_ms = camera_params.get('exposure_ms', 1.0)

                    # Set exposure (PCO SDK wants milliseconds)
                    try:
                        self.active_camera.configuration = {'exposure time': exposure_ms}
                        logger.info(f"Set PCO camera exposure to {exposure_ms} ms")
                    except Exception as e:
                        logger.error(f"Failed to set exposure {exposure_ms} ms: {e}")
                        logger.error("Exposure setting failed - camera will use default exposure")'''

new_code = '''                # Configure PCO camera for continuous high-speed capture
                if self.config and hasattr(self.config, 'get_parameter_group'):
                    camera_params = self.config.get_parameter_group("camera")
                    exposure_ms = camera_params.get('exposure_ms', 1.0)
                    target_fps = camera_params.get('camera_fps', 30.0)
                    if target_fps <= 0:
                        target_fps = 30.0

                    try:
                        # Calculate delay time for target frame rate
                        # Frame time = exposure + delay
                        frame_time_ms = 1000.0 / target_fps  # e.g., 33.33ms for 30 FPS
                        delay_ms = max(0.0, frame_time_ms - exposure_ms)

                        # Configure PCO camera
                        config = {
                            'trigger': 'auto sequence',  # Continuous capture
                            'exposure time': exposure_ms,
                            'delay time': delay_ms,
                        }
                        self.active_camera.configuration = config
                        logger.info(f"PCO configured: {exposure_ms}ms exp, {delay_ms:.2f}ms delay = {target_fps} FPS")
                    except Exception as e:
                        logger.error(f"Failed to configure PCO: {e}")'''

if old_code in content:
    content = content.replace(old_code, new_code)
    with open("apps/backend/src/camera/manager.py", "w", encoding='utf-8') as f:
        f.write(content)
    print("SUCCESS: Fixed PCO FPS configuration")
else:
    print("ERROR: Could not find code to replace")
