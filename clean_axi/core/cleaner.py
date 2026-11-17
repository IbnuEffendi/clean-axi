import os
import shutil
from clean_axi.core.utils import get_disk_usage, get_dir_size, format_size

def clean_target_item(item, dry_run=False, verbose=False):
    """
    Cleans a single target directory or file with full transparency.
    Returns {
        'id': item['id'],
        'name': item['name'],
        'path': item['path'],
        'expected_bytes': item['size_bytes'],
        'deleted_bytes': ...,
        'status': 'success' | 'partial' | 'skipped' | 'dry_run',
        'message': ...
    }
    """
    path = item["path"]
    expected_bytes = item.get("size_bytes", 0)

    if not os.path.exists(path):
        return {
            "id": item["id"],
            "name": item["name"],
            "path": path,
            "expected_bytes": expected_bytes,
            "deleted_bytes": 0,
            "status": "skipped",
            "message": "Path does not exist"
        }

    if dry_run:
        return {
            "id": item["id"],
            "name": item["name"],
            "path": path,
            "expected_bytes": expected_bytes,
            "deleted_bytes": expected_bytes,
            "status": "dry_run",
            "message": f"[DRY-RUN] Would delete {format_size(expected_bytes)}"
        }

    # Real clean execution
    initial_bytes, _ = get_dir_size(path)
    deleted_bytes = 0
    errors = []

    if os.path.isfile(path):
        try:
            os.remove(path)
            deleted_bytes = initial_bytes
        except Exception as e:
            errors.append(str(e))
    else:
        # Directory wipe: For Temp and caches, we wipe the contents to preserve root permissions
        try:
            with os.scandir(path) as it:
                for entry in it:
                    entry_path = entry.path
                    try:
                        entry_sz, _ = get_dir_size(entry_path)
                        if entry.is_dir(follow_symlinks=False):
                            shutil.rmtree(entry_path, ignore_errors=True)
                        else:
                            os.remove(entry_path)
                        deleted_bytes += entry_sz
                        if verbose:
                            print(f"  [OK] Deleted: {os.path.basename(entry_path)} ({format_size(entry_sz)})")
                    except Exception as e:
                        if verbose:
                            print(f"  [SKIP] In use/locked: {os.path.basename(entry_path)}")
                        errors.append(str(e))
        except Exception as e:
            errors.append(str(e))

    final_bytes, _ = get_dir_size(path)
    actual_freed = max(0, initial_bytes - final_bytes)

    if errors and final_bytes > 0:
        status = "partial"
        msg = f"Freed {format_size(actual_freed)} ({len(errors)} items skipped/in use)"
    else:
        status = "success"
        msg = f"Successfully freed {format_size(actual_freed)}"

    return {
        "id": item["id"],
        "name": item["name"],
        "path": path,
        "expected_bytes": expected_bytes,
        "deleted_bytes": actual_freed,
        "status": status,
        "message": msg
    }

def execute_cleaning(items_to_clean, dry_run=False, verbose=False):
    """
    Executes cleaning across multiple items with transparent pre/post disk reporting.
    """
    disk_before = get_disk_usage("C:\\")

    results = []
    total_freed_bytes = 0

    print(f"\n{'[DRY-RUN SIMULATION]' if dry_run else '[CLEANING IN PROGRESS]'}")
    print(f"Disk C: Free Before = {disk_before['free']} (Total: {disk_before['total']})\n")

    for idx, item in enumerate(items_to_clean, 1):
        print(f"[{idx}/{len(items_to_clean)}] {item['name']} ({item['size']})...")
        res = clean_target_item(item, dry_run=dry_run, verbose=verbose)
        results.append(res)
        total_freed_bytes += res["deleted_bytes"]
        print(f"  -> Status: {res['status'].upper()} | {res['message']}")

    disk_after = get_disk_usage("C:\\") if not dry_run else disk_before

    summary = {
        "dry_run": dry_run,
        "disk_before": disk_before,
        "disk_after": disk_after,
        "total_freed_bytes": total_freed_bytes,
        "total_freed": format_size(total_freed_bytes),
        "items": results
    }

    print(f"\n{'='*55}")
    if dry_run:
        print(f"SIMULATION FINISHED: Total Reclaimable Space = {format_size(total_freed_bytes)}")
    else:
        print(f"CLEANING COMPLETE: Reclaimed {format_size(total_freed_bytes)}!")
        print(f"Disk C: Free Space was {disk_before['free']} -> NOW: {disk_after['free']}")
    print(f"{'='*55}\n")

    return summary
