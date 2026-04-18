"""UI presets and dropdown values."""

AUTO_ADAPTER_LABEL = "Auto-detect from Masscan"

TARGET_MODES = [
    "Direct targets",
    "Include file",
]

DISCOVERY_MODES = [
    "SYN scan only",
    "SYN scan + ICMP ping",
]

BANNER_MODES = [
    "Disabled",
    "Enabled",
]

SHOW_MODES = [
    "Open only",
    "Open + closed",
    "Closed only",
]

OUTPUT_FORMATS = [
    "ndjson",
    "json",
    "sqlite",
    "xml",
    "grepable",
    "list",
    "binary",
]

PORT_PRESETS = {
    "Custom": "",
    "Web services": "80,443,8080,8443",
    "Remote access": "22,3389,5900,5938",
    "Windows infrastructure": "53,88,135,139,389,445,464,593,636,3268,3269,5985,9389",
    "Mail services": "25,110,143,465,587,993,995",
    "Database services": "1433,1521,3306,5432,27017",
    "Top 1-1024": "1-1024",
    "All TCP ports": "0-65535",
}

RATE_PRESETS = {
    "Safe lab (100 pps)": 100,
    "Careful (1,000 pps)": 1000,
    "Balanced (10,000 pps)": 10000,
    "Fast LAN (50,000 pps)": 50000,
    "Aggressive (100,000 pps)": 100000,
    "Custom": None,
}

WAIT_PRESETS = {
    "10 seconds": "10",
    "30 seconds": "30",
    "60 seconds": "60",
    "Forever": "forever",
    "Custom": None,
}

SCAN_PROFILES = {
    "Custom": {},
    "Quick Web Survey": {
        "ports_preset": "Web services",
        "ports": PORT_PRESETS["Web services"],
        "rate_preset": "Balanced (10,000 pps)",
        "rate": RATE_PRESETS["Balanced (10,000 pps)"],
        "banner_mode": "Enabled",
        "wait_preset": "30 seconds",
        "wait_value": WAIT_PRESETS["30 seconds"],
    },
    "Remote Access Survey": {
        "ports_preset": "Remote access",
        "ports": PORT_PRESETS["Remote access"],
        "rate_preset": "Careful (1,000 pps)",
        "rate": RATE_PRESETS["Careful (1,000 pps)"],
        "banner_mode": "Disabled",
        "wait_preset": "30 seconds",
        "wait_value": WAIT_PRESETS["30 seconds"],
    },
    "Windows Network Services": {
        "ports_preset": "Windows infrastructure",
        "ports": PORT_PRESETS["Windows infrastructure"],
        "rate_preset": "Balanced (10,000 pps)",
        "rate": RATE_PRESETS["Balanced (10,000 pps)"],
        "banner_mode": "Disabled",
        "wait_preset": "30 seconds",
        "wait_value": WAIT_PRESETS["30 seconds"],
    },
    "Database Exposure Check": {
        "ports_preset": "Database services",
        "ports": PORT_PRESETS["Database services"],
        "rate_preset": "Careful (1,000 pps)",
        "rate": RATE_PRESETS["Careful (1,000 pps)"],
        "banner_mode": "Enabled",
        "wait_preset": "30 seconds",
        "wait_value": WAIT_PRESETS["30 seconds"],
    },
}
