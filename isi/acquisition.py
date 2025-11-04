"""
Acquisition orchestration.

Coordinates camera capture and stimulus presentation during acquisition.
Implements the full sequence: baseline → sweeps → baseline.

CRITICAL: Camera and stimulus run completely independently.
No synchronization during run - only post-hoc timestamp matching.
"""

import logging
from typing import Optional, Dict, List
from dataclasses import dataclass
import numpy as np

from .camera import CameraThread, CameraFrame
from .stimulus import StimulusThread, StimulusLibrary
from .config import ISIConfig


@dataclass
class AcquisitionPhase:
    """Single phase of acquisition sequence"""
    name: str  # e.g., "baseline_initial", "LR_sweep_1", "between"
    phase_type: str  # "baseline", "sweep", "between"
    direction: Optional[str] = None  # For sweep phases
    num_frames: Optional[int] = None  # Number of frames to present


class Acquisition:
    """
    Orchestrates acquisition sequence.

    Sequence:
    1. Initial baseline (N frames of gray)
    2. For each direction (LR, RL, TB, BT):
        For each cycle:
            - Sweep (N frames, direction-specific)
            - Between (M frames of gray)
    3. Final baseline (N frames of gray)

    Camera runs continuously throughout.
    Stimulus presents frames according to sequence.
    All timing is frame-based, not time-based.
    """

    def __init__(
        self,
        camera_thread: CameraThread,
        stimulus_thread: StimulusThread,
        stimulus_library: StimulusLibrary,
        config: ISIConfig
    ):
        self.camera_thread = camera_thread
        self.stimulus_thread = stimulus_thread
        self.stimulus_library = stimulus_library
        self.config = config

        self.phases: List[AcquisitionPhase] = []
        self.current_phase_index = 0
        self.is_running = False

    def build_sequence(self):
        """
        Build acquisition sequence based on configuration.

        Creates list of phases to execute.
        """
        self.phases = []

        # Get measured display FPS
        display_fps = self.config.display.fps_measured
        if display_fps is None:
            raise ValueError("Display FPS not measured. Please run display detection first.")

        # Convert durations to frame counts
        baseline_frames = int(self.config.stimulus.baseline_duration_sec * display_fps)
        interval_frames = int(self.config.stimulus.interval_duration_sec * display_fps)

        # Phase 1: Initial baseline
        self.phases.append(AcquisitionPhase(
            name="baseline_initial",
            phase_type="baseline",
            num_frames=baseline_frames
        ))

        # Phase 2-5: Sweeps for each direction
        for direction in self.config.acquisition.directions:
            for cycle in range(self.config.acquisition.num_cycles):
                # Determine frame count for this direction
                if direction in ["LR", "RL"]:
                    num_frames = self.stimulus_library.frames_per_sweep_LR
                else:  # TB, BT
                    num_frames = self.stimulus_library.frames_per_sweep_TB

                # Sweep phase
                self.phases.append(AcquisitionPhase(
                    name=f"{direction}_sweep_{cycle+1}",
                    phase_type="sweep",
                    direction=direction,
                    num_frames=num_frames
                ))

                # Between phase (except after last sweep)
                if not (direction == self.config.acquisition.directions[-1] and
                        cycle == self.config.acquisition.num_cycles - 1):
                    self.phases.append(AcquisitionPhase(
                        name=f"between_after_{direction}_{cycle+1}",
                        phase_type="between",
                        num_frames=interval_frames
                    ))

        # Phase 6: Final baseline
        self.phases.append(AcquisitionPhase(
            name="baseline_final",
            phase_type="baseline",
            num_frames=baseline_frames
        ))

        total_phases = len(self.phases)
        total_frames = sum(p.num_frames for p in self.phases if p.num_frames)
        logging.info(f"Acquisition sequence built: {total_phases} phases, "
                    f"~{total_frames} total stimulus frames")

    def run(self):
        """
        Execute acquisition sequence.

        Returns when complete or aborted.
        """
        if not self.phases:
            logging.error("No acquisition sequence built")
            return

        self.is_running = True
        logging.info("Starting acquisition")

        # Start camera capture
        self.camera_thread.start_capture()

        # Execute each phase
        for i, phase in enumerate(self.phases):
            if not self.is_running:
                logging.info("Acquisition aborted")
                break

            self.current_phase_index = i
            logging.info(f"Phase {i+1}/{len(self.phases)}: {phase.name}")

            if phase.phase_type == "baseline":
                self._execute_baseline(phase)
            elif phase.phase_type == "sweep":
                self._execute_sweep(phase)
            elif phase.phase_type == "between":
                self._execute_between(phase)

        # Stop camera capture
        self.camera_thread.stop_capture()

        self.is_running = False
        logging.info("Acquisition complete")

    def _execute_baseline(self, phase: AcquisitionPhase):
        """Execute baseline phase (gray screen)"""
        logging.info(f"_execute_baseline: {phase.name}, num_frames={phase.num_frames}")
        luminance = self.config.stimulus.background_luminance
        logging.info(f"  luminance={luminance}")
        logging.info(f"  Calling stimulus_thread.present_background...")
        self.stimulus_thread.present_background(
            num_frames=phase.num_frames,
            luminance=luminance
        )
        logging.info(f"  present_background returned successfully")

    def _execute_sweep(self, phase: AcquisitionPhase):
        """Execute sweep phase"""
        self.stimulus_thread.present_sweep(
            direction=phase.direction,
            num_frames=phase.num_frames
        )

    def _execute_between(self, phase: AcquisitionPhase):
        """Execute between-sweep phase (gray screen)"""
        luminance = self.config.stimulus.background_luminance
        self.stimulus_thread.present_background(
            num_frames=phase.num_frames,
            luminance=luminance
        )

    def abort(self):
        """Abort acquisition"""
        self.is_running = False
        logging.warning("Acquisition aborted by user")

    def get_results(self) -> Dict:
        """
        Get acquisition results.

        Returns:
            Dictionary with camera frames, timestamps, and stimulus timestamps
        """
        camera_frames = self.camera_thread.get_all_frames()
        camera_timestamps = self.camera_thread.get_frame_timestamps()
        stimulus_timestamps = self.stimulus_thread.get_timestamps()

        return {
            'camera_frames': camera_frames,
            'camera_timestamps': camera_timestamps,
            'stimulus_timestamps': stimulus_timestamps,
            'config': self.config,
            'phases': self.phases
        }
