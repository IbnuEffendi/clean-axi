import codecs
from datetime import datetime, timedelta, timezone
import json
import os
import re
import struct
import subprocess

from clean_axi.core.utils import format_size

if os.name == "nt":
    import winreg
else:
    winreg = None


FILETIME_EPOCH = datetime(1601, 1, 1, tzinfo=timezone.utc)

PROTECTED_PATTERNS = [
    "visual c++",
    "redistributable",
    ".net ",
    ".net-",
    "microsoft .net",
    "directx",
    "windows sdk",
    "windows desktop runtime",
    "intel(r)",
    "amd ",
    "nvidia",
    "realtek",
    "driver",
    "vulkan",
    "opencl",
    "microsoft edge webview2",
    "windows terminal",
    "appinstaller",
    "vclibs",
    "ui.xaml",
    "powershell",
    "python",
    "git ",
    "git-",
    "ethernet",
    "usb ",
    "adapter",
    "maintenance service",
]

BLOATWARE_SIGNATURES = [
    ("clipchamp", "Windows bundled video editor (safe to remove if you use another editor)", False),
    ("microsoft.bingnews", "Windows bundled news widget app", False),
    ("microsoft.bingweather", "Windows bundled weather widget app", False),
    ("microsoft.bingfinance", "Windows bundled finance app", False),
    ("microsoft.bingsports", "Windows bundled sports app", False),
    ("microsoft.microsoftsolitairecollection", "Preinstalled casual card game", False),
    ("microsoft.people", "Legacy Windows People contacts app", False),
    ("microsoft.549981c3f5f10", "Deprecated Cortana app", False),
    ("microsoft.gethelp", "Windows Get Help troubleshooter shortcut app", False),
    ("microsoft.windowsfeedbackhub", "Windows Feedback Hub telemetry/feedback app", False),
    ("microsoft.mixedreality.portal", "Windows Mixed Reality Portal (unused unless using VR headset)", False),
    ("microsoft.skypeapp", "Preinstalled Skype Store app", False),
    ("microsoft.todos", "Microsoft To Do Store app (safe if unused)", False),
    ("microsoft.powerautomatedesktop", "Preinstalled Power Automate Desktop", False),
    ("microsoft.xboxgamingoverlay", "Xbox Game Bar overlay (keep if you game on PC)", True),
    ("microsoft.gamingapp", "Xbox Store app (keep if you use PC Game Pass)", True),
    ("mcafee", "OEM-bundled antivirus (often redundant with Windows Defender)", False),
    ("wildtangent", "OEM-bundled casual game launcher", False),
    ("candy crush", "Preinstalled promotional game", False),
    ("spotifyab", "Promotional Store Spotify stub (keep if you actively use Spotify)", True),
    ("dropbox promotion", "OEM Dropbox promotional stub", False),
    ("booking.com", "OEM promotional booking shortcut", False),
    ("expressvpn", "OEM promotional VPN trial", False),
    ("norton", "OEM-bundled antivirus trial", False),
    ("ccleaner", "Third-party cleaner utility (often adds background services)", True),
    ("hp jumpstart", "HP OEM onboarding promo app", False),
    ("lenovo vantage", "OEM utility (keep if you rely on it for battery/firmware)", True),
]


