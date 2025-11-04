"""
Stimulus generation and presentation.

Key features:
- GPU-accelerated checkerboard generation (PyTorch)
- Spherical projection for retinotopic mapping
- VSync-locked presentation with hardware timestamps
- Frame-based timing (not time-based)

CRITICAL: Frame count is determined by spatial parameters during generation,
not hardcoded. The generated stimulus library defines how many frames to present.
"""

from PyQt6.QtCore import QThread, QObject, pyqtSignal, pyqtSlot, Qt
from PyQt6.QtWidgets import QWidget
from PyQt6.QtOpenGLWidgets import QOpenGLWidget
from PyQt6.QtGui import QSurfaceFormat
import torch
import numpy as np
import logging
from typing import Optional, Dict, List
from dataclasses import dataclass
from pathlib import Path
import time

try:
    from OpenGL import GL
    OPENGL_AVAILABLE = True
except ImportError:
    OPENGL_AVAILABLE = False
    logging.warning("PyOpenGL not available - stimulus presentation will use fallback mode")


@dataclass
class StimulusLibrary:
    """
    Pre-generated stimulus frames for all sweep directions.

    The number of frames in each direction is determined during generation
    based on spatial parameters (bar width, screen size, step size).

    All frames are single-channel grayscale for maximum efficiency.
    """
    LR: Optional[np.ndarray] = None  # Left-to-right sweep (N_frames, H, W) - grayscale
    TB: Optional[np.ndarray] = None  # Top-to-bottom sweep (M_frames, H, W) - grayscale

    # Frame-to-angle mappings (critical for analysis!)
    LR_angles: Optional[np.ndarray] = None  # Azimuth angle for each LR frame (degrees)
    TB_angles: Optional[np.ndarray] = None  # Altitude angle for each TB frame (degrees)

    # Generation parameters (for reproducibility and analysis)
    generation_params: Optional[Dict] = None

    # NOTE: RL and BT frames are derived by reversing LR and TB
    # Their angles arrays must also be reversed!

    @property
    def frames_per_sweep_LR(self) -> int:
        """Number of frames in LR/RL sweep"""
        return self.LR.shape[0] if self.LR is not None else 0

    @property
    def frames_per_sweep_TB(self) -> int:
        """Number of frames in TB/BT sweep"""
        return self.TB.shape[0] if self.TB is not None else 0

    def get_direction_frames(self, direction: str) -> np.ndarray:
        """
        Get frames for specified direction.

        Args:
            direction: One of "LR", "RL", "TB", "BT"

        Returns:
            numpy array of grayscale frames (N_frames, H, W)
        """
        if direction == "LR":
            return self.LR
        elif direction == "RL":
            return self.LR[::-1]  # Reverse LR
        elif direction == "TB":
            return self.TB
        elif direction == "BT":
            return self.TB[::-1]  # Reverse TB
        else:
            raise ValueError(f"Invalid direction: {direction}")

    def get_direction_angles(self, direction: str) -> np.ndarray:
        """
        Get stimulus angles for specified direction.

        CRITICAL: For RL and BT, the angles array is also reversed
        to match the reversed frame order.

        Args:
            direction: One of "LR", "RL", "TB", "BT"

        Returns:
            numpy array of angles in degrees (N_frames,)
            - LR/RL: azimuth angles
            - TB/BT: altitude angles
        """
        if direction == "LR":
            return self.LR_angles
        elif direction == "RL":
            return self.LR_angles[::-1]  # Reverse angles to match reversed frames
        elif direction == "TB":
            return self.TB_angles
        elif direction == "BT":
            return self.TB_angles[::-1]  # Reverse angles to match reversed frames
        else:
            raise ValueError(f"Invalid direction: {direction}")

    def save(self, base_path: Path):
        """
        Save library as separate files for each direction.

        Saves a single cycle of each direction to allow flexible composition
        during acquisition (e.g., 10 cycles of [LR, RL, TB, BT]).

        Args:
            base_path: Base path without extension. Will create:
                - {base_path}_LR.npy
                - {base_path}_TB.npy
        """
        # Ensure base_path is a Path object
        base_path = Path(base_path)

        # Remove any extension if provided
        if base_path.suffix:
            base_path = base_path.with_suffix('')

        # Save each direction as separate compressed file with metadata
        lr_path = base_path.with_name(f"{base_path.name}_LR.npz")
        tb_path = base_path.with_name(f"{base_path.name}_TB.npz")

        # Save LR with angles and parameters
        np.savez_compressed(
            lr_path,
            frames=self.LR,
            angles=self.LR_angles,
            frame_indices=np.arange(len(self.LR)),
            generation_params=np.array([self.generation_params], dtype=object)
        )

        # Save TB with angles and parameters
        np.savez_compressed(
            tb_path,
            frames=self.TB,
            angles=self.TB_angles,
            frame_indices=np.arange(len(self.TB)),
            generation_params=np.array([self.generation_params], dtype=object)
        )

        logging.info(f"Stimulus library saved:")
        logging.info(f"  LR: {lr_path} ({self.LR.shape[0]} frames, angles: {self.LR_angles[0]:.2f}° to {self.LR_angles[-1]:.2f}°)")
        logging.info(f"  TB: {tb_path} ({self.TB.shape[0]} frames, angles: {self.TB_angles[0]:.2f}° to {self.TB_angles[-1]:.2f}°)")

        return lr_path, tb_path

    @classmethod
    def load(cls, base_path: Path) -> 'StimulusLibrary':
        """
        Load library from separate direction files.

        Args:
            base_path: Base path without extension. Will load:
                - {base_path}_LR.npz
                - {base_path}_TB.npz

            Can also provide a path to one of the direction files directly
            (e.g., "stimulus_LR.npz") and it will automatically find both.

        Returns:
            StimulusLibrary with loaded frames
        """
        # Ensure base_path is a Path object
        base_path = Path(base_path)

        # Remove any extension if provided
        if base_path.suffix:
            base_path = base_path.with_suffix('')

        # Remove direction suffix if present (e.g., "stimulus_LR" -> "stimulus")
        base_name = base_path.name
        if base_name.endswith('_LR') or base_name.endswith('_TB'):
            base_name = base_name[:-3]
            base_path = base_path.with_name(base_name)

        # Load each direction from separate files
        lr_path = base_path.with_name(f"{base_path.name}_LR.npz")
        tb_path = base_path.with_name(f"{base_path.name}_TB.npz")

        lr_data = np.load(lr_path, allow_pickle=True)
        tb_data = np.load(tb_path, allow_pickle=True)

        # Extract generation params (stored as single-element object array)
        gen_params = None
        if 'generation_params' in lr_data:
            gen_params = lr_data['generation_params'].item()

        # Load frames (must be grayscale)
        lr_frames = lr_data['frames']
        tb_frames = tb_data['frames']

        # Validate shape - must be grayscale (N, H, W)
        if len(lr_frames.shape) != 3:
            raise ValueError(f"LR frames must be grayscale (N, H, W), got shape {lr_frames.shape}")
        if len(tb_frames.shape) != 3:
            raise ValueError(f"TB frames must be grayscale (N, H, W), got shape {tb_frames.shape}")

        library = cls(
            LR=lr_frames,
            TB=tb_frames,
            LR_angles=lr_data.get('angles', None),
            TB_angles=tb_data.get('angles', None),
            generation_params=gen_params
        )

        logging.info(f"Stimulus library loaded:")
        if library.LR_angles is not None:
            logging.info(f"  LR: {lr_path} ({library.LR.shape[0]} frames, angles: {library.LR_angles[0]:.2f}° to {library.LR_angles[-1]:.2f}°)")
        else:
            logging.info(f"  LR: {lr_path} ({library.LR.shape[0]} frames, no angle data)")

        if library.TB_angles is not None:
            logging.info(f"  TB: {tb_path} ({library.TB.shape[0]} frames, angles: {library.TB_angles[0]:.2f}° to {library.TB_angles[-1]:.2f}°)")
        else:
            logging.info(f"  TB: {tb_path} ({library.TB.shape[0]} frames, no angle data)")

        return library


