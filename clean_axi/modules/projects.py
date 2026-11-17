import os
from clean_axi.core.utils import get_dir_size, format_size

ARTIFACT_DIRS = {
    "target": "Rust build target directory (rebuildable with cargo build)",
    "node_modules": "Node.js dependencies directory (rebuildable with npm install)",
    ".venv": "Python virtual environment directory",
    "venv": "Python virtual environment directory",
    "build": "Compiled build output directory",
    "dist": "Compiled distribution bundle directory",
    ".gradle": "Gradle build cache directory"
}

def scan_project_artifacts(base_dir=None, min_size_mb=10):
    """
    Scans a workspace for rebuildable developer build artifacts.
    base_dir defaults to C:\\Users\\HorizonQ\\Documents\\3_PROJECT or current directory.
    min_size_mb filters out tiny empty artifact folders to focus on real space hogs.
    """
    if base_dir is None:
        user_profile = os.environ.get("USERPROFILE", "")
        default_projects = os.path.join(user_profile, "Documents", "3_PROJECT")
        base_dir = default_projects if os.path.exists(default_projects) else os.getcwd()

    results = []
    min_bytes = min_size_mb * 1024 * 1024

    if not os.path.exists(base_dir):
        return results

    try:
        # Scan immediate project directories inside base_dir
        with os.scandir(base_dir) as projects:
            for proj_entry in projects:
                if not proj_entry.is_dir() or proj_entry.name.startswith("."):
                    continue

                proj_name = proj_entry.name
                proj_path = proj_entry.path

                # Look for artifacts within this project (up to depth 3)
                for root, dirs, _ in os.walk(proj_path):
                    # Check which dirs in this level match ARTIFACT_DIRS
                    for d in list(dirs):
                        if d in ARTIFACT_DIRS:
                            artifact_path = os.path.join(root, d)
                            size_bytes, file_count = get_dir_size(artifact_path)

                            if size_bytes >= min_bytes:
                                rel_to_proj = os.path.relpath(artifact_path, proj_path)
                                item_id = f"proj_{proj_name.lower().replace(' ', '_')}_{d}"
                                results.append({
                                    "id": item_id,
                                    "name": f"{proj_name} -> {rel_to_proj}",
                                    "category": "projects",
                                    "project": proj_name,
                                    "artifact": d,
                                    "path": artifact_path,
                                    "description": ARTIFACT_DIRS[d],
                                    "safe": True,
                                    "size_bytes": size_bytes,
                                    "size": format_size(size_bytes),
                                    "file_count": file_count
                                })
                            # Don't recurse into this artifact directory (e.g. don't scan node_modules inside node_modules)
                            dirs.remove(d)

                    # Limit recursion depth
                    depth = root[len(proj_path):].count(os.sep)
                    if depth >= 2:
                        dirs.clear()

    except (PermissionError, OSError):
        pass

    # Sort descending by size
    results.sort(key=lambda x: x["size_bytes"], reverse=True)
    return results
