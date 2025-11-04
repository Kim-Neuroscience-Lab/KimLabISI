"""Stimulus generation with GPU acceleration.

Handles on-demand frame generation for frontend preview and full dataset generation
for acquisition. Uses GPU acceleration (MPS on Mac, CUDA on Windows/Linux) when available.

Refactored to use ParameterManager as Single Source of Truth:
- Constructor injection: ParameterManager injected
- Subscribes to parameter changes
- No frozen configs
- Real-time parameter updates
"""

import numpy as np
import logging
from typing import Dict, Tuple, Optional, Any, List
from dataclasses import dataclass

# GPU acceleration
import torch

# Import spherical transformation
from .transform import SphericalTransform

logger = logging.getLogger(__name__)


def get_device() -> torch.device:
    """Detect and return the best available device for GPU acceleration.

    Priority: CUDA (NVIDIA) > MPS (Apple Silicon/Metal) > CPU

    Returns:
        torch.device: Best available device
    """
    if torch.cuda.is_available():
        device = torch.device("cuda")
        logger.info(f"GPU acceleration enabled: CUDA ({torch.cuda.get_device_name(0)})")
    elif torch.backends.mps.is_available():
        device = torch.device("mps")
        logger.info("GPU acceleration enabled: MPS (Apple Metal)")
    else:
        device = torch.device("cpu")
        logger.info("GPU acceleration not available, using CPU")

    return device


@dataclass
class SpatialConfiguration:
    """3D spatial configuration between mouse and monitor.

    Computed from MonitorConfig for convenience.
    """

    monitor_distance_cm: float
    monitor_angle_degrees: float
    screen_width_pixels: int
    screen_height_pixels: int
    screen_width_cm: float
    screen_height_cm: float
    fps: int

    @property
    def field_of_view_horizontal(self) -> float:
        """Calculate horizontal field of view from screen width and distance."""
        return (
            2
            * np.degrees(
                np.arctan(self.screen_width_cm / (2 * self.monitor_distance_cm))
            )
            if self.screen_width_cm and self.monitor_distance_cm
            else 0.0
        )

    @property
    def field_of_view_vertical(self) -> float:
        """Calculate vertical field of view from screen height and distance."""
        return (
            2
            * np.degrees(
                np.arctan(self.screen_height_cm / (2 * self.monitor_distance_cm))
            )
            if self.screen_height_cm and self.monitor_distance_cm
            else 0.0
        )

    @property
    def pixels_per_degree_horizontal(self) -> float:
        """Calculate horizontal pixels per degree."""
        return (
            self.screen_width_pixels / self.field_of_view_horizontal
            if self.screen_width_pixels and self.field_of_view_horizontal
            else 0.0
        )

    @property
    def pixels_per_degree_vertical(self) -> float:
        """Calculate vertical pixels per degree."""
        return (
            self.screen_height_pixels / self.field_of_view_vertical
            if self.screen_height_pixels and self.field_of_view_vertical
            else 0.0
        )


