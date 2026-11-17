from clean_axi.core.utils import get_disk_usage, format_size
from clean_axi.modules.apps import scan_apps
from clean_axi.modules.agents import scan_agents
from clean_axi.modules.projects import scan_project_artifacts

def run_full_scan(project_base_dir=None, min_project_artifact_mb=10):
    """
    Executes a comprehensive, transparent storage scan across:
    1. App & System Caches
    2. AI Agent & MCP Caches
    3. Project Build Artifacts
    """
    disk = get_disk_usage("C:\\")

    apps_items = scan_apps()
    agents_items = scan_agents()
    projects_items = scan_project_artifacts(base_dir=project_base_dir, min_size_mb=min_project_artifact_mb)

    all_items = apps_items + agents_items + projects_items

    apps_bytes = sum(i["size_bytes"] for i in apps_items)
    agents_bytes = sum(i["size_bytes"] for i in agents_items)
    projects_bytes = sum(i["size_bytes"] for i in projects_items)
    total_reclaimable_bytes = apps_bytes + agents_bytes + projects_bytes

    return {
        "disk": disk,
        "reclaimable_bytes": total_reclaimable_bytes,
        "reclaimable": format_size(total_reclaimable_bytes),
        "categories": {
            "apps": {
                "name": "App & System Caches",
                "total_bytes": apps_bytes,
                "total": format_size(apps_bytes),
                "count": len(apps_items),
                "items": apps_items
            },
            "agents": {
                "name": "AI Agent & Runtime Caches",
                "total_bytes": agents_bytes,
                "total": format_size(agents_bytes),
                "count": len(agents_items),
                "items": agents_items
            },
            "projects": {
                "name": "Developer Build Artifacts",
                "total_bytes": projects_bytes,
                "total": format_size(projects_bytes),
                "count": len(projects_items),
                "items": projects_items
            }
        },
        "all_items": all_items
    }
