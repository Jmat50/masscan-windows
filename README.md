# Masscan Windows GUI

This project turns the upstream `masscan` scanner into a Windows-first desktop application built with Python and Qt (`PySide6`).

The desktop app focuses on:

- a friendlier workflow for the most common Masscan settings
- dropdown-driven presets for ports, rates, wait time, scan profiles, and output format
- command preview before launch
- live process log output
- live result parsing when using `ndjson`
- SQLite export as a built-in output format option
- save/load scan profiles as JSON

## First-Run Setup In Source Mode

When you run the project directly from this repository with Python, the launcher performs first-run bootstrap automatically.

On first launch in source mode it will:

- ensure `pip` is available
- run `python -m pip install -r requirements.txt` when the Python dependencies are missing or outdated
- make sure the bundled Masscan backend exists
- build the bundled backend automatically if it is missing and a supported make tool is available
- run the backend self-test

This source-mode bootstrap is meant for developers and advanced users working from the repository. It is not the same thing as the packaged Windows installer.

The one exception is the Windows packet-capture driver layer. Real scans still need Npcap or another WinPcap-compatible driver.

This project now includes a guided non-OEM flow for that dependency:

- the full Windows installer prompts the user if Npcap is missing and offers to open the official Npcap download page
- the packaged standalone app also prompts on launch if Npcap is still missing

Because the free Npcap edition cannot be silently redistributed, this project guides users to the official installer instead of bundling or auto-installing it.

## Project Layout

- `src/masscan_windows/`: Python application source
- `upstream-reference/`: cloned upstream Masscan source for reference and Windows backend builds

## How It Works

This is a GUI frontend around the real Masscan engine. The Python app launches `masscan.exe`, builds the command-line from form inputs, and renders results in a friendlier desktop UI.

That approach keeps the original scanner behavior while making the Windows experience easier to use and extend.

## Do You Need The Windows Installer?

Short answer: no, the installer is not strictly required for every workflow.

You do not need the installer if you are developing inside this repository, you already have a working Python environment, or you want to edit the code and run the app directly from source.

You should use the installer if you want a normal Windows application experience for yourself or another user, especially on a machine that does not already have Python, `pip`, Qt dependencies, or a Masscan build environment installed.

The installer is the recommended choice for:

- non-technical users
- test machines that should not need a Python toolchain
- distributing the app to other people
- cases where you want one executable entrypoint and a standard Windows install/uninstall flow

You can skip the installer when:

- you are actively developing the GUI
- you want to debug Python code directly
- you want to modify dependencies or the source tree
- you are comfortable running `python launch.pyw` or `masscan-windows`

## Installer Vs Source Mode

The two modes run the same application logic, but they are packaged and maintained differently.

| Topic | Windows installer | Running from source |
| --- | --- | --- |
| Python on target machine | Not required. Python is bundled into the packaged app. | Required. You run the project with your local Python installation. |
| `pip install -r requirements.txt` | Not needed on the target machine. Dependencies are already bundled. | Required initially, and re-run automatically by bootstrap if requirements change. |
| Masscan backend | Bundled with the installed app. | Built from `upstream-reference` or discovered on disk. |
| First launch behavior | Verifies the bundled backend and prompts the user to open the official Npcap download page if packet capture is missing. It does not try to install Python packages. | Can install Python dependencies, build the backend, run self-test, and prompt the user to open the official Npcap download page if packet capture is missing. |
| Typical audience | End users, QA machines, demos, internal distribution. | Developers, contributors, and advanced users. |
| Updating | Rebuild a new installer and install that version. | Pull changes in the repo and rerun from source. |
| Debugging and code changes | Less convenient. Intended for use, not development. | Best choice for editing code, tracing bugs, and testing changes. |
| Default install or run location | `%LOCALAPPDATA%\\Programs\\Masscan Windows GUI` | Wherever this repository lives on disk. |
| Default output and profile storage | `%LOCALAPPDATA%\\masscan-windows-gui\\runs` and `%LOCALAPPDATA%\\masscan-windows-gui\\profiles` | `runs/` and `profiles/` inside the repository root. |
| Dependency on Npcap or WinPcap-compatible driver | Still required for real packet scanning. The installer does not replace this requirement. | Still required for real packet scanning. |

