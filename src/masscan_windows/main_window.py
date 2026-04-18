"""Main Qt window for the Masscan desktop frontend."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import json
import os
import subprocess

from PySide6.QtCore import QProcess, QTimer, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .backend import create_default_output_path, detect_masscan_executable, list_adapters
from .diagnostics import DiagnosticSession, create_session
from .models import ScanSettings
from .sqlite_export import (
    ExportMetadata,
    OpenPortRecord,
    create_capture_output_path,
    create_scan_id,
    normalize_export_path,
    update_open_port_record,
    write_sqlite_database,
)
from .parser import NdjsonTailParser, ScanResult
from .presets import (
    AUTO_ADAPTER_LABEL,
    BANNER_MODES,
    DISCOVERY_MODES,
    OUTPUT_FORMATS,
    PORT_PRESETS,
    RATE_PRESETS,
    SCAN_PROFILES,
    SHOW_MODES,
    TARGET_MODES,
    WAIT_PRESETS,
)
from .runtime import install_root, logs_root, profiles_root, runs_root, user_data_root


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.install_dir = install_root()
        self.user_data_dir = user_data_root()
        self.runs_dir = runs_root()
        self.profiles_dir = profiles_root()
        self.logs_dir = logs_root()
        self.parser = NdjsonTailParser()
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.SeparateChannels)
        self.output_poll_timer = QTimer(self)
        self.output_poll_timer.setInterval(500)
        self.output_poll_timer.timeout.connect(self._poll_output_file)
        self.output_file_position = 0
        self.current_output_path: Path | None = None
        self.current_export_path: Path | None = None
        self.current_settings: ScanSettings | None = None
        self.scan_started_at_utc: datetime | None = None
        self.stop_requested = False
        self.export_records: dict[tuple[str, int, str], OpenPortRecord] = {}
        self.unique_hosts: set[str] = set()
        self.open_count = 0
        self.banner_count = 0
        self.record_count = 0
        self.last_stdout_chunks: list[str] = []
        self.last_stderr_chunks: list[str] = []
        self.app_diagnostic_session = create_session(self.logs_dir, category="app")
        self.current_diagnostic_session: DiagnosticSession | None = None
        self.last_diagnostic_session_dir: Path | None = self.app_diagnostic_session.directory

        self.setWindowTitle("Masscan Windows GUI")
        self.resize(1450, 920)

        self._build_ui()
        self._connect_signals()
        self._load_initial_defaults()
        self.refresh_command_preview()
        self._record_event(
            "info",
            "app_started",
            "Application UI initialized.",
            install_dir=self.install_dir,
            user_data_dir=self.user_data_dir,
            logs_dir=self.logs_dir,
        )

    def _build_ui(self) -> None:
        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._build_left_panel())
        splitter.addWidget(self._build_right_panel())
        splitter.setSizes([520, 860])

        layout.addWidget(splitter)
        self.setCentralWidget(central)

        self.setStatusBar(QStatusBar(self))
        self.statusBar().showMessage("Ready")

        save_action = QAction("Save Profile", self)
        save_action.triggered.connect(self.save_profile)
        load_action = QAction("Load Profile", self)
        load_action.triggered.connect(self.load_profile)

        file_menu = self.menuBar().addMenu("&File")
        file_menu.addAction(save_action)
        file_menu.addAction(load_action)

    def _build_left_panel(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        root.addWidget(self._build_backend_group())
        root.addWidget(self._build_profile_group())
        root.addWidget(self._build_scan_group())
        root.addWidget(self._build_network_group())
        root.addWidget(self._build_output_group())
        root.addStretch(1)

        scroll.setWidget(content)
        return scroll

    def _build_right_panel(self) -> QWidget:
        panel = QWidget()
        root = QVBoxLayout(panel)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        metrics_row = QHBoxLayout()
        metrics_row.setSpacing(10)
        self.hosts_value = self._create_metric_card(metrics_row, "Hosts")
        self.open_value = self._create_metric_card(metrics_row, "Open Records")
        self.banner_value = self._create_metric_card(metrics_row, "Banner Records")
        self.total_value = self._create_metric_card(metrics_row, "Total Records")
        root.addLayout(metrics_row)

        preview_group = QGroupBox("Command Preview")
        preview_layout = QVBoxLayout(preview_group)
        self.command_preview = QPlainTextEdit()
        self.command_preview.setReadOnly(True)
        self.command_preview.setMaximumBlockCount(200)
        self.command_preview.setMinimumHeight(120)
        preview_layout.addWidget(self.command_preview)
        self.preview_hint = QLabel("Tip: use ndjson output for the best live-results experience.")
        preview_layout.addWidget(self.preview_hint)
        root.addWidget(preview_group)

        buttons = QHBoxLayout()
        self.save_profile_button = QPushButton("Save Profile")
        self.load_profile_button = QPushButton("Load Profile")
        self.start_button = QPushButton("Start Scan")
        self.stop_button = QPushButton("Stop")
        self.stop_button.setEnabled(False)
        buttons.addWidget(self.save_profile_button)
        buttons.addWidget(self.load_profile_button)
        buttons.addStretch(1)
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.stop_button)
        root.addLayout(buttons)

        results_group = QGroupBox("Live Results")
        results_layout = QVBoxLayout(results_group)
        self.results_table = QTableWidget(0, 8)
        self.results_table.setHorizontalHeaderLabels(
            ["Timestamp", "IP", "Port", "Protocol", "Record", "Status", "Service", "Banner"]
        )
        self.results_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.results_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.results_table.setAlternatingRowColors(True)
        self.results_table.verticalHeader().setVisible(False)
        self.results_table.horizontalHeader().setStretchLastSection(True)
        self.results_table.setSortingEnabled(False)
        results_layout.addWidget(self.results_table)
        root.addWidget(results_group, 1)

        log_group = QGroupBox("Logs And Diagnostics")
        log_layout = QVBoxLayout(log_group)
        actions = QHBoxLayout()
        self.open_logs_button = QPushButton("Open Log Folder")
        self.copy_diagnostics_button = QPushButton("Copy Diagnostics")
        actions.addWidget(self.open_logs_button)
        actions.addWidget(self.copy_diagnostics_button)
        actions.addStretch(1)
        log_layout.addLayout(actions)

        tabs = QTabWidget()
        self.log_output = QPlainTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setMaximumBlockCount(4000)
        self.diagnostic_output = QPlainTextEdit()
        self.diagnostic_output.setReadOnly(True)
        self.diagnostic_output.setMaximumBlockCount(4000)

        process_tab = QWidget()
        process_layout = QVBoxLayout(process_tab)
        process_layout.setContentsMargins(0, 0, 0, 0)
        process_layout.addWidget(self.log_output)

        diagnostic_tab = QWidget()
        diagnostic_layout = QVBoxLayout(diagnostic_tab)
        diagnostic_layout.setContentsMargins(0, 0, 0, 0)
        diagnostic_layout.addWidget(self.diagnostic_output)

        tabs.addTab(process_tab, "Process")
        tabs.addTab(diagnostic_tab, "Diagnostics")
        log_layout.addWidget(tabs)
        root.addWidget(log_group, 1)

        return panel

    def _build_backend_group(self) -> QGroupBox:
        group = QGroupBox("Backend")
        layout = QFormLayout(group)

        backend_row = QHBoxLayout()
        self.executable_edit = QLineEdit()
        self.browse_backend_button = QPushButton("Browse")
        self.detect_backend_button = QPushButton("Auto-detect")
        backend_row.addWidget(self.executable_edit, 1)
        backend_row.addWidget(self.browse_backend_button)
        backend_row.addWidget(self.detect_backend_button)
        layout.addRow("Masscan executable", self._wrap_row(backend_row))

        adapter_row = QHBoxLayout()
        self.adapter_combo = QComboBox()
        self.adapter_combo.setEditable(True)
        self.refresh_adapters_button = QPushButton("Refresh")
        adapter_row.addWidget(self.adapter_combo, 1)
        adapter_row.addWidget(self.refresh_adapters_button)
        layout.addRow("Adapter", self._wrap_row(adapter_row))

        return group

    def _build_profile_group(self) -> QGroupBox:
        group = QGroupBox("Scan Profile")
        layout = QFormLayout(group)

        self.profile_combo = QComboBox()
        self.profile_combo.addItems(SCAN_PROFILES.keys())
        layout.addRow("Profile", self.profile_combo)

        self.target_mode_combo = QComboBox()
        self.target_mode_combo.addItems(TARGET_MODES)
        layout.addRow("Target source", self.target_mode_combo)

        self.targets_edit = QPlainTextEdit()
        self.targets_edit.setPlaceholderText("Examples: 10.0.0.0/24 192.168.1.10 192.168.2.1-192.168.2.50")
        self.targets_edit.setMinimumHeight(90)
        layout.addRow("Targets", self.targets_edit)

        include_row = QHBoxLayout()
        self.include_file_edit = QLineEdit()
        self.include_file_button = QPushButton("Browse")
        include_row.addWidget(self.include_file_edit, 1)
        include_row.addWidget(self.include_file_button)
        layout.addRow("Include file", self._wrap_row(include_row))

        return group

    def _build_scan_group(self) -> QGroupBox:
        group = QGroupBox("Ports And Timing")
        layout = QFormLayout(group)

        self.port_preset_combo = QComboBox()
        self.port_preset_combo.addItems(PORT_PRESETS.keys())
        layout.addRow("Port preset", self.port_preset_combo)

        self.ports_edit = QLineEdit()
        layout.addRow("Ports", self.ports_edit)

        rate_row = QHBoxLayout()
        self.rate_preset_combo = QComboBox()
        self.rate_preset_combo.addItems(RATE_PRESETS.keys())
        self.rate_spin = QSpinBox()
        self.rate_spin.setMaximum(100_000_000)
        self.rate_spin.setSingleStep(100)
        rate_row.addWidget(self.rate_preset_combo, 2)
        rate_row.addWidget(self.rate_spin, 1)
        layout.addRow("Rate", self._wrap_row(rate_row))

        self.discovery_combo = QComboBox()
        self.discovery_combo.addItems(DISCOVERY_MODES)
        layout.addRow("Discovery mode", self.discovery_combo)

        self.banner_combo = QComboBox()
        self.banner_combo.addItems(BANNER_MODES)
        layout.addRow("Banner grab", self.banner_combo)

        self.retries_spin = QSpinBox()
        self.retries_spin.setRange(0, 100)
        layout.addRow("Retries", self.retries_spin)

        wait_row = QHBoxLayout()
        self.wait_preset_combo = QComboBox()
        self.wait_preset_combo.addItems(WAIT_PRESETS.keys())
        self.wait_edit = QLineEdit()
        wait_row.addWidget(self.wait_preset_combo, 2)
        wait_row.addWidget(self.wait_edit, 1)
        layout.addRow("Wait after send", self._wrap_row(wait_row))

        return group

    def _build_network_group(self) -> QGroupBox:
        group = QGroupBox("Network Overrides")
        layout = QFormLayout(group)

        self.adapter_ip_edit = QLineEdit()
        self.adapter_ip_edit.setPlaceholderText("Optional source IP")
        layout.addRow("Adapter IP", self.adapter_ip_edit)

        self.adapter_port_edit = QLineEdit()
        self.adapter_port_edit.setPlaceholderText("Optional source port or range")
        layout.addRow("Adapter port", self.adapter_port_edit)

        self.router_mac_edit = QLineEdit()
        self.router_mac_edit.setPlaceholderText("Optional router MAC")
        layout.addRow("Router MAC", self.router_mac_edit)

        self.exclude_edit = QPlainTextEdit()
        self.exclude_edit.setPlaceholderText("Optional excludes, separated by spaces or new lines")
        self.exclude_edit.setMinimumHeight(70)
        layout.addRow("Exclude targets", self.exclude_edit)

        exclude_file_row = QHBoxLayout()
        self.exclude_file_edit = QLineEdit()
        self.exclude_file_button = QPushButton("Browse")
        exclude_file_row.addWidget(self.exclude_file_edit, 1)
        exclude_file_row.addWidget(self.exclude_file_button)
        layout.addRow("Exclude file", self._wrap_row(exclude_file_row))

        return group

    def _build_output_group(self) -> QGroupBox:
        group = QGroupBox("Output And Diagnostics")
        layout = QFormLayout(group)

        self.show_mode_combo = QComboBox()
        self.show_mode_combo.addItems(SHOW_MODES)
        layout.addRow("Display status", self.show_mode_combo)

        self.output_format_combo = QComboBox()
        self.output_format_combo.addItems(OUTPUT_FORMATS)
        layout.addRow("Output format", self.output_format_combo)

        output_row = QHBoxLayout()
        self.output_file_edit = QLineEdit()
        self.output_file_button = QPushButton("Browse")
        output_row.addWidget(self.output_file_edit, 1)
        output_row.addWidget(self.output_file_button)
        layout.addRow("Output destination", self._wrap_row(output_row))

        self.output_destination_hint = QLabel()
        self.output_destination_hint.setWordWrap(True)
        layout.addRow("", self.output_destination_hint)

        self.append_output_checkbox = QCheckBox("Append to output file")
        self.packet_trace_checkbox = QCheckBox("Enable packet trace")
        self.offline_checkbox = QCheckBox("Offline mode")
        layout.addRow("", self.append_output_checkbox)
        layout.addRow("", self.packet_trace_checkbox)
        layout.addRow("", self.offline_checkbox)

        return group

    def _connect_signals(self) -> None:
        inputs = [
            self.executable_edit,
            self.profile_combo,
            self.target_mode_combo,
            self.targets_edit,
            self.include_file_edit,
            self.port_preset_combo,
            self.ports_edit,
            self.rate_preset_combo,
            self.rate_spin,
            self.discovery_combo,
            self.banner_combo,
            self.retries_spin,
            self.wait_preset_combo,
            self.wait_edit,
            self.adapter_combo,
            self.adapter_ip_edit,
            self.adapter_port_edit,
            self.router_mac_edit,
            self.exclude_edit,
            self.exclude_file_edit,
            self.show_mode_combo,
            self.output_format_combo,
            self.output_file_edit,
            self.append_output_checkbox,
            self.packet_trace_checkbox,
            self.offline_checkbox,
        ]

        for widget in inputs:
            signal = None
            if isinstance(widget, QLineEdit):
                signal = widget.textChanged
            elif isinstance(widget, QPlainTextEdit):
                signal = widget.textChanged
            elif isinstance(widget, QComboBox):
                signal = widget.currentTextChanged
            elif isinstance(widget, QSpinBox):
                signal = widget.valueChanged
            elif isinstance(widget, QCheckBox):
                signal = widget.stateChanged
            if signal is not None:
                signal.connect(self.refresh_command_preview)

        self.profile_combo.currentTextChanged.connect(self.apply_selected_profile)
        self.target_mode_combo.currentTextChanged.connect(self._sync_target_mode)
        self.port_preset_combo.currentTextChanged.connect(self._sync_port_preset)
        self.rate_preset_combo.currentTextChanged.connect(self._sync_rate_preset)
        self.wait_preset_combo.currentTextChanged.connect(self._sync_wait_preset)
        self.output_format_combo.currentTextChanged.connect(self._sync_output_format)

        self.browse_backend_button.clicked.connect(self.browse_backend)
        self.detect_backend_button.clicked.connect(self.detect_backend)
        self.refresh_adapters_button.clicked.connect(self.refresh_adapters)
        self.include_file_button.clicked.connect(self.browse_include_file)
        self.exclude_file_button.clicked.connect(self.browse_exclude_file)
        self.output_file_button.clicked.connect(self.browse_output_file)
        self.save_profile_button.clicked.connect(self.save_profile)
        self.load_profile_button.clicked.connect(self.load_profile)
        self.start_button.clicked.connect(self.start_scan)
        self.stop_button.clicked.connect(self.stop_scan)
        self.open_logs_button.clicked.connect(self.open_log_folder)
        self.copy_diagnostics_button.clicked.connect(self.copy_diagnostics)

        self.process.readyReadStandardOutput.connect(self._read_stdout)
        self.process.readyReadStandardError.connect(self._read_stderr)
        self.process.finished.connect(self._process_finished)
        self.process.stateChanged.connect(self._process_state_changed)

    def _load_initial_defaults(self) -> None:
        self.adapter_combo.addItem(AUTO_ADAPTER_LABEL, "")
        self.port_preset_combo.setCurrentText("Web services")
        self._sync_port_preset("Web services")
        self.rate_preset_combo.setCurrentText("Balanced (10,000 pps)")
        self._sync_rate_preset("Balanced (10,000 pps)")
        self.wait_preset_combo.setCurrentText("10 seconds")
        self._sync_wait_preset("10 seconds")
        self.output_format_combo.setCurrentText("ndjson")
        self._sync_output_format("ndjson")
        self._sync_target_mode(self.target_mode_combo.currentText())
        self.detect_backend()

    def _sync_target_mode(self, mode: str) -> None:
        direct_mode = mode == "Direct targets"
        self.targets_edit.setEnabled(direct_mode)
        self.include_file_edit.setEnabled(not direct_mode)
        self.include_file_button.setEnabled(not direct_mode)

    def _sync_port_preset(self, preset: str) -> None:
        value = PORT_PRESETS.get(preset)
        if value is not None:
            self.ports_edit.setText(value)

    def _sync_rate_preset(self, preset: str) -> None:
        value = RATE_PRESETS.get(preset)
        if value is not None:
            self.rate_spin.setValue(int(value))

    def _sync_wait_preset(self, preset: str) -> None:
        value = WAIT_PRESETS.get(preset)
        if value is not None:
            self.wait_edit.setText(str(value))

    def _sync_output_format(self, output_format: str) -> None:
        sqlite_selected = output_format == "sqlite"
        self.output_file_edit.setPlaceholderText(
            "SQLite database path (.sqlite, .db, or .sqlite3)"
            if sqlite_selected
            else "Output file path for the selected Masscan format"
        )
        self.output_destination_hint.setText(
            "SQLite writes a database after the scan finishes and keeps live results by using an internal ndjson capture file."
            if sqlite_selected
            else "Masscan writes this file directly in the selected format."
        )
        if sqlite_selected and self.append_output_checkbox.isChecked():
            self.append_output_checkbox.setChecked(False)
        self.append_output_checkbox.setEnabled(not sqlite_selected)
        self.append_output_checkbox.setToolTip(
            "SQLite exports already keep each scan as a separate database record, so Masscan append-output is not used."
            if sqlite_selected
            else ""
        )

    def _create_metric_card(self, parent_layout: QHBoxLayout, title: str) -> QLabel:
        frame = QFrame()
        frame.setObjectName("metricCard")
        inner = QVBoxLayout(frame)
        inner.setContentsMargins(14, 12, 14, 12)
        inner.setSpacing(4)
        title_label = QLabel(title)
        value_label = QLabel("0")
        value_label.setObjectName("metricValue")
        inner.addWidget(title_label)
        inner.addWidget(value_label)
        parent_layout.addWidget(frame, 1)
        return value_label

    def _wrap_row(self, layout: QHBoxLayout) -> QWidget:
        container = QWidget()
        container.setLayout(layout)
        return container

    def _append_diagnostics_line(self, text: str) -> None:
        self.diagnostic_output.appendPlainText(text.rstrip())

    def _active_diagnostic_sessions(self) -> list[DiagnosticSession]:
        sessions = [self.app_diagnostic_session]
        if self.current_diagnostic_session is not None:
            sessions.append(self.current_diagnostic_session)
        return sessions

    def _record_event(self, level: str, event: str, message: str, **fields: object) -> None:
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
        rendered = f"[{timestamp}] {level.upper()} {event}: {message}"
        if fields:
            rendered = f"{rendered} | {json.dumps(fields, default=str, ensure_ascii=True)}"
        self._append_diagnostics_line(rendered)
        for session in self._active_diagnostic_sessions():
            session.log(level, event, message, **fields)

    def _resolve_output_paths(self, settings: ScanSettings) -> tuple[Path | None, Path | None]:
        output_value = settings.output_file.strip()
        if not output_value:
            return None, None

        export_path = Path(output_value)
        if settings.output_format == "sqlite":
            export_path = normalize_export_path(str(export_path))
            return export_path, create_capture_output_path(export_path)

        return export_path, export_path

    def _render_command_preview(self, settings: ScanSettings, masscan_output_path: Path | None = None) -> str:
        prefix_lines: list[str] = []
        preview_output_path = masscan_output_path

        if settings.output_format == "sqlite":
            if preview_output_path is None:
                export_path, preview_output_path = self._resolve_output_paths(settings)
            else:
                export_path = self.current_export_path
                if export_path is None and settings.output_file.strip():
                    export_path = normalize_export_path(settings.output_file)

            if export_path is not None:
                prefix_lines.append(f"# Final SQLite database: {export_path}")
            if preview_output_path is not None:
                prefix_lines.append(f"# Internal ndjson capture: {preview_output_path}")
            else:
                prefix_lines.append("# SQLite uses an internal ndjson capture file during the scan.")

        preview = settings.command_preview(output_file=str(preview_output_path) if preview_output_path else "")
        errors = settings.validate(require_executable=False)
        if errors:
            prefix_lines.extend(["# Missing items:", *[f"# {error}" for error in errors]])
        if prefix_lines:
            return "\n".join(prefix_lines) + f"\n\n{preview}"
        return preview

    def _start_scan_diagnostics(self, settings: ScanSettings, arguments: list[str], command_preview: str) -> None:
        self.current_diagnostic_session = create_session(self.logs_dir, category="scan")
        self.last_diagnostic_session_dir = self.current_diagnostic_session.directory
        self.current_diagnostic_session.update_summary(
            executable_path=settings.executable_path,
            working_directory=self.user_data_dir,
            command_preview=command_preview,
            arguments=arguments,
            settings=settings.to_profile(),
            output_file=settings.output_file,
            masscan_output_file=str(self.current_output_path) if self.current_output_path else "",
        )
        self._record_event(
            "info",
            "scan_session_started",
            "Created diagnostic session for scan.",
            session_directory=self.current_diagnostic_session.directory,
        )

    def _finalize_scan_diagnostics(
        self,
        *,
        exit_code: int | None = None,
        exit_status: str | None = None,
        export_message: str | None = None,
    ) -> Path | None:
        if self.current_diagnostic_session is None:
            return None

        self.current_diagnostic_session.update_summary(
            finished_at_utc=datetime.now(timezone.utc),
            exit_code=exit_code,
            exit_status=exit_status,
            stopped_by_user=self.stop_requested,
            export_message=export_message,
            stdout_tail=self.last_stdout_chunks[-20:],
            stderr_tail=self.last_stderr_chunks[-20:],
        )
        directory = self.current_diagnostic_session.directory
        self.last_diagnostic_session_dir = directory
        self.current_diagnostic_session = None
        return directory

    def _append_process_output(self, text: str, *, stream: str) -> None:
        if not text:
            return

        self.log_output.appendPlainText(text.rstrip())
        if stream == "stdout":
            self.last_stdout_chunks.append(text)
            if self.current_diagnostic_session is not None:
                self.current_diagnostic_session.append_stdout(text)
        else:
            self.last_stderr_chunks.append(text)
            if self.current_diagnostic_session is not None:
                self.current_diagnostic_session.append_stderr(text)

        if self.current_diagnostic_session is not None:
            self.current_diagnostic_session.log(
                "info" if stream == "stdout" else "error",
                f"process_{stream}",
                f"Captured process {stream} output.",
                text=text,
            )

    def _render_failure_summary(self, exit_code: int, exit_status: QProcess.ExitStatus) -> str:
        stderr_excerpt = "".join(self.last_stderr_chunks[-8:]).strip()
        stdout_excerpt = "".join(self.last_stdout_chunks[-8:]).strip()
        parts = [
            f"Masscan exited with code {exit_code} and status "
            f"{'normal' if exit_status == QProcess.ExitStatus.NormalExit else 'crashed'}.",
        ]

        if stderr_excerpt:
            parts.append(f"Recent stderr:\n{stderr_excerpt}")
        elif stdout_excerpt:
            parts.append(f"Recent stdout:\n{stdout_excerpt}")

        if self.last_diagnostic_session_dir:
            parts.append(f"Diagnostics folder:\n{self.last_diagnostic_session_dir}")

        return "\n\n".join(parts)

    def _run_preflight_check(self, settings: ScanSettings, arguments: list[str]) -> bool:
        command = [settings.executable_path, *arguments, "--echo"]
        self._record_event(
            "info",
            "preflight_started",
            "Validating scan command with Masscan --echo.",
            command=command,
        )

        try:
            completed = subprocess.run(
                command,
                cwd=str(self.user_data_dir),
                capture_output=True,
                text=True,
                check=False,
                timeout=15,
            )
        except Exception as exc:  # noqa: BLE001
            self._record_event("error", "preflight_exception", "Preflight validation failed to run.", error=str(exc))
            QMessageBox.critical(
                self,
                "Scan validation failed",
                f"The scan command could not be validated before launch.\n\n{exc}",
            )
            return False

        self._record_event(
            "info" if completed.returncode == 0 else "error",
            "preflight_completed",
            "Masscan preflight validation finished.",
            return_code=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
        )

        if completed.returncode == 0:
            return True

        details = (completed.stderr or completed.stdout or "Masscan rejected the generated command.").strip()
        if self.current_diagnostic_session is not None:
            self.current_diagnostic_session.append_stdout(completed.stdout)
            self.current_diagnostic_session.append_stderr(completed.stderr)

        QMessageBox.critical(
            self,
            "Scan validation failed",
            "Masscan rejected the generated command before the scan started.\n\n"
            f"{details}\n\n"
            f"Diagnostics folder:\n{self.last_diagnostic_session_dir}",
        )
        return False

    def open_log_folder(self, *_args) -> None:
        target = self.last_diagnostic_session_dir or self.logs_dir
        try:
            if os.name == "nt" and hasattr(os, "startfile"):
                os.startfile(str(target))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["explorer", str(target)])
            self._record_event("info", "open_log_folder", "Opened diagnostics folder.", target=target)
        except Exception as exc:  # noqa: BLE001
            self._record_event("error", "open_log_folder_failed", "Failed to open diagnostics folder.", error=str(exc))
            QMessageBox.warning(
                self,
                "Open log folder failed",
                f"The diagnostics folder could not be opened automatically.\n\n{target}\n\n{exc}",
            )

    def copy_diagnostics(self, *_args) -> None:
        command_text = self.command_preview.toPlainText().strip()
        payload = [
            f"Diagnostics folder: {self.last_diagnostic_session_dir or self.logs_dir}",
            f"Working directory: {self.user_data_dir}",
        ]
        if command_text:
            payload.extend(["", "Command preview:", command_text])
        stderr_excerpt = "".join(self.last_stderr_chunks[-8:]).strip()
        stdout_excerpt = "".join(self.last_stdout_chunks[-8:]).strip()
        if stderr_excerpt:
            payload.extend(["", "Recent stderr:", stderr_excerpt])
        elif stdout_excerpt:
            payload.extend(["", "Recent stdout:", stdout_excerpt])

        QApplication.clipboard().setText("\n".join(payload))
        self._record_event("info", "copy_diagnostics", "Copied diagnostics summary to clipboard.")

    def _process_state_changed(self, state: QProcess.ProcessState) -> None:
        label = {
            QProcess.ProcessState.NotRunning: "not-running",
            QProcess.ProcessState.Starting: "starting",
            QProcess.ProcessState.Running: "running",
        }.get(state, str(int(state)))
        self._record_event("info", "process_state_changed", "Masscan process state changed.", state=label)

    def refresh_command_preview(self, *_args) -> None:
        settings = self.collect_settings()
        _export_path, masscan_output_path = self._resolve_output_paths(settings)
        self.command_preview.setPlainText(self._render_command_preview(settings, masscan_output_path))
        self.preview_hint.setText(
            "Tip: ndjson and sqlite keep the live results table fully populated."
            if settings.uses_ndjson_pipeline()
            else "Live table updates are optimized for ndjson or sqlite output."
        )

    def collect_settings(self) -> ScanSettings:
        adapter_text = self.adapter_combo.currentData()
        if adapter_text is None:
            adapter_text = self.adapter_combo.currentText()
        adapter_value = "" if adapter_text == AUTO_ADAPTER_LABEL else str(adapter_text).strip()

        return ScanSettings(
            executable_path=self.executable_edit.text().strip(),
            profile_name=self.profile_combo.currentText(),
            target_mode=self.target_mode_combo.currentText(),
            targets=self.targets_edit.toPlainText(),
            include_file=self.include_file_edit.text().strip(),
            ports_preset=self.port_preset_combo.currentText(),
            ports=self.ports_edit.text().strip(),
            rate_preset=self.rate_preset_combo.currentText(),
            rate=int(self.rate_spin.value()),
            discovery_mode=self.discovery_combo.currentText(),
            banner_mode=self.banner_combo.currentText(),
            adapter=adapter_value,
            adapter_ip=self.adapter_ip_edit.text().strip(),
            adapter_port=self.adapter_port_edit.text().strip(),
            router_mac=self.router_mac_edit.text().strip(),
            exclude_targets=self.exclude_edit.toPlainText(),
            exclude_file=self.exclude_file_edit.text().strip(),
            retries=int(self.retries_spin.value()),
            wait_preset=self.wait_preset_combo.currentText(),
            wait_value=self.wait_edit.text().strip(),
            show_mode=self.show_mode_combo.currentText(),
            output_format=self.output_format_combo.currentText(),
            output_file=self.output_file_edit.text().strip(),
            append_output=self.append_output_checkbox.isChecked(),
            packet_trace=self.packet_trace_checkbox.isChecked(),
            offline=self.offline_checkbox.isChecked(),
        )

    def apply_selected_profile(self, profile_name: str) -> None:
        profile = SCAN_PROFILES.get(profile_name, {})
        if not profile:
            return
        if "ports_preset" in profile:
            self.port_preset_combo.setCurrentText(profile["ports_preset"])
        if "ports" in profile:
            self.ports_edit.setText(profile["ports"])
        if "rate_preset" in profile:
            self.rate_preset_combo.setCurrentText(profile["rate_preset"])
        if "rate" in profile:
            self.rate_spin.setValue(int(profile["rate"]))
        if "banner_mode" in profile:
            self.banner_combo.setCurrentText(profile["banner_mode"])
        if "wait_preset" in profile:
            self.wait_preset_combo.setCurrentText(profile["wait_preset"])
        if "wait_value" in profile:
            self.wait_edit.setText(str(profile["wait_value"]))

    def browse_backend(self, *_args) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Masscan Executable",
            str(self.install_dir),
            "Executables (*.exe);;All files (*.*)",
        )
        if path:
            self.executable_edit.setText(path)

    def detect_backend(self, *_args) -> None:
        detected = detect_masscan_executable(self.install_dir)
        if detected:
            self.executable_edit.setText(str(detected))
            self.statusBar().showMessage(f"Detected backend: {detected}", 4000)
            self._record_event("info", "backend_detected", "Masscan backend auto-detected.", executable=detected)
            self.refresh_adapters()
        else:
            self._record_event("warning", "backend_not_detected", "No Masscan backend was auto-detected.")
            self.statusBar().showMessage("No Masscan executable was auto-detected.", 4000)

    def refresh_adapters(self, *_args) -> None:
        executable = self.executable_edit.text().strip()
        if not executable:
            self.statusBar().showMessage("Choose a backend before refreshing adapters.", 4000)
            return

        previous_text = self.adapter_combo.currentText()
        self.adapter_combo.clear()
        self.adapter_combo.addItem(AUTO_ADAPTER_LABEL, "")

        try:
            adapters = list_adapters(executable)
        except Exception as exc:  # noqa: BLE001
            self._record_event("error", "refresh_adapters_failed", "Adapter refresh failed.", executable=executable, error=str(exc))
            self.statusBar().showMessage(f"Adapter refresh failed: {exc}", 5000)
            return

        for name, description in adapters:
            display = f"{name} | {description}"
            self.adapter_combo.addItem(display, name)

        if previous_text:
            self.adapter_combo.setEditText(previous_text)
        self._record_event("info", "refresh_adapters_completed", "Adapter list refreshed.", adapter_count=len(adapters))
        self.statusBar().showMessage(f"Loaded {len(adapters)} adapters.", 4000)

    def browse_include_file(self, *_args) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Include File",
            str(self.user_data_dir),
            "Text files (*.txt *.lst *.conf);;All files (*.*)",
        )
        if path:
            self.include_file_edit.setText(path)

    def browse_exclude_file(self, *_args) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Exclude File",
            str(self.user_data_dir),
            "Text files (*.txt *.lst *.conf);;All files (*.*)",
        )
        if path:
            self.exclude_file_edit.setText(path)

    def browse_output_file(self, *_args) -> None:
        output_format = self.output_format_combo.currentText()
        selected_path = self.output_file_edit.text().strip() or str(self.runs_dir)
        filters = {
            "ndjson": "NDJSON files (*.ndjson);;All files (*.*)",
            "json": "JSON files (*.json);;All files (*.*)",
            "sqlite": "SQLite databases (*.sqlite *.db *.sqlite3);;All files (*.*)",
            "xml": "XML files (*.xml);;All files (*.*)",
            "grepable": "Text files (*.txt *.grepable);;All files (*.*)",
            "list": "Text files (*.txt *.list);;All files (*.*)",
            "binary": "Masscan binary files (*.scan *.bin);;All files (*.*)",
        }
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Select Output Destination",
            selected_path,
            filters.get(output_format, "All files (*.*)"),
        )
        if path:
            if output_format == "sqlite":
                path = str(normalize_export_path(path))
            self.output_file_edit.setText(path)

    def start_scan(self, *_args) -> None:
        settings = self.collect_settings()
        if not settings.output_file:
            settings.output_file = str(create_default_output_path(self.user_data_dir, settings.output_format))
            self.output_file_edit.setText(settings.output_file)
        if settings.output_format == "sqlite":
            normalized_export_path = normalize_export_path(settings.output_file)
            settings.output_file = str(normalized_export_path)
            self.output_file_edit.setText(settings.output_file)

        errors = settings.validate(require_executable=True)
        if errors:
            QMessageBox.warning(self, "Scan configuration needs attention", "\n".join(errors))
            return

        export_path, masscan_output_path = self._resolve_output_paths(settings)
        if export_path is None or masscan_output_path is None:
            QMessageBox.warning(self, "Scan configuration needs attention", "Choose an output destination before starting a scan.")
            return

        export_path.parent.mkdir(parents=True, exist_ok=True)
        masscan_output_path.parent.mkdir(parents=True, exist_ok=True)

        self.current_settings = settings
        self.current_export_path = export_path
        self.scan_started_at_utc = datetime.now(timezone.utc)
        self.stop_requested = False
        self.current_output_path = masscan_output_path
        self.output_file_position = (
            masscan_output_path.stat().st_size if settings.append_output and masscan_output_path.exists() else 0
        )
        self.parser.reset()
        self._reset_results()
        self.export_records.clear()
        self.log_output.clear()
        self.diagnostic_output.clear()
        self.last_stdout_chunks.clear()
        self.last_stderr_chunks.clear()
        command_preview = self._render_command_preview(settings, masscan_output_path)
        self.command_preview.setPlainText(command_preview)
        arguments = settings.build_arguments(output_file=str(masscan_output_path))
        self._start_scan_diagnostics(settings, arguments, command_preview)
        if not self._run_preflight_check(settings, arguments):
            self._record_event("error", "scan_aborted_preflight", "Scan aborted because preflight validation failed.")
            self._finalize_scan_diagnostics(exit_code=None, exit_status="preflight_failed")
            self.current_settings = None
            self.current_export_path = None
            self.scan_started_at_utc = None
            self.current_output_path = None
            return

        self.process.setWorkingDirectory(str(self.user_data_dir))
        self.process.setProgram(settings.executable_path)
        self.process.setArguments(arguments)
        self._record_event(
            "info",
            "scan_starting",
            "Launching Masscan process.",
            executable=settings.executable_path,
            arguments=arguments,
            working_directory=self.user_data_dir,
        )
        self.process.start()

        if not self.process.waitForStarted(3000):
            self._record_event("error", "scan_start_failed", "Masscan process failed to start.")
            self._finalize_scan_diagnostics(exit_code=None, exit_status="failed_to_start")
            self.current_settings = None
            self.current_export_path = None
            self.scan_started_at_utc = None
            self.current_output_path = None
            QMessageBox.critical(self, "Failed to start scan", "Masscan could not be launched.")
            return

        if settings.uses_ndjson_pipeline():
            self.output_poll_timer.start()

        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.statusBar().showMessage("Scan started")

    def stop_scan(self, *_args) -> None:
        if self.process.state() == QProcess.ProcessState.NotRunning:
            return
        self.stop_requested = True
        self._record_event("warning", "scan_stop_requested", "User requested scan termination.")
        self.process.terminate()
        QTimer.singleShot(2000, self._kill_process_if_needed)
        self.statusBar().showMessage("Stopping scan...")

    def _kill_process_if_needed(self) -> None:
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.kill()

    def _read_stdout(self) -> None:
        text = bytes(self.process.readAllStandardOutput()).decode(errors="replace")
        self._append_process_output(text, stream="stdout")

    def _read_stderr(self) -> None:
        text = bytes(self.process.readAllStandardError()).decode(errors="replace")
        self._append_process_output(text, stream="stderr")

    def _poll_output_file(self) -> None:
        if not self.current_output_path or not self.current_output_path.exists():
            return

        with self.current_output_path.open("r", encoding="utf-8", errors="replace") as handle:
            handle.seek(self.output_file_position)
            chunk = handle.read()
            self.output_file_position = handle.tell()

        if not chunk:
            return

        results = self.parser.feed(chunk)
        if results:
            self._append_results(results)

    def _append_results(self, results: list[ScanResult]) -> None:
        for result in results:
            update_open_port_record(self.export_records, result)
            row = self.results_table.rowCount()
            self.results_table.insertRow(row)
            values = [
                result.timestamp,
                result.ip,
                str(result.port),
                result.proto,
                result.record_type,
                result.status,
                result.service_name,
                result.banner,
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() ^ Qt.ItemFlag.ItemIsEditable)
                self.results_table.setItem(row, column, item)

            self.record_count += 1
            if result.ip:
                self.unique_hosts.add(result.ip)
            if result.record_type == "status" and result.status == "open":
                self.open_count += 1
            if result.record_type == "banner" and result.banner:
                self.banner_count += 1

        self.hosts_value.setText(str(len(self.unique_hosts)))
        self.open_value.setText(str(self.open_count))
        self.banner_value.setText(str(self.banner_count))
        self.total_value.setText(str(self.record_count))
        self.results_table.scrollToBottom()

    def _reset_results(self) -> None:
        self.results_table.setRowCount(0)
        self.export_records.clear()
        self.unique_hosts.clear()
        self.open_count = 0
        self.banner_count = 0
        self.record_count = 0
        self.hosts_value.setText("0")
        self.open_value.setText("0")
        self.banner_value.setText("0")
        self.total_value.setText("0")

    def _process_finished(self, exit_code: int, exit_status: QProcess.ExitStatus) -> None:
        self.output_poll_timer.stop()
        self._poll_output_file()
        export_message = self._export_sqlite_database(exit_code, exit_status)
        self._record_event(
            "info" if exit_code == 0 and exit_status == QProcess.ExitStatus.NormalExit else "error",
            "scan_finished",
            "Masscan process finished.",
            exit_code=exit_code,
            exit_status="normal" if exit_status == QProcess.ExitStatus.NormalExit else "crashed",
            stop_requested=self.stop_requested,
            export_message=export_message,
        )
        diagnostic_dir = self._finalize_scan_diagnostics(
            exit_code=exit_code,
            exit_status="normal" if exit_status == QProcess.ExitStatus.NormalExit else "crashed",
            export_message=export_message,
        )
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.statusBar().showMessage(export_message or "Scan finished", 8000 if export_message else 5000)
        if exit_code != 0 and not self.stop_requested:
            QMessageBox.warning(self, "Scan failed", self._render_failure_summary(exit_code, exit_status))
        elif diagnostic_dir is not None:
            self._append_diagnostics_line(f"Diagnostics saved under: {diagnostic_dir}")
        self.current_settings = None
        self.current_export_path = None
        self.scan_started_at_utc = None
        self.current_output_path = None
        self.stop_requested = False

    def _export_sqlite_database(self, exit_code: int, exit_status: QProcess.ExitStatus) -> str | None:
        if not self.current_settings or self.current_settings.output_format != "sqlite":
            return None

        export_path = self.current_export_path or normalize_export_path(self.current_settings.output_file)
        metadata = ExportMetadata(
            scan_id=create_scan_id(),
            started_at_utc=self.scan_started_at_utc or datetime.now(timezone.utc),
            finished_at_utc=datetime.now(timezone.utc),
            export_file=str(export_path),
            capture_file=str(self.current_output_path) if self.current_output_path else "",
            total_record_count=self.record_count,
            open_record_count=self.open_count,
            banner_record_count=self.banner_count,
            process_exit_code=int(exit_code),
            process_exit_status="normal" if exit_status == QProcess.ExitStatus.NormalExit else "crashed",
            stopped_by_user=self.stop_requested,
        )

        try:
            summary = write_sqlite_database(export_path, self.current_settings, metadata, self.export_records)
        except Exception as exc:  # noqa: BLE001
            self.log_output.appendPlainText(f"SQLite export failed: {exc}")
            self._record_event("error", "sqlite_export_failed", "SQLite export file could not be written.", error=str(exc))
            QMessageBox.warning(
                self,
                "SQLite export failed",
                f"The scan finished, but the SQLite database could not be written.\n\n{exc}",
            )
            return None

        if self.current_output_path and self.current_output_path != export_path:
            try:
                self.current_output_path.unlink(missing_ok=True)
                self._record_event(
                    "info",
                    "sqlite_capture_removed",
                    "Removed temporary ndjson capture file after SQLite export.",
                    capture_file=self.current_output_path,
                )
            except Exception as exc:  # noqa: BLE001
                self._record_event(
                    "warning",
                    "sqlite_capture_cleanup_failed",
                    "Temporary ndjson capture file could not be removed.",
                    capture_file=self.current_output_path,
                    error=str(exc),
                )

        message = (
            f"SQLite export written to {summary.export_path} "
            f"({summary.open_host_count} hosts, {summary.open_port_count} open ports)."
        )
        self.log_output.appendPlainText(message)
        self._record_event(
            "info",
            "sqlite_export_written",
            "SQLite export completed.",
            export_path=summary.export_path,
            open_host_count=summary.open_host_count,
            open_port_count=summary.open_port_count,
        )
        return message

    def save_profile(self, *_args) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save GUI Profile",
            str(self.profiles_dir / "scan-profile.json"),
            "JSON files (*.json)",
        )
        if not path:
            return

        payload = {
            "app": "masscan-windows-gui",
            "version": 1,
            "settings": self.collect_settings().to_profile(),
        }

        Path(path).write_text(json.dumps(payload, indent=2), encoding="utf-8")
        self.statusBar().showMessage(f"Saved profile to {path}", 4000)

    def load_profile(self, *_args) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Load GUI Profile",
            str(self.profiles_dir),
            "JSON files (*.json)",
        )
        if not path:
            return

        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        settings = ScanSettings.from_profile(payload.get("settings", payload))
        self._apply_settings(settings)
        self.statusBar().showMessage(f"Loaded profile from {path}", 4000)

    def _apply_settings(self, settings: ScanSettings) -> None:
        self.executable_edit.setText(settings.executable_path)
        self.profile_combo.setCurrentText(settings.profile_name)
        self.target_mode_combo.setCurrentText(settings.target_mode)
        self.targets_edit.setPlainText(settings.targets)
        self.include_file_edit.setText(settings.include_file)
        self.port_preset_combo.setCurrentText(settings.ports_preset)
        self.ports_edit.setText(settings.ports)
        self.rate_preset_combo.setCurrentText(settings.rate_preset)
        self.rate_spin.setValue(settings.rate)
        self.discovery_combo.setCurrentText(settings.discovery_mode)
        self.banner_combo.setCurrentText(settings.banner_mode)
        self.adapter_combo.setEditText(settings.adapter or AUTO_ADAPTER_LABEL)
        self.adapter_ip_edit.setText(settings.adapter_ip)
        self.adapter_port_edit.setText(settings.adapter_port)
        self.router_mac_edit.setText(settings.router_mac)
        self.exclude_edit.setPlainText(settings.exclude_targets)
        self.exclude_file_edit.setText(settings.exclude_file)
        self.retries_spin.setValue(settings.retries)
        self.wait_preset_combo.setCurrentText(settings.wait_preset)
        self.wait_edit.setText(settings.wait_value)
        self.show_mode_combo.setCurrentText(settings.show_mode)
        self.output_format_combo.setCurrentText(settings.output_format)
        self.output_file_edit.setText(settings.output_file)
        self.append_output_checkbox.setChecked(settings.append_output)
        self.packet_trace_checkbox.setChecked(settings.packet_trace)
        self.offline_checkbox.setChecked(settings.offline)
        self._sync_target_mode(settings.target_mode)
        self._sync_output_format(settings.output_format)
        self.refresh_command_preview()


def build_stylesheet() -> str:
    return """
    QWidget {
        font-size: 13px;
    }
    QMainWindow {
        background: #f4f7fb;
    }
    QGroupBox {
        border: 1px solid #d6deea;
        border-radius: 12px;
        margin-top: 14px;
        padding: 14px 12px 12px 12px;
        background: #ffffff;
        font-weight: 600;
    }
    QGroupBox::title {
        subcontrol-origin: margin;
        left: 12px;
        padding: 0 4px;
        color: #16324f;
    }
    QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QTableWidget {
        border: 1px solid #c7d2e4;
        border-radius: 10px;
        padding: 6px 8px;
        background: #fcfdff;
    }
    QPushButton {
        border: 0;
        border-radius: 10px;
        padding: 8px 14px;
        background: #1d4ed8;
        color: white;
        font-weight: 600;
    }
    QPushButton:disabled {
        background: #9db4eb;
    }
    QCheckBox {
        padding: 2px 0;
    }
    QFrame#metricCard {
        background: #ffffff;
        border: 1px solid #d6deea;
        border-radius: 14px;
    }
    QLabel#metricValue {
        font-size: 24px;
        font-weight: 700;
        color: #0f3d64;
    }
    """


def launch() -> int:
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("Masscan Windows GUI")
    app.setStyleSheet(build_stylesheet())
    window = MainWindow()
    window.show()
    return app.exec()
