"""
HDF5 storage for acquisition sessions.

Saves all data with complete provenance:
- Camera frames and timestamps
- Stimulus timestamps and angles
- All acquisition parameters
- Hardware configuration
"""

import h5py
import numpy as np
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
import logging

from .camera import CameraFrame
from .config import ISIConfig


def save_session(
    save_path: Path,
    camera_frames: List[CameraFrame],
    stimulus_timestamps: np.ndarray,
    stimulus_angles: np.ndarray,
    config: ISIConfig,
    metadata: Optional[Dict] = None
):
    """
    Save acquisition session to HDF5.

    Args:
        save_path: Path to HDF5 file
        camera_frames: List of captured camera frames with metadata
        stimulus_timestamps: Stimulus presentation timestamps
        stimulus_angles: Visual field angles for each stimulus frame
        config: System configuration
        metadata: Additional metadata to save
    """
    logging.info(f"Saving session to {save_path}")

    with h5py.File(save_path, 'w') as f:
        # Camera data
        camera_group = f.create_group('camera')

        # Stack frames into array
        frames_array = np.stack([cf.frame for cf in camera_frames])
        timestamps_array = np.array([cf.timestamp for cf in camera_frames])
        frame_numbers = np.array([cf.frame_number for cf in camera_frames])

        # Save with compression
        camera_group.create_dataset(
            'frames',
            data=frames_array,
            compression='gzip',
            compression_opts=4
        )
        camera_group.create_dataset('timestamps', data=timestamps_array)
        camera_group.create_dataset('frame_numbers', data=frame_numbers)

        # Camera metadata
        camera_group.attrs['num_frames'] = len(camera_frames)
        camera_group.attrs['resolution'] = frames_array.shape[1:3]
        camera_group.attrs['device_index'] = config.camera.index
        camera_group.attrs['use_hardware_timestamps'] = config.camera.use_hardware_timestamps

        # Stimulus data
        stimulus_group = f.create_group('stimulus')
        stimulus_group.create_dataset('timestamps', data=stimulus_timestamps)
        stimulus_group.create_dataset('angles', data=stimulus_angles)

        # Stimulus metadata
        stimulus_group.attrs['num_frames'] = len(stimulus_timestamps)
        stimulus_group.attrs['bar_width_deg'] = config.stimulus.bar_width_deg
        stimulus_group.attrs['background_luminance'] = config.stimulus.background_luminance

        # Display metadata
        display_group = f.create_group('display')
        display_group.attrs['distance_cm'] = config.display.distance_cm
        display_group.attrs['width_cm'] = config.display.width_cm
        display_group.attrs['height_cm'] = config.display.height_cm
        display_group.attrs['fps_measured'] = config.display.fps_measured or 0.0

        # Acquisition metadata
        acq_group = f.create_group('acquisition')
        acq_group.attrs['num_cycles'] = config.acquisition.num_cycles
        acq_group.attrs['directions'] = ','.join(config.acquisition.directions)
        acq_group.attrs['name'] = config.acquisition.name

        # Session metadata
        session_group = f.create_group('session')
        session_group.attrs['timestamp'] = datetime.now().isoformat()
        session_group.attrs['version'] = '2.0.0'

        if metadata:
            for key, value in metadata.items():
                session_group.attrs[key] = value

    logging.info(f"Session saved: {len(camera_frames)} camera frames, "
                f"{len(stimulus_timestamps)} stimulus frames")


def load_session(load_path: Path) -> Dict:
    """
    Load acquisition session from HDF5.

    Args:
        load_path: Path to HDF5 file

    Returns:
        Dictionary with all session data:
            - camera_frames: numpy array (N, H, W)
            - camera_timestamps: numpy array (N,)
            - stimulus_timestamps: numpy array (M,)
            - stimulus_angles: numpy array (M,)
            - config: Configuration parameters
            - metadata: Session metadata
    """
    logging.info(f"Loading session from {load_path}")

    with h5py.File(load_path, 'r') as f:
        # Load camera data
        camera_frames = f['camera/frames'][:]
        camera_timestamps = f['camera/timestamps'][:]

        # Load stimulus data
        stimulus_timestamps = f['stimulus/timestamps'][:]
        stimulus_angles = f['stimulus/angles'][:]

        # Load metadata
        metadata = {
            'num_camera_frames': f['camera'].attrs['num_frames'],
            'num_stimulus_frames': f['stimulus'].attrs['num_frames'],
            'resolution': f['camera'].attrs['resolution'],
            'timestamp': f['session'].attrs.get('timestamp', 'unknown'),
            'version': f['session'].attrs.get('version', 'unknown'),
        }

        # Reconstruct config (partial)
        # NOTE: Full config reconstruction would need all groups
        config_dict = {
            'camera': {
                'index': f['camera'].attrs['device_index'],
                'use_hardware_timestamps': f['camera'].attrs['use_hardware_timestamps'],
            },
            'stimulus': {
                'bar_width_deg': f['stimulus'].attrs['bar_width_deg'],
                'background_luminance': f['stimulus'].attrs['background_luminance'],
            },
            'display': {
                'distance_cm': f['display'].attrs['distance_cm'],
                'width_cm': f['display'].attrs['width_cm'],
                'height_cm': f['display'].attrs['height_cm'],
                'fps_measured': f['display'].attrs['fps_measured'],
            }
        }

    logging.info(f"Session loaded: {len(camera_frames)} camera frames, "
                f"{len(stimulus_timestamps)} stimulus frames")

    return {
        'camera_frames': camera_frames,
        'camera_timestamps': camera_timestamps,
        'stimulus_timestamps': stimulus_timestamps,
        'stimulus_angles': stimulus_angles,
        'config': config_dict,
        'metadata': metadata
    }


def save_analysis_results(
    save_path: Path,
    results: Dict[str, np.ndarray],
    config: Optional[Dict] = None
):
    """
    Save analysis results to HDF5.

    Args:
        save_path: Path to HDF5 file
        results: Dictionary of analysis results (azimuth, elevation, vfs, etc.)
        config: Optional analysis configuration
    """
    logging.info(f"Saving analysis results to {save_path}")

    with h5py.File(save_path, 'w') as f:
        # Save each result map
        for key, value in results.items():
            if isinstance(value, np.ndarray):
                f.create_dataset(key, data=value, compression='gzip')
            elif isinstance(value, dict):
                # Handle nested dictionaries (e.g., magnitude maps per direction)
                group = f.create_group(key)
                for subkey, subvalue in value.items():
                    group.create_dataset(subkey, data=subvalue, compression='gzip')

        # Save metadata
        f.attrs['timestamp'] = datetime.now().isoformat()
        f.attrs['version'] = '2.0.0'

        if config:
            for key, value in config.items():
                f.attrs[key] = value

    logging.info(f"Analysis results saved: {len(results)} maps")


def load_analysis_results(load_path: Path) -> Dict:
    """
    Load analysis results from HDF5.

    Args:
        load_path: Path to HDF5 file

    Returns:
        Dictionary with analysis results and metadata
    """
    logging.info(f"Loading analysis results from {load_path}")

    results = {}

    with h5py.File(load_path, 'r') as f:
        # Load all datasets
        def load_group(group, prefix=''):
            for key in group.keys():
                item = group[key]
                if isinstance(item, h5py.Dataset):
                    results[prefix + key] = item[:]
                elif isinstance(item, h5py.Group):
                    load_group(item, prefix=f"{key}/")

        load_group(f)

        # Load metadata
        results['metadata'] = dict(f.attrs)

    logging.info(f"Analysis results loaded: {len(results)} items")
    return results