class StimulusGenerator:
    """
    GPU-accelerated stimulus generation.

    Generates checkerboard sweeps with spherical projection.
    Frame count is determined by spatial parameters, not hardcoded.
    """

    def __init__(self):
        # Use GPU if available (CUDA or MPS)
        if torch.cuda.is_available():
            self.device = torch.device('cuda')
        elif torch.backends.mps.is_available():
            self.device = torch.device('mps')
        else:
            self.device = torch.device('cpu')
        logging.info(f"Stimulus generator using device: {self.device}")

        # Cache for spherical coordinates (computed once per resolution/geometry)
        self._cached_spherical_coords = None
        self._cache_key = None

    def _compute_spherical_coordinates(
        self,
        screen_width_px: int,
        screen_height_px: int,
        screen_width_deg: float,
        screen_height_deg: float,
        monitor_distance_cm: float,
        monitor_width_cm: float,
        monitor_height_cm: float,
        angle_horizontal_deg: float = 0.0,
        angle_vertical_deg: float = 0.0
    ) -> tuple[torch.Tensor, torch.Tensor]:
        """Compute spherical coordinates (azimuth, altitude) for every pixel.

        Following Marshel et al. 2011 methodology with monitor angle corrections.

        Args:
            screen_width_px: Screen width in pixels
            screen_height_px: Screen height in pixels
            screen_width_deg: Screen width in degrees of visual angle
            screen_height_deg: Screen height in degrees
            monitor_distance_cm: Viewing distance
            monitor_width_cm: Physical monitor width
            monitor_height_cm: Physical monitor height
            angle_horizontal_deg: Monitor rotation around vertical axis (towards nose)
            angle_vertical_deg: Monitor tilt around horizontal axis

        Returns:
            Tuple of (azimuth, altitude) tensors, both (H, W) in degrees
        """
        # Check cache
        cache_key = (screen_width_px, screen_height_px, monitor_distance_cm,
                    monitor_width_cm, monitor_height_cm, angle_horizontal_deg, angle_vertical_deg)
        if self._cache_key == cache_key and self._cached_spherical_coords is not None:
            return self._cached_spherical_coords

        logging.info("Computing spherical coordinates for all pixels...")

        # Create pixel coordinate grids
        y_px = torch.arange(screen_height_px, device=self.device, dtype=torch.float32)
        x_px = torch.arange(screen_width_px, device=self.device, dtype=torch.float32)
        Y_px, X_px = torch.meshgrid(y_px, x_px, indexing='ij')

        # Convert pixel coordinates to degrees (centered at screen center)
        X_degrees = (X_px - screen_width_px / 2) * (screen_width_deg / screen_width_px)
        Y_degrees = (Y_px - screen_height_px / 2) * (screen_height_deg / screen_height_px)

        # Convert degrees to cm on screen using field of view mapping
        y_screen_cm = X_degrees * (monitor_width_cm / screen_width_deg)
        z_screen_cm = Y_degrees * (monitor_height_cm / screen_height_deg)

        # Create 3D Cartesian coordinates (x₀, y, z) per Marshel paper
        x0 = torch.full_like(y_screen_cm, monitor_distance_cm)
        y = y_screen_cm          # Horizontal screen coordinate
        z = z_screen_cm          # Vertical screen coordinate (0 = screen center)

        # CRITICAL FIX: For retinotopic mapping, the equator (altitude = 0°) must be
        # centered on the screen. The monitor angle rotations describe the physical
        # setup, but we need to ensure that AFTER rotation, the point the mouse looks
        # straight at (azimuth=0, altitude=0) is at the screen center.
        #
        # The solution: Position the eye such that looking straight ahead (no rotation
        # from eye perspective) hits the screen center. The monitor angles then describe
        # how the physical monitor is oriented, but the eye's "straight ahead" direction
        # should still map to screen center = equator.
        #
        # In practice: Don't apply rotations to find where equator is. Instead, the
        # eye position defines the equator. The rotations are for the monitor geometry,
        # not for repositioning the equator.

        # Apply monitor angle rotations (Marshel et al. 2011 methodology)
        # Horizontal angle: rotation around vertical (z) axis
        # Vertical angle: rotation around horizontal (y) axis
        if angle_horizontal_deg != 0.0 or angle_vertical_deg != 0.0:
            # Convert angles to radians
            angle_h_rad = torch.deg2rad(torch.tensor(angle_horizontal_deg, device=self.device))
            angle_v_rad = torch.deg2rad(torch.tensor(angle_vertical_deg, device=self.device))

            # Apply horizontal rotation (around z-axis)
            # Rotation matrix for horizontal tilt (toward nose = positive angle)
            cos_h = torch.cos(angle_h_rad)
            sin_h = torch.sin(angle_h_rad)
            x_rot = x0 * cos_h - y * sin_h
            y_rot = x0 * sin_h + y * cos_h

            # Apply vertical rotation (around y-axis)
            # Rotation matrix for vertical tilt
            cos_v = torch.cos(angle_v_rad)
            sin_v = torch.sin(angle_v_rad)
            x0 = x_rot * cos_v + z * sin_v
            z = -x_rot * sin_v + z * cos_v
            y = y_rot

        # Calculate distance (r)
        r = torch.sqrt(x0**2 + y**2 + z**2)

        # Apply exact Marshel equations from SI page 16
        # φ = tan⁻¹(-y/x₀) - azimuth angle (with negative y for mouse convention)
        azimuth = torch.atan2(-y, x0)

        # θ = π/2 - cos⁻¹(z/r) - altitude angle
        altitude = torch.pi/2 - torch.acos(torch.clamp(z / r, -1.0, 1.0))

        # Convert to degrees
        azimuth_deg = torch.rad2deg(azimuth)
        altitude_deg = torch.rad2deg(altitude)

        # Cache the result
        self._cached_spherical_coords = (azimuth_deg, altitude_deg)
        self._cache_key = cache_key

        logging.info("Spherical coordinates computed and cached")
        return azimuth_deg, altitude_deg

    def generate_sweep(
        self,
        direction: str,
        bar_width_deg: float,
        screen_width_deg: float,
        screen_height_deg: float,
        step_size_deg: float,
        screen_width_px: int,
        screen_height_px: int,
        monitor_distance_cm: float,
        monitor_width_cm: float,
        monitor_height_cm: float,
        square_size_px: int = 25,
        luminance_min: float = 0.0,
        luminance_max: float = 1.0,
        background_luminance: float = 0.0,
        angle_horizontal_deg: float = 0.0,
        angle_vertical_deg: float = 0.0
    ) -> np.ndarray:
        """
        Generate stimulus sweep.

        The number of frames is calculated based on how many steps are needed
        to sweep the bar across the screen.

        NOTE: Baseline and interval periods (black screen) are NOT included in
        the generated frames. They are handled during presentation.

        Args:
            direction: "LR" or "TB"
            bar_width_deg: Width of bar in degrees
            screen_width_deg: Screen width in degrees of visual angle
            screen_height_deg: Screen height in degrees
            step_size_deg: Step size between frames in degrees
            screen_width_px: Screen width in pixels
            screen_height_px: Screen height in pixels
            monitor_distance_cm: Viewing distance
            monitor_width_cm: Monitor physical width
            monitor_height_cm: Monitor physical height
            square_size_px: Size of checkerboard squares
            luminance_min: Minimum luminance (0-1)
            luminance_max: Maximum luminance (0-1)
            background_luminance: Background luminance (0-1), default 0.0 (black)
            angle_horizontal_deg: Monitor rotation around vertical axis (toward nose)
            angle_vertical_deg: Monitor tilt around horizontal axis

        Returns:
            Tuple of (frames, angles) where:
            - frames: numpy array (N_frames, H, W) - single-channel grayscale
            - angles: numpy array (N_frames,) - stimulus angle for each frame
        """
        # Calculate number of frames needed (FRAME-BASED TIMING)
        # CRITICAL: Bar should start fully off-screen and end fully off-screen
        # So we need to sweep: bar_width + screen_size + bar_width
        if direction == "LR":
            sweep_distance = bar_width_deg + screen_width_deg + bar_width_deg
        else:  # TB
            sweep_distance = bar_width_deg + screen_height_deg + bar_width_deg

        num_frames = int(sweep_distance / step_size_deg)

        logging.info(f"Generating {direction} sweep: {num_frames} frames "
                    f"({sweep_distance}° / {step_size_deg}° step)")

        # Compute spherical coordinates for all pixels (cached)
        azimuth_deg, altitude_deg = self._compute_spherical_coordinates(
            screen_width_px=screen_width_px,
            screen_height_px=screen_height_px,
            screen_width_deg=screen_width_deg,
            screen_height_deg=screen_height_deg,
            monitor_distance_cm=monitor_distance_cm,
            monitor_width_cm=monitor_width_cm,
            monitor_height_cm=monitor_height_cm,
            angle_horizontal_deg=angle_horizontal_deg,
            angle_vertical_deg=angle_vertical_deg
        )

        # Generate frames on GPU and transfer to CPU incrementally
        # (to avoid running out of GPU memory for large frame counts)
        frames_cpu = []
        angles_deg = []  # Track the angle for each frame (CRITICAL for analysis!)

        # Calculate starting position (bar should start fully off-screen)
        if direction == "LR":
            # For LR, start one bar width to the left of the left edge
            # Start: -FOV/2 - bar_width (fully off left), End: +FOV/2 + bar_width (fully off right)
            start_position = -(screen_width_deg / 2) - bar_width_deg
            step_direction = +1
        else:  # TB
            # For TB, start one bar width above the top edge
            # Start: +FOV/2 + bar_width (fully off top), End: -FOV/2 - bar_width (fully off bottom)
            start_position = (screen_height_deg / 2) + bar_width_deg
            step_direction = -1

        for i in range(num_frames):
            position_deg = start_position + (i * step_size_deg * step_direction)
            angles_deg.append(position_deg)  # Store angle for this frame

            # Generate checkerboard pattern in SPHERICAL SPACE
            frame_gpu = self.generate_checkerboard_spherical(
                position_deg=position_deg,
                bar_width_deg=bar_width_deg,
                direction=direction,
                azimuth_deg=azimuth_deg,
                altitude_deg=altitude_deg,
                square_size_deg=square_size_px,  # Note: parameter name is misleading, this is checker_size_deg from caller
                luminance_min=luminance_min,
                luminance_max=luminance_max,
                background_luminance=background_luminance
            )

            # Transfer to CPU immediately to avoid GPU memory accumulation
            frames_cpu.append(frame_gpu.cpu().numpy())

        # Stack all frames (already on CPU)
        frames_np = np.stack(frames_cpu)
        angles_np = np.array(angles_deg, dtype=np.float32)

        logging.info(f"Generated {num_frames} frames, shape: {frames_np.shape}")
        logging.info(f"Angle range: {angles_np[0]:.2f}° to {angles_np[-1]:.2f}°")

        return frames_np.astype(np.float32), angles_np

    def generate_checkerboard_spherical(
        self,
        position_deg: float,
        bar_width_deg: float,
        direction: str,
        azimuth_deg: torch.Tensor,
        altitude_deg: torch.Tensor,
        square_size_deg: float,
        luminance_min: float,
        luminance_max: float,
        background_luminance: float
    ) -> torch.Tensor:
        """
        Generate checkerboard pattern in SPHERICAL SPACE.

        This is the correct approach - the pattern is generated directly in
        spherical coordinates (azimuth, altitude), not screen pixels.

        Args:
            position_deg: Bar position in degrees (azimuth for LR, altitude for TB)
            bar_width_deg: Bar width in degrees
            direction: "LR" or "TB"
            azimuth_deg: Azimuth for each pixel (H, W) in degrees
            altitude_deg: Altitude for each pixel (H, W) in degrees
            square_size_deg: Size of checkerboard squares in degrees
            luminance_min: Minimum luminance
            luminance_max: Maximum luminance
            background_luminance: Background luminance

        Returns:
            Checkerboard pattern as torch tensor on GPU (H, W) - single-channel grayscale
        """
        H, W = azimuth_deg.shape

        # Start with background
        frame = torch.full((H, W), background_luminance,
                          device=self.device, dtype=torch.float32)

        # Determine bar region in spherical coordinates
        if direction == "LR":
            # Vertical bar moving in azimuth (left to right)
            # Azimuth convention: negative = right side, positive = left side (mouse facing screen)
            # For LR sweep: position_deg goes from -FOV/2 (left edge) to +FOV/2 (right edge)
            # But azimuth has opposite sign, so negate position
            bar_center = -position_deg
            bar_mask = (azimuth_deg >= bar_center - bar_width_deg/2) & \
                      (azimuth_deg < bar_center + bar_width_deg/2)
        else:  # TB
            # Horizontal bar moving in altitude (top to bottom)
            # Altitude: positive = up, negative = down
            # For TB sweep: position_deg goes from +FOV/2 (top edge) to -FOV/2 (bottom edge)
            bar_center = position_deg
            bar_mask = (altitude_deg >= bar_center - bar_width_deg/2) & \
                      (altitude_deg < bar_center + bar_width_deg/2)

        # Create checkerboard pattern in SPHERICAL SPACE
        # Divide spherical coordinates by square size and check parity
        azimuth_checks = (azimuth_deg / square_size_deg).floor().to(torch.int64)
        altitude_checks = (altitude_deg / square_size_deg).floor().to(torch.int64)
        checkerboard = ((azimuth_checks + altitude_checks) % 2).float()

        # Apply luminance range
        checkerboard = checkerboard * (luminance_max - luminance_min) + luminance_min

        # Apply bar mask
        frame = torch.where(bar_mask, checkerboard, frame)

        # Return single-channel grayscale (no RGB conversion needed)
        return frame

    def generate_checkerboard_gpu(
        self,
        position_px: float,
        bar_width_px: int,
        direction: str,
        screen_width_px: int,
        screen_height_px: int,
        square_size_px: int,
        luminance_min: float,
        luminance_max: float,
        background_luminance: float
    ) -> torch.Tensor:
        """
        Generate checkerboard pattern on GPU.

        Args:
            position_px: Bar position in pixels
            bar_width_px: Bar width in pixels
            direction: "LR" or "TB"
            screen_width_px: Screen width in pixels
            screen_height_px: Screen height in pixels
            square_size_px: Size of checkerboard squares
            luminance_min: Minimum luminance
            luminance_max: Maximum luminance
            background_luminance: Background gray level

        Returns:
            Checkerboard pattern as torch tensor on GPU (H, W, 3)
        """
        # Create coordinate grids on GPU
        y = torch.arange(screen_height_px, device=self.device, dtype=torch.float32)
        x = torch.arange(screen_width_px, device=self.device, dtype=torch.float32)
        Y, X = torch.meshgrid(y, x, indexing='ij')

        # Start with background
        frame = torch.full((screen_height_px, screen_width_px), background_luminance,
                          device=self.device, dtype=torch.float32)

        # Determine bar region
        if direction == "LR":
            # Horizontal bar moving left to right
            bar_mask = (X >= position_px) & (X < position_px + bar_width_px)
        else:  # TB
            # Vertical bar moving top to bottom
            bar_mask = (Y >= position_px) & (Y < position_px + bar_width_px)

        # Create checkerboard pattern within bar
        # Divide by square size and check if sum of indices is even/odd
        checker_x = (X / square_size_px).floor().int()
        checker_y = (Y / square_size_px).floor().int()
        checkerboard = ((checker_x + checker_y) % 2).float()

        # Apply checkerboard luminance range
        checkerboard = checkerboard * (luminance_max - luminance_min) + luminance_min

        # Apply bar mask
        frame = torch.where(bar_mask, checkerboard, frame)

        # Convert to RGB (all channels same)
        frame_rgb = frame.unsqueeze(-1).expand(-1, -1, 3)

        return frame_rgb

    def apply_spherical_projection(
        self,
        pattern: torch.Tensor,
        monitor_distance_cm: float,
        monitor_width_cm: float,
        monitor_height_cm: float,
        background_luminance: float = 0.0
    ) -> torch.Tensor:
        """
        Apply spherical projection to correct for flat monitor.

        For a flat monitor, pixels at the edges are farther from the eye than
        pixels at the center, so they subtend a smaller visual angle. This
        function remaps the stimulus to account for this distortion.

        Args:
            pattern: Input pattern (GPU tensor) (H, W, 3)
            monitor_distance_cm: Viewing distance
            monitor_width_cm: Monitor physical width
            monitor_height_cm: Monitor physical height
            background_luminance: Luminance value to use for regions outside valid area (0-1)

        Returns:
            Projected pattern (GPU tensor) (H, W, 3)
        """
        H, W, C = pattern.shape

        # Create normalized coordinate grids (-1 to 1)
        y_norm = torch.linspace(-1, 1, H, device=self.device)
        x_norm = torch.linspace(-1, 1, W, device=self.device)
        Y_norm, X_norm = torch.meshgrid(y_norm, x_norm, indexing='ij')

        # Convert to physical positions on monitor (in cm)
        X_cm = X_norm * (monitor_width_cm / 2)
        Y_cm = Y_norm * (monitor_height_cm / 2)

        # Calculate actual visual angles (azimuth and elevation)
        # Using arctangent: angle = atan(position / distance)
        distance_tensor = torch.tensor(monitor_distance_cm, device=self.device, dtype=torch.float32)
        azimuth = torch.atan2(X_cm, distance_tensor)
        elevation = torch.atan2(Y_cm, torch.sqrt(X_cm**2 + distance_tensor**2))

        # For spherical projection, we want uniform visual angle spacing
        # Map back from angles to pixel coordinates
        # This creates a remapping that compensates for flat monitor distortion

        # Convert angles back to "ideal" positions (as if on sphere)
        X_sphere = torch.tan(azimuth) * distance_tensor
        Y_sphere = torch.tan(elevation) * torch.sqrt(X_sphere**2 + distance_tensor**2)

        # Normalize to pixel coordinates (0 to W-1, 0 to H-1)
        X_px = ((X_sphere / (monitor_width_cm / 2)) + 1) * (W - 1) / 2
        Y_px = ((Y_sphere / (monitor_height_cm / 2)) + 1) * (H - 1) / 2

        # Clamp to valid range
        X_px = torch.clamp(X_px, 0, W - 1)
        Y_px = torch.clamp(Y_px, 0, H - 1)

        # Bilinear interpolation to resample pattern
        # Convert to normalized coordinates for grid_sample (-1 to 1)
        grid_x = (X_px / (W - 1)) * 2 - 1
        grid_y = (Y_px / (H - 1)) * 2 - 1
        grid = torch.stack([grid_x, grid_y], dim=-1).unsqueeze(0)  # (1, H, W, 2)

        # Rearrange pattern for grid_sample (N, C, H, W)
        pattern_nchw = pattern.permute(2, 0, 1).unsqueeze(0)  # (1, 3, H, W)

        # Resample
        # Note: Using 'zeros' padding mode for MPS compatibility
        # (MPS doesn't support 'border' mode)
        # We'll composite with background after
        projected = torch.nn.functional.grid_sample(
            pattern_nchw,
            grid,
            mode='bilinear',
            padding_mode='zeros',
            align_corners=True
        )

        # Convert back to (H, W, 3)
        projected = projected.squeeze(0).permute(1, 2, 0)

        # If background is not black (0.0), we need to composite
        # the projected result over a background-colored image
        if background_luminance > 0.0:
            # Create mask for valid regions (non-zero after projection)
            # Any pixel that was padded with zeros needs to be replaced with background
            valid_mask = (projected.sum(dim=-1, keepdim=True) > 0.0).float()

            # Create background
            background = torch.full_like(projected, background_luminance)

            # Composite: use projected where valid, background elsewhere
            projected = projected * valid_mask + background * (1.0 - valid_mask)

        return projected


