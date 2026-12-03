import os
from clean_axi.core.utils import format_size, get_directory_size


def scan_app_logs():
    """
    Scan for accumulated application log directories and crash dumps
    in AppData\\Local and AppData\\Roaming.
    """
    reclaimable_items = []
    user_profile = os.environ.get("USERPROFILE", "")
    local_appdata = os.path.join(user_profile, "AppData", "Local")
    roaming_appdata = os.path.join(user_profile, "AppData", "Roaming")

    target_log_paths = [
        ("zoom_logs", "Zoom Meeting Connection Logs", os.path.join(roaming_appdata, "Zoom", "logs")),
        ("npm_logs", "NPM Global Debug Logs", os.path.join(local_appdata, "npm-cache", "_logs")),
        ("crash_dumps", "Windows Crash Dumps", os.path.join(local_appdata, "CrashDumps")),
        ("discord_logs", "Discord Diagnostic Logs", os.path.join(roaming_appdata, "discord", "logs")),
        ("telegram_dumps", "Telegram Crash & Dump Logs", os.path.join(roaming_appdata, "Telegram Desktop", "dumps")),
        ("zed_logs", "Zed Editor Logs", os.path.join(local_appdata, "Zed", "logs")),
    ]

    for item_id, name, path in target_log_paths:
        if os.path.exists(path):
            size_bytes = get_directory_size(path)
            if size_bytes > 5 * 1024 * 1024:
                reclaimable_items.append({
                    "id": item_id,
                    "name": name,
                    "path": path,
                    "size_bytes": size_bytes,
                    "size": format_size(size_bytes),
                    "type": "directory",
                    "category": "apps",
                    "safe": True,
                    "risk_tier": "tier1_safe",
                    "recommended_action": "delete_recycle",
                    "description": f"Accumulated diagnostic logs in {path}",
                })

    return reclaimable_items
