"""
Main application entry point and GUI window.

This module contains:
- MainWindow: Single unified panel showing all controls
- Application setup and lifecycle management
"""

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGroupBox, QPushButton, QLabel, QComboBox, QSpinBox, QDoubleSpinBox,
    QProgressBar, QTextEdit, QFileDialog, QMessageBox, QCheckBox, QLineEdit
)
from PyQt6.QtCore import Qt, pyqtSignal, pyqtSlot, QThread, QTimer
from PyQt6.QtGui import QImage, QPixmap
import numpy as np
import sys
import logging
from typing import Optional
from pathlib import Path
import time
from datetime import datetime

from .stimulus import StimulusGenerator, StimulusLibrary, StimulusThread, StimulusWindow
from .acquisition import Acquisition
from .camera import CameraThread
from .config import ISIConfig


class MainWindow(QMainWindow):
    """
    Main application window with unified single-panel interface.

    Layout:
    - Stimulus section (generation, preview, library management)
    - Camera section (device selection, preview, connection)
    - Acquisition section (parameters, recording controls, progress)
    - Analysis section (session loading, processing, results)
    - Status/log area at bottom

    All state is visible at once - no tabs, no hidden state.
    """

    def __init__(self):
        super().__init__()
        self.setWindowTitle("KimLab ISI - Retinotopic Mapping")
        self.setMinimumSize(1200, 800)

        # Initialize configuration (load from file if exists, otherwise use defaults)
        # Save config in project root for version control and portability
        self.config_file = Path(__file__).parent.parent / "isi_config.json"

        if self.config_file.exists():
            try:
                self.config = ISIConfig.load(self.config_file)
                logging.info(f"Loaded configuration from {self.config_file}")
            except Exception as e:
                logging.warning(f"Failed to load config, using defaults: {e}")
                self.config = ISIConfig()
        else:
            self.config = ISIConfig()
            logging.info("Using default configuration")

        # Detect ALL available displays (ALWAYS refresh on startup, never persist)
        from PyQt6.QtGui import QGuiApplication
        self.available_screens = QGuiApplication.screens()

        # Use index from config if set, otherwise use first display
        # (but user should explicitly select in UI)
        if self.config.display.index is not None:
            self.selected_screen_index = self.config.display.index
        else:
            self.selected_screen_index = 0  # Temporary default until user selects
            logging.warning("No display selected in config - using first display. Please select correct display in Monitor Configuration.")

        logging.info(f"Detected {len(self.available_screens)} display(s)")
        for i, screen in enumerate(self.available_screens):
            geom = screen.geometry()
            fps = screen.refreshRate()
            logging.info(f"  Display {i}: {geom.width()}x{geom.height()} at ({geom.x()}, {geom.y()}), {fps}Hz")

        # Get selected screen dimensions and refresh rate
        selected_screen = self.available_screens[self.selected_screen_index]
        screen_geometry = selected_screen.geometry()
        self.screen_width_px = screen_geometry.width()
        self.screen_height_px = screen_geometry.height()
        self.screen_fps = selected_screen.refreshRate()  # Hz

        # Save measured FPS to config
        self.config.display.fps_measured = self.screen_fps
        divisor = self.config.display.target_fps_divisor
        effective_fps = self.screen_fps / divisor
        logging.info(f"Display: {self.screen_fps:.1f} Hz native, target: {effective_fps:.1f} Hz (divisor: {divisor}x)")

        # Initialize FOV (will be 0 if monitor dimensions not set)
        self.screen_width_deg = 0.0
        self.screen_height_deg = 0.0

        # Calculate screen dimensions in degrees (will be recalculated when monitor params change)
        self._update_screen_fov()

        # Detect available cameras (ALWAYS refresh on startup, never persist)
        self.available_cameras = self._detect_cameras()

        # Initialize components
        self.stimulus_generator = StimulusGenerator()
        self.stimulus_library: Optional[StimulusLibrary] = None

        self.camera_thread = None
        self.stimulus_thread = None
        self.stimulus_window = None
        self.acquisition = None

        self._setup_menu()
        self._setup_ui()
        self._connect_signals()

        logging.info("Application started")

    def _setup_menu(self):
        """Create menu bar"""
        menubar = self.menuBar()

        # File menu
        file_menu = menubar.addMenu("File")

        exit_action = file_menu.addAction("Exit")
        exit_action.triggered.connect(self.close)

    def _update_screen_fov(self):
        """Calculate screen field of view from physical dimensions and distance"""
        import numpy as np

        # Check if monitor dimensions are set
        if (self.config.display.width_cm is None or
            self.config.display.height_cm is None):
            self.screen_width_deg = 0.0
            self.screen_height_deg = 0.0
            logging.warning("Monitor dimensions not set - please enter width and height in cm")

            # Update info label if it exists
            if hasattr(self, 'screen_info_label'):
                self.screen_info_label.setText(
                    f"Detected: {self.screen_width_px}×{self.screen_height_px} px, "
                    f"⚠️ Please set monitor dimensions"
                )
                self.screen_info_label.setStyleSheet("color: orange; font-size: 10px;")

            # Update FOV fields
            if hasattr(self, 'screen_fov_width_field'):
                self.screen_fov_width_field.setText("Not set")
                self.screen_fov_height_field.setText("Not set")

            return

        self.screen_width_deg = float(2 * np.rad2deg(np.arctan(
            self.config.display.width_cm / (2 * self.config.display.distance_cm)
        )))
        self.screen_height_deg = float(2 * np.rad2deg(np.arctan(
            self.config.display.height_cm / (2 * self.config.display.distance_cm)
        )))
        logging.info(f"Screen field of view: {self.screen_width_deg:.1f}° x {self.screen_height_deg:.1f}°")

        # Update info label if it exists
        if hasattr(self, 'screen_info_label'):
            self.screen_info_label.setText(
                f"Detected: {self.screen_width_px}×{self.screen_height_px} px, "
                f"FOV: {self.screen_width_deg:.1f}°×{self.screen_height_deg:.1f}°"
            )
            self.screen_info_label.setStyleSheet("color: gray; font-size: 10px;")

        # Update FOV fields
        if hasattr(self, 'screen_fov_width_field'):
            self.screen_fov_width_field.setText(f"{self.screen_width_deg:.1f}")
            self.screen_fov_height_field.setText(f"{self.screen_height_deg:.1f}")

    def _detect_cameras(self):
        """Detect available cameras using OpenCV"""
        import cv2
        import os

        available_cameras = []

        logging.info("Detecting cameras...")

        # Suppress OpenCV warnings about non-existent cameras
        old_env = os.environ.get('OPENCV_LOG_LEVEL')
        os.environ['OPENCV_LOG_LEVEL'] = 'ERROR'

        try:
            # Try to open cameras at indices 0-9
            for index in range(10):
                cap = cv2.VideoCapture(index)
                if cap.isOpened():
                    # Get camera info
                    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                    fps = cap.get(cv2.CAP_PROP_FPS)

                    available_cameras.append({
                        'index': index,
                        'name': f"Camera {index} ({width}×{height})",
                        'width': width,
                        'height': height,
                        'fps': fps
                    })

                    logging.info(f"  Found Camera {index}: {width}×{height} @ {fps:.1f} FPS")
                    cap.release()
        finally:
            # Restore OpenCV log level
            if old_env is not None:
                os.environ['OPENCV_LOG_LEVEL'] = old_env
            else:
                os.environ.pop('OPENCV_LOG_LEVEL', None)

        if not available_cameras:
            logging.warning("No cameras detected")
        else:
            logging.info(f"Detected {len(available_cameras)} camera(s)")

        return available_cameras

    def _setup_ui(self):
        """Create and layout all UI components"""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)

        # Left side: All controls
        left_panel = QVBoxLayout()

        # Top row: Monitor config, Camera controls, and Stimulus
        top_row = QHBoxLayout()
        top_row.addWidget(self._create_status_group())
        top_row.addWidget(self._create_camera_group())
        top_row.addWidget(self._create_stimulus_group())
        left_panel.addLayout(top_row)

        # Acquisition section
        left_panel.addWidget(self._create_acquisition_group())

        # Analysis section
        left_panel.addWidget(self._create_analysis_group())

        # Log area at bottom
        left_panel.addWidget(self._create_log_area())

        main_layout.addLayout(left_panel, 1)  # Expands to fill available space

        # Right side: Preview panels (camera + stimulus) - sized to content, right-aligned
        right_panel = QVBoxLayout()
        right_panel.addWidget(self._create_camera_preview(), 0, Qt.AlignmentFlag.AlignRight)
        right_panel.addWidget(self._create_stimulus_preview(), 0, Qt.AlignmentFlag.AlignRight)
        right_panel.addStretch()
        main_layout.addLayout(right_panel, 0)  # Stretch factor 0 = sizes to content, doesn't expand

    def _create_camera_preview(self):
        """Camera preview panel - ALWAYS SQUARE, cropped and centered

        Constraints:
        - ALWAYS square aspect ratio (enforced)
        - Maximum height: 50% of window height
        - Maximum width: 50% of window width
        - Dynamically resizes with window
        """
        from PyQt6.QtWidgets import QSizePolicy

        # Custom QLabel subclass that enforces square aspect ratio
        class SquareLabel(QLabel):
            def __init__(self, parent=None):
                super().__init__(parent)

            def heightForWidth(self, width):
                """Always return height equal to width (square)"""
                return width

            def hasHeightForWidth(self):
                """Enable height-for-width policy"""
                return True

        group = QGroupBox("Camera Preview")
        # Set size policy on the group box itself to not expand
        group.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum)
        layout = QVBoxLayout()
        layout.setContentsMargins(5, 5, 5, 5)

        # Preview label (will display camera frames) - ALWAYS SQUARE
        self.camera_preview_label = SquareLabel()
        self.camera_preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.camera_preview_label.setStyleSheet("background-color: black; border: 1px solid gray;")
        self.camera_preview_label.setMinimumSize(200, 200)  # Minimum square size
        # Use Fixed horizontal policy to prevent expanding beyond max
        self.camera_preview_label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.camera_preview_label.setScaledContents(False)
        self.camera_preview_label.setText("No camera connected")
        layout.addWidget(self.camera_preview_label, 0, Qt.AlignmentFlag.AlignTop)

        # Status displays
        self.camera_capture_fps_label = QLabel("Capture: -- FPS")
        self.camera_capture_fps_label.setStyleSheet("color: #4CAF50; font-size: 10px;")
        layout.addWidget(self.camera_capture_fps_label)

        self.camera_preview_fps_label = QLabel("Preview: -- FPS")
        self.camera_preview_fps_label.setStyleSheet("color: gray; font-size: 10px;")
        layout.addWidget(self.camera_preview_fps_label)

        group.setLayout(layout)
        return group

    def _create_stimulus_preview(self):
        """Stimulus preview panel - shows what's on presentation display

        Width matches camera preview, height maintains screen aspect ratio
        """
        from PyQt6.QtWidgets import QSizePolicy

        group = QGroupBox("Stimulus Preview")
        group.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum)
        layout = QVBoxLayout()
        layout.setContentsMargins(5, 5, 5, 5)

        # Preview label (will display stimulus frames)
        self.stimulus_preview_label = QLabel()
        self.stimulus_preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stimulus_preview_label.setStyleSheet("background-color: #333; border: 1px solid gray;")
        self.stimulus_preview_label.setMinimumSize(150, 100)
        self.stimulus_preview_label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.stimulus_preview_label.setScaledContents(True)
        self.stimulus_preview_label.setText("No stimulus")
        layout.addWidget(self.stimulus_preview_label)

        # Status displays
        self.stimulus_presentation_fps_label = QLabel("Presentation: -- FPS")
        self.stimulus_presentation_fps_label.setStyleSheet("color: #4CAF50; font-size: 10px;")
        layout.addWidget(self.stimulus_presentation_fps_label)

        self.stimulus_preview_fps_label = QLabel("Preview: -- FPS")
        self.stimulus_preview_fps_label.setStyleSheet("color: gray; font-size: 10px;")
        layout.addWidget(self.stimulus_preview_fps_label)

        self.stimulus_status_label = QLabel("Direction: -- | Frame: --/-- | Cycle: --/-- | Angle: --°")
        self.stimulus_status_label.setStyleSheet("color: #2196F3; font-size: 10px;")
        layout.addWidget(self.stimulus_status_label)

        group.setLayout(layout)
        return group

    def _create_stimulus_group(self):
        """Stimulus generation and library controls"""
        group = QGroupBox("Stimulus")
        layout = QVBoxLayout()

        # Row 1: Bar width, drift speed, checker size
        params_row1 = QHBoxLayout()
        params_row1.addWidget(QLabel("Bar Width (°):"))
        self.bar_width_spin = QDoubleSpinBox()
        self.bar_width_spin.setRange(0.1, 180.0)
        self.bar_width_spin.setValue(self.config.stimulus.bar_width_deg)
        self.bar_width_spin.setSingleStep(1.0)
        self.bar_width_spin.valueChanged.connect(self._on_stimulus_params_changed)
        params_row1.addWidget(self.bar_width_spin)

        params_row1.addWidget(QLabel("Drift Speed (°/s):"))
        self.drift_speed_spin = QDoubleSpinBox()
        self.drift_speed_spin.setRange(0.01, 1000.0)
        self.drift_speed_spin.setValue(self.config.stimulus.drift_speed_deg_per_sec)
        self.drift_speed_spin.setSingleStep(0.5)
        self.drift_speed_spin.setDecimals(2)
        self.drift_speed_spin.valueChanged.connect(self._on_stimulus_params_changed)
        params_row1.addWidget(self.drift_speed_spin)

        params_row1.addStretch()
        layout.addLayout(params_row1)

        # Row 2: Checker size, strobe rate
        params_row2 = QHBoxLayout()
        params_row2.addWidget(QLabel("Checker Size (°):"))
        self.checker_size_spin = QDoubleSpinBox()
        self.checker_size_spin.setRange(0.1, 180.0)
        self.checker_size_spin.setValue(self.config.stimulus.checker_size_deg)
        self.checker_size_spin.setSingleStep(1.0)
        self.checker_size_spin.setDecimals(1)
        self.checker_size_spin.valueChanged.connect(self._on_stimulus_params_changed)
        params_row2.addWidget(self.checker_size_spin)

        params_row2.addWidget(QLabel("Strobe Rate (Hz):"))
        self.strobe_rate_spin = QDoubleSpinBox()
        self.strobe_rate_spin.setRange(0.01, 100.0)
        self.strobe_rate_spin.setValue(self.config.stimulus.strobe_frequency_hz)
        self.strobe_rate_spin.setSingleStep(0.1)
        self.strobe_rate_spin.setDecimals(2)
        self.strobe_rate_spin.valueChanged.connect(self._on_stimulus_params_changed)
        params_row2.addWidget(self.strobe_rate_spin)

        params_row2.addStretch()
        layout.addLayout(params_row2)

        # Buttons row
        buttons_layout = QHBoxLayout()
        self.generate_btn = QPushButton("Generate")
        self.generate_btn.clicked.connect(self._on_generate_stimulus)
        buttons_layout.addWidget(self.generate_btn)

        self.save_library_btn = QPushButton("Save")
        self.save_library_btn.setEnabled(False)
        self.save_library_btn.clicked.connect(self._on_save_library)
        buttons_layout.addWidget(self.save_library_btn)

        self.load_library_btn = QPushButton("Load")
        self.load_library_btn.clicked.connect(self._on_load_library)
        buttons_layout.addWidget(self.load_library_btn)

        buttons_layout.addStretch()
        layout.addLayout(buttons_layout)

        # Status label
        self.stimulus_status = QLabel("No stimulus loaded")
        layout.addWidget(self.stimulus_status)

        # Progress bar
        self.stimulus_progress = QProgressBar()
        self.stimulus_progress.setVisible(False)
        layout.addWidget(self.stimulus_progress)

        group.setLayout(layout)
        return group

    def _create_status_group(self):
        """System status and monitor configuration"""
        group = QGroupBox("Monitor Configuration")
        layout = QVBoxLayout()

        # Display selector (refreshed on every startup)
        display_row = QHBoxLayout()
        display_row.addWidget(QLabel("Display:"))
        display_row.addStretch()
        self.display_selector = QComboBox()
        for i, screen in enumerate(self.available_screens):
            geom = screen.geometry()
            self.display_selector.addItem(f"Display {i} ({geom.width()}×{geom.height()})", i)
        self.display_selector.setCurrentIndex(self.selected_screen_index)
        self.display_selector.currentIndexChanged.connect(self._on_display_changed)
        display_row.addWidget(self.display_selector)
        layout.addLayout(display_row)

        # Monitor physical parameters
        monitor_row1 = QHBoxLayout()
        monitor_row1.addWidget(QLabel("Distance (cm):"))
        monitor_row1.addStretch()
        self.monitor_distance_spin = QDoubleSpinBox()
        self.monitor_distance_spin.setRange(1.0, 200.0)
        self.monitor_distance_spin.setValue(self.config.display.distance_cm)
        self.monitor_distance_spin.setSingleStep(0.1)
        self.monitor_distance_spin.setDecimals(1)
        self.monitor_distance_spin.valueChanged.connect(self._on_monitor_params_changed)
        monitor_row1.addWidget(self.monitor_distance_spin)
        layout.addLayout(monitor_row1)

        monitor_row2 = QHBoxLayout()
        monitor_row2.addWidget(QLabel("W (cm):"))
        self.monitor_width_spin = QDoubleSpinBox()
        self.monitor_width_spin.setRange(1.0, 500.0)
        self.monitor_width_spin.setValue(self.config.display.width_cm if self.config.display.width_cm is not None else 1.0)
        self.monitor_width_spin.setSingleStep(0.1)
        self.monitor_width_spin.setDecimals(2)
        self.monitor_width_spin.setSpecialValueText("Not set")  # Show "Not set" when at minimum
        self.monitor_width_spin.valueChanged.connect(self._on_monitor_params_changed)
        monitor_row2.addWidget(self.monitor_width_spin)

        monitor_row2.addWidget(QLabel("H (cm):"))
        self.monitor_height_spin = QDoubleSpinBox()
        self.monitor_height_spin.setRange(1.0, 500.0)
        self.monitor_height_spin.setValue(self.config.display.height_cm if self.config.display.height_cm is not None else 1.0)
        self.monitor_height_spin.setSingleStep(0.1)
        self.monitor_height_spin.setDecimals(2)
        self.monitor_height_spin.setSpecialValueText("Not set")  # Show "Not set" when at minimum
        self.monitor_height_spin.valueChanged.connect(self._on_monitor_params_changed)
        monitor_row2.addWidget(self.monitor_height_spin)
        layout.addLayout(monitor_row2)

        # Monitor angles
        monitor_row3 = QHBoxLayout()
        monitor_row3.addWidget(QLabel("H Angle (°):"))
        self.monitor_angle_h_spin = QDoubleSpinBox()
        self.monitor_angle_h_spin.setRange(-180.0, 180.0)
        self.monitor_angle_h_spin.setValue(self.config.display.angle_horizontal_deg)
        self.monitor_angle_h_spin.setSingleStep(1.0)
        self.monitor_angle_h_spin.setDecimals(1)
        self.monitor_angle_h_spin.valueChanged.connect(self._on_monitor_params_changed)
        monitor_row3.addWidget(self.monitor_angle_h_spin)

        monitor_row3.addWidget(QLabel("V Angle (°):"))
        self.monitor_angle_v_spin = QDoubleSpinBox()
        self.monitor_angle_v_spin.setRange(-90.0, 90.0)
        self.monitor_angle_v_spin.setValue(self.config.display.angle_vertical_deg)
        self.monitor_angle_v_spin.setSingleStep(1.0)
        self.monitor_angle_v_spin.setDecimals(1)
        self.monitor_angle_v_spin.valueChanged.connect(self._on_monitor_params_changed)
        monitor_row3.addWidget(self.monitor_angle_v_spin)
        layout.addLayout(monitor_row3)

        # Resolution display (read-only) - width and height
        monitor_row4 = QHBoxLayout()
        monitor_row4.addWidget(QLabel("Res W (px):"))
        self.screen_resolution_width_field = QLineEdit()
        self.screen_resolution_width_field.setReadOnly(True)
        self.screen_resolution_width_field.setText(f"{self.screen_width_px}")
        self.screen_resolution_width_field.setMaximumWidth(80)
        monitor_row4.addWidget(self.screen_resolution_width_field)

        monitor_row4.addWidget(QLabel("H (px):"))
        self.screen_resolution_height_field = QLineEdit()
        self.screen_resolution_height_field.setReadOnly(True)
        self.screen_resolution_height_field.setText(f"{self.screen_height_px}")
        self.screen_resolution_height_field.setMaximumWidth(80)
        monitor_row4.addWidget(self.screen_resolution_height_field)
        layout.addLayout(monitor_row4)

        # FOV display (read-only) - width and height
        monitor_row5 = QHBoxLayout()
        monitor_row5.addWidget(QLabel("FOV W (°):"))
        self.screen_fov_width_field = QLineEdit()
        self.screen_fov_width_field.setReadOnly(True)
        if self.screen_width_deg > 0:
            self.screen_fov_width_field.setText(f"{self.screen_width_deg:.1f}")
        else:
            self.screen_fov_width_field.setText("Not set")
        self.screen_fov_width_field.setMaximumWidth(80)
        monitor_row5.addWidget(self.screen_fov_width_field)

        monitor_row5.addWidget(QLabel("H (°):"))
        self.screen_fov_height_field = QLineEdit()
        self.screen_fov_height_field.setReadOnly(True)
        if self.screen_height_deg > 0:
            self.screen_fov_height_field.setText(f"{self.screen_height_deg:.1f}")
        else:
            self.screen_fov_height_field.setText("Not set")
        self.screen_fov_height_field.setMaximumWidth(80)
        monitor_row5.addWidget(self.screen_fov_height_field)
        layout.addLayout(monitor_row5)

        # Scale factor (on its own line since it doesn't have a natural pair)
        monitor_row6 = QHBoxLayout()
        monitor_row6.addWidget(QLabel("Scale Factor:"))
        monitor_row6.addStretch()
        self.scale_factor_spin = QDoubleSpinBox()
        self.scale_factor_spin.setRange(0.1, 2.0)
        self.scale_factor_spin.setValue(self.config.display.scale_factor)
        self.scale_factor_spin.setSingleStep(0.1)
        self.scale_factor_spin.setDecimals(2)
        self.scale_factor_spin.valueChanged.connect(self._on_monitor_params_changed)
        monitor_row6.addWidget(self.scale_factor_spin)
        layout.addLayout(monitor_row6)

        # Target FPS divisor (VSync control)
        monitor_row7 = QHBoxLayout()
        monitor_row7.addWidget(QLabel("Target FPS:"))
        monitor_row7.addStretch()
        self.target_fps_divisor_combo = QComboBox()
        # Populate options based on detected refresh rate
        fps = self.screen_fps if self.screen_fps > 0 else 60.0
        self.target_fps_divisor_combo.addItem(f"1x ({fps:.0f} Hz)", 1)
        self.target_fps_divisor_combo.addItem(f"1/2x ({fps/2:.0f} Hz)", 2)
        self.target_fps_divisor_combo.addItem(f"1/3x ({fps/3:.0f} Hz)", 3)
        self.target_fps_divisor_combo.addItem(f"1/4x ({fps/4:.0f} Hz)", 4)
        # Set current value
        current_divisor = self.config.display.target_fps_divisor
        index = self.target_fps_divisor_combo.findData(current_divisor)
        if index >= 0:
            self.target_fps_divisor_combo.setCurrentIndex(index)
        self.target_fps_divisor_combo.currentIndexChanged.connect(self._on_target_fps_changed)
        self.target_fps_divisor_combo.setToolTip(
            "VSync frame rate divisor. Lower rates provide more headroom.\n"
            "IMPORTANT: Requires application restart to take effect."
        )
        monitor_row7.addWidget(self.target_fps_divisor_combo)
        layout.addLayout(monitor_row7)

        group.setLayout(layout)
        return group

    def _create_camera_group(self):
        """Camera controls and preview"""
        group = QGroupBox("Camera")
        layout = QVBoxLayout()

        # Row 1: Camera device dropdown
        device_row = QHBoxLayout()
        device_row.addWidget(QLabel("Device:"))
        device_row.addStretch()
        self.camera_selector = QComboBox()

        # Populate with detected cameras (refreshed on startup)
        if self.available_cameras:
            for cam in self.available_cameras:
                self.camera_selector.addItem(cam['name'], cam['index'])
        else:
            self.camera_selector.addItem("No cameras detected", -1)

        device_row.addWidget(self.camera_selector)
        layout.addLayout(device_row)

        # Row 2: Connect/Disconnect buttons
        buttons_row = QHBoxLayout()
        self.camera_connect_btn = QPushButton("Connect")
        self.camera_connect_btn.clicked.connect(self._on_camera_connect)
        buttons_row.addWidget(self.camera_connect_btn)

        self.camera_disconnect_btn = QPushButton("Disconnect")
        self.camera_disconnect_btn.setEnabled(False)
        self.camera_disconnect_btn.clicked.connect(self._on_camera_disconnect)
        buttons_row.addWidget(self.camera_disconnect_btn)

        buttons_row.addStretch()
        layout.addLayout(buttons_row)

        # Row 3: Resolution (read-only) - width and height
        resolution_row = QHBoxLayout()
        resolution_row.addWidget(QLabel("Res W (px):"))
        self.camera_resolution_width_field = QLineEdit()
        self.camera_resolution_width_field.setReadOnly(True)
        if self.config.camera.width_px:
            self.camera_resolution_width_field.setText(f"{self.config.camera.width_px}")
        else:
            self.camera_resolution_width_field.setText("Not connected")
        self.camera_resolution_width_field.setMaximumWidth(80)
        resolution_row.addWidget(self.camera_resolution_width_field)

        resolution_row.addWidget(QLabel("H (px):"))
        self.camera_resolution_height_field = QLineEdit()
        self.camera_resolution_height_field.setReadOnly(True)
        if self.config.camera.height_px:
            self.camera_resolution_height_field.setText(f"{self.config.camera.height_px}")
        else:
            self.camera_resolution_height_field.setText("Not connected")
        self.camera_resolution_height_field.setMaximumWidth(80)
        resolution_row.addWidget(self.camera_resolution_height_field)
        layout.addLayout(resolution_row)

        # Row 4: Exposure (user-configurable)
        exposure_row = QHBoxLayout()
        exposure_row.addWidget(QLabel("Exposure (µs):"))
        exposure_row.addStretch()
        self.camera_exposure_spin = QDoubleSpinBox()
        self.camera_exposure_spin.setRange(1.0, 100000.0)
        self.camera_exposure_spin.setValue(self.config.camera.exposure_us if self.config.camera.exposure_us else 1000.0)
        self.camera_exposure_spin.setSingleStep(100.0)
        self.camera_exposure_spin.setDecimals(0)
        self.camera_exposure_spin.setSpecialValueText("Auto")
        self.camera_exposure_spin.valueChanged.connect(self._on_camera_params_changed)
        exposure_row.addWidget(self.camera_exposure_spin)
        layout.addLayout(exposure_row)

        # Camera status
        self.camera_status_label = QLabel("Not connected")
        self.camera_status_label.setStyleSheet("color: gray;")
        layout.addWidget(self.camera_status_label)

        group.setLayout(layout)
        return group

    def _create_acquisition_group(self):
        """Acquisition parameters and controls"""
        group = QGroupBox("Acquisition")
        layout = QVBoxLayout()

        # Acquisition parameters
        params_row = QHBoxLayout()
        params_row.addWidget(QLabel("Cycles:"))
        self.cycles_spin = QSpinBox()
        self.cycles_spin.setRange(1, 1000)
        self.cycles_spin.setValue(self.config.acquisition.num_cycles)
        self.cycles_spin.valueChanged.connect(self._on_acquisition_params_changed)
        params_row.addWidget(self.cycles_spin)

        params_row.addWidget(QLabel("Baseline (s):"))
        self.baseline_spin = QDoubleSpinBox()
        self.baseline_spin.setRange(0.0, 3600.0)
        self.baseline_spin.setValue(self.config.stimulus.baseline_duration_sec)
        self.baseline_spin.setSingleStep(0.1)
        self.baseline_spin.setDecimals(1)
        self.baseline_spin.valueChanged.connect(self._on_acquisition_params_changed)
        params_row.addWidget(self.baseline_spin)

        params_row.addWidget(QLabel("Between (s):"))
        self.between_spin = QDoubleSpinBox()
        self.between_spin.setRange(0.0, 3600.0)
        self.between_spin.setValue(self.config.stimulus.interval_duration_sec)
        self.between_spin.setSingleStep(0.1)
        self.between_spin.setDecimals(1)
        self.between_spin.valueChanged.connect(self._on_acquisition_params_changed)
        params_row.addWidget(self.between_spin)

        params_row.addStretch()
        layout.addLayout(params_row)

        # Direction selection
        direction_row = QHBoxLayout()
        direction_row.addWidget(QLabel("Directions:"))
        self.dir_lr_check = QCheckBox("LR")
        self.dir_lr_check.setChecked(True)
        direction_row.addWidget(self.dir_lr_check)
        self.dir_rl_check = QCheckBox("RL")
        self.dir_rl_check.setChecked(True)
        direction_row.addWidget(self.dir_rl_check)
        self.dir_tb_check = QCheckBox("TB")
        self.dir_tb_check.setChecked(True)
        direction_row.addWidget(self.dir_tb_check)
        self.dir_bt_check = QCheckBox("BT")
        self.dir_bt_check.setChecked(True)
        direction_row.addWidget(self.dir_bt_check)
        direction_row.addStretch()
        layout.addLayout(direction_row)

        # Session name
        session_row = QHBoxLayout()
        session_row.addWidget(QLabel("Session Name:"))
        session_row.addStretch()
        self.session_name_edit = QLineEdit()
        self.session_name_edit.setText(self.config.acquisition.name)
        self.session_name_edit.setPlaceholderText("Enter session name")
        self.session_name_edit.textChanged.connect(self._on_acquisition_params_changed)
        session_row.addWidget(self.session_name_edit)
        layout.addLayout(session_row)

        # Recording toggle
        recording_row = QHBoxLayout()
        self.recording_enabled_check = QCheckBox("Enable Recording")
        self.recording_enabled_check.setChecked(True)  # Default ON
        self.recording_enabled_check.setToolTip(
            "When enabled, camera frames are saved to disk.\n"
            "When disabled, acquisition runs in preview mode without saving data.\n"
            "Useful for testing timing and parameters without filling disk space."
        )
        self.recording_enabled_check.stateChanged.connect(self._on_recording_toggle_changed)
        recording_row.addWidget(self.recording_enabled_check)

        # Recording status indicator
        self.recording_status_label = QLabel("● Recording")
        self.recording_status_label.setStyleSheet("color: red; font-weight: bold;")
        recording_row.addWidget(self.recording_status_label)

        recording_row.addStretch()
        layout.addLayout(recording_row)

        # Control buttons
        control_row = QHBoxLayout()
        self.start_acquisition_btn = QPushButton("Start Acquisition")
        self.start_acquisition_btn.setEnabled(False)  # Enable when camera connected and stimulus ready
        self.start_acquisition_btn.clicked.connect(self._on_start_acquisition)
        control_row.addWidget(self.start_acquisition_btn)

        self.stop_acquisition_btn = QPushButton("Stop")
        self.stop_acquisition_btn.setEnabled(False)
        self.stop_acquisition_btn.clicked.connect(self._on_stop_acquisition)
        control_row.addWidget(self.stop_acquisition_btn)

        control_row.addStretch()
        layout.addLayout(control_row)

        # Progress
        self.acquisition_progress = QProgressBar()
        self.acquisition_progress.setVisible(False)
        layout.addWidget(self.acquisition_progress)

        self.acquisition_status_label = QLabel("")
        layout.addWidget(self.acquisition_status_label)

        group.setLayout(layout)
        return group

    def _create_analysis_group(self):
        """Analysis controls and results"""
        group = QGroupBox("Analysis")
        layout = QHBoxLayout()

        # Load session button
        self.load_session_btn = QPushButton("Load Session")
        self.load_session_btn.clicked.connect(self._on_load_session)
        layout.addWidget(self.load_session_btn)

        # Run analysis button
        self.run_analysis_btn = QPushButton("Run Analysis")
        self.run_analysis_btn.setEnabled(False)
        self.run_analysis_btn.clicked.connect(self._on_run_analysis)
        layout.addWidget(self.run_analysis_btn)

        # Analysis status
        self.analysis_status_label = QLabel("No session loaded")
        self.analysis_status_label.setStyleSheet("color: gray;")
        layout.addWidget(self.analysis_status_label)

        layout.addStretch()

        group.setLayout(layout)
        return group

    def _create_log_area(self):
        """Log output area"""
        self.log_widget = QTextEdit()
        self.log_widget.setReadOnly(True)
        self.log_widget.setMaximumHeight(150)
        self.log_widget.setStyleSheet("QTextEdit { background-color: #1e1e1e; color: #d4d4d4; font-family: 'Menlo', 'Monaco', 'Courier New', monospace; }")

        # Connect to logging system
        import logging

        class QTextEditLogger(logging.Handler):
            def __init__(self, widget):
                super().__init__()
                self.widget = widget

            def emit(self, record):
                msg = self.format(record)
                self.widget.append(msg)
                # Auto-scroll to bottom
                self.widget.verticalScrollBar().setValue(
                    self.widget.verticalScrollBar().maximum()
                )

        handler = QTextEditLogger(self.log_widget)
        handler.setFormatter(logging.Formatter('%(levelname)s: %(message)s'))
        logging.getLogger().addHandler(handler)

        return self.log_widget

    def _connect_signals(self):
        """Connect all signal/slot connections"""
        # Signals will be connected when threads are created
        pass

    def _on_generate_stimulus(self):
        """Generate stimulus library"""
        # Disable button during generation
        self.generate_btn.setEnabled(False)
        self.stimulus_progress.setVisible(True)
        self.stimulus_progress.setRange(0, 0)  # Indeterminate progress
        self.stimulus_status.setText("Generating stimulus...")

        # Get parameters from GUI
        bar_width = self.bar_width_spin.value()
        drift_speed = self.drift_speed_spin.value()
        checker_size = self.checker_size_spin.value()
        strobe_rate = self.strobe_rate_spin.value()

        # Calculate step size from drift speed and effective target FPS
        display_fps = self.screen_fps
        divisor = self.config.display.target_fps_divisor
        effective_fps = display_fps / divisor
        step_size = drift_speed / effective_fps
        logging.info(f"Using target refresh rate: {effective_fps:.1f} Hz (display: {display_fps:.1f} Hz, divisor: {divisor}x)")

        # Use config and detected screen parameters
        screen_width_deg = self.screen_width_deg
        screen_height_deg = self.screen_height_deg

        # Apply scale factor for performance (generate at lower resolution, upscale during presentation)
        scale_factor = self.scale_factor_spin.value()
        screen_width_px = int(self.screen_width_px * scale_factor)
        screen_height_px = int(self.screen_height_px * scale_factor)

        monitor_distance_cm = self.config.display.distance_cm
        monitor_width_cm = self.config.display.width_cm
        monitor_height_cm = self.config.display.height_cm

        # Convert checker size from degrees to pixels (using scaled resolution)
        deg_per_pixel_x = screen_width_deg / screen_width_px
        checker_size_px = int(checker_size / deg_per_pixel_x)

        logging.info(f"Stimulus parameters: bar={bar_width}°, drift={drift_speed}°/s, "
                    f"step={step_size:.3f}°, checker={checker_size}° ({checker_size_px}px), "
                    f"screen={screen_width_deg:.1f}°x{screen_height_deg:.1f}°")
        logging.info(f"Generating at {screen_width_px}x{screen_height_px} px (scale_factor={scale_factor:.2f})")
        logging.info(f"Note: Baseline ({self.config.stimulus.baseline_duration_sec}s) and intervals "
                    f"({self.config.stimulus.interval_duration_sec}s) will be handled during presentation, "
                    f"not in stimulus generation")

        try:
            start_time = time.time()

            # Generate LR sweep (no baseline frames - handled during presentation)
            logging.info(f"Generating LR sweep (bar={bar_width}°, step={step_size:.3f}°)")
            lr_frames, lr_angles = self.stimulus_generator.generate_sweep(
                direction="LR",
                bar_width_deg=bar_width,
                screen_width_deg=screen_width_deg,
                screen_height_deg=screen_height_deg,
                step_size_deg=step_size,
                screen_width_px=screen_width_px,
                screen_height_px=screen_height_px,
                monitor_distance_cm=monitor_distance_cm,
                monitor_width_cm=monitor_width_cm,
                monitor_height_cm=monitor_height_cm,
                square_size_px=checker_size,  # Checker size in degrees (param name misleading)
                luminance_min=self.config.stimulus.luminance_min,
                luminance_max=self.config.stimulus.luminance_max,
                background_luminance=self.config.stimulus.background_luminance,
                angle_horizontal_deg=self.config.display.angle_horizontal_deg,
                angle_vertical_deg=self.config.display.angle_vertical_deg
            )

            # Generate TB sweep (no baseline frames - handled during presentation)
            logging.info(f"Generating TB sweep (bar={bar_width}°, step={step_size:.3f}°)")
            tb_frames, tb_angles = self.stimulus_generator.generate_sweep(
                direction="TB",
                bar_width_deg=bar_width,
                screen_width_deg=screen_width_deg,
                screen_height_deg=screen_height_deg,
                step_size_deg=step_size,
                screen_width_px=screen_width_px,
                screen_height_px=screen_height_px,
                monitor_distance_cm=monitor_distance_cm,
                monitor_width_cm=monitor_width_cm,
                monitor_height_cm=monitor_height_cm,
                square_size_px=checker_size,  # Checker size in degrees (param name misleading)
                luminance_min=self.config.stimulus.luminance_min,
                luminance_max=self.config.stimulus.luminance_max,
                background_luminance=self.config.stimulus.background_luminance,
                angle_horizontal_deg=self.config.display.angle_horizontal_deg,
                angle_vertical_deg=self.config.display.angle_vertical_deg
            )

            # Store generation parameters for reproducibility
            generation_params = {
                'bar_width_deg': bar_width,
                'checker_size_deg': checker_size,
                'drift_speed_deg_per_sec': drift_speed,
                'step_size_deg': step_size,
                'screen_width_deg': screen_width_deg,
                'screen_height_deg': screen_height_deg,
                'screen_width_px': screen_width_px,
                'screen_height_px': screen_height_px,
                'monitor_distance_cm': monitor_distance_cm,
                'monitor_width_cm': monitor_width_cm,
                'monitor_height_cm': monitor_height_cm,
                'angle_horizontal_deg': self.config.display.angle_horizontal_deg,
                'angle_vertical_deg': self.config.display.angle_vertical_deg,
                'scale_factor': scale_factor,
                'display_fps': display_fps,
                'luminance_min': self.config.stimulus.luminance_min,
                'luminance_max': self.config.stimulus.luminance_max,
                'background_luminance': self.config.stimulus.background_luminance,
            }

            # Create library with frames, angles, and generation parameters
            from .stimulus import StimulusLibrary
            self.stimulus_library = StimulusLibrary(
                LR=lr_frames,
                TB=tb_frames,
                LR_angles=lr_angles,
                TB_angles=tb_angles,
                generation_params=generation_params
            )

            elapsed = time.time() - start_time
            lr_count = self.stimulus_library.frames_per_sweep_LR
            tb_count = self.stimulus_library.frames_per_sweep_TB

            status_msg = f"Stimulus ready: 4 directions (LR/RL={lr_count}, TB/BT={tb_count} frames) [{elapsed:.1f}s]"
            self.stimulus_status.setText(status_msg)
            logging.info(status_msg)
            logging.info("  Note: RL and BT are derived by time-reversing LR and TB")

            # Enable save button
            self.save_library_btn.setEnabled(True)

            # Enable acquisition if camera is connected
            if self.camera_thread is not None:
                self.start_acquisition_btn.setEnabled(True)

            # Display first frame in stimulus preview
            self._update_stimulus_preview_from_library()

            logging.info(f"Stimulus generation complete: LR={lr_count} frames, TB={tb_count} frames, time={elapsed:.1f}s")

        except Exception as e:
            error_msg = f"Error generating stimulus: {str(e)}"
            logging.error(error_msg, exc_info=True)
            self.stimulus_status.setText("Error during generation")

        finally:
            # Re-enable button and hide progress
            self.generate_btn.setEnabled(True)
            self.stimulus_progress.setVisible(False)

    def _on_save_library(self):
        """Save stimulus library to separate files for each direction"""
        if self.stimulus_library is None:
            return

        # Get base filename (without extension)
        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Save Stimulus Library (base name)",
            str(Path.home() / "stimulus_library"),
            "All Files (*)"
        )

        if filename:
            try:
                # Save returns paths to both files created
                lr_path, tb_path = self.stimulus_library.save(Path(filename))

                QMessageBox.information(
                    self,
                    "Save Successful",
                    f"Stimulus library saved as separate files:\n\n"
                    f"LR: {lr_path.name}\n"
                    f"TB: {tb_path.name}\n\n"
                    f"Directory: {lr_path.parent}"
                )
                logging.info(f"Stimulus library saved to {lr_path.parent}")
            except Exception as e:
                error_msg = f"Error saving library: {str(e)}"
                logging.error(error_msg, exc_info=True)
                QMessageBox.critical(self, "Save Error", error_msg)

    def _on_load_library(self):
        """Load stimulus library from separate direction files"""
        # Ask user to select one of the direction files (LR or TB)
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Load Stimulus Library (select any _LR.npz or _TB.npz file)",
            str(Path.home()),
            "Numpy Archive (*_LR.npz *_TB.npz *.npz)"
        )

        if filename:
            try:
                from .stimulus import StimulusLibrary

                # Extract base path (remove _LR or _TB suffix if present)
                file_path = Path(filename)
                base_name = file_path.stem  # filename without extension

                # Remove direction suffix if present
                if base_name.endswith('_LR') or base_name.endswith('_TB'):
                    base_name = base_name[:-3]  # Remove last 3 chars (_LR or _TB)

                # Construct base path
                base_path = file_path.parent / base_name

                # Load from base path
                self.stimulus_library = StimulusLibrary.load(base_path)

                lr_count = self.stimulus_library.frames_per_sweep_LR
                tb_count = self.stimulus_library.frames_per_sweep_TB

                status_msg = f"Stimulus loaded: LR={lr_count} frames, TB={tb_count} frames"
                self.stimulus_status.setText(status_msg)
                logging.info(f"Stimulus library loaded from {base_path}")

                # Enable save button
                self.save_library_btn.setEnabled(True)

                # Display first frame in stimulus preview
                self._update_stimulus_preview_from_library()

                QMessageBox.information(
                    self,
                    "Load Successful",
                    f"Stimulus library loaded!\n\n"
                    f"LR sweep: {lr_count} frames\n"
                    f"TB sweep: {tb_count} frames"
                )

            except Exception as e:
                error_msg = f"Error loading library: {str(e)}"
                logging.error(error_msg, exc_info=True)
                QMessageBox.critical(self, "Load Error", error_msg)

    def _on_camera_connect(self):
        """Connect to camera"""
        device_index = self.camera_selector.currentData()

        if device_index < 0:
            QMessageBox.warning(self, "No Camera", "No camera detected. Please connect a camera and restart the application.")
            return

        logging.info(f"Connecting to camera {device_index}...")

        try:
            self.camera_thread = CameraThread(device_index=device_index)
            self.camera_thread.preview_ready.connect(self._on_camera_preview)  # For GUI preview
            self.camera_thread.frame_dropped.connect(self._on_frame_dropped)
            self.camera_thread.start()

            # Start capture immediately for preview
            # (capture will continue running for preview, stopped/restarted during acquisition)
            self.camera_thread.start_capture()

            # Auto-detect and save camera resolution from detected camera info
            for cam in self.available_cameras:
                if cam['index'] == device_index:
                    self.config.camera.width_px = cam['width']
                    self.config.camera.height_px = cam['height']
                    self.config.camera.index = device_index

                    # Save config with detected camera info
                    try:
                        self.config.save(self.config_file)
                        logging.info(f"Saved camera resolution: {cam['width']}×{cam['height']}")
                    except Exception as e:
                        logging.error(f"Failed to save camera config: {e}")
                    break

            self.camera_status_label.setText(f"Connected to camera {device_index}")
            self.camera_status_label.setStyleSheet("color: green;")
            self.camera_connect_btn.setEnabled(False)
            self.camera_disconnect_btn.setEnabled(True)

            # Update camera resolution fields
            if hasattr(self, 'camera_resolution_width_field'):
                if self.config.camera.width_px:
                    self.camera_resolution_width_field.setText(f"{self.config.camera.width_px}")
                    self.camera_resolution_height_field.setText(f"{self.config.camera.height_px}")

            # Enable acquisition if stimulus is ready
            if self.stimulus_library is not None:
                self.start_acquisition_btn.setEnabled(True)

        except Exception as e:
            error_msg = f"Failed to connect to camera: {str(e)}"
            logging.error(error_msg)
            self.camera_status_label.setText(error_msg)
            self.camera_status_label.setStyleSheet("color: red;")
            QMessageBox.critical(self, "Camera Error", error_msg)

    def _on_camera_disconnect(self):
        """Disconnect camera"""
        if self.camera_thread is not None:
            self.camera_thread.stop()
            self.camera_thread.wait()
            self.camera_thread = None

        self.camera_status_label.setText("Not connected")
        self.camera_status_label.setStyleSheet("color: gray;")
        self.camera_connect_btn.setEnabled(True)
        self.camera_disconnect_btn.setEnabled(False)
        self.start_acquisition_btn.setEnabled(False)

        # Update camera resolution fields
        if hasattr(self, 'camera_resolution_width_field'):
            self.camera_resolution_width_field.setText("Not connected")
            self.camera_resolution_height_field.setText("Not connected")

        logging.info("Camera disconnected")

    def _on_camera_preview(self, frame, timestamp, frame_number):
        """Handle incoming camera preview frame.

        Receives RGB frames from camera thread (throttled to ~5 FPS).
        No OpenCV operations in GUI thread - thread-safe and cross-platform.
        """
        # Debug logging for first few frames
        if frame_number < 5:
            logging.info(f"_on_camera_preview called: frame_number={frame_number}, shape={frame.shape}")

        if frame_number % 30 == 0:  # Log every 30 frames (once per second at 30 FPS)
            logging.info(f"Updating camera preview: frame {frame_number}")

        # Frame is RGB (H, W, 3)
        h, w, c = frame.shape

        # Crop to square (center-crop to smaller dimension)
        size = min(h, w)
        y_start = (h - size) // 2
        x_start = (w - size) // 2
        frame_square = frame[y_start:y_start+size, x_start:x_start+size]

        # Convert RGB numpy array to QImage
        # OpenCV uses BGR, Qt uses RGB, so we need to swap channels
        h, w, c = frame_square.shape

        # BGR → RGB for Qt (reverse channel order)
        frame_rgb = frame_square[:, :, ::-1].copy()  # Copy to ensure contiguous

        # Create QImage from numpy array
        # PyQt6 requires bytes, not memoryview
        bytes_per_line = w * 3
        q_img = QImage(frame_rgb.tobytes(), w, h, bytes_per_line, QImage.Format.Format_RGB888).copy()

        # Scale to preview size while maintaining square aspect ratio
        # PERFORMANCE: Use FastTransformation for preview (5x faster than SmoothTransformation)
        preview_size = self.camera_preview_label.size()
        display_size = min(preview_size.width(), preview_size.height())

        pixmap = QPixmap.fromImage(q_img).scaled(
            display_size, display_size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation
        )

        self.camera_preview_label.setPixmap(pixmap)

        # Track camera capture FPS (actual hardware frame rate)
        if not hasattr(self, '_camera_capture_frame_count'):
            self._camera_capture_frame_count = 0
            self._camera_capture_last_time = timestamp
            self._camera_capture_last_frame_number = frame_number

        # Calculate capture FPS from frame_number increments
        frame_delta = frame_number - self._camera_capture_last_frame_number
        if frame_delta >= 30:  # Update every 30 frames
            elapsed = timestamp - self._camera_capture_last_time
            capture_fps = frame_delta / elapsed if elapsed > 0 else 0
            self.camera_capture_fps_label.setText(f"Capture: {capture_fps:.1f} FPS")
            self._camera_capture_last_time = timestamp
            self._camera_capture_last_frame_number = frame_number

        # Track preview rendering FPS (how fast we're updating the display)
        if not hasattr(self, '_camera_preview_frame_count'):
            self._camera_preview_frame_count = 0
            self._camera_preview_last_time = timestamp

        self._camera_preview_frame_count += 1
        if self._camera_preview_frame_count >= 30:
            elapsed = timestamp - self._camera_preview_last_time
            preview_fps = self._camera_preview_frame_count / elapsed if elapsed > 0 else 0
            self.camera_preview_fps_label.setText(f"Preview: {preview_fps:.1f} FPS")
            self._camera_preview_frame_count = 0
            self._camera_preview_last_time = timestamp

    def _update_stimulus_preview_from_library(self):
        """Update stimulus preview to show first frame from library

        First frame will be all black if baseline duration is non-zero,
        otherwise it will be the first frame of the LR sweep.
        """
        if self.stimulus_library is None:
            return

        try:
            from PyQt6.QtGui import QImage, QPixmap
            import numpy as np

            # Get first frame from LR sweep (guaranteed to be grayscale)
            first_frame = self.stimulus_library.LR[0]  # Shape: (H, W)

            # Convert to uint8 for display
            if first_frame.dtype != np.uint8:
                # Assuming frame is in [0, 1] range
                first_frame = (first_frame * 255).astype(np.uint8)

            # Ensure contiguous array for QImage
            first_frame = np.ascontiguousarray(first_frame)

            # IMPORTANT: Copy data to avoid segfault
            h, w = first_frame.shape
            q_img = QImage(first_frame.data, w, h, w, QImage.Format.Format_Grayscale8).copy()
            pixmap = QPixmap.fromImage(q_img)

            # Scale to fit preview label
            scaled_pixmap = pixmap.scaled(
                self.stimulus_preview_label.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )

            self.stimulus_preview_label.setPixmap(scaled_pixmap)
            logging.debug("Updated stimulus preview with first frame")

        except Exception as e:
            logging.error(f"Error updating stimulus preview: {e}", exc_info=True)

    def _on_frame_dropped(self, frame_number):
        """Handle dropped frame (CRITICAL ERROR)"""
        error_msg = f"CRITICAL: Frame {frame_number} dropped!"
        logging.critical(error_msg)
        self.camera_status_label.setText(error_msg)
        self.camera_status_label.setStyleSheet("color: red;")

    def _on_recording_toggle_changed(self, state):
        """Update UI when recording toggle changes"""
        if state:
            self.recording_status_label.setText("● Recording")
            self.recording_status_label.setStyleSheet("color: red; font-weight: bold;")
        else:
            self.recording_status_label.setText("○ Preview Only")
            self.recording_status_label.setStyleSheet("color: orange; font-weight: bold;")

    def _on_start_acquisition(self):
        """Start acquisition sequence"""
        # Validate prerequisites
        if self.stimulus_library is None:
            logging.error("Cannot start acquisition: Please generate stimulus first")
            return

        if self.camera_thread is None or not self.camera_thread.isRunning():
            logging.error("Cannot start acquisition: Camera is not running. Please connect camera first")
            return

        # Check if already running
        if self.acquisition is not None and self.acquisition.is_running:
            logging.warning("Acquisition is already in progress")
            return

        # Check if recording is enabled
        recording_enabled = self.recording_enabled_check.isChecked()

        if recording_enabled:
            logging.info("Starting acquisition WITH RECORDING...")
        else:
            logging.info("Starting acquisition in PREVIEW MODE (no recording)...")

        # Update UI state
        self.start_acquisition_btn.setEnabled(False)
        self.stop_acquisition_btn.setEnabled(True)
        self.generate_btn.setEnabled(False)

        try:
            # Only create stimulus window if multiple displays detected
            if len(self.available_screens) >= 2:
                logging.info("Multiple displays detected - using OpenGL window for stimulus presentation")
                # Create stimulus window for VSync-locked presentation (if not exists)
                if self.stimulus_window is None:
                    self.stimulus_window = StimulusWindow(screen_index=self.selected_screen_index)
                    self.stimulus_window.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)

                # Show fullscreen on selected display
                self.stimulus_window.setGeometry(self.available_screens[self.selected_screen_index].geometry())
                self.stimulus_window.showFullScreen()
            else:
                logging.warning("Single display detected - using software timing fallback (no VSync)")
                self.stimulus_window = None

            # Create stimulus thread
            # Use live screen refresh rate instead of cached value
            display_fps = self.screen_fps
            # Calculate effective target FPS based on VSync divisor
            divisor = self.config.display.target_fps_divisor
            effective_fps = display_fps / divisor
            logging.info(f"Target FPS: {effective_fps:.1f} Hz (display: {display_fps:.1f} Hz, divisor: {divisor}x)")
            self.stimulus_thread = StimulusThread(
                library=self.stimulus_library,
                target_fps=effective_fps,
                stimulus_window=self.stimulus_window  # Will be None for single display
            )

            # Connect stimulus signals
            self.stimulus_thread.frame_presented.connect(self._on_stimulus_frame_presented)
            self.stimulus_thread.frame_ready_preview.connect(self._on_stimulus_frame_preview)
            self.stimulus_thread.timing_violation.connect(self._on_timing_violation)
            self.stimulus_thread.presentation_complete.connect(self._on_acquisition_complete)

            # Create acquisition manager
            self.acquisition = Acquisition(
                camera_thread=self.camera_thread,
                stimulus_thread=self.stimulus_thread,
                stimulus_library=self.stimulus_library,
                config=self.config
            )

            # Build acquisition sequence
            self.acquisition.build_sequence()

            # Start acquisition in background thread
            from PyQt6.QtCore import QThread

            class AcquisitionRunner(QThread):
                """Background thread for running acquisition"""
                def __init__(self, acquisition, parent=None):
                    super().__init__(parent)
                    self.acquisition = acquisition

                def run(self):
                    self.acquisition.run()

            self.acquisition_runner = AcquisitionRunner(self.acquisition, self)
            self.acquisition_runner.finished.connect(
                lambda: self._on_acquisition_finished(recording_enabled)
            )
            self.acquisition_runner.start()

            logging.info("Acquisition started successfully")

        except Exception as e:
            logging.error(f"Failed to start acquisition: {e}")
            import traceback
            logging.debug(traceback.format_exc())
            self._reset_acquisition_ui()

    def _on_stop_acquisition(self):
        """Stop acquisition"""
        if self.acquisition is None or not self.acquisition.is_running:
            logging.warning("No acquisition running to stop")
            return

        logging.info("Stopping acquisition...")
        self.acquisition.abort()

        # Disable stop button
        self.stop_acquisition_btn.setEnabled(False)

    def _on_stimulus_frame_presented(self, frame_index: int, timestamp: float):
        """Handle stimulus frame presented signal"""
        # Track presentation FPS (actual stimulus frame rate)
        if not hasattr(self, '_stimulus_presentation_frame_count'):
            self._stimulus_presentation_frame_count = 0
            self._stimulus_presentation_last_time = timestamp

        self._stimulus_presentation_frame_count += 1
        if self._stimulus_presentation_frame_count >= 60:  # Update every 60 frames
            elapsed = timestamp - self._stimulus_presentation_last_time
            presentation_fps = self._stimulus_presentation_frame_count / elapsed if elapsed > 0 else 0
            self.stimulus_presentation_fps_label.setText(f"Presentation: {presentation_fps:.1f} FPS")
            self._stimulus_presentation_frame_count = 0
            self._stimulus_presentation_last_time = timestamp

        # Update detailed status and progress
        if self.acquisition is not None:
            total_phases = len(self.acquisition.phases)
            current_phase_idx = self.acquisition.current_phase_index
            current_phase = self.acquisition.phases[current_phase_idx]
            phase_name = current_phase.name

            # Update main acquisition status
            self.acquisition_status_label.setText(
                f"Acquiring: Phase {current_phase_idx + 1}/{total_phases} ({phase_name})"
            )

            # Update detailed stimulus status
            if current_phase.phase_type == "sweep":
                direction = current_phase.direction
                total_frames = current_phase.num_frames

                # Get current angle from library
                current_angle = 0.0
                if self.stimulus_library:
                    direction_angles = self.stimulus_library.get_direction_angles(direction)
                    if direction_angles is not None and frame_index < len(direction_angles):
                        current_angle = direction_angles[frame_index]

                # Count which cycle we're in for this direction
                cycle_num = 1
                for i in range(current_phase_idx):
                    phase = self.acquisition.phases[i]
                    if phase.phase_type == "sweep" and phase.direction == direction:
                        cycle_num += 1

                total_cycles = self.config.acquisition.num_cycles

                self.stimulus_status_label.setText(
                    f"Direction: {direction} | Frame: {frame_index + 1}/{total_frames} | "
                    f"Cycle: {cycle_num}/{total_cycles} | Angle: {current_angle:.1f}°"
                )
            else:
                # Baseline or between phase
                self.stimulus_status_label.setText(
                    f"Direction: -- | Frame: {frame_index + 1}/{current_phase.num_frames} | "
                    f"Cycle: --/-- | Angle: --"
                )

    def _on_stimulus_frame_preview(self, frame: np.ndarray):
        """Update stimulus preview with current frame"""
        try:
            # Convert to uint8 if needed
            if frame.dtype != np.uint8:
                frame = (frame * 255).astype(np.uint8)

            # Ensure contiguous
            frame = np.ascontiguousarray(frame)

            # Create QImage (copy data to avoid segfault)
            h, w = frame.shape
            q_img = QImage(frame.data, w, h, w, QImage.Format.Format_Grayscale8).copy()
            pixmap = QPixmap.fromImage(q_img)

            # Scale to preview size
            # PERFORMANCE: Use FastTransformation for preview
            scaled_pixmap = pixmap.scaled(
                self.stimulus_preview_label.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.FastTransformation
            )

            self.stimulus_preview_label.setPixmap(scaled_pixmap)

            # Update FPS counter (every frame since frames are throttled to every 30th)
            import time
            current_time = time.perf_counter()
            if not hasattr(self, '_stimulus_preview_frame_count'):
                self._stimulus_preview_frame_count = 0
                self._stimulus_preview_last_time = current_time

            self._stimulus_preview_frame_count += 1
            if self._stimulus_preview_frame_count >= 10:  # Update every 10 preview frames
                elapsed = current_time - self._stimulus_preview_last_time
                fps = self._stimulus_preview_frame_count / elapsed if elapsed > 0 else 0
                self.stimulus_preview_fps_label.setText(f"Preview: {fps:.1f} FPS")
                self._stimulus_preview_frame_count = 0
                self._stimulus_preview_last_time = current_time
        except Exception as e:
            logging.debug(f"Error updating stimulus preview: {e}")

    def _on_timing_violation(self, expected_time: float, actual_time: float):
        """Handle timing violation signal"""
        drift_ms = (actual_time - expected_time) * 1000
        logging.error(f"TIMING VIOLATION: Expected {expected_time:.6f}, got {actual_time:.6f} "
                     f"(drift: {drift_ms:.2f}ms)")
        logging.error(f"Acquisition aborted due to timing violation")
        self._on_stop_acquisition()

    def _on_acquisition_complete(self):
        """Handle acquisition completion signal"""
        logging.info("Acquisition sequence complete")

    def _on_acquisition_finished(self, recording_enabled: bool):
        """Handle acquisition thread finished"""
        logging.info("Acquisition thread finished")

        try:
            if recording_enabled and self.acquisition is not None:
                # Get acquisition results
                results = self.acquisition.get_results()

                # Create session file path
                save_dir = Path(self.config.acquisition.save_directory)
                save_dir.mkdir(parents=True, exist_ok=True)

                session_name = self.config.acquisition.name or "session"
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                save_path = save_dir / f"{session_name}_{timestamp}.h5"

                # Save to HDF5
                from .storage import save_session

                # Extract stimulus timestamps and angles from phases
                stimulus_timestamps = results['stimulus_timestamps']

                # Build angle array matching the acquisition sequence
                stimulus_angles = []
                for phase in results['phases']:
                    if phase.phase_type == "sweep":
                        # Get angles for this direction
                        direction_angles = self.stimulus_library.get_direction_angles(phase.direction)
                        # Take only the frames that were presented
                        stimulus_angles.extend(direction_angles[:phase.num_frames])
                    else:
                        # Baseline and between phases: no spatial angle (use NaN)
                        stimulus_angles.extend([np.nan] * phase.num_frames)

                stimulus_angles = np.array(stimulus_angles, dtype=np.float32)

                save_session(
                    save_path=save_path,
                    camera_frames=results['camera_frames'],
                    stimulus_timestamps=stimulus_timestamps,
                    stimulus_angles=stimulus_angles,
                    config=self.config,
                    metadata={'recording_enabled': True}
                )

                logging.info(f"Session saved to {save_path}")
                self.acquisition_status_label.setText(f"Complete: Saved to {save_path.name}")

            else:
                # Preview mode - no saving
                logging.info("Preview mode - data not saved")
                self.acquisition_status_label.setText("Complete: Preview mode (not saved)")

        except Exception as e:
            logging.error(f"Error finishing acquisition: {e}")
            import traceback
            logging.debug(traceback.format_exc())

        finally:
            self._reset_acquisition_ui()

    def _reset_acquisition_ui(self):
        """Reset UI to ready state after acquisition"""
        self.start_acquisition_btn.setEnabled(True)
        self.stop_acquisition_btn.setEnabled(False)
        self.generate_btn.setEnabled(True)

        # Clean up threads and windows
        if self.stimulus_thread is not None:
            self.stimulus_thread = None

        if self.stimulus_window is not None:
            self.stimulus_window.hide()

        self.acquisition = None

    def _on_load_session(self):
        """Load session for analysis"""
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Load Session",
            str(self.config.acquisition.save_directory),
            "HDF5 Files (*.h5 *.hdf5)"
        )

        if filename:
            logging.info(f"Loading session from {filename}")
            # TODO: Load and display session info
            self.analysis_status_label.setText(f"Loaded: {Path(filename).name}")
            self.run_analysis_btn.setEnabled(True)

    def _on_run_analysis(self):
        """Run analysis on loaded session"""
        # TODO: Implement analysis pipeline
        logging.info("Running analysis...")
        QMessageBox.information(self, "TODO", "Analysis pipeline not yet implemented")

    def _on_stimulus_params_changed(self):
        """Handle stimulus parameter changes"""
        # Update config from UI
        self.config.stimulus.bar_width_deg = self.bar_width_spin.value()
        self.config.stimulus.drift_speed_deg_per_sec = self.drift_speed_spin.value()
        self.config.stimulus.checker_size_deg = self.checker_size_spin.value()
        self.config.stimulus.strobe_frequency_hz = self.strobe_rate_spin.value()

        # Save config to file
        try:
            self.config.save(self.config_file)
            logging.debug(f"Stimulus configuration saved")
        except Exception as e:
            logging.error(f"Failed to save configuration: {e}")

    def _on_camera_params_changed(self):
        """Handle camera parameter changes"""
        # Update config from UI
        exposure_val = self.camera_exposure_spin.value()
        self.config.camera.exposure_us = None if exposure_val <= 1.0 else exposure_val

        # Save config to file
        try:
            self.config.save(self.config_file)
            logging.debug(f"Camera configuration saved")
        except Exception as e:
            logging.error(f"Failed to save configuration: {e}")

    def _on_acquisition_params_changed(self):
        """Handle acquisition parameter changes"""
        # Update config from UI
        self.config.acquisition.num_cycles = self.cycles_spin.value()
        self.config.stimulus.baseline_duration_sec = self.baseline_spin.value()
        self.config.stimulus.interval_duration_sec = self.between_spin.value()
        self.config.acquisition.name = self.session_name_edit.text()

        # Save config to file
        try:
            self.config.save(self.config_file)
            logging.debug(f"Acquisition configuration saved")
        except Exception as e:
            logging.error(f"Failed to save configuration: {e}")

    def _on_monitor_params_changed(self):
        """Handle monitor parameter changes"""
        # Update config from UI
        self.config.display.distance_cm = self.monitor_distance_spin.value()

        # Save width/height as None if at minimum (1.0 = "Not set")
        width_val = self.monitor_width_spin.value()
        self.config.display.width_cm = None if width_val <= 1.0 else width_val

        height_val = self.monitor_height_spin.value()
        self.config.display.height_cm = None if height_val <= 1.0 else height_val

        # Save monitor angles
        self.config.display.angle_horizontal_deg = self.monitor_angle_h_spin.value()
        self.config.display.angle_vertical_deg = self.monitor_angle_v_spin.value()

        # Save scale factor
        self.config.display.scale_factor = self.scale_factor_spin.value()

        # Recalculate field of view
        self._update_screen_fov()

        # Update target FPS divisor combo box options
        if hasattr(self, 'target_fps_divisor_combo'):
            self.target_fps_divisor_combo.clear()
            fps = self.screen_fps
            self.target_fps_divisor_combo.addItem(f"1x ({fps:.0f} Hz)", 1)
            self.target_fps_divisor_combo.addItem(f"1/2x ({fps/2:.0f} Hz)", 2)
            self.target_fps_divisor_combo.addItem(f"1/3x ({fps/3:.0f} Hz)", 3)
            self.target_fps_divisor_combo.addItem(f"1/4x ({fps/4:.0f} Hz)", 4)
            # Restore current divisor
            current_divisor = self.config.display.target_fps_divisor
            index = self.target_fps_divisor_combo.findData(current_divisor)
            if index >= 0:
                self.target_fps_divisor_combo.setCurrentIndex(index)

        # Save config to file
        try:
            self.config.save(self.config_file)
            logging.info(f"Configuration saved to {self.config_file}")
        except Exception as e:
            logging.error(f"Failed to save configuration: {e}")

        # Trigger window resize to update preview sizes
        self.resizeEvent(None)

    def _on_display_changed(self, index):
        """Handle display selection change"""
        self.selected_screen_index = index
        logging.info(f"Display changed to index {index}")

        # Save monitor index to config
        self.config.display.index = index

        # Update screen dimensions and refresh rate from new display
        selected_screen = self.available_screens[index]
        screen_geometry = selected_screen.geometry()
        self.screen_width_px = screen_geometry.width()
        self.screen_height_px = screen_geometry.height()
        self.screen_fps = selected_screen.refreshRate()

        # Save measured FPS to config
        self.config.display.fps_measured = self.screen_fps

        logging.info(f"New screen: {self.screen_width_px}×{self.screen_height_px} px @ {self.screen_fps}Hz")

        # Update screen resolution fields
        if hasattr(self, 'screen_resolution_width_field'):
            self.screen_resolution_width_field.setText(f"{self.screen_width_px}")
            self.screen_resolution_height_field.setText(f"{self.screen_height_px}")

        # Recalculate field of view
        self._update_screen_fov()

        # Save config
        try:
            self.config.save(self.config_file)
            logging.info(f"Saved display selection: Display {index}")
        except Exception as e:
            logging.error(f"Failed to save config: {e}")

        # Trigger window resize to update preview sizes
        self.resizeEvent(None)

    def _on_target_fps_changed(self, index):
        """Handle target FPS divisor change"""
        divisor = self.target_fps_divisor_combo.itemData(index)
        old_divisor = self.config.display.target_fps_divisor

        if divisor != old_divisor:
            # Update config
            self.config.display.target_fps_divisor = divisor

            # Save config
            try:
                self.config.save(self.config_file)
                target_fps = self.screen_fps / divisor if self.screen_fps > 0 else 60 / divisor
                logging.info(f"Target FPS divisor changed: {old_divisor}x -> {divisor}x (effective: {target_fps:.0f} Hz)")
                logging.warning(f"IMPORTANT: Restart application for VSync divisor change to take effect")
            except Exception as e:
                logging.error(f"Failed to save config: {e}")

    def resizeEvent(self, event):
        """Handle window resize to maintain preview constraints

        Camera preview constraints:
        - Always square
        - Max width: 50% of total window width
        - Max height: 50% of total window height
        - Uses whichever is smaller to stay within both constraints

        Stimulus preview constraints:
        - Width matches camera preview
        - Height maintains screen aspect ratio
        """
        super().resizeEvent(event)

        # Force camera preview to be square and respect size constraints
        if hasattr(self, 'camera_preview_label'):
            window_size = self.size()
            # Max width is 50% of total window width
            max_width = window_size.width() // 2
            # Max height is 50% of total window height
            max_height = window_size.height() // 2
            # Since it's square, use the smaller of the two
            max_size = min(max_width, max_height)
            max_size = max(max_size, 200)  # At least minimum size

            # Set both minimum and maximum to the calculated size to enforce it
            self.camera_preview_label.setMinimumSize(max_size, max_size)
            self.camera_preview_label.setMaximumSize(max_size, max_size)
            self.camera_preview_label.setFixedSize(max_size, max_size)

            # Resize stimulus preview to match camera width but maintain screen aspect ratio
            if hasattr(self, 'stimulus_preview_label'):
                # Width = camera width
                stim_width = max_size

                # Height based on screen aspect ratio (only if dimensions are set)
                if self.screen_width_deg > 0 and self.screen_height_deg > 0:
                    aspect_ratio = self.screen_height_deg / self.screen_width_deg
                    stim_height = int(stim_width * aspect_ratio)
                else:
                    # Default to 16:9 aspect ratio if monitor dimensions not set
                    stim_height = int(stim_width * (9.0 / 16.0))

                self.stimulus_preview_label.setMinimumSize(stim_width, stim_height)
                self.stimulus_preview_label.setMaximumSize(stim_width, stim_height)
                self.stimulus_preview_label.setFixedSize(stim_width, stim_height)

    def closeEvent(self, event):
        """Clean shutdown of threads and resources"""
        if self.camera_thread is not None:
            self.camera_thread.stop()
            self.camera_thread.wait()

        logging.info("Application closing")
        event.accept()


def main():
    """Application entry point"""
    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    # Load config to get VSync divisor setting
    from isi.config import ISIConfig
    from pathlib import Path
    config_path = Path("isi_config.json")
    if config_path.exists():
        config = ISIConfig.load(config_path)
        swap_interval = config.display.target_fps_divisor
        logging.info(f"Loaded config: VSync divisor = {swap_interval}x")
    else:
        swap_interval = 1
        logging.warning("Config file not found, using default VSync divisor = 1x")

    # Set OpenGL surface format BEFORE creating QApplication
    from PyQt6.QtGui import QSurfaceFormat
    fmt = QSurfaceFormat()
    fmt.setSwapInterval(swap_interval)  # Set VSync divisor from config
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    QSurfaceFormat.setDefaultFormat(fmt)
    logging.info(f"OpenGL swap interval set to {swap_interval}")

    # Create application
    app = QApplication(sys.argv)
    app.setApplicationName("KimLab ISI")

    # Create and show main window
    window = MainWindow()
    window.show()

    # Run event loop
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
