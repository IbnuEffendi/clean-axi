import os
import shutil
import subprocess
import zipfile
from datetime import datetime, timezone
from clean_axi.core.utils import get_dir_size, format_size
from clean_axi.modules.projects import ARTIFACT_DIRS

def get_git_last_commit_date(repo_path):
    """
    Retrieves the timestamp of the last git commit in a repository.
    Returns datetime object or None if not a git repo / no commits.
    """
    git_dir = os.path.join(repo_path, ".git")
    if not os.path.exists(git_dir):
        return None

    try:
        result = subprocess.run(
            ["git", "-C", repo_path, "log", "-1", "--format=%ct"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3
        )
        if result.returncode == 0 and result.stdout.strip().isdigit():
            timestamp = int(result.stdout.strip())
            return datetime.fromtimestamp(timestamp, tz=timezone.utc)
    except Exception:
        pass
    return None

def get_latest_file_mtime(dir_path):
    """Fallback: finds the newest file modification time in a folder."""
    latest = 0
    try:
        for root, _, files in os.walk(dir_path):
            if ".git" in root or "node_modules" in root or "target" in root:
                continue
            for f in files:
                try:
                    mtime = os.path.getmtime(os.path.join(root, f))
                    if mtime > latest:
                        latest = mtime
                except OSError:
                    continue
    except Exception:
        pass
    if latest > 0:
        return datetime.fromtimestamp(latest, tz=timezone.utc)
    return None

def scan_stale_projects(base_dir=None, stale_days=45):
    """
    Scans all projects, checks activity dates via Git/filesystem,
    and categorizes into 'active', 'idle', and 'stale'.
    """
    if base_dir is None:
        user_profile = os.environ.get("USERPROFILE", "")
        default_projects = os.path.join(user_profile, "Documents", "3_PROJECT")
        base_dir = default_projects if os.path.exists(default_projects) else os.getcwd()

    now = datetime.now(timezone.utc)
    results = []

    if not os.path.exists(base_dir):
        return results

    try:
        with os.scandir(base_dir) as entries:
            for entry in entries:
                if not entry.is_dir() or entry.name.startswith("."):
                    continue

                proj_name = entry.name
                proj_path = entry.path

                # Calculate total project size and file count
                total_bytes, total_files = get_dir_size(proj_path)
                if total_bytes == 0:
                    continue

                # Calculate artifact sizes inside project
                artifact_bytes = 0
                artifact_list = []
                for root, dirs, _ in os.walk(proj_path):
                    for d in list(dirs):
                        if d in ARTIFACT_DIRS:
                            art_path = os.path.join(root, d)
                            sz, _ = get_dir_size(art_path)
                            if sz > 0:
                                artifact_bytes += sz
                                artifact_list.append((d, sz, art_path))
                            dirs.remove(d)

                source_bytes = max(0, total_bytes - artifact_bytes)

                # Determine last activity date
                last_active = get_git_last_commit_date(proj_path)
                source_type = "git"
                if not last_active:
                    last_active = get_latest_file_mtime(proj_path)
                    source_type = "file"

                if last_active:
                    days_inactive = (now - last_active).days
                    date_str = last_active.strftime("%Y-%m-%d")
                else:
                    days_inactive = 999
                    date_str = "Unknown"

                # Categorize freshness
                if days_inactive < 14:
                    status = "active"
                elif days_inactive <= stale_days:
                    status = "idle"
                else:
                    status = "stale"

                results.append({
                    "name": proj_name,
                    "path": proj_path,
                    "total_bytes": total_bytes,
                    "total_size": format_size(total_bytes),
                    "source_bytes": source_bytes,
                    "source_size": format_size(source_bytes),
                    "artifact_bytes": artifact_bytes,
                    "artifact_size": format_size(artifact_bytes),
                    "artifacts": artifact_list,
                    "status": status,
                    "days_inactive": days_inactive,
                    "last_active": date_str,
                    "activity_source": source_type
                })
    except (PermissionError, OSError):
        pass

    results.sort(key=lambda x: x["days_inactive"], reverse=True)
    return results

def archive_project(proj_path, destination_dir, clean_artifacts=True, create_zip=True, dry_run=False):
    """
    Archives a stale project:
    1. Optionally removes build artifacts (node_modules, target, etc.)
    2. Packages source code into a clean zip archive or moves to destination
    3. Reports space savings with total transparency
    """
    if not os.path.exists(proj_path):
        return {"status": "error", "message": f"Project path does not exist: {proj_path}"}

    proj_name = os.path.basename(proj_path.rstrip("\\/"))
    initial_bytes, _ = get_dir_size(proj_path)

    if dry_run:
        return {
            "status": "dry_run",
            "project": proj_name,
            "initial_size": format_size(initial_bytes),
            "message": f"[DRY-RUN] Would archive {proj_name} ({format_size(initial_bytes)}) to {destination_dir}"
        }

    os.makedirs(destination_dir, exist_ok=True)
    cleaned_bytes = 0

    # Step 1: Clean rebuildable artifacts before archiving
    if clean_artifacts:
        for root, dirs, _ in os.walk(proj_path):
            for d in list(dirs):
                if d in ARTIFACT_DIRS:
                    art_path = os.path.join(root, d)
                    sz, _ = get_dir_size(art_path)
                    shutil.rmtree(art_path, ignore_errors=True)
                    cleaned_bytes += sz
                    dirs.remove(d)

    # Step 2: Zip source code
    if create_zip:
        today_str = datetime.now().strftime("%Y%m%d")
        zip_filename = f"{today_str}-{proj_name}.zip"
        zip_path = os.path.join(destination_dir, zip_filename)

        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for root, _, files in os.walk(proj_path):
                for f in files:
                    full_p = os.path.join(root, f)
                    rel_p = os.path.relpath(full_p, proj_path)
                    try:
                        zf.write(full_p, rel_p)
                    except OSError:
                        continue

        final_zip_bytes = os.path.getsize(zip_path)
        return {
            "status": "success",
            "project": proj_name,
            "archive_path": zip_path,
            "initial_size": format_size(initial_bytes),
            "archive_size": format_size(final_zip_bytes),
            "artifacts_cleaned": format_size(cleaned_bytes),
            "saved_bytes": max(0, initial_bytes - final_zip_bytes),
            "saved_size": format_size(max(0, initial_bytes - final_zip_bytes))
        }

    return {"status": "error", "message": "No valid archive action executed"}
