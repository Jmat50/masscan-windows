"""Data models and command construction."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import shlex
import subprocess


def split_entries(text: str) -> list[str]:
    collapsed = text.replace("\r", " ").replace("\n", " ").strip()
    if not collapsed:
        return []
    return shlex.split(collapsed)


@dataclass(slots=True)
class ScanSettings:
    executable_path: str = ""
    profile_name: str = "Custom"
    target_mode: str = "Direct targets"
    targets: str = ""
    include_file: str = ""
    ports_preset: str = "Custom"
    ports: str = ""
    rate_preset: str = "Balanced (10,000 pps)"
    rate: int = 10000
    discovery_mode: str = "SYN scan only"
    banner_mode: str = "Disabled"
    adapter: str = ""
    adapter_ip: str = ""
    adapter_port: str = ""
    router_mac: str = ""
    exclude_targets: str = ""
    exclude_file: str = ""
    retries: int = 1
    wait_preset: str = "10 seconds"
    wait_value: str = "10"
    show_mode: str = "Open only"
    output_format: str = "ndjson"
    output_file: str = ""
    append_output: bool = False
    packet_trace: bool = False
    offline: bool = False

    def validate(self, *, require_executable: bool) -> list[str]:
        errors: list[str] = []
        target_entries: list[str] = []

        if require_executable:
            if not self.executable_path:
                errors.append("Select a Masscan executable before starting a scan.")
            elif not Path(self.executable_path).exists():
                errors.append(f"Masscan executable was not found: {self.executable_path}")

        try:
            if self.target_mode == "Direct targets":
                target_entries = split_entries(self.targets)
            split_entries(self.exclude_targets)
        except ValueError as exc:
            errors.append(f"One of the target or exclude entries could not be parsed: {exc}")

        if self.target_mode == "Direct targets" and not target_entries:
            errors.append("Add at least one target range, host, or CIDR block.")

        if self.target_mode == "Include file" and not self.include_file:
            errors.append("Choose an include file when target mode is set to Include file.")

        if not self.ports.strip():
            errors.append("Choose a port preset or enter a custom port list.")

        if self.rate <= 0:
            errors.append("Rate must be greater than zero.")

        wait_value = self.wait_value.strip()
        if not wait_value:
            errors.append("Choose a wait time or provide a custom wait value.")
        elif wait_value.lower() != "forever":
            try:
                if int(wait_value) < 0:
                    errors.append("Wait time cannot be negative.")
            except ValueError:
                errors.append("Wait time must be an integer number of seconds or 'forever'.")

        return errors

    def uses_ndjson_pipeline(self) -> bool:
        return self.output_format in {"ndjson", "sqlite"}

    def masscan_output_format(self) -> str:
        return "ndjson" if self.output_format == "sqlite" else self.output_format

    def build_arguments(self, *, output_file: str | None = None) -> list[str]:
        args: list[str] = []

        if self.target_mode == "Direct targets":
            args.extend(split_entries(self.targets))
        elif self.include_file:
            args.extend(["--includefile", self.include_file])

        if self.ports.strip():
            args.extend(["--ports", self.ports.strip()])

        args.extend(["--rate", str(self.rate)])

        if self.discovery_mode == "SYN scan + ICMP ping":
            args.append("--ping")

        if self.banner_mode == "Enabled":
            args.append("--banners")

        if self.adapter:
            args.extend(["--adapter", self.adapter])

        if self.adapter_ip.strip():
            args.extend(["--adapter-ip", self.adapter_ip.strip()])

        if self.adapter_port.strip():
            args.extend(["--adapter-port", self.adapter_port.strip()])

        if self.router_mac.strip():
            args.extend(["--router-mac", self.router_mac.strip()])

        for entry in split_entries(self.exclude_targets):
            args.extend(["--exclude", entry])

        if self.exclude_file.strip():
            args.extend(["--excludefile", self.exclude_file.strip()])

        args.extend(["--retries", str(self.retries)])

        if self.wait_value.strip():
            args.extend(["--wait", self.wait_value.strip()])

        if self.show_mode == "Open only":
            args.append("--open")
        elif self.show_mode == "Open + closed":
            args.extend(["--show", "closed"])
        elif self.show_mode == "Closed only":
            args.extend(["--show", "closed", "--noshow", "open"])

        if self.append_output:
            args.append("--append-output")

        if self.packet_trace:
            args.append("--packet-trace")

        if self.offline:
            args.append("--offline")

        resolved_output_file = (output_file or self.output_file).strip()
        if resolved_output_file:
            args.extend(
                [
                    "--output-format",
                    self.masscan_output_format(),
                    "--output-file",
                    resolved_output_file,
                ]
            )

        return [arg for arg in args if arg != ""]

    def command_preview(self, *, output_file: str | None = None) -> str:
        command = [self.executable_path or "masscan.exe", *self.build_arguments(output_file=output_file)]
        return subprocess.list2cmdline(command)

    def to_profile(self) -> dict:
        return asdict(self)

    @classmethod
    def from_profile(cls, payload: dict) -> "ScanSettings":
        legacy_mysql_export = str(payload.get("mysql_export_file", "")).strip()
        valid = {field.name for field in cls.__dataclass_fields__.values()}
        filtered = {key: value for key, value in payload.items() if key in valid}
        if legacy_mysql_export and filtered.get("output_format", "ndjson") == "ndjson":
            filtered["output_format"] = "sqlite"
            filtered["output_file"] = legacy_mysql_export
        return cls(**filtered)
