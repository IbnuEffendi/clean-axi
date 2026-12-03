import hashlib
import os
from clean_axi.core.config import get_project_dirs
from clean_axi.core.safety import is_junction_or_symlink
from clean_axi.core.utils import format_size, get_dir_size

ARTIFACT_DIRS = {
    "target": "Rust build target directory (rebuildable with cargo build)",
    "node_modules": "Node.js dependencies directory (rebuildable with npm install)",
    ".venv": "Python virtual environment directory",
    "venv": "Python virtual environment directory",
    "build": "Compiled build output directory",
    "dist": "Compiled distribution bundle directory",
    ".gradle": "Gradle build cache directory",
}

ARTIFACT_IMPACTS = {
    "target": "Project Rust binaries will be removed; requires cargo build before running",
    "node_modules": "Project Node dependencies will be removed; requires npm install before running",
    ".venv": "Project Python virtual environment will be removed; requires pip install or uv sync before running",
    "venv": "Project Python virtual environment will be removed; requires pip install or uv sync before running",
    "build": "Compiled build output will be removed; requires re-building project",
    "dist": "Distribution bundle will be removed; requires re-building if not already deployed",
    ".gradle": "Local Gradle cache will be removed; next Gradle build will re-download/recompile",
}


def scan_project_artifacts(base_dir=None, min_size_mb=10):
    """
    Scan project workspaces for rebuildable developer build artifacts.
    Uses get_project_dirs(base_dir) and skips junctions/symlinks.
    Marks all project artifacts as tier2_confirm to avoid wiping active workspaces unasked.
    """
    project_roots = get_project_dirs(base_dir)
    results = []
    min_bytes = min_size_mb * 1024 * 1024
    seen_ids = set()

    for root_dir in project_roots:
        if not os.path.exists(root_dir) or is_junction_or_symlink(root_dir):
            continue

        try:
            with os.scandir(root_dir) as projects:
                for proj_entry in projects:
                    if (
                        not proj_entry.is_dir(follow_symlinks=False)
                        or proj_entry.name.startswith(".")
                        or is_junction_or_symlink(proj_entry.path)
                    ):
                        continue

                    proj_name = proj_entry.name
                    proj_path = proj_entry.path

                    for root, dirs, _ in os.walk(proj_path):
                        # Filter out junctions before descending
                        dirs[:] = [
                            d for d in dirs
                            if not is_junction_or_symlink(os.path.join(root, d))
                        ]

                        for d in list(dirs):
                            if d in ARTIFACT_DIRS:
                                artifact_path = os.path.join(root, d)
                                size_bytes, file_count = get_dir_size(artifact_path)

                                if size_bytes >= min_bytes:
                                    rel_to_proj = os.path.relpath(artifact_path, proj_path)
                                    base_id = f"proj_{proj_name.lower().replace(' ', '_')}_{d}"
                                    item_id = base_id
                                    if item_id in seen_ids:
                                        suffix = hashlib.md5(
                                            artifact_path.lower().encode("utf-8")
                                        ).hexdigest()[:4]
                                        item_id = f"{base_id}_{suffix}"
                                    seen_ids.add(item_id)

                                    results.append({
                                        "id": item_id,
                                        "name": f"{proj_name} -> {rel_to_proj}",
                                        "category": "projects",
                                        "project": proj_name,
                                        "artifact": d,
                                        "path": artifact_path,
                                        "description": ARTIFACT_DIRS[d],
                                        "impact": ARTIFACT_IMPACTS.get(d, ""),
                                        "safe": False,
                                        "risk_tier": "tier2_confirm",
                                        "recommended_action": "confirm_delete",
                                        "size_bytes": size_bytes,
                                        "size": format_size(size_bytes),
                                        "file_count": file_count,
                                    })
                                dirs.remove(d)

                        depth = root[len(proj_path):].count(os.sep)
                        if depth >= 2:
                            dirs.clear()

        except (PermissionError, OSError):
            pass

    results.sort(key=lambda x: x["size_bytes"], reverse=True)
    return results
