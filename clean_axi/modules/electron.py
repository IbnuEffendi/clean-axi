import os
import re
from clean_axi.core.utils import get_directory_size, format_size

def parse_semver(version_str):
    """Extract numeric tuple from version string like 'app-3.6.10' -> (3, 6, 10)."""
    clean_v = re.sub(r'^[^\d]*', '', version_str)
    parts = re.findall(r'\d+', clean_v)
    return tuple(map(int, parts)) if parts else (0,)

def scan_electron_duplicates():
    """
    Scans AppData\\Local for Electron & Squirrel-based applications that leave
    behind old duplicate app-<semver> installation folders during auto-updates.
    Examples: GitHubDesktop, Discord, Slack, Teams, Postman, etc.
    """
    reclaimable_items = []
    user_profile = os.environ.get("USERPROFILE", "")
    local_appdata = os.path.join(user_profile, "AppData", "Local")

    if not os.path.exists(local_appdata):
        return reclaimable_items

    candidate_apps = [
        "GitHubDesktop", "Discord", "Slack", "Postman", "Teams", "Notion",
        "Spotify", "Figma", "WhatsApp", "BraveSoftware", "Cursor", "Insomnia"
    ]

    for app_name in candidate_apps:
        app_dir = os.path.join(local_appdata, app_name)
        if not os.path.exists(app_dir):
            continue

        try:
            subdirs = [
                d for d in os.listdir(app_dir)
                if os.path.isdir(os.path.join(app_dir, d)) and d.startswith("app-")
            ]
        except Exception:
            continue

        if len(subdirs) > 1:
            # Sort by version ascending
            subdirs_sorted = sorted(subdirs, key=parse_semver)
            active_version = subdirs_sorted[-1]
            old_versions = subdirs_sorted[:-1]

            for old_ver in old_versions:
                old_path = os.path.join(app_dir, old_ver)
                size_bytes = get_directory_size(old_path)
                if size_bytes > 5 * 1024 * 1024:  # Only report if > 5 MB
                    reclaimable_items.append({
                        "id": f"electron_{app_name.lower()}_{old_ver.replace('.', '_')}",
                        "name": f"{app_name} Old Version ({old_ver} -> Active: {active_version})",
                        "path": old_path,
                        "size_bytes": size_bytes,
                        "size": format_size(size_bytes),
                        "type": "directory",
                        "category": "apps",
                        "description": f"Superseded Electron version folder left behind after updating to {active_version}"
                    })

    return reclaimable_items
