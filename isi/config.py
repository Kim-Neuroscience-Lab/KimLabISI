"""
Configuration management for ISI system.

All parameters in one place with type safety and validation.

Naming conventions:
- All time values use suffix _sec (seconds)
- All spatial values use suffix _deg (degrees) or _cm (centimeters) or _px (pixels)
- All frequency values use suffix _hz (hertz)
- No redundant prefixes within each config class
- Snake_case for all parameter names
- Units always explicit in parameter name
"""

from dataclasses import dataclass, field, asdict
from typing import Optional
import json
from pathlib import Path


@dataclass
class DisplayConfig:
    """Display and monitor parameters

    Physical setup parameters for the stimulus presentation display.
    """
    # Hardware selection (user must select)
    index: Optional[int] = None

    # Physical dimensions (user must measure)
    distance_cm: float = 10.0  # Typical for mouse retinotopy
    width_cm: Optional[float] = None
    height_cm: Optional[float] = None

    # Orientation (degrees from perpendicular)
    # IMPORTANT: For retinotopic mapping with equator centered on screen, these should be 0.0
    # Non-zero values represent physical monitor tilt/rotation from the standard setup.
    angle_horizontal_deg: float = 0.0  # Rotation around vertical axis (toward nose)
    angle_vertical_deg: float = 0.0    # Tilt around horizontal axis (up/down)

    # Rendering scale factor (for stimulus generation)
    scale_factor: float = 1.0  # 1.0 = native resolution, 0.5 = half resolution, etc.

    # VSync frame rate control
    # Controls OpenGL swap interval to run at a fraction of native refresh rate
    # 1 = native rate (e.g., 120 FPS on 120 Hz), 2 = half rate (60 FPS), 3 = third (40 FPS), 4 = quarter (30 FPS)
    # Lower rates provide more computational headroom and guaranteed frame timing
    # IMPORTANT: Changing this requires application restart
    target_fps_divisor: int = 1

    # Runtime measurements (not user-configurable)
    fps_measured: Optional[float] = None


@dataclass
class StimulusConfig:
    """Stimulus generation parameters

    Parameters for generating checkerboard bar sweeps.
    """
    # Bar geometry
    bar_width_deg: float = 20.0

    # Checkerboard pattern
    checker_size_deg: float = 25.0
    luminance_min: float = 0.0  # Black
    luminance_max: float = 1.0  # White

    # Background (always black for retinotopy)
    background_luminance: float = 0.0

    # Motion parameters
    drift_speed_deg_per_sec: float = 9.0

    # Temporal modulation
    strobe_frequency_hz: float = 6.0  # Counterphase flicker

    # Timing (converted to frames at runtime)
    baseline_duration_sec: float = 5.0
    interval_duration_sec: float = 5.0  # Between sweeps

    # Derived properties (computed at runtime)
    def step_size_deg(self, fps: float) -> float:
        """Calculate step size from drift speed and FPS"""
        return self.drift_speed_deg_per_sec / fps

    def baseline_frames(self, fps: float) -> int:
        """Calculate baseline frames from duration and FPS"""
        return int(self.baseline_duration_sec * fps)

    def interval_frames(self, fps: float) -> int:
        """Calculate interval frames from duration and FPS"""
        return int(self.interval_duration_sec * fps)

    def sweep_duration_sec(self, frames: int, fps: float) -> float:
        """Calculate sweep duration from frame count"""
        return frames / fps


@dataclass
class CameraConfig:
    """Camera parameters

    Hardware and acquisition settings for the imaging camera.
    """
    # Hardware selection (user must select)
    index: Optional[int] = None

    # Resolution (auto-detected on connect)
    width_px: Optional[int] = None
    height_px: Optional[int] = None

    # Exposure settings (optional, camera-specific)
    exposure_us: Optional[float] = None  # Microseconds
    gain: Optional[float] = None         # Camera-dependent units

    # Timing mode
    use_hardware_timestamps: bool = True


@dataclass
class AcquisitionConfig:
    """Acquisition sequence parameters

    Parameters for running a complete acquisition session.
    """
    # Sequence structure
    num_cycles: int = 10
    directions: list[str] = field(default_factory=lambda: ["LR", "RL", "TB", "BT"])

    # Session metadata
    name: str = "session"
    save_directory: Path = field(default_factory=lambda: Path("./data"))


@dataclass
class AnalysisConfig:
    """Analysis pipeline parameters

    Parameters for processing acquired data.
    """
    coherence_threshold: float = 0.3
    smoothing_sigma: float = 3.0
    vfs_threshold_multiplier: float = 1.5  # Visual field sign statistical threshold


@dataclass
class ISIConfig:
    """
    Complete system configuration.

    All parameters for display, stimulus, camera, acquisition, and analysis.
    Can be saved/loaded from JSON.
    """
    display: DisplayConfig = field(default_factory=DisplayConfig)
    stimulus: StimulusConfig = field(default_factory=StimulusConfig)
    camera: CameraConfig = field(default_factory=CameraConfig)
    acquisition: AcquisitionConfig = field(default_factory=AcquisitionConfig)
    analysis: AnalysisConfig = field(default_factory=AnalysisConfig)

    def save(self, path: Path):
        """Save configuration to JSON file"""
        with open(path, 'w') as f:
            json.dump(asdict(self), f, indent=2, default=str)

    @classmethod
    def load(cls, path: Path) -> 'ISIConfig':
        """Load configuration from JSON file"""
        with open(path, 'r') as f:
            data = json.load(f)

        # Convert save_directory string back to Path
        acq_data = data.get('acquisition', {})
        if 'save_directory' in acq_data:
            acq_data['save_directory'] = Path(acq_data['save_directory'])

        return cls(
            display=DisplayConfig(**data.get('display', {})),
            stimulus=StimulusConfig(**data.get('stimulus', {})),
            camera=CameraConfig(**data.get('camera', {})),
            acquisition=AcquisitionConfig(**acq_data),
            analysis=AnalysisConfig(**data.get('analysis', {})),
        )

    def validate(self) -> list[str]:
        """
        Validate configuration parameters.

        Returns:
            List of error messages (empty if valid)
        """
        errors = []

        # Display validation
        if self.display.distance_cm <= 0:
            errors.append("Display distance must be positive")

        if self.display.fps_measured is None:
            errors.append("Display FPS must be measured before acquisition")

        if self.display.width_cm is None or self.display.height_cm is None:
            errors.append("Display physical dimensions must be set")

        # Stimulus validation
        if not (0 <= self.stimulus.background_luminance <= 1):
            errors.append("Background luminance must be in [0, 1]")

        if self.stimulus.bar_width_deg <= 0:
            errors.append("Bar width must be positive")

        if self.stimulus.drift_speed_deg_per_sec <= 0:
            errors.append("Drift speed must be positive")

        # Camera validation
        if not self.camera.use_hardware_timestamps:
            errors.append("WARNING: Hardware timestamps disabled - not recommended")

        if self.camera.index is None:
            errors.append("Camera must be selected")

        # Acquisition validation
        if self.acquisition.num_cycles < 1:
            errors.append("Number of cycles must be at least 1")

        if not self.acquisition.directions:
            errors.append("At least one direction must be selected")

        return errors