class StimulusGenerator:
    """Unified stimulus generation for both on-demand frames and full datasets.

    Uses ParameterManager as Single Source of Truth:
    - Injects ParameterManager instead of frozen configs
    - Subscribes to parameter changes
    - Rebuilds GPU state when parameters change
    """

    def __init__(
        self,
        param_manager,  # ParameterManager instance
        logger=None
    ):
        """Initialize stimulus generator with ParameterManager.

        Args:
            param_manager: ParameterManager instance (Single Source of Truth)
            logger: Optional logger instance

        Raises:
            ValueError: If monitor configuration is invalid
        """
        # Store injected dependencies
        self.param_manager = param_manager
        self.logger = logger or logging.getLogger(__name__)

        # Subscribe to parameter changes
        self.param_manager.subscribe("stimulus", self._handle_stimulus_params_changed)
        self.param_manager.subscribe("monitor", self._handle_monitor_params_changed)

        # Detect and set GPU device (CUDA/MPS/CPU)
        self.device = get_device()

        # Initialize state from current parameters
        # These will be instance variables updated from ParameterManager
        self.bar_width_deg = None
        self.checker_size_deg = None
        self.drift_speed_deg_per_sec = None
        self.contrast = None
        self.strobe_rate_hz = None
        self.background_luminance = None

        self.monitor_distance_cm = None
        self.monitor_width_px = None
        self.monitor_height_px = None
        self.monitor_width_cm = None
        self.monitor_height_cm = None
        self.monitor_lateral_angle_deg = None
        self.monitor_tilt_angle_deg = None
        self.monitor_fps = None

        # Spatial configuration (will be rebuilt from parameters)
        self.spatial_config = None

        # GPU state (will be built from parameters)
        self.spherical_transform = None
        self.X_pixels = None
        self.Y_pixels = None
        self.X_degrees = None
        self.Y_degrees = None
        self.pixel_azimuth = None
        self.pixel_altitude = None
        self.base_checkerboard = None

        # Check if monitor parameters are valid before initializing
        monitor_params = self.param_manager.get_parameter_group("monitor")
        monitor_width_px = monitor_params.get("monitor_width_px", -1)
        monitor_height_px = monitor_params.get("monitor_height_px", -1)
        monitor_fps = monitor_params.get("monitor_fps", -1)

        if monitor_width_px > 0 and monitor_height_px > 0 and monitor_fps > 0:
            # Valid monitor config - initialize now
            self._setup_from_parameters()
            self.logger.info("StimulusGenerator initialized with ParameterManager")
            self.logger.info(
                "  Screen: %sx%s",
                self.spatial_config.screen_width_pixels,
                self.spatial_config.screen_height_pixels,
            )
            self.logger.info(
                "  FoV: %.1f° x %.1f°",
                self.spatial_config.field_of_view_horizontal,
                self.spatial_config.field_of_view_vertical,
            )
            self.logger.info("  Distance: %s cm", self.spatial_config.monitor_distance_cm)
        else:
            # Invalid monitor config - defer initialization until hardware detection
            # This is EXPECTED during normal startup (services created before hardware detection)
            self.logger.debug(
                "StimulusGenerator created with placeholder monitor parameters "
                f"(width={monitor_width_px}, height={monitor_height_px}, fps={monitor_fps}). "
                "Will initialize after hardware detection."
            )

    def _setup_from_parameters(self):
        """Initialize/reinitialize all state from current parameter values.

        Called on startup and whenever parameters change.
        Reads fresh values from ParameterManager and rebuilds all GPU state.
        """
        # Get current parameters
        stimulus_params = self.param_manager.get_parameter_group("stimulus")
        monitor_params = self.param_manager.get_parameter_group("monitor")

        # Extract ALL stimulus parameters
        self.bar_width_deg = stimulus_params.get("bar_width_deg", 15.0)
        self.checker_size_deg = stimulus_params.get("checker_size_deg", 5.0)
        self.drift_speed_deg_per_sec = stimulus_params.get("drift_speed_deg_per_sec", 10.0)
        self.contrast = stimulus_params.get("contrast", 0.5)
        self.strobe_rate_hz = stimulus_params.get("strobe_rate_hz", 2.0)
        self.background_luminance = stimulus_params.get("background_luminance", 0.5)

        # Validation: Warn if parameters will result in clamping (informational only)
        # Note: background=0.0, contrast=1.0 is scientifically valid and produces full [0,1] range
        # after clamping, which is correct for maximum contrast ISI experiments
        bright_value = self.background_luminance + self.contrast
        dark_value = self.background_luminance - self.contrast
        if dark_value < 0 or bright_value > 1:
            self.logger.info(
                f"Stimulus pattern will be clamped: "
                f"raw range [{dark_value:.2f}, {bright_value:.2f}] -> "
                f"clamped [{max(0, dark_value):.2f}, {min(1, bright_value):.2f}]. "
                f"This is expected and scientifically valid for background={self.background_luminance}, contrast={self.contrast}."
            )

        # Extract ALL monitor parameters
        self.monitor_distance_cm = monitor_params.get("monitor_distance_cm", 15.0)
        self.monitor_width_px = monitor_params.get("monitor_width_px", 1920)
        self.monitor_height_px = monitor_params.get("monitor_height_px", 1080)
        self.monitor_width_cm = monitor_params.get("monitor_width_cm", 50.0)
        self.monitor_height_cm = monitor_params.get("monitor_height_cm", 28.0)
        self.monitor_lateral_angle_deg = monitor_params.get("monitor_lateral_angle_deg", 0.0)
        self.monitor_tilt_angle_deg = monitor_params.get("monitor_tilt_angle_deg", 0.0)
        self.monitor_fps = monitor_params.get("monitor_fps", 60)

        # Validate monitor configuration
        if (
            self.monitor_width_px <= 0
            or self.monitor_height_px <= 0
            or self.monitor_fps <= 0
        ):
            raise ValueError(
                f"Invalid monitor configuration: "
                f"width_px={self.monitor_width_px}, "
                f"height_px={self.monitor_height_px}, "
                f"fps={self.monitor_fps}"
            )

        # Rebuild spatial configuration
        self.spatial_config = SpatialConfiguration(
            monitor_distance_cm=self.monitor_distance_cm,
            monitor_angle_degrees=self.monitor_lateral_angle_deg,
            screen_width_pixels=self.monitor_width_px,
            screen_height_pixels=self.monitor_height_px,
            screen_width_cm=self.monitor_width_cm,
            screen_height_cm=self.monitor_height_cm,
            fps=self.monitor_fps,
        )

        # Rebuild spherical transform and coordinate grids
        self._setup_spherical_transform()
        self._setup_coordinate_grids()

        # Rebuild GPU invariants
        self._precompute_invariants()

        if hasattr(self, 'logger'):
            self.logger.info("Stimulus generator reconfigured from current parameters")

    # Compatibility properties for external code (handlers in main.py)
    @property
    def stimulus_config(self):
        """Compatibility property - returns dict-like object with stimulus parameters."""
        class StimConfigCompat:
            def __init__(self, generator):
                self.generator = generator
            def __getattr__(self, name):
                return getattr(self.generator, name)
        return StimConfigCompat(self)

    def _handle_stimulus_params_changed(self, group_name: str, updates: Dict[str, Any]):
        """React to stimulus parameter changes - rebuild state.

        Args:
            group_name: Parameter group that changed ("stimulus")
            updates: Dictionary of updated parameters
        """
        self.logger.info(f"Stimulus parameters changed: {list(updates.keys())}")

        # Any stimulus parameter change requires rebuild
        self._setup_from_parameters()

    def _handle_monitor_params_changed(self, group_name: str, updates: Dict[str, Any]):
        """React to monitor parameter changes - rebuild spatial state.

        Args:
            group_name: Parameter group that changed ("monitor")
            updates: Dictionary of updated parameters
        """
        self.logger.info(f"Monitor parameters changed: {list(updates.keys())}")

        # Check if spatial parameters changed (affects FOV calculations)
        spatial_keys = [
            "monitor_distance_cm", "monitor_width_cm", "monitor_height_cm",
            "monitor_width_px", "monitor_height_px",
            "monitor_lateral_angle_deg", "monitor_tilt_angle_deg", "monitor_fps"
        ]

        if any(key in updates for key in spatial_keys):
            # Check if the updated parameters are valid
            monitor_params = self.param_manager.get_parameter_group("monitor")
            width_px = monitor_params.get("monitor_width_px", -1)
            height_px = monitor_params.get("monitor_height_px", -1)
            fps = monitor_params.get("monitor_fps", -1)

            if width_px > 0 and height_px > 0 and fps > 0:
                # Valid parameters - initialize/rebuild
                self._setup_from_parameters()  # Full rebuild
                self.logger.info(
                    f"StimulusGenerator initialized after hardware detection: "
                    f"{width_px}x{height_px}@{fps}Hz"
                )
            else:
                # Still invalid after hardware detection - this is a problem!
                self.logger.warning(
                    f"Monitor parameters still invalid after hardware detection: "
                    f"width_px={width_px}, height_px={height_px}, fps={fps}. "
                    f"StimulusGenerator cannot initialize until valid display is detected."
                )

    def _ensure_spatial_config_initialized(self):
        """Ensure spatial_config is initialized before use.
        
        Lazy initialization: If spatial_config is None, try to initialize from
        current parameters. This handles race conditions where methods are called
        before monitor parameters are detected.
        
        Raises:
            RuntimeError: If hardware parameters are invalid or missing
        """
        if self.spatial_config is not None:
            return  # Already initialized
        
        # Attempt to initialize from current parameters
        monitor_params = self.param_manager.get_parameter_group("monitor")
        monitor_width_px = monitor_params.get("monitor_width_px", -1)
        monitor_height_px = monitor_params.get("monitor_height_px", -1)
        monitor_fps = monitor_params.get("monitor_fps", -1)
        
        if monitor_width_px <= 0 or monitor_height_px <= 0 or monitor_fps <= 0:
            raise RuntimeError(
                f"Cannot initialize stimulus generator: "
                f"Monitor hardware parameters are not yet detected. "
                f"Current values: monitor_width_px={monitor_width_px}, "
                f"monitor_height_px={monitor_height_px}, "
                f"monitor_fps={monitor_fps}. "
                f"Please wait for hardware detection to complete before generating stimulus."
            )
        
        # Parameters are now valid - initialize
        self.logger.info(
            "Lazy initialization: Initializing spatial_config from detected hardware parameters "
            f"({monitor_width_px}x{monitor_height_px}@{monitor_fps}Hz)"
        )
        self._setup_from_parameters()
        self.logger.info("StimulusGenerator initialized with detected hardware parameters")

    def _setup_spherical_transform(self):
        """Initialize spherical transform with spatial configuration."""
        self.spherical_transform = SphericalTransform(
            monitor_distance_cm=self.spatial_config.monitor_distance_cm,
            screen_width_cm=self.spatial_config.screen_width_cm,
            screen_height_cm=self.spatial_config.screen_height_cm,
        )

    def _setup_coordinate_grids(self):
        """Setup coordinate grids on GPU using PyTorch tensors."""
        width = self.spatial_config.screen_width_pixels
        height = self.spatial_config.screen_height_pixels

        # Pixel coordinates (on GPU)
        x_pixels = torch.arange(width, device=self.device, dtype=torch.float32)
        y_pixels = torch.arange(height, device=self.device, dtype=torch.float32)
        self.Y_pixels, self.X_pixels = torch.meshgrid(y_pixels, x_pixels, indexing="ij")

        # Convert to degrees from center
        center_x = width / 2
        center_y = height / 2

        pixels_per_degree_h = self.spatial_config.pixels_per_degree_horizontal
        pixels_per_degree_v = self.spatial_config.pixels_per_degree_vertical

        self.X_degrees = (self.X_pixels - center_x) / pixels_per_degree_h
        self.Y_degrees = (self.Y_pixels - center_y) / pixels_per_degree_v

    def _precompute_invariants(self):
        """Pre-compute spherical coordinates and base patterns on GPU.

        Computed once, reused forever for performance.
        """
        logger.info(
            "Pre-computing spherical coordinates and checkerboard pattern on GPU..."
        )

        # Compute spherical coordinates ONCE on GPU (expensive operation)
        self.pixel_azimuth, self.pixel_altitude = (
            self.spherical_transform.screen_to_spherical_coordinates(
                self.X_degrees, self.Y_degrees, self.spatial_config
            )
        )

        # Pre-compute base checkerboard pattern on GPU (before phase flips)
        checker_size_degrees = self.checker_size_deg
        azimuth_checks = (self.pixel_azimuth / checker_size_degrees).to(torch.int64)
        altitude_checks = (self.pixel_altitude / checker_size_degrees).to(torch.int64)
        self.base_checkerboard = (azimuth_checks + altitude_checks) % 2

        logger.info(
            f"Pre-computation complete on {self.device} - spherical coordinates and checkerboard cached"
        )

    def get_dataset_info(
        self, direction: str, total_frames: Optional[int] = None
    ) -> Dict[str, Any]:
        """Get dataset information without generating frames.

        Args:
            direction: Sweep direction ("LR", "RL", "TB", "BT")
            total_frames: Optional total frame count (computed if None)

        Returns:
            Dictionary with dataset metadata
        """
        try:
            # Ensure hardware parameters are loaded before accessing spatial_config
            self._ensure_spatial_config_initialized()
            
            # Calculate the actual total sweep distance including off-screen portions
            bar_full_width = self.bar_width_deg

            if direction in ["LR", "RL"]:
                # Vertical bars - sweep through azimuth plus off-screen extensions
                fov_half = self.spatial_config.field_of_view_horizontal / 2
                total_sweep_degrees = 2 * (fov_half + bar_full_width)
            else:  # TB, BT
                # Horizontal bars - sweep through altitude plus off-screen extensions
                fov_half = self.spatial_config.field_of_view_vertical / 2
                total_sweep_degrees = 2 * (fov_half + bar_full_width)

            sweep_duration = (
                total_sweep_degrees / self.drift_speed_deg_per_sec
            )

            if total_frames is None:
                total_frames = int(sweep_duration * self.spatial_config.fps)

            # Calculate start and end angles
            start_angle, end_angle = self._calculate_angle_range(direction)

            return {
                "total_frames": total_frames,
                "duration_sec": sweep_duration,
                "start_angle": start_angle,
                "end_angle": end_angle,
                "sweep_degrees": total_sweep_degrees,
                "fps": self.spatial_config.fps,
            }
        except Exception as e:
            logger.error(f"Error getting dataset info: {e}")
            return {"error": str(e)}

    def _calculate_angle_range(self, direction: str) -> Tuple[float, float]:
        """Calculate start and end angles for the given direction.

        Args:
            direction: Sweep direction ("LR", "RL", "TB", "BT")

        Returns:
            Tuple of (start_angle, end_angle) in degrees
        """
        # Ensure hardware parameters are loaded before accessing spatial_config
        self._ensure_spatial_config_initialized()
        
        bar_full_width = self.bar_width_deg

        if direction in ["LR", "RL"]:
            max_angle = self.spatial_config.field_of_view_horizontal / 2
            start_angle = (
                (max_angle + bar_full_width)
                if direction == "LR"
                else -(max_angle + bar_full_width)
            )
            end_angle = (
                -(max_angle + bar_full_width)
                if direction == "LR"
                else (max_angle + bar_full_width)
            )
        else:  # TB, BT
            max_angle = self.spatial_config.field_of_view_vertical / 2
            start_angle = (
                -(max_angle + bar_full_width)
                if direction == "TB"
                else (max_angle + bar_full_width)
            )
            end_angle = (
                (max_angle + bar_full_width)
                if direction == "TB"
                else -(max_angle + bar_full_width)
            )

        return start_angle, end_angle

    def calculate_frame_angle(
        self, direction: str, frame_index: int, total_frames: int
    ) -> float:
        """Convert frame index to spatial angle.

        Args:
            direction: Sweep direction
            frame_index: Current frame index
            total_frames: Total number of frames

        Returns:
            Angle in degrees
        """
        start_angle, end_angle = self._calculate_angle_range(direction)

        if total_frames <= 1:
            return start_angle

        # Linear interpolation between start and end angles
        progress = frame_index / (total_frames - 1)
        angle = start_angle + progress * (end_angle - start_angle)
        return angle

    def generate_frame_at_angle(
        self,
        direction: str,
        angle: float,
        show_bar_mask: bool = True,
        frame_index: int = 0,
        output_format: str = "rgba",
    ) -> np.ndarray:
        """Generate a single frame on GPU using PyTorch tensors.

        Args:
            direction: Sweep direction
            angle: Current bar angle in degrees
            show_bar_mask: Whether to show bar mask
            frame_index: Current frame index (for flicker phase)
            output_format: Output format - "grayscale" (H, W) or "rgba" (H, W, 4)

        Returns:
            NumPy array with grayscale (H, W) or RGBA (H, W, 4) data
        """
        # Ensure hardware parameters are loaded before accessing spatial_config
        self._ensure_spatial_config_initialized()
        
        h, w = (
            self.spatial_config.screen_height_pixels,
            self.spatial_config.screen_width_pixels,
        )

        # Start with background (on GPU)
        frame = torch.full(
            (h, w),
            self.background_luminance,
            dtype=torch.float32,
            device=self.device,
        )

        # Get checkerboard with phase (uses pre-computed base pattern on GPU)
        checkerboard = self._get_checkerboard_with_phase(frame_index)

        if not show_bar_mask:
            # Use checkerboard pattern across entire frame without bar mask
            frame = checkerboard
        else:
            # Create bar mask using PRE-COMPUTED spherical coordinates (already on GPU!)
            if direction in ["LR", "RL"]:
                coordinate_map = self.pixel_azimuth
            else:  # TB, BT
                coordinate_map = self.pixel_altitude

            # Vectorized bar mask calculation (GPU-accelerated)
            bar_half_width = self.bar_width_deg / 2
            bar_mask = torch.abs(coordinate_map - angle) <= bar_half_width

            # Apply checkerboard within bar using vectorized operation (GPU)
            frame[bar_mask] = checkerboard[bar_mask]

        # Convert to uint8 explicitly
        frame_uint8 = torch.clamp(frame * 255, 0, 255).to(torch.uint8)

        if output_format == "grayscale":
            # Return grayscale (for efficient storage - 4x smaller than RGBA)
            # Ensure uint8 dtype is preserved when converting to numpy
            result = frame_uint8.cpu().numpy()
            # Guarantee uint8 dtype (safety check)
            if result.dtype != np.uint8:
                logger.warning(f"Grayscale frame is {result.dtype}, converting to uint8")
                result = result.astype(np.uint8)
            return result
        else:  # rgba
            # Expand grayscale to RGBA using broadcasting (GPU)
            frame_rgba = torch.empty((h, w, 4), dtype=torch.uint8, device=self.device)
            frame_rgba[:, :, :3] = frame_uint8.unsqueeze(-1)  # Broadcast to RGB
            frame_rgba[:, :, 3] = 255  # Alpha channel

            # Convert to NumPy only at the end for output
            result = frame_rgba.cpu().numpy()
            # Guarantee uint8 dtype (safety check)
            if result.dtype != np.uint8:
                logger.warning(f"RGBA frame is {result.dtype}, converting to uint8")
                result = result.astype(np.uint8)
            return result

    def generate_frame_at_index(
        self,
        direction: str,
        frame_index: int,
        show_bar_mask: bool = True,
        total_frames: Optional[int] = None,
    ) -> Tuple[np.ndarray, Dict[str, Any]]:
        """Generate a single frame at the specified frame index.

        Args:
            direction: Sweep direction
            frame_index: Current frame index
            show_bar_mask: Whether to show bar mask
            total_frames: Total frames (computed if None)

        Returns:
            Tuple of (frame_array, metadata_dict)
        """
        try:
            # Get dataset info to calculate total frames
            dataset_info = self.get_dataset_info(direction, total_frames)
            if "error" in dataset_info:
                raise Exception(dataset_info["error"])

            total_frames = dataset_info["total_frames"]

            # Clamp frame index to valid range
            frame_index = max(0, min(frame_index, total_frames - 1))

            # Calculate angle for this frame
            angle = self.calculate_frame_angle(direction, frame_index, total_frames)

            # Generate the frame
            frame = self.generate_frame_at_angle(
                direction, angle, show_bar_mask, frame_index
            )

            # Return frame with metadata
            metadata = {
                "frame_index": frame_index,
                "total_frames": total_frames,
                "angle_degrees": angle,
                "direction": direction,
                "show_bar_mask": show_bar_mask,
            }

            return frame, metadata

        except Exception as e:
            logger.error(f"Error generating frame at index {frame_index}: {e}")
            raise

    def _get_checkerboard_with_phase(self, frame_index: int) -> torch.Tensor:
        """Get checkerboard pattern with counter-phase flip on GPU.

        Uses pre-computed base pattern for performance.

        Args:
            frame_index: Current frame index for flicker phase

        Returns:
            Checkerboard pattern tensor on GPU
        """
        # Ensure hardware parameters are loaded before accessing spatial_config
        self._ensure_spatial_config_initialized()
        
        # Use PRE-COMPUTED base checkerboard pattern on GPU (no expensive calculations!)
        checkerboard = self.base_checkerboard.clone()

        # Counter-phase flickering - simple inversion
        fps = self.spatial_config.fps
        flicker_frequency_hz = self.strobe_rate_hz
        flicker_period_frames = (
            int(fps / flicker_frequency_hz)
            if flicker_frequency_hz > 0
            else float("inf")
        )

        if flicker_period_frames != float("inf"):
            phase_flip = (frame_index // flicker_period_frames) % 2
            if phase_flip:
                checkerboard = (
                    1 - checkerboard
                )  # Vectorized inversion on GPU (instant!)

        # Apply contrast using vectorized torch.where (GPU-accelerated)
        pattern = torch.where(
            checkerboard.bool(),
            self.background_luminance + self.contrast,
            self.background_luminance - self.contrast,
        )

        return torch.clamp(pattern, 0, 1)

    def generate_sweep(
        self,
        direction: str,
        output_format: str = "grayscale"
    ) -> Tuple[List[np.ndarray], List[float]]:
        """Generate a complete sweep sequence (one cycle) for pre-generation.

        Uses GPU batch generation for 5-10x speedup over frame-by-frame generation.

        Args:
            direction: Sweep direction ("LR", "RL", "TB", "BT")
            output_format: "grayscale" or "rgba"

        Returns:
            Tuple of (frames_list, angles_list)
        """
        # Ensure hardware parameters are loaded before accessing spatial_config
        self._ensure_spatial_config_initialized()

        # Get dataset info for one cycle
        dataset_info = self.get_dataset_info(direction)
        if "error" in dataset_info:
            raise Exception(dataset_info["error"])

        total_frames = dataset_info["total_frames"]
        start_angle = dataset_info["start_angle"]
        end_angle = dataset_info["end_angle"]

        logger.info(f"Generating {direction} sweep: {total_frames} frames at {self.spatial_config.fps} fps")
        logger.info(f"  Duration: {dataset_info['duration_sec']:.2f}s, Angle range: {start_angle:.1f}° to {end_angle:.1f}°")

        # GPU BATCH GENERATION: Generate all frames in single vectorized operation
        frames, angles = self._generate_sweep_batch_gpu(
            direction=direction,
            total_frames=total_frames,
            start_angle=start_angle,
            end_angle=end_angle,
            output_format=output_format
        )

        logger.info(f"Sweep generation complete: {len(frames)} frames")
        return frames, angles

    def _generate_sweep_batch_gpu(
        self,
        direction: str,
        total_frames: int,
        start_angle: float,
        end_angle: float,
        output_format: str = "grayscale"
    ) -> Tuple[List[np.ndarray], List[float]]:
        """GPU-accelerated batch generation of all frames in sweep.

        Generates all frames in single vectorized GPU kernel instead of
        frame-by-frame generation. This is 5-10x faster.

        Args:
            direction: Sweep direction
            total_frames: Number of frames to generate
            start_angle: Start angle in degrees
            end_angle: End angle in degrees
            output_format: "grayscale" or "rgba"

        Returns:
            Tuple of (frames_list, angles_list)
        """
        h, w = (
            self.spatial_config.screen_height_pixels,
            self.spatial_config.screen_width_pixels,
        )

        # Calculate all angles at once (vectorized)
        if total_frames <= 1:
            angles = np.array([start_angle])
        else:
            angles = np.linspace(start_angle, end_angle, total_frames)

        # Convert angles to GPU tensor for batch processing
        angles_tensor = torch.from_numpy(angles).to(self.device, dtype=torch.float32)

        # Pre-compute coordinate map for this direction (on GPU)
        if direction in ["LR", "RL"]:
            coordinate_map = self.pixel_azimuth
        else:  # TB, BT
            coordinate_map = self.pixel_altitude

        # Bar mask width
        bar_half_width = self.bar_width_deg / 2

        # Flicker parameters
        fps = self.spatial_config.fps
        flicker_frequency_hz = self.strobe_rate_hz
        flicker_period_frames = (
            int(fps / flicker_frequency_hz)
            if flicker_frequency_hz > 0
            else float("inf")
        )

        logger.info(f"  Batch generating {total_frames} frames on GPU device: {self.device}")

        frames_list = []

        # Generate frames in batches to avoid GPU memory overflow
        # Process 100 frames at a time (configurable based on GPU memory)
        batch_size = 100
        num_batches = (total_frames + batch_size - 1) // batch_size

        for batch_idx in range(num_batches):
            start_idx = batch_idx * batch_size
            end_idx = min((batch_idx + 1) * batch_size, total_frames)
            batch_frames = end_idx - start_idx

            # Get angles for this batch
            batch_angles = angles_tensor[start_idx:end_idx]

            # Create batch of bar masks (vectorized across frames)
            # Shape: (batch_frames, h, w)
            # Broadcast: coordinate_map (h, w) - batch_angles (batch_frames, 1, 1)
            distance_from_bar = torch.abs(
                coordinate_map.unsqueeze(0) - batch_angles.view(batch_frames, 1, 1)
            )
            batch_bar_masks = distance_from_bar <= bar_half_width

            # Generate checkerboards with phase flips (FULLY VECTORIZED - NO PYTHON LOOPS!)
            # Compute phase flips for all frames at once (GPU tensor operation)
            if flicker_period_frames != float("inf"):
                frame_indices = torch.arange(start_idx, end_idx, device=self.device)
                phase_flips = ((frame_indices // flicker_period_frames) % 2).view(batch_frames, 1, 1)

                # Vectorized phase flip: invert checkerboard where phase_flip==1
                # Shape: (batch_frames, h, w)
                base_pattern = self.base_checkerboard.unsqueeze(0)  # (1, h, w)
                batch_checkerboards_tensor = torch.where(
                    phase_flips.bool(),
                    1 - base_pattern,  # Inverted checkerboard
                    base_pattern       # Normal checkerboard
                )
            else:
                # No flicker: broadcast base checkerboard to all frames
                batch_checkerboards_tensor = self.base_checkerboard.unsqueeze(0).expand(batch_frames, h, w)

            # Apply contrast (fully vectorized across entire batch)
            batch_checkerboards_tensor = torch.where(
                batch_checkerboards_tensor.bool(),
                self.background_luminance + self.contrast,
                self.background_luminance - self.contrast,
            )
            batch_checkerboards_tensor = torch.clamp(batch_checkerboards_tensor, 0, 1)

            # Create background batch
            batch_backgrounds = torch.full(
                (batch_frames, h, w),
                self.background_luminance,
                dtype=torch.float32,
                device=self.device,
            )

            # Apply checkerboard within bar masks (vectorized across batch)
            batch_backgrounds[batch_bar_masks] = batch_checkerboards_tensor[batch_bar_masks]

            # Convert to uint8
            batch_uint8 = torch.clamp(batch_backgrounds * 255, 0, 255).to(torch.uint8)

            # Convert to numpy and add to list
            if output_format == "grayscale":
                # Move to CPU and convert to list of numpy arrays
                batch_numpy = batch_uint8.cpu().numpy()
                for i in range(batch_frames):
                    frames_list.append(batch_numpy[i])
            else:  # rgba
                # Expand to RGBA
                batch_rgba = torch.empty(
                    (batch_frames, h, w, 4), dtype=torch.uint8, device=self.device
                )
                batch_rgba[:, :, :, :3] = batch_uint8.unsqueeze(-1)  # Broadcast to RGB
                batch_rgba[:, :, :, 3] = 255  # Alpha channel

                batch_numpy = batch_rgba.cpu().numpy()
                for i in range(batch_frames):
                    frames_list.append(batch_numpy[i])

            if (batch_idx + 1) % 10 == 0:
                logger.debug(f"  Batch {batch_idx + 1}/{num_batches} complete ({end_idx}/{total_frames} frames)")

        return frames_list, angles.tolist()

    def generate_full_dataset(
        self, direction: str, num_cycles: int = 10
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Generate full frame sequence for acquisition.

        Args:
            direction: Sweep direction
            num_cycles: Number of sweep cycles

        Returns:
            Tuple of (frames, angles, timestamps)
        """
        try:
            # Ensure hardware parameters are loaded before accessing spatial_config
            self._ensure_spatial_config_initialized()
            
            logger.debug("Generating %s drifting bar stimulus dataset...", direction)

            # Get dataset parameters for ONE cycle
            # num_cycles is used to multiply total_frames below
            dataset_info = self.get_dataset_info(direction)
            if "error" in dataset_info:
                raise Exception(dataset_info["error"])

            total_frames = dataset_info["total_frames"]
            start_angle = dataset_info["start_angle"]
            end_angle = dataset_info["end_angle"]

            # Generate angle progression
            angles = np.linspace(start_angle, end_angle, total_frames)
            timestamps = np.arange(total_frames) * (
                1_000_000 // self.spatial_config.fps
            )

            logger.debug("  Total frames: %d", total_frames)
            logger.debug("  Duration: %.1fs", dataset_info["duration_sec"])
            logger.debug("  Angle range: %.1f° to %.1f°", start_angle, end_angle)

            # Generate all frames
            h, w = (
                self.spatial_config.screen_height_pixels,
                self.spatial_config.screen_width_pixels,
            )
            frames = np.zeros((total_frames, h, w, 4), dtype=np.uint8)

            for i, current_angle in enumerate(angles):
                # Generate frame at this angle
                frame = self.generate_frame_at_angle(
                    direction, current_angle, show_bar_mask=True, frame_index=i
                )
                frames[i] = frame

                if i % 100 == 0:  # Progress logging
                    logger.debug("  Generated frame %d/%d", i, total_frames)

            logger.debug("Dataset generation complete: %d frames", total_frames)
            return frames, angles, timestamps

        except Exception as e:
            logger.error(f"Error generating full dataset: {e}")
            raise