def _filetime_to_datetime(filetime_val):
    """Convert a Windows 64-bit FILETIME integer to UTC datetime if in valid range."""
    if not filetime_val or filetime_val <= 0:
        return None
    try:
        dt = FILETIME_EPOCH + timedelta(microseconds=filetime_val // 10)
        if 2005 <= dt.year <= 2100:
            return dt
    except (OverflowError, OSError, ValueError):
        pass
    return None


def parse_userassist_binary(raw_bytes):
    """
    Parse a Windows 10/11 72-byte UserAssist Count binary value.
    Returns (run_count, last_executed_dt) or (0, None) if invalid.
    """
    if not isinstance(raw_bytes, (bytes, bytearray)) or len(raw_bytes) < 68:
        return 0, None
    try:
        run_count = struct.unpack_from("<I", raw_bytes, 4)[0]
        last_exec_ft = struct.unpack_from("<Q", raw_bytes, 60)[0]
        last_dt = _filetime_to_datetime(last_exec_ft)
        return run_count, last_dt
    except struct.error:
        return 0, None


def _parse_install_date(raw_date):
    """Parse YYYYMMDD registry InstallDate into ISO YYYY-MM-DD or None."""
    if not raw_date or not isinstance(raw_date, str):
        return None
    clean = raw_date.strip()
    if len(clean) == 8 and clean.isdigit():
        try:
            dt = datetime.strptime(clean, "%Y%m%d").replace(tzinfo=timezone.utc)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            return None
    return None


def _read_reg_str(key, name):
    """Safely read a string value from an open winreg key."""
    try:
        val, _ = winreg.QueryValueEx(key, name)
        return str(val).strip() if val is not None else ""
    except OSError:
        return ""


def _read_reg_int(key, name):
    """Safely read an integer value from an open winreg key."""
    try:
        val, _ = winreg.QueryValueEx(key, name)
        return int(val)
    except (OSError, ValueError, TypeError):
        return 0


def scan_win32_apps():
    """Read installed Win32 desktop applications from Windows Uninstall registry keys."""
    if winreg is None:
        return []

    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    skip_release_types = {"security update", "update rollup", "hotfix", "service pack"}

    apps = []
    seen = set()

    for hive, subkey_path in roots:
        try:
            root_key = winreg.OpenKey(hive, subkey_path, 0, winreg.KEY_READ)
        except OSError:
            continue

        with root_key:
            idx = 0
            while True:
                try:
                    entry_name = winreg.EnumKey(root_key, idx)
                    idx += 1
                except OSError:
                    break

                try:
                    with winreg.OpenKey(root_key, entry_name, 0, winreg.KEY_READ) as item_key:
                        display_name = _read_reg_str(item_key, "DisplayName")
                        if not display_name:
                            continue
                        if _read_reg_int(item_key, "SystemComponent") == 1:
                            continue
                        if _read_reg_str(item_key, "ParentKeyName"):
                            continue
                        rel_type = _read_reg_str(item_key, "ReleaseType").lower()
                        if rel_type in skip_release_types:
                            continue

                        version = _read_reg_str(item_key, "DisplayVersion")
                        dedup_key = (display_name.lower(), version.lower())
                        if dedup_key in seen:
                            continue
                        seen.add(dedup_key)

                        est_kb = _read_reg_int(item_key, "EstimatedSize")
                        size_bytes = max(0, est_kb * 1024)
                        publisher = _read_reg_str(item_key, "Publisher")
                        install_date = _parse_install_date(_read_reg_str(item_key, "InstallDate"))
                        install_loc = _read_reg_str(item_key, "InstallLocation")
                        uninstall_str = _read_reg_str(item_key, "UninstallString")

                        apps.append({
                            "name": display_name,
                            "package_id": entry_name,
                            "publisher": publisher,
                            "version": version,
                            "size_bytes": size_bytes,
                            "size": format_size(size_bytes) if size_bytes > 0 else "Unknown",
                            "install_date": install_date,
                            "install_location": install_loc,
                            "uninstall_hint": uninstall_str,
                            "source": "win32",
                        })
                except OSError:
                    continue

    return apps


def scan_uwp_apps():
    """Read removable Microsoft Store / UWP apps via Get-AppxPackage."""
    if os.name != "nt":
        return []

    ps_cmd = (
        "Get-AppxPackage | Where-Object { -not $_.IsFramework -and -not $_.NonRemovable } | "
        "Select-Object Name, PackageFullName, Publisher, InstallLocation | ConvertTo-Json -Compress"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=15,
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

    apps = []
    for pkg in data:
        if not isinstance(pkg, dict):
            continue
        name = (pkg.get("Name") or "").strip()
        if not name:
            continue
        apps.append({
            "name": name,
            "package_id": (pkg.get("PackageFullName") or name).strip(),
            "publisher": (pkg.get("Publisher") or "").strip(),
            "version": "",
            "size_bytes": 0,
            "size": "Store App",
            "install_date": None,
            "install_location": (pkg.get("InstallLocation") or "").strip(),
            "uninstall_hint": f"Remove-AppxPackage {(pkg.get('PackageFullName') or name).strip()}",
            "source": "uwp",
        })
    return apps


def parse_userassist_usage():
    """
    Parse HKCU UserAssist execution history (ROT13 names + 72-byte binary timestamps).
    Returns list of dicts: {'target': decoded_name_lower, 'run_count': int, 'last_used': datetime}.
    """
    if winreg is None:
        return []

    ua_root = r"Software\Microsoft\Windows\CurrentVersion\Explorer\UserAssist"
    records = []

    try:
        root_key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, ua_root, 0, winreg.KEY_READ)
    except OSError:
        return []

    with root_key:
        idx = 0
        while True:
            try:
                guid_name = winreg.EnumKey(root_key, idx)
                idx += 1
            except OSError:
                break

            count_path = f"{ua_root}\\{guid_name}\\Count"
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, count_path, 0, winreg.KEY_READ) as ck:
                    v_idx = 0
                    while True:
                        try:
                            val_name, val_data, val_type = winreg.EnumValue(ck, v_idx)
                            v_idx += 1
                        except OSError:
                            break
                        if val_type != winreg.REG_BINARY:
                            continue
                        decoded = codecs.decode(val_name, "rot_13").lower()
                        run_count, last_dt = parse_userassist_binary(val_data)
                        if last_dt is not None:
                            records.append({
                                "target": decoded,
                                "run_count": run_count,
                                "last_used": last_dt,
                            })
            except OSError:
                continue

    return records