Important: the Windows installer is a packaging convenience, not a networking-driver replacement. Even with the installer, real scans still require Npcap or another WinPcap-compatible driver at runtime. The app now guides users to the official Npcap installer, but it does not redistribute the free Npcap package.

## Backend Requirement In Source Mode

When you run from source, you still need a Masscan executable available on disk. The app will try to auto-detect one in:

- `upstream-reference/bin/masscan.exe`
- `upstream-reference/bin/masscan`
- your `PATH`

If you do not already have `masscan.exe`, build it from the upstream source in `upstream-reference/`.

### Building The Backend On Windows

The upstream project includes a Visual Studio solution in:

- `upstream-reference/vs10/masscan.sln`

Open that solution in Visual Studio and build the project, or use MSBuild from a Developer Command Prompt.

This workspace also includes a MinGW-based build path that works with the upstream `Makefile`.

## One-Command Build

From the project root, run:

```powershell
.\build.ps1
```

That script will:

- install Python dependencies
- build `upstream-reference/bin/masscan.exe`
- run Masscan self-test
- run the Python unit tests

## Windows Installer

To build a standalone Windows installer that does not require Python on the target machine, run:

```powershell
.\build-installer.ps1
```

That process:

- rebuilds and verifies the backend
- bundles the GUI and Python runtime with PyInstaller
- includes the bundled `masscan.exe`
- compiles an Inno Setup installer

The installer output is written to `installer-output/`.

The installer is configured as a per-user install, so it defaults to:

- `%LOCALAPPDATA%\Programs\Masscan Windows GUI`

When installed this way, the app keeps user-generated data in:

- `%LOCALAPPDATA%\masscan-windows-gui\runs`
- `%LOCALAPPDATA%\masscan-windows-gui\profiles`

The installer is useful when you want the app to behave like a regular desktop program:

- no separate Python installation on the target machine
- no manual `pip install`
- no need to build `masscan.exe` on the target machine
- simpler launch, uninstall, and distribution story

If Npcap is not already present, the installer now shows a prompt after installation and offers to open the official Npcap download page. If the user skips that step, the packaged app will prompt again on launch until Npcap is installed.

The installer is not required for repository-based development. If you are making changes in this project, running from source is usually the better workflow.

## Running The GUI

If you are running from source, install the Python dependency:

```powershell
pip install -r requirements.txt
```

Run the app:

```powershell
python launch.pyw
```

Or install the package and use the entrypoint:

```powershell
pip install -e .
masscan-windows
```

If you are using the packaged Windows installer, install the generated setup executable and then launch the app from the Start menu or desktop shortcut. In that installed mode, you do not run `pip install -r requirements.txt` on the target machine.

If Npcap is missing, both the installer and the packaged app will offer to open the official Npcap download page for the user.

## Notes

- `ndjson` is the best raw Masscan output format for the desktop app because it supports live table updates.
- `sqlite` is available in the same output-format dropdown as `json`, `xml`, and the other formats.
- When `sqlite` is selected, the GUI writes a SQLite database file after the scan finishes and records scan metadata plus the discovered open hosts and open ports.
- The `sqlite` mode uses an internal `ndjson` capture file during the scan so the live results table stays populated.
- In source mode, the app saves generated scan outputs under `runs/` and saved GUI profiles under `profiles/` by default.
- In installed mode, generated scan outputs default to `%LOCALAPPDATA%\masscan-windows-gui\runs` and saved GUI profiles default to `%LOCALAPPDATA%\masscan-windows-gui\profiles`.
- The GUI now writes detailed diagnostics under `logs/` in source mode and `%LOCALAPPDATA%\masscan-windows-gui\logs` in installed mode. Each scan gets its own folder with structured events, stdout, stderr, and a summary file.
- The installed app still performs a startup verification of the bundled backend, but it does not run `pip` or compile Python dependencies on the target machine.
- The project uses a guided non-OEM Npcap flow: it prompts the user and opens the official Npcap site instead of bundling the free Npcap installer.
- Real packet capture/transmit on Windows still requires Npcap or WinPcap at runtime. The backend can build and self-test without it, but live scans will need `Packet.dll`/`wpcap.dll` available.
