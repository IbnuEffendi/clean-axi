from datetime import datetime, timezone
import io
import os
import tarfile

from clean_axi.core.config import is_path_locked
from clean_axi.core.safety import (
    delete_directory_tree,
    is_junction_or_symlink,
    is_protected_system_path,
    is_subpath,
    move_to_recycle_bin,
)
from clean_axi.core.utils import format_size, get_dir_size


HIGH_COMPRESS_EXTS = {
    ".sql", ".csv", ".tsv", ".json", ".jsonl", ".xml", ".yaml", ".yml",
    ".log", ".txt", ".md", ".html", ".css", ".js", ".ts", ".py", ".rs",
    ".go", ".java", ".c", ".cpp", ".h", ".bmp", ".wav", ".svg",
}

MEDIUM_COMPRESS_EXTS = {
    ".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx",
    ".psd", ".ai", ".iso", ".exe", ".msi", ".dll", ".bin",
}

LOW_COMPRESS_EXTS = {
    ".mp4", ".mkv", ".mov", ".avi", ".webm", ".mp3", ".aac", ".flac",
    ".jpg", ".jpeg", ".png", ".webp", ".gif", ".zip", ".rar", ".7z",
    ".gz", ".xz", ".zst",
}

SKIP_DIRS = {"_cold_backups", "_archives", ".git", "node_modules", ".venv", "venv", "target"}


def classify_compressibility(path):
    """
    Estimate LZMA compressibility for a file or directory.
    Returns (level, est_keep_ratio, note).
    """
    if not path or os.path.isdir(path):
        return "medium", 0.65, "Mixed content (~30-40% estimated savings via LZMA)"

    ext = os.path.splitext(path)[1].lower()
    if ext in HIGH_COMPRESS_EXTS:
        return "high", 0.18, "High compression (~75-85% smaller via LZMA)"
    if ext in MEDIUM_COMPRESS_EXTS:
        return "medium", 0.68, "Moderate compression (~25-35% smaller via LZMA)"
    if ext in LOW_COMPRESS_EXTS:
        return "low", 0.98, "Already compressed (~0-3% savings; review to delete or move instead)"
    return "medium", 0.65, "Mixed content (~30-40% estimated savings via LZMA)"


def _categorize_bucket(abs_path):
    """Map an absolute path into a clean top-level bucket inside a cold archive."""
    user_profile = os.path.abspath(os.environ.get("USERPROFILE", os.path.expanduser("~")))
    for bucket in ("Documents", "Downloads", "Pictures", "Videos", "Desktop"):
        bucket_dir = os.path.join(user_profile, bucket)
        if os.path.isdir(bucket_dir) and is_subpath(abs_path, bucket_dir):
            return bucket
    return "Other"


def _compute_weighted_estimate(target_path):
    """Return (total_bytes, est_compressed_bytes) weighted per file inside target_path."""
    if os.path.isfile(target_path):
        sz = os.path.getsize(target_path)
        _, ratio, _ = classify_compressibility(target_path)
        return sz, int(sz * ratio)

    total_bytes = 0
    est_bytes = 0
    for cur_root, dirs, files in os.walk(target_path):
        dirs[:] = [
            d for d in dirs
            if d.lower() not in SKIP_DIRS
            and not is_junction_or_symlink(os.path.join(cur_root, d))
        ]
        for fname in files:
            fpath = os.path.join(cur_root, fname)
            if is_junction_or_symlink(fpath):
                continue
            try:
                sz = os.lstat(fpath).st_size
                _, ratio, _ = classify_compressibility(fpath)
                total_bytes += sz
                est_bytes += int(sz * ratio)
            except OSError:
                continue
    return total_bytes, est_bytes


