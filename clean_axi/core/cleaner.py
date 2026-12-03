import os
from clean_axi.core.config import is_path_locked
from clean_axi.core.safety import (
    delete_directory_tree,
    is_junction_or_symlink,
    is_protected_system_path,
    move_to_recycle_bin,
)
from clean_axi.core.utils import format_size, get_dir_size, get_disk_usage


def _delete_entry(path, permanent=False):
    """Delete a file or folder via Recycle Bin (default) or permanently."""
    if not permanent:
        return move_to_recycle_bin(path)

    if os.path.isfile(path):
        try:
            os.remove(path)
            return True, ""
        except OSError as e:
            return False, str(e)

    ok, errs = delete_directory_tree(path)
    return ok, "; ".join(errs[:3]) if errs else ""


def clean_target_item(item, dry_run=False, verbose=False, permanent=False, custom_excludes=None):
    """
    Clean a single target directory or file with defense-in-depth safety checks.
    Defaults to Recycle Bin deletion unless permanent=True.
    """
    path = item["path"]
    expected_bytes = item.get("size_bytes", 0)

    if is_protected_system_path(path):
        return {
            "id": item["id"],
            "name": item["name"],
            "path": path,
            "expected_bytes": expected_bytes,
            "deleted_bytes": 0,
            "status": "blocked",
            "message": f"Blocked protected system path: {path}",
        }

    if is_junction_or_symlink(path):
        return {
            "id": item["id"],
            "name": item["name"],
            "path": path,
            "expected_bytes": expected_bytes,
            "deleted_bytes": 0,
            "status": "blocked",
            "message": f"Blocked junction or symlink: {path}",
        }

    if is_path_locked(path, custom_excludes=custom_excludes) or is_path_locked(
        item.get("name", ""), custom_excludes=custom_excludes
    ):
        return {
            "id": item["id"],
            "name": item["name"],
            "path": path,
            "expected_bytes": expected_bytes,
            "deleted_bytes": 0,
            "status": "locked",
            "message": f"Protected by locklist: {path}",
        }

    if not os.path.exists(path):
        return {
            "id": item["id"],
            "name": item["name"],
            "path": path,
            "expected_bytes": expected_bytes,
            "deleted_bytes": 0,
            "status": "skipped",
            "message": "Path does not exist",
        }

    mode_label = "PERMANENT DELETE" if permanent else "RECYCLE BIN"
    if dry_run:
        return {
            "id": item["id"],
            "name": item["name"],
            "path": path,
            "expected_bytes": expected_bytes,
            "deleted_bytes": expected_bytes,
            "status": "dry_run",
            "message": f"[DRY-RUN | {mode_label}] Would clean {format_size(expected_bytes)}",
        }

    initial_bytes, _ = get_dir_size(path)
    errors = []
    skipped_locked = 0

    if os.path.isfile(path):
        ok, err = _delete_entry(path, permanent=permanent)
        if not ok and err:
            errors.append(err)
    else:
        try:
            with os.scandir(path) as it:
                for entry in it:
                    entry_path = entry.path
                    if is_junction_or_symlink(entry_path) or is_protected_system_path(entry_path):
                        skipped_locked += 1
                        continue
                    if is_path_locked(entry_path, custom_excludes=custom_excludes):
                        skipped_locked += 1
                        continue

                    entry_sz, _ = get_dir_size(entry_path)
                    ok, err = _delete_entry(entry_path, permanent=permanent)
                    if ok:
                        if verbose:
                            print(f"  [OK] Cleaned ({mode_label}): {os.path.basename(entry_path)} ({format_size(entry_sz)})")
                    else:
                        if verbose:
                            print(f"  [SKIP] In use/error: {os.path.basename(entry_path)} ({err})")
                        if err:
                            errors.append(err)
        except Exception as e:
            errors.append(str(e))

    final_bytes, _ = get_dir_size(path)
    actual_freed = max(0, initial_bytes - final_bytes)

    if errors or skipped_locked:
        if actual_freed == 0 and final_bytes > 0 and errors:
            status = "error"
            msg = f"Failed to clean ({len(errors)} errors: {errors[0]})"
        else:
            status = "partial"
            parts = []
            if errors:
                parts.append(f"{len(errors)} in use/failed")
            if skipped_locked:
                parts.append(f"{skipped_locked} locked/junction skipped")
            msg = f"Cleaned {format_size(actual_freed)} ({', '.join(parts)})"
    else:
        status = "success"
        msg = f"Successfully cleaned {format_size(actual_freed)} ({mode_label})"

    return {
        "id": item["id"],
        "name": item["name"],
        "path": path,
        "expected_bytes": expected_bytes,
        "deleted_bytes": actual_freed,
        "status": status,
        "message": msg,
    }


def execute_cleaning(items_to_clean, dry_run=False, verbose=False, permanent=False, custom_excludes=None):
    """
    Execute cleaning across multiple items with transparent pre/post disk reporting.
    """
    disk_before = get_disk_usage("C:\\")
    results = []
    total_freed_bytes = 0
    mode_tag = "PERMANENT DELETE" if permanent else "RECYCLE BIN"

    if dry_run:
        header = f"[DRY-RUN SIMULATION | {mode_tag}]"
    else:
        header = f"[CLEANING IN PROGRESS | {mode_tag}]"

    print(f"\n{header}")
    print(f"Disk C: Free Before = {disk_before['free']} (Total: {disk_before['total']})\n")

    for idx, item in enumerate(items_to_clean, 1):
        print(f"[{idx}/{len(items_to_clean)}] {item['name']} ({item['size']})...")
        res = clean_target_item(
            item,
            dry_run=dry_run,
            verbose=verbose,
            permanent=permanent,
            custom_excludes=custom_excludes,
        )
        results.append(res)
        total_freed_bytes += res["deleted_bytes"]
        print(f"  -> Status: {res['status'].upper()} | {res['message']}")

    disk_after = get_disk_usage("C:\\") if not dry_run else disk_before

    summary = {
        "dry_run": dry_run,
        "permanent": permanent,
        "disk_before": disk_before,
        "disk_after": disk_after,
        "total_freed_bytes": total_freed_bytes,
        "total_freed": format_size(total_freed_bytes),
        "items": results,
    }

    print(f"\n{'=' * 55}")
    if dry_run:
        print(f"SIMULATION FINISHED ({mode_tag}): Total Reclaimable = {format_size(total_freed_bytes)}")
    else:
        print(f"CLEANING COMPLETE ({mode_tag}): Processed {format_size(total_freed_bytes)}!")
        print(f"Disk C: Free Space was {disk_before['free']} -> NOW: {disk_after['free']}")
    print(f"{'=' * 55}\n")

    return summary