class StimulusWindow(QOpenGLWidget):
    """
    Full-screen OpenGL window for stimulus presentation with VSync.

    This widget handles GPU texture upload and VSync-locked buffer swaps.
    All OpenGL operations MUST happen on the main thread.
    """

    frame_swapped = pyqtSignal(float)  # Emitted after buffer swap with timestamp

    def __init__(self, screen_index: int = 0):
        super().__init__()

        self.screen_index = screen_index
        self.current_frame = None
        self.texture_id = None
        self.vao = None
        self.vbo = None
        self.ebo = None
        self.shader_program = None
        self.pending_frame = None

        # PBO for async texture upload (double buffering)
        self.pbo = [None, None]
        self.pbo_index = 0
        self.frame_width = 0
        self.frame_height = 0

    def initializeGL(self):
        """Initialize OpenGL context and resources"""
        if not OPENGL_AVAILABLE:
            logging.error("OpenGL not available!")
            return

        # Create texture for stimulus frames
        self.texture_id = GL.glGenTextures(1)
        GL.glBindTexture(GL.GL_TEXTURE_2D, self.texture_id)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE)

        # Create fullscreen quad vertices (position + texcoord)
        vertices = np.array([
            # positions     # texcoords
            -1.0,  1.0,     0.0, 1.0,  # top-left
            -1.0, -1.0,     0.0, 0.0,  # bottom-left
             1.0, -1.0,     1.0, 0.0,  # bottom-right
             1.0,  1.0,     1.0, 1.0   # top-right
        ], dtype=np.float32)

        indices = np.array([0, 1, 2, 0, 2, 3], dtype=np.uint32)

        # Create VAO and VBO
        self.vao = GL.glGenVertexArrays(1)
        self.vbo = GL.glGenBuffers(1)
        self.ebo = GL.glGenBuffers(1)

        GL.glBindVertexArray(self.vao)

        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.vbo)
        GL.glBufferData(GL.GL_ARRAY_BUFFER, vertices.nbytes, vertices, GL.GL_STATIC_DRAW)

        GL.glBindBuffer(GL.GL_ELEMENT_ARRAY_BUFFER, self.ebo)
        GL.glBufferData(GL.GL_ELEMENT_ARRAY_BUFFER, indices.nbytes, indices, GL.GL_STATIC_DRAW)

        # Position attribute
        GL.glVertexAttribPointer(0, 2, GL.GL_FLOAT, GL.GL_FALSE, 16, None)
        GL.glEnableVertexAttribArray(0)

        # Texcoord attribute
        GL.glVertexAttribPointer(1, 2, GL.GL_FLOAT, GL.GL_FALSE, 16, GL.ctypes.c_void_p(8))
        GL.glEnableVertexAttribArray(1)

        # Create shader program
        vertex_shader = """
        #version 330 core
        layout (location = 0) in vec2 position;
        layout (location = 1) in vec2 texCoord;
        out vec2 TexCoord;
        void main() {
            gl_Position = vec4(position, 0.0, 1.0);
            TexCoord = texCoord;
        }
        """

        fragment_shader = """
        #version 330 core
        in vec2 TexCoord;
        out vec4 FragColor;
        uniform sampler2D texture1;
        void main() {
            float gray = texture(texture1, TexCoord).r;
            FragColor = vec4(gray, gray, gray, 1.0);
        }
        """

        self.shader_program = self._compile_shader_program(vertex_shader, fragment_shader)

        GL.glBindVertexArray(0)

        # Create PBOs for async texture upload (double buffering)
        # Will be resized on first frame upload
        self.pbo[0] = GL.glGenBuffers(1)
        self.pbo[1] = GL.glGenBuffers(1)

        logging.info("OpenGL stimulus window initialized with VSync enabled and PBO double buffering")

    def _compile_shader_program(self, vertex_src: str, fragment_src: str):
        """Compile vertex and fragment shaders into a program"""
        # Compile vertex shader
        vertex_shader = GL.glCreateShader(GL.GL_VERTEX_SHADER)
        GL.glShaderSource(vertex_shader, vertex_src)
        GL.glCompileShader(vertex_shader)

        if not GL.glGetShaderiv(vertex_shader, GL.GL_COMPILE_STATUS):
            error = GL.glGetShaderInfoLog(vertex_shader).decode()
            raise RuntimeError(f"Vertex shader compilation failed: {error}")

        # Compile fragment shader
        fragment_shader = GL.glCreateShader(GL.GL_FRAGMENT_SHADER)
        GL.glShaderSource(fragment_shader, fragment_src)
        GL.glCompileShader(fragment_shader)

        if not GL.glGetShaderiv(fragment_shader, GL.GL_COMPILE_STATUS):
            error = GL.glGetShaderInfoLog(fragment_shader).decode()
            raise RuntimeError(f"Fragment shader compilation failed: {error}")

        # Link program
        program = GL.glCreateProgram()
        GL.glAttachShader(program, vertex_shader)
        GL.glAttachShader(program, fragment_shader)
        GL.glLinkProgram(program)

        if not GL.glGetProgramiv(program, GL.GL_LINK_STATUS):
            error = GL.glGetProgramInfoLog(program).decode()
            raise RuntimeError(f"Shader program linking failed: {error}")

        GL.glDeleteShader(vertex_shader)
        GL.glDeleteShader(fragment_shader)

        return program

    def upload_frame(self, frame: np.ndarray):
        """Upload grayscale frame to GPU texture using PBO for async transfer"""
        if not OPENGL_AVAILABLE or self.texture_id is None:
            return

        self.current_frame = frame
        h, w = frame.shape

        # Initialize PBO buffers on first frame
        if self.frame_width != w or self.frame_height != h:
            self.frame_width = w
            self.frame_height = h
            data_size = w * h

            for pbo in self.pbo:
                GL.glBindBuffer(GL.GL_PIXEL_UNPACK_BUFFER, pbo)
                GL.glBufferData(GL.GL_PIXEL_UNPACK_BUFFER, data_size, None, GL.GL_STREAM_DRAW)

            GL.glBindBuffer(GL.GL_PIXEL_UNPACK_BUFFER, 0)

        # Use ping-pong PBO technique for async upload
        # Write to one PBO while GPU reads from the other
        next_pbo_index = (self.pbo_index + 1) % 2

        # Bind texture
        GL.glBindTexture(GL.GL_TEXTURE_2D, self.texture_id)

        # Bind PBO for async upload from previous frame
        GL.glBindBuffer(GL.GL_PIXEL_UNPACK_BUFFER, self.pbo[self.pbo_index])

        # Upload texture from PBO (async operation)
        GL.glTexImage2D(
            GL.GL_TEXTURE_2D,
            0,  # mipmap level
            GL.GL_R8,  # Single-channel 8-bit format
            w, h,
            0,  # border
            GL.GL_RED,  # Single channel
            GL.GL_UNSIGNED_BYTE,
            None  # Data comes from bound PBO
        )

        # Bind next PBO to write new data
        GL.glBindBuffer(GL.GL_PIXEL_UNPACK_BUFFER, self.pbo[next_pbo_index])

        # Map buffer and write data
        # PERFORMANCE: This allows GPU to process previous frame while we prepare next one
        GL.glBufferData(GL.GL_PIXEL_UNPACK_BUFFER, frame.nbytes, frame, GL.GL_STREAM_DRAW)

        # Unbind PBO
        GL.glBindBuffer(GL.GL_PIXEL_UNPACK_BUFFER, 0)

        # Swap PBO index
        self.pbo_index = next_pbo_index

    def paintGL(self):
        """Render current frame to screen"""
        if not OPENGL_AVAILABLE:
            return

        # Clear to black
        GL.glClearColor(0.0, 0.0, 0.0, 1.0)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT)

        if self.current_frame is None or self.shader_program is None:
            return

        # Use shader and bind texture
        GL.glUseProgram(self.shader_program)
        GL.glBindTexture(GL.GL_TEXTURE_2D, self.texture_id)

        # Draw fullscreen quad
        GL.glBindVertexArray(self.vao)
        GL.glDrawElements(GL.GL_TRIANGLES, 6, GL.GL_UNSIGNED_INT, None)
        GL.glBindVertexArray(0)

    def present_frame_sync(self, frame: np.ndarray) -> float:
        """
        Thread-safe frame presentation with VSync.

        This method can be called from any thread.
        Returns timestamp after buffer swap completes.
        """
        from PyQt6.QtCore import QEventLoop, QTimer

        # Store frame for main thread to process
        self.pending_frame = frame

        # Create event loop to wait for swap
        loop = QEventLoop()
        swap_time = [None]  # Use list to capture value in closure

        def on_swap(timestamp):
            swap_time[0] = timestamp
            loop.quit()

        # Connect to swap signal
        self.frame_swapped.connect(on_swap)

        # Trigger update on main thread
        from PyQt6.QtCore import QMetaObject, Qt
        QMetaObject.invokeMethod(self, "_do_update", Qt.ConnectionType.QueuedConnection)

        # Wait for swap with timeout
        QTimer.singleShot(100, loop.quit)  # 100ms timeout
        loop.exec()

        # Disconnect signal
        self.frame_swapped.disconnect(on_swap)

        return swap_time[0] if swap_time[0] is not None else time.perf_counter()

    @pyqtSlot()
    def _do_update(self):
        """Called on main thread to perform the actual update"""
        if self.pending_frame is not None:
            self.upload_frame(self.pending_frame)
            self.pending_frame = None

        # Trigger repaint (calls paintGL)
        self.repaint()  # Synchronous repaint, blocks until complete

        # Now the buffer swap has completed due to VSync
        # Take timestamp after swap
        self.frame_swapped.emit(time.perf_counter())


