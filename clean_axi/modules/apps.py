import os
from clean_axi.core.utils import format_size, get_dir_size


def get_app_targets():
    """Return standard definitions of app and system cache targets."""
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    app_data = os.environ.get("APPDATA", "")
    user_profile = os.environ.get("USERPROFILE", "")
    temp_dir = os.environ.get("TEMP", "")

    return [
        {
            "id": "spotify_cache",
            "name": "Spotify Stream & Track Cache",
            "category": "apps",
            "path": os.path.join(local_app_data, "Spotify", "Data"),
            "description": "Offline cache of streamed tracks in Spotify (Safe to wipe, doesn't delete liked songs)",
            "safe": True,
            "risk_tier": "tier1_safe",
            "recommended_action": "delete_recycle",
        },
        {
            "id": "discord_cache",
            "name": "Discord Media Cache",
            "category": "apps",
            "path": os.path.join(app_data, "discord", "Cache"),
            "description": "Cached media and image thumbnails from Discord chats",
            "safe": True,
            "risk_tier": "tier1_safe",
            "recommended_action": "delete_recycle",
        },
        {
            "id": "windows_temp",
            "name": "Windows User Temp Files",
            "category": "apps",
            "path": temp_dir,
            "description": "Temporary installation and runtime files created by Windows apps",
            "safe": True,
            "risk_tier": "tier1_safe",
            "recommended_action": "delete_recycle",
        },
        {
            "id": "intel_shader_cache",
            "name": "Intel GPU Shader Cache",
            "category": "apps",
            "path": os.path.join(user_profile, "AppData", "LocalLow", "Intel", "ShaderCache"),
            "description": "Compiled DirectX/OpenGL shaders for GPU",
            "safe": True,
            "risk_tier": "tier1_safe",
            "recommended_action": "delete_recycle",
        },
        {
            "id": "capcut_cache",
            "name": "CapCut Video Cache",
            "category": "apps",
            "path": os.path.join(local_app_data, "CapCut", "User Data", "Cache"),
            "description": "Cached preview frames and proxy files from CapCut video editor",
            "safe": True,
            "risk_tier": "tier1_safe",
            "recommended_action": "delete_recycle",
        },
        {
            "id": "steam_html_cache",
            "name": "Steam Client Web Cache",
            "category": "apps",
            "path": os.path.join(local_app_data, "Steam", "htmlcache"),
            "description": "Web browser cache for Steam store and community pages",
            "safe": True,
            "risk_tier": "tier1_safe",
            "recommended_action": "delete_recycle",
        },
    ]


def scan_apps():
    """Scan and compute real-time sizes for all app cache targets."""
    targets = get_app_targets()
    results = []
    for t in targets:
        path = t["path"]
        if path and os.path.exists(path):
            size_bytes, file_count = get_dir_size(path)
            if size_bytes > 0:
                results.append({
                    "id": t["id"],
                    "name": t["name"],
                    "category": t["category"],
                    "path": path,
                    "description": t["description"],
                    "safe": t["safe"],
                    "risk_tier": t["risk_tier"],
                    "recommended_action": t["recommended_action"],
                    "size_bytes": size_bytes,
                    "size": format_size(size_bytes),
                    "file_count": file_count,
                })
    return results