def scan_old_folders(roots=None, older_than_days=90, min_folder_mb=30, max_items=15):
    """
    Scan depth-1 and depth-2 subdirectories inside personal roots for folders whose
    files are all inactive >= older_than_days and total >= min_folder_mb.
    Computes content-weighted LZMA compression estimates and honest recommendations.
    """
    if roots is None:
        user_profile = os.environ.get("USERPROFILE", os.path.expanduser("~"))
        candidates = [
            os.path.join(user_profile, "Documents"),
            os.path.join(user_profile, "Downloads"),
            os.path.join(user_profile, "Pictures"),
            os.path.join(user_profile, "Videos"),
            os.path.join(user_profile, "Desktop"),
        ]
        roots = [p for p in candidates if os.path.isdir(p)]
    else:
        roots = [os.path.abspath(p) for p in roots if p and os.path.isdir(p)]

    now = datetime.now(timezone.utc)
    min_bytes = max(1, min_folder_mb) * 1024 * 1024
    candidate_dirs = []

    for root_dir in roots:
        if is_junction_or_symlink(root_dir):
            continue
        try:
            with os.scandir(root_dir) as d1_it:
                for d1 in d1_it:
                    if not d1.is_dir(follow_symlinks=False) or d1.name.lower() in SKIP_DIRS:
                        continue
                    if is_junction_or_symlink(d1.path):
                        continue
                    candidate_dirs.append((1, d1.path))
                    try:
                        with os.scandir(d1.path) as d2_it:
                            for d2 in d2_it:
                                if not d2.is_dir(follow_symlinks=False) or d2.name.lower() in SKIP_DIRS:
                                    continue
                                if is_junction_or_symlink(d2.path):
                                    continue
                                candidate_dirs.append((2, d2.path))
                    except OSError:
                        pass
        except OSError:
            continue

    raw_records = []
    for depth, folder_path in candidate_dirs:
        total_bytes = 0
        est_comp_bytes = 0
        low_comp_bytes = 0
        file_count = 0
        latest_ts = 0.0

        try:
            for cur_root, dirs, files in os.walk(folder_path):
                dirs[:] = [
                    d for d in dirs
                    if d.lower() not in SKIP_DIRS
                    and not is_junction_or_symlink(os.path.join(cur_root, d))
                ]
                for fname in files:
                    fpath = os.path.join(cur_root, fname)
                    if is_junction_or_symlink(fpath):
                        continue
                    try:
                        st = os.lstat(fpath)
                        sz = st.st_size
                        total_bytes += sz
                        file_count += 1
                        if st.st_mtime > latest_ts:
                            latest_ts = st.st_mtime
                        level, ratio, _ = classify_compressibility(fpath)
                        est_comp_bytes += int(sz * ratio)
                        if level == "low":
                            low_comp_bytes += sz
                    except OSError:
                        continue
        except (PermissionError, OSError):
            continue

        if file_count < 2 or total_bytes < min_bytes or latest_ts <= 0:
            continue

        latest_dt = datetime.fromtimestamp(latest_ts, tz=timezone.utc)
        days_old = (now - latest_dt).days
        if days_old < older_than_days:
            continue

        est_save_bytes = max(0, total_bytes - est_comp_bytes)
        savings_pct = round((est_save_bytes / total_bytes) * 100, 1) if total_bytes > 0 else 0.0
        media_pct = round((low_comp_bytes / total_bytes) * 100, 1) if total_bytes > 0 else 0.0

        if savings_pct >= 35.0:
            rec = (
                f"Good Cold Archive candidate (est. save ~{savings_pct}% via LZMA) "
                "after sorting out unneeded files"
            )
        else:
            rec = (
                f"Mostly photos/media/Office (low lossless savings ~{savings_pct}%); "
                "best to sort and delete unneeded files or move to Cloud/SSD"
            )

        raw_records.append({
            "name": os.path.basename(folder_path),
            "path": folder_path,
            "depth": depth,
            "file_count": file_count,
            "size_bytes": total_bytes,
            "size": format_size(total_bytes),
            "days_old": days_old,
            "last_modified": latest_dt.strftime("%Y-%m-%d"),
            "est_compressed_bytes": est_comp_bytes,
            "est_compressed": format_size(est_comp_bytes),
            "est_savings_bytes": est_save_bytes,
            "est_savings": format_size(est_save_bytes),
            "est_savings_pct": savings_pct,
            "media_pct": media_pct,
            "recommendation": rec,
            "locked": is_path_locked(folder_path),
        })

    # Deduplicate overlapping parent/child folders by preferring depth 1 when already matched
    depth1_paths = [r["path"] for r in raw_records if r["depth"] == 1]
    filtered = []
    for r in raw_records:
        if r["depth"] == 2 and any(is_subpath(r["path"], p1) for p1 in depth1_paths):
            continue
        filtered.append(r)

    filtered.sort(key=lambda x: x["size_bytes"], reverse=True)
    return filtered[:max_items]


