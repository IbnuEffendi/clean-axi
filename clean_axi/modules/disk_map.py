from concurrent.futures import ThreadPoolExecutor
import os
import time

from clean_axi.core.config import is_path_locked
from clean_axi.core.safety import is_junction_or_symlink, is_protected_system_path
from clean_axi.core.utils import format_size, get_available_drives, get_file_size_on_disk


def classify_path(path, is_dir=True):
    """
    Classify a directory or file path into a storage category and recommended action
    without relying on external disk analyzer exports.
    Returns (category, recommended_action).
    """
    norm = os.path.abspath(os.path.normpath(path)).lower()
    name = os.path.basename(norm)
    ext = os.path.splitext(name)[1] if not is_dir else ""

    if is_protected_system_path(norm) or "\\windows\\" in norm or norm.endswith("\\windows"):
        return "system_protected", "protected_os_tool"

    if ext in {".vhdx", ".vmdk", ".vdi", ".qcow2"} or any(
        k in norm for k in ("\\docker\\", "\\wsl\\", "\\hyper-v\\")
    ):
        return "vm_container", "compact_vhdx"

    if any(
        k in norm
        for k in (
            "\\huggingface",
            "\\.ollama",
            "\\models",
            "\\stable-diffusion",
            "\\comfyui",
        )
    ) or ext in {".gguf", ".safetensors", ".ckpt", ".onnx"}:
        return "ai_models", "move_or_relocate"

    if any(
        k in norm
        for k in (
            "\\android\\sdk",
            "\\flutter",
            "\\rustup",
            "\\.cargo",
            "\\.gradle",
            "\\ms-playwright",
        )
    ):
        return "dev_sdk", "compress_lzx"

    if name in {"node_modules", "target", ".venv", "venv", "build", "dist", "__pycache__", ".next"}:
        return "dev_artifacts", "confirm_delete"

    if any(
        k in norm
        for k in (
            "\\temp",
            "\\cache",
            "\\code cache",
            "\\gpucache",
            "\\shadercache",
            "\\crashdumps",
            "\\logs",
            "\\npm-cache",
            "\\pip\\cache",
        )
    ):
        return "cache", "clean_recycle"

    if any(
        k in norm
        for k in (
            "\\steamapps",
            "\\epic games",
            "\\riot games",
            "\\ubisoft",
            "\\xboxgames",
            "\\battlenet",
        )
    ):
        return "games", "uninstall_or_move"

    if any(
        k in norm
        for k in ("\\downloads", "\\videos", "\\pictures", "\\music")
    ) or ext in {".mp4", ".mkv", ".mov", ".avi", ".iso", ".zip", ".rar", ".7z", ".exe", ".msi"}:
        return "media_downloads", "move_or_relocate"

    if "\\appdata\\" in norm or "\\programdata\\" in norm:
        return "app_data", "inspect_ask_user"

    if ext == ".sql":
        return "dev_artifacts", "move_or_relocate"

    return "unknown_large", "inspect_ask_user"


def _scan_subtree(dir_path, current_depth, max_depth, min_file_bytes, use_size_on_disk):
    """
    Recursively compute dir_path size while recording subdirectories up to max_depth
    and individual files >= min_file_bytes. Skips junctions and symlinks.
    Returns (total_bytes, file_count, dir_records, file_records, scanned_dirs_count).
    """
    if is_junction_or_symlink(dir_path):
        return 0, 0, [], [], 0

    total_bytes = 0
    file_count = 0
    dir_records = []
    file_records = []
    scanned_dirs = 1

    try:
        with os.scandir(dir_path) as it:
            for entry in it:
                try:
                    if is_junction_or_symlink(entry.path):
                        continue
                    if entry.is_file(follow_symlinks=False):
                        if use_size_on_disk:
                            sz = get_file_size_on_disk(entry.path)
                        else:
                            sz = entry.stat(follow_symlinks=False).st_size
                        total_bytes += sz
                        file_count += 1
                        if sz >= min_file_bytes:
                            cat, action = classify_path(entry.path, is_dir=False)
                            file_records.append({
                                "path": entry.path,
                                "name": entry.name,
                                "size_bytes": sz,
                                "size": format_size(sz),
                                "category": cat,
                                "recommended_action": action,
                                "locked": is_path_locked(entry.path),
                            })
                    elif entry.is_dir(follow_symlinks=False):
                        sub_bytes, sub_files, sub_dirs, sub_large_files, sub_scanned = _scan_subtree(
                            entry.path,
                            current_depth + 1,
                            max_depth,
                            min_file_bytes,
                            use_size_on_disk,
                        )
                        total_bytes += sub_bytes
                        file_count += sub_files
                        dir_records.extend(sub_dirs)
                        file_records.extend(sub_large_files)
                        scanned_dirs += sub_scanned
                except (PermissionError, OSError):
                    continue
    except (PermissionError, OSError):
        pass

    if current_depth <= max_depth and total_bytes > 0:
        cat, action = classify_path(dir_path, is_dir=True)
        dir_records.append({
            "path": dir_path,
            "name": os.path.basename(dir_path) or dir_path,
            "depth": current_depth,
            "size_bytes": total_bytes,
            "size": format_size(total_bytes),
            "file_count": file_count,
            "category": cat,
            "recommended_action": action,
            "locked": is_path_locked(dir_path),
        })

    return total_bytes, file_count, dir_records, file_records, scanned_dirs