def _extract_app_tokens(app):
    """Build meaningful matching tokens from app name and install location."""
    raw = f"{app.get('name', '')} {os.path.basename(app.get('install_location', '') or '')}".lower()
    tokens = [t for t in re.findall(r"[a-z0-9]{4,}", raw) if t not in {"microsoft", "windows", "desktop", "client", "version", "setup"}]
    return tokens[:5]


def _estimate_appdata_mtime(app):
    """Check Local/Roaming AppData for matching folder mtime as a secondary signal."""
    user_profile = os.environ.get("USERPROFILE", "")
    roots = [
        os.path.join(user_profile, "AppData", "Local"),
        os.path.join(user_profile, "AppData", "Roaming"),
    ]
    tokens = _extract_app_tokens(app)
    if not tokens:
        return None

    latest = None
    for r in roots:
        if not os.path.isdir(r):
            continue
        for tok in tokens[:2]:
            candidate = os.path.join(r, tok)
            if os.path.isdir(candidate):
                try:
                    dt = datetime.fromtimestamp(os.path.getmtime(candidate), tz=timezone.utc)
                    if latest is None or dt > latest:
                        latest = dt
                except OSError:
                    continue
    return latest


def evaluate_app_usage(app, ua_records, unused_days=90, now=None):
    """
    Combine UserAssist execution records, AppData mtime, and install_date
    to estimate last usage, days_since_used, usage_status, and confidence.
    """
    if now is None:
        now = datetime.now(timezone.utc)

    tokens = _extract_app_tokens(app)
    install_loc = (app.get("install_location") or "").lower().strip()

    best_ua_dt = None
    for rec in ua_records:
        target = rec["target"]
        matched = False
        if install_loc and install_loc in target:
            matched = True
        elif tokens and any(tok in target for tok in tokens):
            matched = True

        if matched:
            if best_ua_dt is None or rec["last_used"] > best_ua_dt:
                best_ua_dt = rec["last_used"]

    if best_ua_dt is not None:
        days = max(0, (now - best_ua_dt).days)
        return {
            "last_used": best_ua_dt.strftime("%Y-%m-%d"),
            "days_since_used": days,
            "usage_status": "unused" if days > unused_days else "active",
            "usage_confidence": "high",
        }

    ad_dt = _estimate_appdata_mtime(app)
    if ad_dt is not None:
        days = max(0, (now - ad_dt).days)
        return {
            "last_used": ad_dt.strftime("%Y-%m-%d"),
            "days_since_used": days,
            "usage_status": "unused" if days > unused_days else "active",
            "usage_confidence": "medium",
        }

    if app.get("install_date"):
        try:
            inst_dt = datetime.strptime(app["install_date"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
            days = max(0, (now - inst_dt).days)
            return {
                "last_used": f"installed:{app['install_date']}",
                "days_since_used": days,
                "usage_status": "unused" if days > unused_days else "unknown",
                "usage_confidence": "low",
            }
        except ValueError:
            pass

    return {
        "last_used": "Unknown",
        "days_since_used": None,
        "usage_status": "unknown",
        "usage_confidence": "low",
    }


def classify_app(app):
    """
    Classify an installed app as protected, bloatware, unused_app, or installed_app.
    Protected runtimes/drivers are NEVER flagged as bloatware.
    """
    haystack = f"{app.get('name', '')} {app.get('package_id', '')} {app.get('publisher', '')}".lower()

    for prot in PROTECTED_PATTERNS:
        if prot in haystack:
            return {
                "category": "protected",
                "bloatware_reason": None,
                "suggested_action": "keep_runtime_or_driver",
            }

    for sig, reason, advisory in BLOATWARE_SIGNATURES:
        if sig in haystack:
            # Advisory items like Xbox Game Bar or Lenovo Vantage are skipped if actively used
            if advisory and app.get("usage_status") == "active":
                continue
            action = (
                f"Uninstall via PowerShell: {app.get('uninstall_hint')}"
                if app.get("source") == "uwp"
                else f"Uninstall via Settings > Installed Apps (or winget uninstall \"{app.get('name')}\")"
            )
            return {
                "category": "bloatware",
                "bloatware_reason": reason,
                "suggested_action": action,
            }

    if app.get("usage_status") == "unused":
        return {
            "category": "unused_app",
            "bloatware_reason": None,
            "suggested_action": "Ask user if still needed before uninstalling via Settings > Installed Apps",
        }

    return {
        "category": "installed_app",
        "bloatware_reason": None,
        "suggested_action": "keep",
    }


def audit_installed_apps(unused_days=90, bloatware_only=False):
    """
    Perform a read-only audit of Win32 & UWP installed apps, bloatware candidates,
    and apps with no recent usage signals.
    """
    win32_apps = scan_win32_apps()
    uwp_apps = scan_uwp_apps()
    ua_records = parse_userassist_usage()
    now = datetime.now(timezone.utc)

    all_apps = []
    bloatware = []
    unused_apps = []

    for app in win32_apps + uwp_apps:
        usage = evaluate_app_usage(app, ua_records, unused_days=unused_days, now=now)
        enriched = {**app, **usage}
        cls = classify_app(enriched)
        enriched.update(cls)

        if bloatware_only and enriched["category"] != "bloatware":
            continue

        all_apps.append(enriched)
        if enriched["category"] == "bloatware":
            bloatware.append(enriched)
        elif enriched["category"] == "unused_app":
            unused_apps.append(enriched)

    all_apps.sort(key=lambda x: x.get("size_bytes", 0), reverse=True)
    bloatware.sort(key=lambda x: x.get("size_bytes", 0), reverse=True)
    unused_apps.sort(
        key=lambda x: (x.get("size_bytes", 0), x.get("days_since_used") or 0),
        reverse=True,
    )

    return {
        "unused_days_threshold": unused_days,
        "total_scanned": len(win32_apps) + len(uwp_apps),
        "win32_count": len(win32_apps),
        "uwp_count": len(uwp_apps),
        "bloatware_count": len(bloatware),
        "unused_count": len(unused_apps),
        "bloatware": bloatware,
        "unused_apps": unused_apps,
        "all_apps": all_apps,
    }
