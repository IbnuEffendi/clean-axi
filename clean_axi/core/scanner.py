from clean_axi.core.config import is_path_locked
from clean_axi.core.utils import format_size, get_disk_usage
from clean_axi.modules.agents import scan_agents
from clean_axi.modules.apps import scan_apps
from clean_axi.modules.electron import scan_electron_duplicates
from clean_axi.modules.logs import scan_app_logs
from clean_axi.modules.projects import scan_project_artifacts


def run_full_scan(project_base_dir=None, min_project_artifact_mb=10, custom_excludes=None):
    """
    Execute a comprehensive, transparent storage scan across:
    1. App & System Caches (including Electron version duplicates & App Logs)
    2. AI Agent & MCP Caches
    3. Project Build Artifacts (with automatic persistent locklist protection)
    Preserves risk_tier ('tier1_safe' vs 'tier2_confirm') and recommended_action.
    """
    disk = get_disk_usage("C:\\")

    apps_items = scan_apps()
    electron_items = scan_electron_duplicates()
    logs_items = scan_app_logs()
    combined_apps_items = apps_items + electron_items + logs_items

    agents_items = scan_agents()
    projects_items = scan_project_artifacts(
        base_dir=project_base_dir,
        min_size_mb=min_project_artifact_mb,
    )

    all_raw_items = combined_apps_items + agents_items + projects_items

    all_items = []
    unlocked_bytes = 0
    locked_bytes = 0
    tier1_bytes = 0
    tier2_bytes = 0

    for item in all_raw_items:
        item.setdefault("risk_tier", "tier2_confirm")
        item.setdefault("recommended_action", "confirm_delete")
        locked = is_path_locked(item["path"], custom_excludes=custom_excludes) or is_path_locked(
            item["name"], custom_excludes=custom_excludes
        )
        item["locked"] = locked
        all_items.append(item)
        if locked:
            locked_bytes += item["size_bytes"]
        else:
            unlocked_bytes += item["size_bytes"]
            if item["risk_tier"] == "tier1_safe":
                tier1_bytes += item["size_bytes"]
            else:
                tier2_bytes += item["size_bytes"]

    apps_bytes = sum(i["size_bytes"] for i in combined_apps_items if not i.get("locked"))
    agents_bytes = sum(i["size_bytes"] for i in agents_items if not i.get("locked"))
    projects_bytes = sum(i["size_bytes"] for i in projects_items if not i.get("locked"))

    return {
        "disk": disk,
        "reclaimable_bytes": unlocked_bytes,
        "reclaimable": format_size(unlocked_bytes),
        "tier1_reclaimable_bytes": tier1_bytes,
        "tier1_reclaimable": format_size(tier1_bytes),
        "tier2_reclaimable_bytes": tier2_bytes,
        "tier2_reclaimable": format_size(tier2_bytes),
        "locked_bytes": locked_bytes,
        "locked_total": format_size(locked_bytes),
        "categories": {
            "apps": {
                "name": "App Caches, Electron Duplicates & Logs",
                "total_bytes": apps_bytes,
                "total": format_size(apps_bytes),
                "count": len(combined_apps_items),
                "items": combined_apps_items,
            },
            "agents": {
                "name": "AI Agent & Runtime Caches",
                "total_bytes": agents_bytes,
                "total": format_size(agents_bytes),
                "count": len(agents_items),
                "items": agents_items,
            },
            "projects": {
                "name": "Developer Build Artifacts",
                "total_bytes": projects_bytes,
                "total": format_size(projects_bytes),
                "count": len(projects_items),
                "items": projects_items,
            },
        },
        "all_items": all_items,
    }
