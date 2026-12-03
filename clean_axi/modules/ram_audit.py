import ctypes
from ctypes import wintypes
import json
import os
import subprocess

from clean_axi.core.utils import format_size

if os.name == "nt":
    import winreg
else:
    winreg = None


class MEMORYSTATUSEX(ctypes.Structure):
    """Win32 MEMORYSTATUSEX struct for GlobalMemoryStatusEx."""

    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


PROTECTED_PROCESSES = {
    "system",
    "idle",
    "registry",
    "memory compression",
    "smss",
    "csrss",
    "wininit",
    "winlogon",
    "services",
    "lsass",
    "svchost",
    "dwm",
    "explorer",
    "msmpeng",
    "securityhealthservice",
    "securityhealthsystray",
    "audiodg",
    "fontdrvhost",
    "searchhost",
    "startmenuexperiencehost",
    "shellexperiencehost",
    "textinputhost",
    "conhost",
    "ctfmon",
    "runtimebroker",
    "spoolsv",
    "sihost",
    "taskhostw",
    "dllhost",
    "wudfhost",
    "lsaiso",
    "nissrv",
    "sgrmbroker",
    "ntoskrnl",
    "dashost",
    "wlanext",
}

OPTIONAL_BG_SIGNATURES = [
    ("onedrive", "Cloud sync client running in background (disable startup if unused)"),
    ("widgetservice", "Windows Widgets background webview"),
    ("widgets", "Windows Widgets background webview"),
    ("phoneexperiencehost", "Phone Link background sync"),
    ("yourphone", "Phone Link background sync"),
    ("ms-teams", "Microsoft Teams background resident process"),
    ("msteams", "Microsoft Teams background resident process"),
    ("teams", "Microsoft Teams background resident process"),
    ("ccleaner", "Third-party cleaner background optimizer/monitor"),
    ("adobeupdate", "Adobe Creative Cloud background updater"),
    ("ccxprocess", "Adobe Creative Cloud background updater"),
    ("cclibrary", "Adobe Creative Cloud background updater"),
    ("creative cloud", "Adobe Creative Cloud background updater"),
    ("armhelper", "Adobe Creative Cloud background updater"),
    ("powerautomate", "Power Automate Desktop background host"),
    ("pad.console", "Power Automate Desktop background host"),
    ("gamebar", "Xbox / Game Bar background overlay (keep if gaming)"),
    ("xboxpcapp", "Xbox / Game Bar background overlay (keep if gaming)"),
    ("ollama", "Local LLM server resident in RAM (stop when not running local AI)"),
    ("vmmemwsl", "WSL2 / Docker VM memory allocation (run 'wsl --shutdown' when idle)"),
    ("vmmem", "WSL2 / Docker VM memory allocation (run 'wsl --shutdown' when idle)"),
    ("com.docker", "WSL2 / Docker VM memory allocation (run 'wsl --shutdown' when idle)"),
    ("discord", "Desktop app resident in tray/background"),
    ("spotify", "Desktop app resident in tray/background"),
    ("epicwebhelper", "Desktop app resident in tray/background"),
    ("steamwebhelper", "Desktop app resident in tray/background"),
    ("overwolf", "Desktop app resident in tray/background"),
    ("zoom", "Desktop app resident in tray/background"),
    ("telegram", "Desktop app resident in tray/background"),
    ("mcafee", "OEM/third-party background utility"),
    ("norton", "OEM/third-party background utility"),
    ("razer", "OEM/third-party background utility"),
    ("armourycrate", "OEM/third-party background utility"),
    ("icue", "OEM/third-party background utility"),
    ("lenovovantage", "OEM/third-party background utility"),
    ("hpapphelper", "OEM/third-party background utility"),
    ("dellsupportassist", "OEM/third-party background utility"),
]

STARTUP_PROTECTED_PATTERNS = [
    "securityhealth",
    "rtkaud",
    "realtek",
    "igfx",
    "intel",
    "nvbackend",
    "nvidia",
    "amd",
    "synaptics",
    "elan",
    "windowsdefender",
]

STARTUP_BLOAT_PATTERNS = [
    "onedrive",
    "ccleaner",
    "teams",
    "skype",
    "edgeupdate",
    "adobe",
    "spotify",
    "discord",
    "steam",
    "epic",
    "zoom",
    "powerautomate",
    "mcafee",
    "norton",
    "bing",
]