def _resolve_preset_roots(preset):
    """Resolve root directories for user, system, or all presets."""
    user_profile = os.environ.get("USERPROFILE", os.path.expanduser("~"))
    if preset == "system":
        candidates = [
            user_profile,
            os.environ.get("ProgramFiles", "C:\\Program Files"),
            os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)"),
            os.environ.get("ProgramData", "C:\\ProgramData"),
        ]
        seen = set()
        roots = []
        for p in candidates:
            if p and os.path.exists(p):
                norm = os.path.abspath(p).lower()
                if norm not in seen:
                    seen.add(norm)
                    roots.append(p)
        return roots
    if preset == "all":
        drives = [d["root"] for d in get_available_drives()]
        return drives if drives else ["C:\\"]
    return [user_profile] if os.path.exists(user_profile) else [os.getcwd()]


def map_disk_usage(
    root_paths=None,
    max_depth=3,
    top_dirs=20,
    top_files=15,
    min_size_mb=50,
    preset="user",
    use_size_on_disk=False,
):
    """
    Built-in multi-threaded disk space mapper.
    Produces top directories (up to max_depth) and top large files (>= min_size_mb)
    with category tags, locklist status, and recommended actions.
    """
    start_ts = time.perf_counter()
    if root_paths:
        roots = [os.path.abspath(p) for p in root_paths if p and os.path.exists(p)]
    else:
        roots = _resolve_preset_roots(preset)

    min_file_bytes = max(1, min_size_mb) * 1024 * 1024
    all_dir_records = []
    all_file_records = []
    total_scanned_dirs = 0

    for root in roots:
        if is_junction_or_symlink(root):
            continue

        root_total = 0
        root_files = 0
        child_dirs = []

        try:
            with os.scandir(root) as it:
                for entry in it:
                    try:
                        if is_junction_or_symlink(entry.path):
                            continue
                        if entry.is_file(follow_symlinks=False):
                            sz = (
                                get_file_size_on_disk(entry.path)
                                if use_size_on_disk
                                else entry.stat(follow_symlinks=False).st_size
                            )
                            root_total += sz
                            root_files += 1
                            if sz >= min_file_bytes:
                                cat, action = classify_path(entry.path, is_dir=False)
                                all_file_records.append({
                                    "path": entry.path,
                                    "name": entry.name,
                                    "size_bytes": sz,
                                    "size": format_size(sz),
                                    "category": cat,
                                    "recommended_action": action,
                                    "locked": is_path_locked(entry.path),
                                })
                        elif entry.is_dir(follow_symlinks=False):
                            child_dirs.append(entry.path)
                    except (PermissionError, OSError):
                        continue
        except (PermissionError, OSError):
            continue

        total_scanned_dirs += 1

        if child_dirs:
            workers = min(8, len(child_dirs))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [
                    pool.submit(
                        _scan_subtree,
                        c_dir,
                        1,
                        max_depth,
                        min_file_bytes,
                        use_size_on_disk,
                    )
                    for c_dir in child_dirs
                ]
                for fut in futures:
                    sub_b, sub_f, sub_dirs, sub_files, sub_sc = fut.result()
                    root_total += sub_b
                    root_files += sub_f
                    all_dir_records.extend(sub_dirs)
                    all_file_records.extend(sub_files)
                    total_scanned_dirs += sub_sc

        cat, action = classify_path(root, is_dir=True)
        all_dir_records.append({
            "path": root,
            "name": os.path.basename(root) or root,
            "depth": 0,
            "size_bytes": root_total,
            "size": format_size(root_total),
            "file_count": root_files,
            "category": cat,
            "recommended_action": action,
            "locked": is_path_locked(root),
        })

    # Filter directories >= min_file_bytes (always keep depth <= 1 so overview is informative)
    filtered_dirs = [
        d for d in all_dir_records
        if d["size_bytes"] >= min_file_bytes or d["depth"] <= 1
    ]
    filtered_dirs.sort(key=lambda x: x["size_bytes"], reverse=True)
    all_file_records.sort(key=lambda x: x["size_bytes"], reverse=True)

    elapsed = round(time.perf_counter() - start_ts, 2)

    return {
        "roots": roots,
        "preset": preset,
        "max_depth": max_depth,
        "min_size_mb": min_size_mb,
        "size_on_disk": use_size_on_disk,
        "scanned_dirs": total_scanned_dirs,
        "elapsed_seconds": elapsed,
        "top_dirs": filtered_dirs[:top_dirs],
        "top_files": all_file_records[:top_files],
    }