def scan_old_files(roots=None, older_than_days=90, min_size_mb=20, max_items=30):
    """
    Scan personal user directories for old large files and inactive old folders
    based on mtime and size, with weighted LZMA compression estimates.
    """
    if roots is None:
        user_profile = os.environ.get("USERPROFILE", os.path.expanduser("~"))
        candidates = [
            os.path.join(user_profile, "Documents"),
            os.path.join(user_profile, "Downloads"),
            os.path.join(user_profile, "Videos"),
            os.path.join(user_profile, "Pictures"),
            os.path.join(user_profile, "Desktop"),
        ]
        roots = [p for p in candidates if os.path.isdir(p)]
    else:
        roots = [os.path.abspath(p) for p in roots if p and os.path.isdir(p)]

    now = datetime.now(timezone.utc)
    min_bytes = max(1, min_size_mb) * 1024 * 1024

    compressible = []
    already_compressed = []

    for root_dir in roots:
        if is_junction_or_symlink(root_dir):
            continue
        try:
            for cur_root, dirs, files in os.walk(root_dir):
                dirs[:] = [
                    d for d in dirs
                    if d.lower() not in SKIP_DIRS
                    and not is_junction_or_symlink(os.path.join(cur_root, d))
                ]
                for fname in files:
                    fpath = os.path.join(cur_root, fname)
                    if is_junction_or_symlink(fpath):
                        continue
                    try:
                        st = os.lstat(fpath)
                        sz = st.st_size
                        if sz < min_bytes:
                            continue
                        mtime = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc)
                        days_old = (now - mtime).days
                        if days_old < older_than_days:
                            continue

                        level, ratio, note = classify_compressibility(fpath)
                        est_comp = int(sz * ratio)
                        est_save = max(0, sz - est_comp)
                        rec = {
                            "name": fname,
                            "path": fpath,
                            "size_bytes": sz,
                            "size": format_size(sz),
                            "days_old": days_old,
                            "last_modified": mtime.strftime("%Y-%m-%d"),
                            "compressibility": level,
                            "est_compressed_bytes": est_comp,
                            "est_compressed": format_size(est_comp),
                            "est_savings_bytes": est_save,
                            "est_savings": format_size(est_save),
                            "note": note,
                            "locked": is_path_locked(fpath),
                        }
                        if level == "low":
                            already_compressed.append(rec)
                        else:
                            compressible.append(rec)
                    except OSError:
                        continue
        except (PermissionError, OSError):
            continue

    compressible.sort(key=lambda x: x["size_bytes"], reverse=True)
    already_compressed.sort(key=lambda x: x["size_bytes"], reverse=True)

    comp_top = compressible[:max_items]
    low_top = already_compressed[:max_items]

    old_folders = scan_old_folders(
        roots=roots,
        older_than_days=older_than_days,
        min_folder_mb=min_size_mb,
        max_items=min(15, max_items),
    )

    comp_bytes = sum(x["size_bytes"] for x in compressible)
    comp_est_bytes = sum(x["est_compressed_bytes"] for x in compressible)
    comp_save_bytes = sum(x["est_savings_bytes"] for x in compressible)
    low_bytes = sum(x["size_bytes"] for x in already_compressed)
    total_bytes = comp_bytes + low_bytes

    return {
        "roots": roots,
        "older_than_days": older_than_days,
        "min_size_mb": min_size_mb,
        "total_count": len(compressible) + len(already_compressed),
        "total_bytes": total_bytes,
        "total_size": format_size(total_bytes),
        "compressible_count": len(compressible),
        "compressible_bytes": comp_bytes,
        "compressible_size": format_size(comp_bytes),
        "compressible_est_compressed_bytes": comp_est_bytes,
        "compressible_est_compressed": format_size(comp_est_bytes),
        "compressible_est_savings_bytes": comp_save_bytes,
        "compressible_est_savings": format_size(comp_save_bytes),
        "already_compressed_count": len(already_compressed),
        "already_compressed_bytes": low_bytes,
        "already_compressed_size": format_size(low_bytes),
        "compressible_files": comp_top,
        "already_compressed_files": low_top,
        "old_folders_count": len(old_folders),
        "old_folders": old_folders,
    }