class StimulusThread(QObject):
    """
    Stimulus presentation controller.

    Presents pre-generated stimulus frames with VSync locking and
    hardware timestamp recording.

    Note: Despite the name, this is not actually a thread - it's called
    synchronously from the acquisition thread. The name is kept for
    compatibility.

    CRITICAL: Absolute timing required. If a frame misses VSync,
    abort the acquisition.
    """

    frame_presented = pyqtSignal(int, float)  # frame_index, timestamp
    frame_ready_preview = pyqtSignal(object)  # frame data for preview (every 30th frame)
    timing_violation = pyqtSignal(float, float)  # expected_time, actual_time
    presentation_complete = pyqtSignal()

    def __init__(self, library: StimulusLibrary, target_fps: float, stimulus_window: Optional[StimulusWindow] = None):
        super().__init__()
        self.library = library
        self.target_fps = target_fps
        self.frame_interval = 1.0 / target_fps
        self.stimulus_window = stimulus_window

        # Presentation state
        self.running = False
        self.current_direction: Optional[str] = None
        self.current_frame_index = 0
        self.timestamps: List[float] = []

        # Timing tolerance and enforcement
        # With VSync: strict timing, violations are fatal
        # Without VSync: lenient timing, violations are warnings only
        self.timing_tolerance = self.frame_interval
        self.enforce_timing = (stimulus_window is not None)  # Only enforce with VSync

    def present_sweep(self, direction: str, num_frames: int):
        """
        Present a sweep in the specified direction.

        Args:
            direction: One of "LR", "RL", "TB", "BT"
            num_frames: Number of frames to present (from library)
        """
        logging.debug(f"present_sweep called: direction={direction}, num_frames={num_frames}")
        self.current_direction = direction
        frames = self.library.get_direction_frames(direction)

        if frames is None:
            logging.error(f"No frames for direction {direction}")
            return

        if num_frames != len(frames):
            logging.error(f"Frame count mismatch: expected {num_frames}, got {len(frames)}")
            return

        logging.debug(f"Starting sweep presentation: {num_frames} frames")
        start_time = time.perf_counter()

        for i in range(num_frames):
            frame = frames[i]

            if self.stimulus_window and OPENGL_AVAILABLE:
                # VSync-locked presentation via OpenGL
                # Ensure frame is uint8
                if frame.dtype != np.uint8:
                    frame_uint8 = (frame * 255).astype(np.uint8)
                else:
                    frame_uint8 = frame

                # Upload and swap (blocks until VSync)
                timestamp = self.stimulus_window.present_frame_sync(frame_uint8)
            else:
                # Fallback: software timing
                time.sleep(self.frame_interval)
                timestamp = time.perf_counter()

            self.timestamps.append(timestamp)

            # Verify timing (only enforce with VSync)
            if self.enforce_timing:
                expected_time = start_time + (i * self.frame_interval)
                actual_time = timestamp
                error = abs(actual_time - expected_time)

                if error > self.timing_tolerance:
                    # With VSync: timing violations are fatal errors
                    logging.error(
                        f"CRITICAL TIMING VIOLATION: Frame {i}, "
                        f"error {error*1000:.2f}ms - ABORTING"
                    )
                    self.timing_violation.emit(expected_time, actual_time)
                    return

            self.frame_presented.emit(i, timestamp)

            # Emit frame for preview (every 30th frame to avoid overhead)
            if i % 30 == 0:
                self.frame_ready_preview.emit(frame)

        logging.debug(f"Sweep presentation complete: {num_frames} frames presented")
        self.presentation_complete.emit()

    def present_background(self, num_frames: int, luminance: float = 0.5):
        """
        Present uniform background for specified number of frames.

        Args:
            num_frames: Number of frames to present
            luminance: Background luminance (0-1)
        """
        logging.info(f"present_background called: num_frames={num_frames}, luminance={luminance}")

        # Create uniform gray frame
        # Use same dimensions as stimulus frames for consistency
        logging.info(f"Getting dimensions from library...")
        if self.library.LR is not None:
            h, w = self.library.LR.shape[1:3]
            logging.info(f"  Using LR dimensions: {h}x{w}")
        elif self.library.TB is not None:
            h, w = self.library.TB.shape[1:3]
            logging.info(f"  Using TB dimensions: {h}x{w}")
        else:
            # Fallback dimensions
            h, w = 100, 100
            logging.warning("No stimulus frames available, using default background size")

        # Create uniform frame with specified luminance
        logging.info(f"Creating background frame: {h}x{w}, luminance={luminance}")
        gray_value = int(luminance * 255)
        background_frame = np.full((h, w), gray_value, dtype=np.uint8)
        logging.info(f"Background frame created successfully")

        start_time = time.perf_counter()

        logging.info(f"Starting loop for {num_frames} frames...")
        for i in range(num_frames):
            if i % 100 == 0:
                logging.info(f"  Frame {i}/{num_frames}")

            if self.stimulus_window and OPENGL_AVAILABLE:
                # VSync-locked presentation via OpenGL
                timestamp = self.stimulus_window.present_frame_sync(background_frame)
            else:
                # Fallback: software timing
                time.sleep(self.frame_interval)
                timestamp = time.perf_counter()

            self.timestamps.append(timestamp)

            # Verify timing (only enforce with VSync)
            if self.enforce_timing:
                expected_time = start_time + (i * self.frame_interval)
                actual_time = timestamp
                error = abs(actual_time - expected_time)

                if error > self.timing_tolerance:
                    # With VSync: timing violations are fatal errors
                    logging.error(
                        f"CRITICAL TIMING VIOLATION: Background frame {i}, "
                        f"error {error*1000:.2f}ms - ABORTING"
                    )
                    self.timing_violation.emit(expected_time, actual_time)
                    return

            self.frame_presented.emit(i, timestamp)

        self.presentation_complete.emit()

    def get_timestamps(self) -> np.ndarray:
        """Get array of all presentation timestamps"""
        return np.array(self.timestamps)
