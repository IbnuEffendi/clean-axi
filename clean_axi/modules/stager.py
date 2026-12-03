from datetime import datetime, timezone
import gzip
import os
import shutil
from clean_axi.core.config import get_project_dirs, is_path_locked
from clean_axi.core.safety import is_junction_or_symlink, move_to_recycle_bin
from clean_axi.core.utils import format_size


def scan_unorganized_files(project_base_dir=None):
    """
    Scan Downloads, Videos, Pictures, and project directories for misplaced,
    unnamed, or oversized files that violate staging rules.
    """
    user_profile = os.environ.get("USERPROFILE", "")
    downloads_dir = os.path.join(user_profile, "Downloads")
    videos_dir = os.path.join(user_profile, "Videos")
    pictures_dir = os.path.join(user_profile, "Pictures")
    project_dirs = get_project_dirs(project_base_dir)

    now = datetime.now(timezone.utc)
    results = {
        "installers": [],
        "large_archives": [],
        "unnamed_videos": [],
        "misplaced_in_pictures": [],
        "large_sql_dumps": [],
    }

    if os.path.exists(downloads_dir):
        try:
            with os.scandir(downloads_dir) as entries:
                for entry in entries:
                    if entry.is_file(follow_symlinks=False):
                        ext = os.path.splitext(entry.name)[1].lower()
                        sz = entry.stat(follow_symlinks=False).st_size
                        mtime = datetime.fromtimestamp(entry.stat(follow_symlinks=False).st_mtime, tz=timezone.utc)
                        days_old = (now - mtime).days

                        if ext in [".exe", ".msi"] and days_old > 7:
                            results["installers"].append({
                                "name": entry.name,
                                "path": entry.path,
                                "size": format_size(sz),
                                "size_bytes": sz,
                                "days_old": days_old,
                                "recommendation": "Safe to move to Recycle Bin if app is already installed",
                            })
                        elif ext in [".zip", ".rar", ".7z", ".tar", ".gz"] and sz > 50 * 1024 * 1024:
                            results["large_archives"].append({
                                "name": entry.name,
                                "path": entry.path,
                                "size": format_size(sz),
                                "size_bytes": sz,
                                "days_old": days_old,
                                "recommendation": "Candidate to move to secondary drive",
                            })
        except OSError:
            pass

    if os.path.exists(videos_dir):
        try:
            for root, dirs, files in os.walk(videos_dir):
                dirs[:] = [d for d in dirs if not is_junction_or_symlink(os.path.join(root, d))]
                for f in files:
                    ext = os.path.splitext(f)[1].lower()
                    if ext in [".mp4", ".mkv", ".mov"]:
                        full_p = os.path.join(root, f)
                        try:
                            stat = os.lstat(full_p)
                            sz = stat.st_size
                            mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
                            days_old = (now - mtime).days

                            is_unnamed = (
                                f.startswith("Screen Recording")
                                or (f.startswith("202") and ext == ".mkv")
                                or f.startswith("Capture")
                            )

                            if is_unnamed and sz > 100 * 1024 * 1024:
                                results["unnamed_videos"].append({
                                    "name": f,
                                    "path": full_p,
                                    "size": format_size(sz),
                                    "size_bytes": sz,
                                    "days_old": days_old,
                                    "recommendation": "Rename or archive to secondary drive",
                                })
                        except OSError:
                            continue
        except OSError:
            pass

    if os.path.exists(pictures_dir):
        try:
            with os.scandir(pictures_dir) as entries:
                for entry in entries:
                    if entry.is_file(follow_symlinks=False):
                        ext = os.path.splitext(entry.name)[1].lower()
                        sz = entry.stat(follow_symlinks=False).st_size
                        if ext in [".zip", ".rar", ".mp4", ".mkv", ".pdf"] and sz > 15 * 1024 * 1024:
                            results["misplaced_in_pictures"].append({
                                "name": entry.name,
                                "path": entry.path,
                                "size": format_size(sz),
                                "size_bytes": sz,
                                "type": ext,
                                "recommendation": "Move to Datasets, Videos, or Documents",
                            })
        except OSError:
            pass

    seen_sql = set()
    for proj_dir in project_dirs:
        if not os.path.exists(proj_dir) or is_junction_or_symlink(proj_dir):
            continue
        try:
            for root, dirs, files in os.walk(proj_dir):
                dirs[:] = [d for d in dirs if not is_junction_or_symlink(os.path.join(root, d))]
                for f in files:
                    if f.lower().endswith(".sql"):
                        full_p = os.path.join(root, f)
                        norm_p = os.path.abspath(full_p).lower()
                        if norm_p in seen_sql:
                            continue
                        seen_sql.add(norm_p)
                        try:
                            sz = os.path.getsize(full_p)
                            if sz > 100 * 1024 * 1024:
                                results["large_sql_dumps"].append({
                                    "name": f,
                                    "path": full_p,
                                    "size": format_size(sz),
                                    "size_bytes": sz,
                                    "locked": is_path_locked(full_p),
                                    "recommendation": "Compress to .sql.gz (Will save ~90% space)",
                                })
                        except OSError:
                            continue
        except OSError:
            pass

    return results