OPTIONAL_SERVICES = {
    "diagtrack": ("bloatware_service", "Windows Telemetry (Connected User Experiences)", "Safe to disable/set Manual"),
    "dmwappushservice": ("bloatware_service", "WAP Push Telemetry Routing", "Safe to disable/set Manual"),
    "mapsbroker": ("optional_service", "Downloaded Maps Manager", "Safe to set Manual if not using Windows Maps"),
    "fax": ("optional_service", "Windows Fax Service", "Safe to disable if you never send faxes"),
    "retaildemo": ("bloatware_service", "Retail Demo Service", "Safe to disable on personal PCs"),
    "remoteregistry": ("optional_service", "Remote Registry access", "Safe to disable on personal PCs"),
    "xblauthmanager": ("advisory_service", "Xbox Live / Game Pass background service", "Optional: disable only if you do not use Xbox/Game Pass"),
    "xblgamesave": ("advisory_service", "Xbox Live / Game Pass background service", "Optional: disable only if you do not use Xbox/Game Pass"),
    "xboxgipsvc": ("advisory_service", "Xbox Live / Game Pass background service", "Optional: disable only if you do not use Xbox/Game Pass"),
    "xboxnetapisvc": ("advisory_service", "Xbox Live / Game Pass background service", "Optional: disable only if you do not use Xbox/Game Pass"),
    "sysmain": ("advisory_service", "SysMain / Superfetch preloader", "Optional: can reduce RAM/disk usage on SSDs, keep if you prefer faster cold app launch"),
    "ccleanerperformanceoptimizerservice": ("bloatware_service", "Third-party cleaner background optimizer service", "Safe to disable/uninstall if unused"),
    "ccleaner": ("bloatware_service", "Third-party cleaner background optimizer service", "Safe to disable/uninstall if unused"),
    "adobearmservice": ("bloatware_service", "Adobe background updater/genuine service", "Safe to set Manual"),
    "agmservice": ("bloatware_service", "Adobe background updater/genuine service", "Safe to set Manual"),
    "agsservice": ("bloatware_service", "Adobe background updater/genuine service", "Safe to set Manual"),
    "gupdate": ("optional_service", "Browser background updater service", "Optional: browsers still update when opened"),
    "gupdatem": ("optional_service", "Browser background updater service", "Optional: browsers still update when opened"),
    "edgeupdate": ("optional_service", "Browser background updater service", "Optional: browsers still update when opened"),
    "edgeupdatem": ("optional_service", "Browser background updater service", "Optional: browsers still update when opened"),
    "mozillamaintenance": ("optional_service", "Browser background updater service", "Optional: browsers still update when opened"),
    "postgresql": ("advisory_service", "Database server running continuously in background", "Set to Manual if you only need it during development"),
    "mysql": ("advisory_service", "Database server running continuously in background", "Set to Manual if you only need it during development"),
    "mariadb": ("advisory_service", "Database server running continuously in background", "Set to Manual if you only need it during development"),
    "mongodb": ("advisory_service", "Database server running continuously in background", "Set to Manual if you only need it during development"),
    "oracle": ("advisory_service", "Database server running continuously in background", "Set to Manual if you only need it during development"),
}


def get_memory_summary():
    """Return physical RAM usage summary using Win32 GlobalMemoryStatusEx."""
    if os.name == "nt":
        try:
            mem = MEMORYSTATUSEX()
            mem.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
                total = int(mem.ullTotalPhys)
                avail = int(mem.ullAvailPhys)
                used = max(0, total - avail)
                pct = round((used / total) * 100, 1) if total > 0 else float(mem.dwMemoryLoad)
                return {
                    "total_bytes": total,
                    "available_bytes": avail,
                    "used_bytes": used,
                    "used_percent": pct,
                    "total": format_size(total),
                    "used": format_size(used),
                    "available": format_size(avail),
                }
        except Exception:
            pass
    return {
        "total_bytes": 0,
        "available_bytes": 0,
        "used_bytes": 0,
        "used_percent": 0.0,
        "total": "0 B",
        "used": "0 B",
        "available": "0 B",
    }


