"""
Minimal Session Management for Stage 1

Lightweight session data management to connect pipeline stages without
implementing the full FAIR-compliant system (deferred to post-Stage 1).

This provides just enough structure to:
- Save head ring parameters from camera_focus.py
- Organize acquisition data
- Load data for analysis
- Track basic metadata

See docs/session_management_architecture.md for full system design.
"""

import json
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional, Any


class MinimalSession:
    """
    Lightweight session management for Stage 1.

    Creates a simple directory structure for organizing experimental data:

    session_dir/
    ├── session_config.json       # Basic metadata
    ├── acquisition/              # Raw acquisition data
    │   ├── camera_frames.h5
    │   └── stimulus_presentation.h5
    └── analysis/                 # Analysis results
        ├── retinotopy_results.h5
        └── figures/

    Example:
        >>> # Create session
        >>> session = MinimalSession("data/mouse_M137_P60_20251126")
        >>>
        >>> # Save head ring from camera_focus.py
        >>> session.set_head_ring(center_x=1024, center_y=1024, radius=250)
        >>>
        >>> # Get paths for acquisition
        >>> acq_dir = session.get_acquisition_dir()
        >>>
        >>> # Get paths for analysis
        >>> analysis_dir = session.get_analysis_dir()
        >>> head_ring = session.get_head_ring()
    """

    def __init__(self, session_dir: str | Path):
        """
        Initialize or load a session.

        Args:
            session_dir: Path to session directory (creates if doesn't exist)
        """
        self.session_dir = Path(session_dir)
        self.config_file = self.session_dir / "session_config.json"
        self.load_or_create()

    def load_or_create(self):
        """Load existing session config or create new one."""
        # Default structure - ensures all keys exist
        default_config = {
            'session_id': self.session_dir.name,
            'created_at': datetime.now().isoformat(),
            'last_modified': datetime.now().isoformat(),
            'preparation': {},
            'stimulus': {},
            'acquisition': {},
            'analysis': {}
        }

        if self.config_file.exists():
            with open(self.config_file, 'r') as f:
                loaded = json.load(f)
            # Merge loaded config with defaults (loaded values take precedence)
            self.config = {**default_config, **loaded}
            # Ensure nested dicts exist
            for key in ['preparation', 'stimulus', 'acquisition', 'analysis']:
                if key not in self.config or not isinstance(self.config[key], dict):
                    self.config[key] = {}
        else:
            # Create session directory
            self.session_dir.mkdir(parents=True, exist_ok=True)
            self.config = default_config
            self.save()

    def save(self):
        """Save config to JSON file."""
        self.config['last_modified'] = datetime.now().isoformat()
        with open(self.config_file, 'w') as f:
            json.dump(self.config, f, indent=2)

    def set_head_ring(self, center_x: int, center_y: int, radius: int):
        """
        Save head ring circle parameters from camera_focus.py.

        Args:
            center_x: Circle center X coordinate (pixels)
            center_y: Circle center Y coordinate (pixels)
            radius: Circle radius (pixels)
        """
        self.config['preparation']['head_ring'] = {
            'center_x': int(center_x),
            'center_y': int(center_y),
            'radius': int(radius),
            'timestamp': datetime.now().isoformat()
        }
        self.save()
        print(f"Head ring saved: center=({center_x}, {center_y}), radius={radius}")

    def get_head_ring(self) -> Optional[Dict[str, int]]:
        """
        Get saved head ring parameters.

        Returns:
            Dictionary with 'center_x', 'center_y', 'radius' or None if not set
        """
        return self.config['preparation'].get('head_ring')

    def set_camera_settings(self, exposure_us: float, roi: Dict[str, int] = None):
        """
        Save camera calibration settings.

        Args:
            exposure_us: Exposure time in microseconds
            roi: Optional ROI dict with 'x', 'y', 'width', 'height'
        """
        self.config['preparation']['camera'] = {
            'exposure_us': float(exposure_us),
            'roi': roi,
            'timestamp': datetime.now().isoformat()
        }
        self.save()

    def get_camera_settings(self) -> Optional[Dict]:
        """Get saved camera settings."""
        return self.config['preparation'].get('camera')

    def set_stimulus_params(self, params: Dict[str, Any]):
        """
        Save stimulus generation parameters.

        Args:
            params: Stimulus parameters dictionary
        """
        self.config['stimulus'] = {
            'params': params,
            'generated_at': datetime.now().isoformat()
        }
        self.save()

    def get_stimulus_params(self) -> Optional[Dict]:
        """Get saved stimulus parameters."""
        return self.config['stimulus'].get('params')

    def set_acquisition_params(self, params: Dict[str, Any]):
        """
        Save acquisition parameters.

        Args:
            params: Acquisition parameters (cycles, baseline, etc.)
        """
        self.config['acquisition'] = {
            'params': params,
            'acquired_at': datetime.now().isoformat()
        }
        self.save()

    def get_acquisition_params(self) -> Optional[Dict]:
        """Get saved acquisition parameters."""
        return self.config['acquisition'].get('params')

    def set_analysis_params(self, params: Dict[str, Any]):
        """
        Save analysis parameters.

        Args:
            params: Analysis parameters (thresholds, smoothing, etc.)
        """
        self.config['analysis'] = {
            'params': params,
            'analyzed_at': datetime.now().isoformat()
        }
        self.save()

    def get_analysis_params(self) -> Optional[Dict]:
        """Get saved analysis parameters."""
        return self.config['analysis'].get('params')

    def get_acquisition_dir(self) -> Path:
        """
        Get directory for acquisition data.

        Returns:
            Path to acquisition directory (creates if doesn't exist)
        """
        acq_dir = self.session_dir / "acquisition"
        acq_dir.mkdir(exist_ok=True)
        return acq_dir

    def get_analysis_dir(self) -> Path:
        """
        Get directory for analysis results.

        Returns:
            Path to analysis directory (creates if doesn't exist)
        """
        analysis_dir = self.session_dir / "analysis"
        analysis_dir.mkdir(exist_ok=True)
        return analysis_dir

    def get_figures_dir(self) -> Path:
        """
        Get directory for analysis figures.

        Returns:
            Path to figures directory (creates if doesn't exist)
        """
        figures_dir = self.get_analysis_dir() / "figures"
        figures_dir.mkdir(exist_ok=True)
        return figures_dir

    def get_stimulus_library_dir(self) -> Path:
        """
        Get directory for stimulus library.

        Returns:
            Path to stimulus library directory (creates if doesn't exist)
        """
        stim_dir = self.session_dir / "stimulus"
        stim_dir.mkdir(exist_ok=True)
        return stim_dir

    def print_summary(self):
        """Print session summary."""
        print(f"\n{'='*60}")
        print(f"Session: {self.config['session_id']}")
        print(f"{'='*60}")
        print(f"Created: {self.config['created_at']}")
        print(f"Modified: {self.config['last_modified']}")
        print(f"Location: {self.session_dir.absolute()}")
        print()

        # Head ring
        head_ring = self.get_head_ring()
        if head_ring:
            print(f"Head Ring: center=({head_ring['center_x']}, {head_ring['center_y']}), "
                  f"radius={head_ring['radius']}")
        else:
            print("Head Ring: Not set")

        # Acquisition
        if self.config['acquisition'].get('acquired_at'):
            print(f"Acquisition: {self.config['acquisition']['acquired_at']}")
        else:
            print("Acquisition: Not run")

        # Analysis
        if self.config['analysis'].get('analyzed_at'):
            print(f"Analysis: {self.config['analysis']['analyzed_at']}")
        else:
            print("Analysis: Not run")

        print(f"{'='*60}\n")

    @staticmethod
    def create_session_id(animal_id: str, age: str, note: str = "") -> str:
        """
        Generate standard session ID.

        Args:
            animal_id: Animal identifier (e.g., "M137")
            age: Animal age (e.g., "P60")
            note: Optional note (e.g., "V1mapping")

        Returns:
            Session ID string (e.g., "mouse_M137_P60_20251126_143022" or
                               "mouse_M137_P60_20251126_143022_V1mapping")
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        session_id = f"mouse_{animal_id}_{age}_{timestamp}"
        if note:
            session_id += f"_{note}"
        return session_id


def main():
    """Example usage."""
    import argparse

    parser = argparse.ArgumentParser(description="Minimal session management")
    parser.add_argument("session_dir", help="Session directory")
    parser.add_argument("--create", metavar="ANIMAL_ID",
                       help="Create new session with animal ID (e.g., M137)")
    parser.add_argument("--age", default="P60", help="Animal age (default: P60)")
    parser.add_argument("--note", default="", help="Optional session note")
    parser.add_argument("--summary", action="store_true", help="Print session summary")

    args = parser.parse_args()

    if args.create:
        # Create new session with generated ID
        session_id = MinimalSession.create_session_id(args.create, args.age, args.note)
        session_dir = Path(args.session_dir) / session_id
        print(f"Creating session: {session_id}")
        session = MinimalSession(session_dir)
        session.print_summary()
    else:
        # Load existing session
        session = MinimalSession(args.session_dir)
        if args.summary:
            session.print_summary()
        else:
            print(f"Session loaded: {session.session_dir}")
            print(f"Use --summary to see details")


if __name__ == "__main__":
    main()