def _verify_tar_xz(archive_path):
    """Stream-verify every member inside a .tar.xz archive to confirm LZMA integrity."""
    try:
        with tarfile.open(archive_path, "r:xz") as tf:
            for member in tf.getmembers():
                if member.isfile():
                    f = tf.extractfile(member)
                    if f is None:
                        return False, f"Missing readable stream for {member.name}"
                    while f.read(1024 * 1024):
                        pass
        return True, ""
    except Exception as e:
        return False, str(e)


def _unique_archive_path(dest_dir, archive_name):
    """Return a non-colliding .tar.xz path inside dest_dir."""
    if not archive_name:
        today_str = datetime.now().strftime("%Y%m%d")
        archive_name = f"{today_str}-cold-backup.tar.xz"
    if not archive_name.lower().endswith(".tar.xz"):
        archive_name += ".tar.xz"

    candidate = os.path.join(dest_dir, archive_name)
    if not os.path.exists(candidate):
        return candidate

    stem = archive_name[:-7]
    idx = 2
    while True:
        alt = os.path.join(dest_dir, f"{stem}-{idx}.tar.xz")
        if not os.path.exists(alt):
            return alt
        idx += 1


def create_cold_archive(
    paths,
    dest_dir=None,
    archive_name=None,
    remove_originals=False,
    dry_run=False,
    permanent=False,
):
    """
    Bundle selected old files/folders into a single structured LZMA (.tar.xz) archive
    organized by bucket (Documents/, Pictures/, etc.) with an embedded manifest.txt
    and full decompression verification.
    Never removes originals matched by locklist, and defaults to Recycle Bin.
    """
    if not paths:
        return {"status": "error", "message": "At least one source file or folder path is required."}

    if dest_dir is None:
        user_profile = os.environ.get("USERPROFILE", os.path.expanduser("~"))
        dest_dir = os.path.join(user_profile, "Documents", "_COLD_BACKUPS")

    resolved_items = []
    total_bytes = 0
    est_compressed_bytes = 0
    locked_skipped = []
    used_arc_names = set()

    for p in paths:
        if not p or not os.path.exists(p):
            return {"status": "error", "message": f"Source path does not exist: {p}"}
        if is_protected_system_path(p):
            return {"status": "error", "message": f"Blocked protected system path: {p}"}
        if is_junction_or_symlink(p):
            return {"status": "error", "message": f"Blocked junction or symlink path: {p}"}

        abs_p = os.path.abspath(os.path.normpath(p))
        sz, est_comp = _compute_weighted_estimate(abs_p)
        locked = is_path_locked(abs_p)
        if remove_originals and locked:
            locked_skipped.append(abs_p)

        bucket = _categorize_bucket(abs_p)
        base_name = os.path.basename(abs_p)
        arc_name = f"{bucket}/{base_name}"
        if arc_name.lower() in used_arc_names:
            suffix = 2
            while f"{bucket}/{base_name}_{suffix}".lower() in used_arc_names:
                suffix += 1
            arc_name = f"{bucket}/{base_name}_{suffix}"
        used_arc_names.add(arc_name.lower())

        total_bytes += sz
        est_compressed_bytes += est_comp
        resolved_items.append({
            "path": abs_p,
            "name": base_name,
            "arc_name": arc_name,
            "size_bytes": sz,
            "locked": locked,
        })

    est_savings_bytes = max(0, total_bytes - est_compressed_bytes)
    target_archive = _unique_archive_path(dest_dir, archive_name)

    if dry_run:
        return {
            "status": "dry_run",
            "archive_path": target_archive,
            "item_count": len(resolved_items),
            "original_bytes": total_bytes,
            "original_size": format_size(total_bytes),
            "est_compressed_bytes": est_compressed_bytes,
            "est_compressed_size": format_size(est_compressed_bytes),
            "est_savings_bytes": est_savings_bytes,
            "est_savings": format_size(est_savings_bytes),
            "locked_skipped": locked_skipped,
            "message": (
                f"[DRY-RUN] Would compress {len(resolved_items)} item(s) ({format_size(total_bytes)}) "
                f"into {target_archive} -> Est. {format_size(est_compressed_bytes)} (Save ~{format_size(est_savings_bytes)})"
            ),
        }

    os.makedirs(dest_dir, exist_ok=True)
    manifest_lines = [
        "clean-axi Cold Archive Manifest",
        f"Created UTC: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"Items: {len(resolved_items)}",
        "",
    ]

    try:
        with tarfile.open(target_archive, "w:xz", preset=6) as tf:
            for idx, item in enumerate(resolved_items, 1):
                tf.add(item["path"], arcname=item["arc_name"], recursive=True)
                manifest_lines.append(
                    f"[{idx}] {item['path']}  ({format_size(item['size_bytes'])})  ->  {item['arc_name']}"
                )

            manifest_bytes = ("\n".join(manifest_lines) + "\n").encode("utf-8")
            ti = tarfile.TarInfo(name="manifest.txt")
            ti.size = len(manifest_bytes)
            tf.addfile(ti, io.BytesIO(manifest_bytes))
    except Exception as e:
        return {"status": "error", "message": f"Failed to create cold archive: {e}"}

    ok_verify, verify_err = _verify_tar_xz(target_archive)
    if not ok_verify:
        return {
            "status": "error",
            "archive_path": target_archive,
            "message": f"Archive verification failed ({verify_err}). Originals kept untouched.",
        }

    archive_bytes = os.path.getsize(target_archive)
    saved_bytes = max(0, total_bytes - archive_bytes)
    savings_pct = round((saved_bytes / total_bytes) * 100, 1) if total_bytes > 0 else 0.0

    removed_count = 0
    locked_kept = []
    if remove_originals:
        for item in resolved_items:
            if item["locked"]:
                locked_kept.append(item["path"])
                continue
            if permanent:
                if os.path.isdir(item["path"]):
                    ok_del, _ = delete_directory_tree(item["path"])
                else:
                    try:
                        os.remove(item["path"])
                        ok_del = True
                    except OSError:
                        ok_del = False
            else:
                ok_del, _ = move_to_recycle_bin(item["path"])
            if ok_del:
                removed_count += 1

    return {
        "status": "success",
        "archive_path": target_archive,
        "item_count": len(resolved_items),
        "original_bytes": total_bytes,
        "original_size": format_size(total_bytes),
        "archive_bytes": archive_bytes,
        "archive_size": format_size(archive_bytes),
        "saved_bytes": saved_bytes,
        "saved_size": format_size(saved_bytes),
        "savings_percent": savings_pct,
        "removed_count": removed_count,
        "locked_kept": locked_kept,
    }
