import os
import re
from clean_axi.core.safety import get_running_process_paths, is_dir_in_use_by_process
from clean_axi.core.utils import format_size, get_directory_size


def parse_semver(version_str):
    """Extract numeric tuple from version string like 'app-3.6.10' -> (3, 6, 10)."""
    clean_v = re.sub(r"^[^\d]*", "", version_str)
    parts = re.findall(r"\d+", clean_v)
    return tuple(map(int, parts)) if parts else (0,)


def scan_electron_duplicates():
    """
    Scan AppData\\Local for Electron & Squirrel-based applications that leave
    behind old duplicate app-<semver> installation folders during auto-updates.
    Skips any version folder currently running a live process.
    """
    reclaimable_items = []
    user_profile = os.environ.get("USERPROFILE", "")
    local_appdata = os.path.join(user_profile, "AppData", "Local")

    if not os.path.exists(local_appdata):
        return reclaimable_items

    running_paths = get_running_process_paths()

    candidate_apps = [
        "GitHubDesktop",
        "Discord",
        "Slack",
        "Postman",
        "Teams",
        "Notion",
        "Spotify",
        "Figma",
        "WhatsApp",
        "BraveSoftware",
        "Cursor",
        "Insomnia",
    ]

    for app_name in candidate_apps:
        app_dir = os.path.join(local_appdata, app_name)
        if not os.path.exists(app_dir):
            continue

        try:
            subdirs = [
                d
                for d in os.listdir(app_dir)
                if os.path.isdir(os.path.join(app_dir, d)) and d.startswith("app-")
            ]
        except Exception:
            continue

        if len(subdirs) > 1:
            subdirs_sorted = sorted(subdirs, key=parse_semver)
            active_version = subdirs_sorted[-1]
            old_versions = subdirs_sorted[:-1]

            for old_ver in old_versions:
                old_path = os.path.join(app_dir, old_ver)
                if is_dir_in_use_by_process(old_path, running_paths):
                    continue
                size_bytes = get_directory_size(old_path)
                if size_bytes > 5 * 1024 * 1024:
                    reclaimable_items.append({
                        "id": f"electron_{app_name.lower()}_{old_ver.replace('.', '_')}",
                        "name": f"{app_name} Old Version ({old_ver} -> Active: {active_version})",
                        "path": old_path,
                        "size_bytes": size_bytes,
                        "size": format_size(size_bytes),
                        "type": "directory",
                        "category": "apps",
                        "safe": True,
                        "risk_tier": "tier1_safe",
                        "recommended_action": "delete_recycle",
                        "description": f"Superseded Electron version folder left behind after updating to {active_version}",
                    })

    return reclaimable_items
