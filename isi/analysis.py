"""
Analysis pipeline for retinotopic mapping.

Implements Fourier-based analysis following Kalatsky & Stryker (2003)
and Zhuang et al. (2017).

CRITICAL: Algorithms must match MATLAB reference implementation exactly
for scientific validity.
"""

import numpy as np
from scipy import fft, ndimage
from typing import Dict, Tuple, Optional
import logging
import cv2


class AnalysisPipeline:
    """
    Fourier analysis pipeline for retinotopic mapping.

    Steps:
    1. Match camera timestamps to stimulus timestamps → assign visual angles
    2. Fourier analysis per pixel per direction → phase, magnitude, coherence
    3. Bidirectional analysis → azimuth, elevation
    4. Visual field sign (VFS) computation
    5. Two-stage filtering (coherence + statistical)
    """

    def __init__(self, coherence_threshold: float = 0.3, smoothing_sigma: float = 3.0):
        self.coherence_threshold = coherence_threshold
        self.smoothing_sigma = smoothing_sigma

    def analyze_session(
        self,
        camera_frames: np.ndarray,
        camera_timestamps: np.ndarray,
        stimulus_timestamps: np.ndarray,
        stimulus_angles: np.ndarray
    ) -> Dict[str, np.ndarray]:
        """
        Complete analysis pipeline.

        Args:
            camera_frames: Array of camera frames (N_frames, H, W)
            camera_timestamps: Camera hardware timestamps (N_frames,)
            stimulus_timestamps: Stimulus presentation timestamps (M_frames,)
            stimulus_angles: Visual field angles for each stimulus frame (M_frames,)

        Returns:
            Dictionary with analysis results:
                - azimuth: Azimuth map
                - elevation: Elevation map
                - vfs: Visual field sign map
                - magnitude: Magnitude maps for each direction
                - coherence: Coherence maps for each direction
        """
        logging.info("Starting analysis pipeline")

        # Convert to grayscale if needed (camera captures in RGB)
        # This happens once at the start of analysis (offline, non-time-critical)
        if len(camera_frames.shape) == 4:  # (N, H, W, C) - color frames
            logging.info(f"Converting {camera_frames.shape[0]} RGB frames to grayscale...")
            # Convert each frame using vectorized operation
            grayscale_frames = np.zeros((camera_frames.shape[0], camera_frames.shape[1], camera_frames.shape[2]), dtype=camera_frames.dtype)
            for i in range(camera_frames.shape[0]):
                grayscale_frames[i] = cv2.cvtColor(camera_frames[i], cv2.COLOR_BGR2GRAY)
            camera_frames = grayscale_frames
            logging.info(f"Conversion complete. Shape: {camera_frames.shape}")
        else:  # Already grayscale (N, H, W)
            logging.info(f"Frames already in grayscale format: {camera_frames.shape}")

        # Step 1: Match timestamps
        matched_angles = self.match_timestamps(
            camera_timestamps,
            stimulus_timestamps,
            stimulus_angles
        )

        # Step 2: Fourier analysis per direction
        # TODO: Extract frames for each direction from matched_angles
        # TODO: Run Fourier analysis
        phase_maps = {}
        magnitude_maps = {}
        coherence_maps = {}

        for direction in ["LR", "RL", "TB", "BT"]:
            phase, magnitude, coherence = self.fourier_analysis_direction(
                camera_frames,
                matched_angles,
                direction
            )
            phase_maps[direction] = phase
            magnitude_maps[direction] = magnitude
            coherence_maps[direction] = coherence

        # Step 3: Bidirectional analysis
        azimuth = self.compute_bidirectional(
            phase_maps["LR"],
            phase_maps["RL"]
        )
        elevation = self.compute_bidirectional(
            phase_maps["TB"],
            phase_maps["BT"]
        )

        # Step 4: VFS computation
        vfs = self.compute_vfs(azimuth, elevation)

        # Step 5: Filtering
        vfs_filtered = self.apply_filtering(vfs, coherence_maps)

        return {
            'azimuth': azimuth,
            'elevation': elevation,
            'vfs': vfs,
            'vfs_filtered': vfs_filtered,
            'magnitude': magnitude_maps,
            'coherence': coherence_maps,
            'phase': phase_maps
        }

    def match_timestamps(
        self,
        camera_ts: np.ndarray,
        stimulus_ts: np.ndarray,
        stimulus_angles: np.ndarray
    ) -> np.ndarray:
        """
        Match camera timestamps to stimulus timestamps.

        For each camera frame, find the nearest stimulus frame and
        assign its visual field angle.

        Args:
            camera_ts: Camera timestamps (N,)
            stimulus_ts: Stimulus timestamps (M,)
            stimulus_angles: Visual angles for each stimulus frame (M,)

        Returns:
            Array of matched angles for each camera frame (N,)
        """
        matched_angles = np.zeros(len(camera_ts))

        for i, cam_t in enumerate(camera_ts):
            # Find nearest stimulus timestamp
            idx = np.argmin(np.abs(stimulus_ts - cam_t))
            matched_angles[i] = stimulus_angles[idx]

        logging.info(f"Matched {len(camera_ts)} camera frames to stimulus angles")
        return matched_angles

    def fourier_analysis_direction(
        self,
        frames: np.ndarray,
        angles: np.ndarray,
        direction: str
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        Fourier analysis for one direction.

        Args:
            frames: Camera frames (N, H, W)
            angles: Visual field angles for each frame (N,)
            direction: Direction identifier

        Returns:
            phase, magnitude, coherence maps (all H x W)
        """
        # TODO: Implement per-pixel Fourier analysis
        # This is the CRITICAL scientific algorithm that must match MATLAB

        N, H, W = frames.shape

        # Placeholder
        phase = np.zeros((H, W))
        magnitude = np.zeros((H, W))
        coherence = np.zeros((H, W))

        # For each pixel:
        # 1. Extract temporal signal
        # 2. Apply FFT
        # 3. Extract phase, magnitude at fundamental frequency
        # 4. Compute coherence (normalized magnitude)

        logging.info(f"Fourier analysis for {direction}: "
                    f"{N} frames, {H}x{W} pixels")

        return phase, magnitude, coherence

    def compute_bidirectional(
        self,
        phase_forward: np.ndarray,
        phase_backward: np.ndarray
    ) -> np.ndarray:
        """
        Compute bidirectional phase map.

        Azimuth = (LR - RL) / 2
        Elevation = (TB - BT) / 2

        Args:
            phase_forward: Phase map for forward direction
            phase_backward: Phase map for backward direction

        Returns:
            Bidirectional phase map
        """
        return (phase_forward - phase_backward) / 2.0

    def compute_vfs(
        self,
        azimuth: np.ndarray,
        elevation: np.ndarray
    ) -> np.ndarray:
        """
        Compute visual field sign.

        Following Garrett et al. (2014) and Zhuang et al. (2017).

        Args:
            azimuth: Azimuth map (H, W)
            elevation: Elevation map (H, W)

        Returns:
            VFS map (H, W), values in [-1, 1]
        """
        # Step 1: FFT-based smoothing
        azimuth_smooth = self.fft_smooth(azimuth, self.smoothing_sigma)
        elevation_smooth = self.fft_smooth(elevation, self.smoothing_sigma)

        # Step 2: Compute gradients
        dAz_dx, dAz_dy = np.gradient(azimuth_smooth)
        dEl_dx, dEl_dy = np.gradient(elevation_smooth)

        # Step 3: Compute VFS
        # VFS = sign(dAz/dx * dEl/dy - dAz/dy * dEl/dx)
        vfs = np.sign(dAz_dx * dEl_dy - dAz_dy * dEl_dx)

        return vfs

    def fft_smooth(self, map_2d: np.ndarray, sigma: float) -> np.ndarray:
        """
        FFT-based smoothing.

        Args:
            map_2d: 2D map to smooth
            sigma: Smoothing sigma in pixels

        Returns:
            Smoothed map
        """
        # Use Gaussian filter in Fourier space
        return ndimage.gaussian_filter(map_2d, sigma=sigma)

    def apply_filtering(
        self,
        vfs: np.ndarray,
        coherence_maps: Dict[str, np.ndarray]
    ) -> np.ndarray:
        """
        Apply two-stage filtering to VFS map.

        Stage 1: Coherence threshold
        Stage 2: Statistical threshold (outlier removal)

        Args:
            vfs: Raw VFS map
            coherence_maps: Coherence maps for each direction

        Returns:
            Filtered VFS map
        """
        # Compute mean coherence across directions
        coherence_mean = np.mean([
            coherence_maps[d] for d in ["LR", "RL", "TB", "BT"]
        ], axis=0)

        # Stage 1: Coherence threshold
        mask_coherence = coherence_mean > self.coherence_threshold

        # Stage 2: Statistical threshold
        vfs_std = np.std(vfs)
        vfs_mean = np.mean(vfs)
        mask_statistical = np.abs(vfs - vfs_mean) < (1.5 * vfs_std)

        # Combined mask
        mask = mask_coherence & mask_statistical

        # Apply mask
        vfs_filtered = vfs.copy()
        vfs_filtered[~mask] = 0

        logging.info(f"Filtering: {np.sum(mask)} / {mask.size} pixels retained "
                    f"({100*np.sum(mask)/mask.size:.1f}%)")

        return vfs_filtered


def validate_against_reference(
    our_results: Dict[str, np.ndarray],
    reference_results: Dict[str, np.ndarray]
) -> Dict[str, float]:
    """
    Validate our analysis against MATLAB reference implementation.

    Args:
        our_results: Results from this implementation
        reference_results: Results from MATLAB reference

    Returns:
        Dictionary of correlation values for each map
    """
    correlations = {}

    for key in ['azimuth', 'elevation', 'vfs']:
        if key in our_results and key in reference_results:
            our = our_results[key].flatten()
            ref = reference_results[key].flatten()

            # Compute correlation
            corr = np.corrcoef(our, ref)[0, 1]
            correlations[key] = corr

            logging.info(f"Validation {key}: correlation = {corr:.4f}")

    return correlations
