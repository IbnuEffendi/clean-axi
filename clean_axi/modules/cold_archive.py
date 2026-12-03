from datetime import datetime, timezone
import io
import os
import tarfile

from clean_axi.core.config import is_path_locked
from clean_axi.core.safety import (
    delete_directory_tree,
    is_junction_or_symlink,
    is_protected_system_path,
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


def scan_old_files(roots=None, older_than_days=90, min_size_mb=20, max_items=30):
    """
    Scan personal user directories for old large files based on mtime and size.
    Splits files into compressible vs already-compressed with estimated savings.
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
    skip_dirs = {"_cold_backups", "_archives", ".git", "node_modules", ".venv", "venv", "target"}

    compressible = []
    already_compressed = []

    for root_dir in roots:
        if is_junction_or_symlink(root_dir):
            continue
        try:
            for cur_root, dirs, files in os.walk(root_dir):
                dirs[:] = [
                    d for d in dirs
                    if d.lower() not in skip_dirs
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
    }


def _verify_tar_xz(archive_path):
    """Stream-verify every member inside an .tar.xz archive to confirm LZMA integrity."""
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
    Bundle selected old files/folders into a single LZMA (.tar.xz) archive with
    an embedded manifest.txt and full decompression verification.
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

    for p in paths:
        if not p or not os.path.exists(p):
            return {"status": "error", "message": f"Source path does not exist: {p}"}
        if is_protected_system_path(p):
            return {"status": "error", "message": f"Blocked protected system path: {p}"}
        if is_junction_or_symlink(p):
            return {"status": "error", "message": f"Blocked junction or symlink path: {p}"}

        abs_p = os.path.abspath(os.path.normpath(p))
        sz, _ = get_dir_size(abs_p) if os.path.isdir(abs_p) else (os.path.getsize(abs_p), 1)
        _, ratio, _ = classify_compressibility(abs_p)
        est_comp = int(sz * ratio)
        locked = is_path_locked(abs_p)
        if remove_originals and locked:
            locked_skipped.append(abs_p)

        total_bytes += sz
        est_compressed_bytes += est_comp
        resolved_items.append({
            "path": abs_p,
            "name": os.path.basename(abs_p),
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
        f"clean-axi Cold Archive Manifest",
        f"Created UTC: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"Items: {len(resolved_items)}",
        "",
    ]

    try:
        with tarfile.open(target_archive, "w:xz", preset=6) as tf:
            for idx, item in enumerate(resolved_items, 1):
                arc_name = f"files/{idx}_{item['name']}"
                tf.add(item["path"], arcname=arc_name, recursive=True)
                manifest_lines.append(
                    f"[{idx}] {item['path']}  ({format_size(item['size_bytes'])})  ->  {arc_name}"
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