def classify_process(name, is_background=True):
    """
    Classify a process into system_protected, bloat_or_optional_bg, background_app, or active_app.
    Core Windows/security processes are strictly protected.
    """
    norm = (name or "").lower().strip()
    if norm.endswith(".exe"):
        norm = norm[:-4]

    if norm in PROTECTED_PROCESSES:
        return "system_protected", "Core Windows/security process - never terminate"

    for sig, reason in OPTIONAL_BG_SIGNATURES:
        if sig in norm:
            return "bloat_or_optional_bg", reason

    if is_background:
        return "background_app", "Running without visible window - review if needed"
    return "active_app", "Active foreground application"


def scan_background_processes(top_n=20, min_mb=30):
    """
    Read-only scan of running processes grouped by ProcessName.
    Identifies headless/background RAM consumers vs foreground apps.
    """
    if os.name != "nt":
        return []

    ps_cmd = (
        "Get-Process | Select-Object ProcessName, Id, WorkingSet64, MainWindowHandle, Path "
        "| ConvertTo-Json -Compress"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return []
        data = json.loads(res.stdout)
    except Exception:
        return []

    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return []

    grouped = {}
    for proc in data:
        if not isinstance(proc, dict):
            continue
        pname = (proc.get("ProcessName") or "").strip()
        if not pname:
            continue
        key = pname.lower()
        ws = int(proc.get("WorkingSet64") or 0)
        hwnd = int(proc.get("MainWindowHandle") or 0)
        path = (proc.get("Path") or "").strip()

        if key not in grouped:
            grouped[key] = {
                "name": pname,
                "memory_bytes": 0,
                "process_count": 0,
                "has_window": False,
                "path": path,
            }
        grouped[key]["memory_bytes"] += ws
        grouped[key]["process_count"] += 1
        if hwnd != 0:
            grouped[key]["has_window"] = True
        if not grouped[key]["path"] and path:
            grouped[key]["path"] = path

    min_bytes = max(0, min_mb) * 1024 * 1024
    results = []
    for entry in grouped.values():
        if entry["memory_bytes"] < min_bytes:
            continue
        is_bg = not entry["has_window"]
        cat, reason = classify_process(entry["name"], is_background=is_bg)
        results.append({
            "name": entry["name"],
            "process_count": entry["process_count"],
            "memory_bytes": entry["memory_bytes"],
            "memory": format_size(entry["memory_bytes"]),
            "is_background": is_bg,
            "category": cat,
            "reason": reason,
            "path": entry["path"],
        })

    results.sort(key=lambda x: x["memory_bytes"], reverse=True)
    return results[:top_n]


def _read_startup_approved_map(hive):
    """Read Windows StartupApproved\\Run binary flags to determine enabled/disabled state."""
    status_map = {}
    if winreg is None:
        return status_map
    subkey = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
    try:
        with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ) as key:
            idx = 0
            while True:
                try:
                    name, val, val_type = winreg.EnumValue(key, idx)
                    idx += 1
                except OSError:
                    break
                if val_type == winreg.REG_BINARY and isinstance(val, (bytes, bytearray)) and len(val) >= 1:
                    # Even byte (e.g. 0x02, 0x06) = enabled; odd byte (e.g. 0x03, 0x07) = disabled
                    status_map[name.lower()] = (val[0] & 1) == 0
    except OSError:
        pass
    return status_map


def _classify_startup_item(name, command):
    """Classify startup item into protected, bloatware_startup, or optional_startup."""
    hay = f"{name} {command}".lower()
    for pat in STARTUP_PROTECTED_PATTERNS:
        if pat in hay:
            return "protected"
    for pat in STARTUP_BLOAT_PATTERNS:
        if pat in hay:
            return "bloatware_startup"
    return "optional_startup"