def _verify_gzip_integrity(gz_path, expected_bytes):
    """Stream-decompress gz_path to verify gzip CRC32 and exact uncompressed byte count."""
    total = 0
    try:
        with gzip.open(gz_path, "rb") as f_check:
            while True:
                chunk = f_check.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
        return total == expected_bytes
    except Exception:
        return False


def compress_sql_file(sql_path, delete_original=False, dry_run=False, permanent=False):
    """
    Compress a raw .sql file into a .sql.gz archive with gzip.
    Verifies gzip CRC32 and uncompressed byte length before deleting the original,
    and never deletes originals matched by the persistent locklist.
    """
    if not sql_path or not os.path.exists(sql_path):
        return {"status": "error", "message": f"File does not exist: {sql_path}"}

    locked = is_path_locked(sql_path)
    orig_size = os.path.getsize(sql_path)
    gz_path = sql_path + ".gz"

    if dry_run:
        est_gz_size = int(orig_size * 0.12)
        msg = f"[DRY-RUN] Would compress {format_size(orig_size)} -> ~{format_size(est_gz_size)}"
        if delete_original and locked:
            msg += " (Original protected by locklist - will NOT delete original)"
        return {
            "status": "dry_run",
            "file": os.path.basename(sql_path),
            "original_size": format_size(orig_size),
            "estimated_compressed": format_size(est_gz_size),
            "estimated_saved": format_size(max(0, orig_size - est_gz_size)),
            "locked": locked,
            "message": msg,
        }

    print(f"Compressing {os.path.basename(sql_path)} ({format_size(orig_size)})...")
    with open(sql_path, "rb") as f_in:
        with gzip.open(gz_path, "wb", compresslevel=6) as f_out:
            shutil.copyfileobj(f_in, f_out)

    if not _verify_gzip_integrity(gz_path, orig_size):
        return {
            "status": "error",
            "file": os.path.basename(sql_path),
            "compressed_path": gz_path,
            "original_deleted": False,
            "message": "Gzip integrity verification failed. Original SQL file kept untouched.",
        }

    compressed_size = os.path.getsize(gz_path)
    saved_bytes = max(0, orig_size - compressed_size)
    original_deleted = False

    if delete_original:
        if locked:
            return {
                "status": "success",
                "file": os.path.basename(sql_path),
                "compressed_path": gz_path,
                "original_size": format_size(orig_size),
                "compressed_size": format_size(compressed_size),
                "saved_size": format_size(saved_bytes),
                "savings_percent": round((saved_bytes / orig_size) * 100, 1) if orig_size > 0 else 0,
                "original_deleted": False,
                "locked": True,
                "message": "Compressed and verified, but original is protected by locklist so it was kept.",
            }
        if permanent:
            os.remove(sql_path)
            original_deleted = True
        else:
            ok, err = move_to_recycle_bin(sql_path)
            original_deleted = ok
            if not ok:
                return {
                    "status": "error",
                    "file": os.path.basename(sql_path),
                    "compressed_path": gz_path,
                    "original_deleted": False,
                    "message": f"Compressed and verified, but failed to move original to Recycle Bin: {err}",
                }

    return {
        "status": "success",
        "file": os.path.basename(sql_path),
        "compressed_path": gz_path,
        "original_size": format_size(orig_size),
        "compressed_size": format_size(compressed_size),
        "saved_size": format_size(saved_bytes),
        "savings_percent": round((saved_bytes / orig_size) * 100, 1) if orig_size > 0 else 0,
        "original_deleted": original_deleted,
        "locked": locked,
    }
