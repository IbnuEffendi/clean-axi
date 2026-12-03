import ctypes
from ctypes import wintypes
import os
import shutil
import string
from clean_axi.core.safety import is_junction_or_symlink


INVALID_FILE_SIZE = 0xFFFFFFFF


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


def get_file_size_on_disk(path):
    """
    Return the actual compressed/allocated size on disk on Windows NTFS using
    GetCompressedFileSizeW, falling back to logical os.path.getsize on failure.
    """
    if os.name == "nt":
        try:
            high = wintypes.DWORD(0)
            low = ctypes.windll.kernel32.GetCompressedFileSizeW(
                ctypes.c_wchar_p(path),
                ctypes.byref(high),
            )
            if low == INVALID_FILE_SIZE:
                err = ctypes.windll.kernel32.GetLastError()
                if err != 0:
                    return os.path.getsize(path)
            return (high.value << 32) | low
        except OSError:
            pass
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def get_dir_size(path, use_size_on_disk=False):
    """
    Calculate total size and file count of a directory or file.
    Skips junctions and symlinks to prevent double-counting or loops.
    Returns (total_bytes, file_count).
    """
    if not path or not os.path.exists(path):
        return 0, 0
    if is_junction_or_symlink(path):
        return 0, 0
    if os.path.isfile(path):
        try:
            sz = get_file_size_on_disk(path) if use_size_on_disk else os.path.getsize(path)
            return sz, 1
        except OSError:
            return 0, 0

    total_bytes = 0
    file_count = 0
    try:
        with os.scandir(path) as it:
            for entry in it:
                try:
                    if is_junction_or_symlink(entry.path):
                        continue
                    if entry.is_file(follow_symlinks=False):
                        if use_size_on_disk:
                            total_bytes += get_file_size_on_disk(entry.path)
                        else:
                            total_bytes += entry.stat(follow_symlinks=False).st_size
                        file_count += 1
                    elif entry.is_dir(follow_symlinks=False):
                        sub_bytes, sub_count = get_dir_size(
                            entry.path,
                            use_size_on_disk=use_size_on_disk,
                        )
                        total_bytes += sub_bytes
                        file_count += sub_count
                except (PermissionError, OSError):
                    continue
    except (PermissionError, OSError):
        pass

    return total_bytes, file_count


def get_directory_size(path, use_size_on_disk=False):
    """Convenience helper returning just total_bytes."""
    return get_dir_size(path, use_size_on_disk=use_size_on_disk)[0]


def get_disk_usage(path="C:\\"):
    """Get total, used, and free disk space for a given drive path."""
    try:
        total, used, free = shutil.disk_usage(path)
        return {
            "drive": path[:2].upper(),
            "root": path,
            "total_bytes": total,
            "used_bytes": used,
            "free_bytes": free,
            "total": format_size(total),
            "used": format_size(used),
            "free": format_size(free),
            "used_percent": round((used / total) * 100, 1) if total > 0 else 0,
        }
    except Exception:
        return {
            "drive": path[:2].upper(),
            "root": path,
            "total_bytes": 0,
            "used_bytes": 0,
            "free_bytes": 0,
            "total": "0 B",
            "used": "0 B",
            "free": "0 B",
            "used_percent": 0,
        }


def get_available_drives():
    """Return disk usage records for all mounted local drive letters."""
    if os.name != "nt":
        return [get_disk_usage("/")]

    drives = []
    for letter in string.ascii_uppercase:
        root = f"{letter}:\\"
        if os.path.exists(root):
            usage = get_disk_usage(root)
            if usage["total_bytes"] > 0:
                drives.append(usage)
    return drives