def scan_startup_entries():
    """
    Scan Registry Run keys, Startup folders, and non-Windows Logon/Boot Scheduled Tasks.
    Returns list of startup entries with enabled state and CLI toggle eligibility.
    """
    entries = []
    if winreg is not None:
        hkcu_approved = _read_startup_approved_map(winreg.HKEY_CURRENT_USER)
        hklm_approved = _read_startup_approved_map(winreg.HKEY_LOCAL_MACHINE)

        run_sources = [
            (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", "hkcu_run", hkcu_approved),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run", "hklm_run", hklm_approved),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run", "hklm_wow64_run", hklm_approved),
        ]

        for hive, subkey, scope, approved_map in run_sources:
            try:
                with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ) as key:
                    idx = 0
                    while True:
                        try:
                            name, val, _ = winreg.EnumValue(key, idx)
                            idx += 1
                        except OSError:
                            break
                        cmd_str = str(val).strip()
                        enabled = approved_map.get(name.lower(), True)
                        cat = _classify_startup_item(name, cmd_str)
                        entries.append({
                            "name": name,
                            "command": cmd_str,
                            "scope": scope,
                            "enabled": enabled,
                            "category": cat,
                            "can_toggle_via_cli": scope == "hkcu_run" and cat != "protected",
                        })
            except OSError:
                continue

    # Startup folders
    startup_folders = [
        os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup"),
        os.path.join(os.environ.get("ProgramData", ""), "Microsoft", "Windows", "Start Menu", "Programs", "StartUp"),
    ]
    for folder in startup_folders:
        if not folder or not os.path.isdir(folder):
            continue
        try:
            with os.scandir(folder) as it:
                for entry in it:
                    if entry.name.lower() == "desktop.ini":
                        continue
                    cat = _classify_startup_item(entry.name, entry.path)
                    entries.append({
                        "name": entry.name,
                        "command": entry.path,
                        "scope": "startup_folder",
                        "enabled": True,
                        "category": cat,
                        "can_toggle_via_cli": False,
                    })
        except OSError:
            continue

    # Non-Windows logon/boot scheduled tasks
    if os.name == "nt":
        ps_tasks = (
            "Get-ScheduledTask | Where-Object { $_.State -ne 'Disabled' -and $_.TaskPath -notlike '\\Microsoft\\Windows\\*' } | "
            "ForEach-Object { $hasLogon = ($_.Triggers | Where-Object { $_.CimClass.CimClassName -in @('MSFT_TaskLogonTrigger','MSFT_TaskBootTrigger') }).Count -gt 0; "
            "if ($hasLogon) { [PSCustomObject]@{ TaskName=$_.TaskName; TaskPath=$_.TaskPath; Execute=($_.Actions | Select-Object -First 1 -ExpandProperty Execute) } } } | "
            "ConvertTo-Json -Compress"
        )
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_tasks],
                capture_output=True,
                text=True,
                timeout=12,
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip():
                tdata = json.loads(res.stdout)
                if isinstance(tdata, dict):
                    tdata = [tdata]
                if isinstance(tdata, list):
                    for t in tdata:
                        if not isinstance(t, dict):
                            continue
                        tname = (t.get("TaskName") or "").strip()
                        if not tname:
                            continue
                        texec = (t.get("Execute") or "").strip()
                        cat = _classify_startup_item(tname, texec)
                        entries.append({
                            "name": tname,
                            "command": texec or t.get("TaskPath", ""),
                            "scope": "scheduled_task",
                            "enabled": True,
                            "category": cat,
                            "can_toggle_via_cli": False,
                        })
        except Exception:
            pass

    return entries


def classify_service(name, display_name="", state="", start_mode=""):
    """
    Classify a Windows service ONLY if it matches curated optional/bloatware/advisory services.
    Returns None for all core/unrecognized services (fail-safe).
    """
    norm_name = (name or "").lower().strip()
    norm_disp = (display_name or "").lower().strip()

    matched = OPTIONAL_SERVICES.get(norm_name)
    if matched is None:
        for prefix, meta in OPTIONAL_SERVICES.items():
            if norm_name.startswith(prefix) or prefix in norm_disp:
                matched = meta
                break

    if matched is None:
        return None

    category, reason, impact = matched
    return {
        "name": name,
        "display_name": display_name or name,
        "state": state,
        "start_mode": start_mode,
        "category": category,
        "reason": reason,
        "impact": impact,
        "suggested_action": f"Review in services.msc or Admin PowerShell: Set-Service -Name \"{name}\" -StartupType Manual",
    }


