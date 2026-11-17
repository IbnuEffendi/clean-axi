import os
import gzip
import shutil
from datetime import datetime, timezone
from clean_axi.core.utils import get_dir_size, format_size

def scan_unorganized_files():
    """
    Scans Downloads, Videos, Pictures, and Projects for misplaced,
    unnamed, or oversized files that violate staging rules.
    """
    user_profile = os.environ.get("USERPROFILE", "")
    downloads_dir = os.path.join(user_profile, "Downloads")
    videos_dir = os.path.join(user_profile, "Videos")
    pictures_dir = os.path.join(user_profile, "Pictures")
    projects_dir = os.path.join(user_profile, "Documents", "3_PROJECT")

    now = datetime.now(timezone.utc)
    results = {
        "installers": [],
        "large_archives": [],
        "unnamed_videos": [],
        "misplaced_in_pictures": [],
        "large_sql_dumps": []
    }

    # 1. Downloads Scan (Old Installers & Big Archives)
    if os.path.exists(downloads_dir):
        try:
            with os.scandir(downloads_dir) as entries:
                for entry in entries:
                    if entry.is_file():
                        ext = os.path.splitext(entry.name)[1].lower()
                        sz = entry.stat().st_size
                        mtime = datetime.fromtimestamp(entry.stat().st_mtime, tz=timezone.utc)
                        days_old = (now - mtime).days

                        if ext in [".exe", ".msi"] and days_old > 7:
                            results["installers"].append({
                                "name": entry.name,
                                "path": entry.path,
                                "size": format_size(sz),
                                "size_bytes": sz,
                                "days_old": days_old,
                                "recommendation": "Safe to delete (App already installed)"
                            })
                        elif ext in [".zip", ".rar", ".7z", ".tar", ".gz"] and sz > 50 * 1024 * 1024:
                            results["large_archives"].append({
                                "name": entry.name,
                                "path": entry.path,
                                "size": format_size(sz),
                                "size_bytes": sz,
                                "days_old": days_old,
                                "recommendation": "Candidate to move to External SSD"
                            })
        except OSError:
            pass

    # 2. Videos Scan (Unnamed Screen Recordings & OBS MKV)
    if os.path.exists(videos_dir):
        try:
            for root, _, files in os.walk(videos_dir):
                for f in files:
                    ext = os.path.splitext(f)[1].lower()
                    if ext in [".mp4", ".mkv", ".mov"]:
                        full_p = os.path.join(root, f)
                        try:
                            stat = os.stat(full_p)
                            sz = stat.st_size
                            mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
                            days_old = (now - mtime).days

                            # Pattern match for default Windows / OBS recordings
                            is_unnamed = (
                                f.startswith("Screen Recording") or
                                f.startswith("202") and ext == ".mkv" or
                                f.startswith("Capture")
                            )

                            if is_unnamed and sz > 100 * 1024 * 1024: # > 100 MB
                                results["unnamed_videos"].append({
                                    "name": f,
                                    "path": full_p,
                                    "size": format_size(sz),
                                    "size_bytes": sz,
                                    "days_old": days_old,
                                    "recommendation": "Rename or archive to External SSD"
                                })
                        except OSError:
                            continue
        except OSError:
            pass

    # 3. Pictures Scan (Misplaced Archives, Datasets, or Video files)
    if os.path.exists(pictures_dir):
        try:
            with os.scandir(pictures_dir) as entries:
                for entry in entries:
                    if entry.is_file():
                        ext = os.path.splitext(entry.name)[1].lower()
                        sz = entry.stat().st_size
                        if ext in [".zip", ".rar", ".mp4", ".mkv", ".pdf"] and sz > 15 * 1024 * 1024:
                            results["misplaced_in_pictures"].append({
                                "name": entry.name,
                                "path": entry.path,
                                "size": format_size(sz),
                                "size_bytes": sz,
                                "type": ext,
                                "recommendation": "Move to Datasets, Videos, or Documents"
                            })
        except OSError:
            pass

    # 4. Projects Scan (Raw SQL database dumps > 100 MB)
    if os.path.exists(projects_dir):
        try:
            for root, _, files in os.walk(projects_dir):
                for f in files:
                    if f.lower().endswith(".sql"):
                        full_p = os.path.join(root, f)
                        try:
                            sz = os.path.getsize(full_p)
                            if sz > 100 * 1024 * 1024: # > 100 MB
                                results["large_sql_dumps"].append({
                                    "name": f,
                                    "path": full_p,
                                    "size": format_size(sz),
                                    "size_bytes": sz,
                                    "recommendation": "Compress to .sql.gz (Will save ~90% space)"
                                })
                        except OSError:
                            continue
        except OSError:
            pass

    return results

def compress_sql_file(sql_path, delete_original=False, dry_run=False):
    """
    Compresses a raw .sql file into a .sql.gz archive with gzip.
    Reports compression ratio and space savings.
    """
    if not os.path.exists(sql_path):
        return {"status": "error", "message": f"File does not exist: {sql_path}"}

    orig_size = os.path.getsize(sql_path)
    gz_path = sql_path + ".gz"

    if dry_run:
        # Typical SQL text gzip ratio is ~85-92%
        est_gz_size = int(orig_size * 0.12)
        return {
            "status": "dry_run",
            "file": os.path.basename(sql_path),
            "original_size": format_size(orig_size),
            "estimated_compressed": format_size(est_gz_size),
            "estimated_saved": format_size(orig_size - est_gz_size),
            "message": f"[DRY-RUN] Would compress {format_size(orig_size)} -> ~{format_size(est_gz_size)}"
        }

    print(f"Compressing {os.path.basename(sql_path)} ({format_size(orig_size)})...")
    with open(sql_path, "rb") as f_in:
        with gzip.open(gz_path, "wb", compresslevel=6) as f_out:
            shutil.copyfileobj(f_in, f_out)

    compressed_size = os.path.getsize(gz_path)
    saved_bytes = max(0, orig_size - compressed_size)

    if delete_original and os.path.exists(gz_path):
        os.remove(sql_path)

    return {
        "status": "success",
        "file": os.path.basename(sql_path),
        "compressed_path": gz_path,
        "original_size": format_size(orig_size),
        "compressed_size": format_size(compressed_size),
        "saved_size": format_size(saved_bytes),
        "savings_percent": round((saved_bytes / orig_size) * 100, 1) if orig_size > 0 else 0
    }
