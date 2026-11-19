import os
import shutil

def format_size(size_bytes):
    """Convert bytes to human-readable format."""
    if size_bytes is None or size_bytes < 0:
        return "0 B"
    size = float(size_bytes)
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size < 1024.0:
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} PB"

def get_dir_size(path):
    """
    Calculate the total size and file count of a directory.
    Returns (total_bytes, file_count).
    Gracefully ignores inaccessible files.
    """
    if not os.path.exists(path):
        return 0, 0
    if os.path.isfile(path):
        try:
            return os.path.getsize(path), 1
        except OSError:
            return 0, 0

    total_bytes = 0
    file_count = 0
    try:
        with os.scandir(path) as it:
            for entry in it:
                try:
                    if entry.is_file(follow_symlinks=False):
                        total_bytes += entry.stat(follow_symlinks=False).st_size
                        file_count += 1
                    elif entry.is_dir(follow_symlinks=False):
                        sub_bytes, sub_count = get_dir_size(entry.path)
                        total_bytes += sub_bytes
                        file_count += sub_count
                except (PermissionError, OSError):
                    continue
    except (PermissionError, OSError):
        pass

    return total_bytes, file_count

def get_directory_size(path):
    """Convenience helper returning just total_bytes."""
    return get_dir_size(path)[0]

def get_disk_usage(path="C:\\"):
    """Get total, used, and free disk space for a given drive path."""
    try:
        total, used, free = shutil.disk_usage(path)
        return {
            "drive": path[:2].upper(),
            "total_bytes": total,
            "used_bytes": used,
            "free_bytes": free,
            "total": format_size(total),
            "used": format_size(used),
            "free": format_size(free),
            "used_percent": round((used / total) * 100, 1) if total > 0 else 0
        }
    except Exception:
        return {
            "drive": path[:2].upper(),
            "total_bytes": 0, "used_bytes": 0, "free_bytes": 0,
            "total": "0 B", "used": "0 B", "free": "0 B", "used_percent": 0
        }