def scan_optional_services():
    """
    Read-only scan of running or Auto-start Windows services filtered strictly through
    curated optional/bloatware/advisory signatures.
    """
    if os.name != "nt":
        return []

    ps_cmd = (
        "Get-CimInstance Win32_Service | Where-Object { $_.State -eq 'Running' -or $_.StartMode -eq 'Auto' } | "
        "Select-Object Name, DisplayName, State, StartMode | ConvertTo-Json -Compress"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=12,
            check=False,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return []
        data = json.loads(res.stdout)
    except Exception:
        return []

    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return []

    results = []
    for svc in data:
        if not isinstance(svc, dict):
            continue
        cls = classify_service(
            svc.get("Name") or "",
            svc.get("DisplayName") or "",
            svc.get("State") or "",
            svc.get("StartMode") or "",
        )
        if cls is not None:
            results.append(cls)

    results.sort(key=lambda x: (x["category"], x["name"].lower()))
    return results


def set_hkcu_startup_enabled(entry_name, enabled, dry_run=False):
    """
    Reversibly enable or disable an HKCU\\...\\Run startup entry using Windows
    StartupApproved\\Run (identical to Task Manager > Startup Apps).
    Blocks protected system/driver entries.
    """
    if not entry_name or not isinstance(entry_name, str) or not entry_name.strip():
        return {"status": "error", "message": "Startup entry name is required."}

    target_name = entry_name.strip()
    if winreg is None:
        return {"status": "error", "message": "Startup registry toggling is only supported on Windows."}

    run_subkey = r"Software\Microsoft\Windows\CurrentVersion\Run"
    approved_subkey = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"

    matched_name = None
    matched_cmd = ""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, run_subkey, 0, winreg.KEY_READ) as run_key:
            idx = 0
            while True:
                try:
                    name, val, _ = winreg.EnumValue(run_key, idx)
                    idx += 1
                except OSError:
                    break
                if name.lower() == target_name.lower():
                    matched_name = name
                    matched_cmd = str(val)
                    break
    except OSError as e:
        return {"status": "error", "message": f"Failed to read HKCU Run registry key: {e}"}

    if matched_name is None:
        return {
            "status": "error",
            "message": f"Startup entry '{target_name}' not found in HKCU\\...\\Run (only current-user Run entries can be toggled safely).",
        }

    if _classify_startup_item(matched_name, matched_cmd) == "protected":
        return {
            "status": "blocked",
            "message": f"Blocked protected system/driver startup entry: {matched_name}",
        }

    action_word = "enable" if enabled else "disable"
    if dry_run:
        return {
            "status": "dry_run",
            "name": matched_name,
            "enabled": enabled,
            "message": f"[DRY-RUN] Would {action_word} HKCU startup entry '{matched_name}' via StartupApproved\\Run.",
        }

    # Standard 12-byte Windows StartupApproved binary flag
    flag_bytes = (
        b"\x02\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
        if enabled
        else b"\x03\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
    )

    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, approved_subkey, 0, winreg.KEY_SET_VALUE) as app_key:
            winreg.SetValueEx(app_key, matched_name, 0, winreg.REG_BINARY, flag_bytes)
        state_label = "ENABLED" if enabled else "DISABLED"
        return {
            "status": "success",
            "name": matched_name,
            "enabled": enabled,
            "message": f"Startup entry '{matched_name}' is now {state_label} (reversible via Task Manager or 'clean-axi startup enable').",
        }
    except OSError as e:
        return {"status": "error", "message": f"Failed to update StartupApproved\\Run: {e}"}


def audit_ram_and_background(top_n=20, min_mb=30):
    """
    Perform a comprehensive read-only audit of RAM usage, hidden background processes,
    startup entries, and curated optional/bloatware services.
    """
    memory = get_memory_summary()
    processes = scan_background_processes(top_n=top_n, min_mb=min_mb)
    background_hogs = [
        p for p in processes
        if p["category"] in {"bloat_or_optional_bg", "background_app"}
    ]
    startup_entries = scan_startup_entries()
    optional_services = scan_optional_services()

    return {
        "memory": memory,
        "top_processes": processes,
        "background_hogs": background_hogs,
        "startup_entries": startup_entries,
        "optional_services": optional_services,
        "summary": {
            "top_process_count": len(processes),
            "background_hog_count": len(background_hogs),
            "startup_enabled_count": sum(1 for s in startup_entries if s["enabled"]),
            "startup_total_count": len(startup_entries),
            "optional_service_count": len(optional_services),
        },
    }
