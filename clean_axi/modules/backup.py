import os
import subprocess
from clean_axi.core.config import is_path_locked
from clean_axi.core.safety import (
    create_directory_junction,
    delete_directory_tree,
    is_junction_or_symlink,
    is_protected_system_path,
    is_subpath,
    move_to_recycle_bin,
)
from clean_axi.core.utils import format_size, get_dir_size, get_disk_usage


def backup_folder(
    source_path,
    target_ssd_path,
    create_junction=False,
    delete_source=False,
    dry_run=False,
    permanent=False,
):
    """
    Safely copy/migrate a large directory from local Drive C: to a secondary drive.
    Verifies robocopy exit code (< 8) and copied byte/file counts before touching source.
    With create_junction=True, uses atomic rename -> junction -> cleanup with rollback on failure.
    """
    if not source_path or not os.path.exists(source_path):
        return {
            "status": "error",
            "message": f"Source path does not exist: {source_path}",
        }

    if is_protected_system_path(source_path):
        return {
            "status": "error",
            "message": f"Blocked protected system path: {source_path}",
        }

    if is_junction_or_symlink(source_path):
        return {
            "status": "error",
            "message": f"Source is already a junction or symlink: {source_path}",
        }

    if (delete_source or create_junction) and is_path_locked(source_path):
        return {
            "status": "error",
            "message": f"Source path is protected by locklist: {source_path}",
        }

    abs_source = os.path.abspath(os.path.normpath(source_path))
    folder_name = os.path.basename(abs_source)

    final_dest = target_ssd_path
    if (
        os.path.isdir(target_ssd_path)
        or target_ssd_path.endswith("\\")
        or target_ssd_path.endswith("/")
    ):
        final_dest = os.path.join(target_ssd_path, folder_name)
    abs_dest = os.path.abspath(os.path.normpath(final_dest))

    if abs_dest.lower() == abs_source.lower() or is_subpath(abs_dest, abs_source):
        return {
            "status": "error",
            "message": f"Destination cannot be the same as or nested inside source: {abs_dest}",
        }

    total_bytes, total_files = get_dir_size(abs_source)

    if dry_run:
        actions = [
            f"Verify destination space and robocopy {abs_source} ({format_size(total_bytes)}, {total_files} files) -> {abs_dest}"
        ]
        if create_junction:
            actions.append(f"Verify copy, atomically swap source, and create Directory Junction: {abs_source} <==> {abs_dest}")
        elif delete_source:
            mode = "permanently delete" if permanent else "move to Recycle Bin"
            actions.append(f"Verify copy, then {mode} local source {abs_source}")
        return {
            "status": "dry_run",
            "source": abs_source,
            "destination": abs_dest,
            "size": format_size(total_bytes),
            "actions": actions,
            "message": f"[DRY RUN] Would backup {folder_name} to {abs_dest}",
        }

    dest_drive, _ = os.path.splitdrive(abs_dest)
    dest_root = (dest_drive + "\\") if dest_drive else os.path.dirname(abs_dest)
    if dest_drive and not os.path.exists(dest_root):
        return {
            "status": "error",
            "message": f"Destination drive is not mounted: {dest_root}",
        }

    if dest_drive:
        dest_usage = get_disk_usage(dest_root)
        required_with_headroom = int(total_bytes * 1.05)
        if dest_usage["free_bytes"] > 0 and dest_usage["free_bytes"] < required_with_headroom:
            return {
                "status": "error",
                "message": (
                    f"Insufficient free space on {dest_root} "
                    f"(Free: {dest_usage['free']}, Needed with 5% headroom: {format_size(required_with_headroom)})"
                ),
            }

    parent_dest = os.path.dirname(abs_dest)
    if parent_dest and not os.path.exists(parent_dest):
        os.makedirs(parent_dest, exist_ok=True)

    try:
        robo_cmd = [
            "robocopy",
            abs_source,
            abs_dest,
            "/E",
            "/COPY:DAT",
            "/R:1",
            "/W:1",
            "/NFL",
            "/NDL",
            "/NJH",
            "/NJS",
        ]
        res = subprocess.run(robo_cmd, capture_output=True, text=True, check=False)
        if res.returncode >= 8:
            return {
                "status": "error",
                "message": f"Robocopy failed with exit code {res.returncode}. Local source kept untouched.",
            }

        copied_bytes, copied_files = get_dir_size(abs_dest)
        if (total_bytes > 0 and copied_bytes < total_bytes) or (
            total_files > 0 and copied_files < total_files
        ):
            return {
                "status": "error",
                "message": (
                    f"Verification mismatch after copy (source: {format_size(total_bytes)} / {total_files} files, "
                    f"dest: {format_size(copied_bytes)} / {copied_files} files). Local source kept untouched."
                ),
            }

        junction_created = False
        source_deleted = False

        if create_junction:
            backup_tmp = f"{abs_source}.clean_axi_bak"
            if os.path.exists(backup_tmp):
                return {
                    "status": "error",
                    "message": f"Temporary rollback folder already exists: {backup_tmp}. Clean it up first.",
                }
            try:
                os.rename(abs_source, backup_tmp)
            except OSError as e:
                return {
                    "status": "error",
                    "message": f"Cannot swap source (files may be in use): {e}. Copy remains at {abs_dest}.",
                }

            ok_link, link_err = create_directory_junction(abs_source, abs_dest)
            if not ok_link:
                try:
                    os.rename(backup_tmp, abs_source)
                except OSError as rollback_err:
                    return {
                        "status": "error",
                        "message": f"Junction failed ({link_err}) and rollback rename failed ({rollback_err}). Original files are at {backup_tmp}.",
                    }
                return {
                    "status": "error",
                    "message": f"Junction creation failed ({link_err}). Rolled back local source cleanly.",
                }

            junction_created = True
            if permanent:
                ok_del, del_errs = delete_directory_tree(backup_tmp)
                source_deleted = ok_del
                if not ok_del:
                    return {
                        "status": "error",
                        "message": f"Junction linked, but failed to clean temp backup {backup_tmp}: {del_errs[0] if del_errs else 'unknown'}",
                    }
            else:
                ok_del, del_err = move_to_recycle_bin(backup_tmp)
                source_deleted = ok_del
                if not ok_del:
                    ok_tree, _ = delete_directory_tree(backup_tmp)
                    source_deleted = ok_tree

        elif delete_source:
            if permanent:
                ok_del, del_errs = delete_directory_tree(abs_source)
                source_deleted = ok_del
                if not ok_del:
                    return {
                        "status": "error",
                        "message": f"Copy verified at {abs_dest}, but deleting source failed: {del_errs[0] if del_errs else 'unknown'}",
                    }
            else:
                ok_del, del_err = move_to_recycle_bin(abs_source)
                source_deleted = ok_del
                if not ok_del:
                    return {
                        "status": "error",
                        "message": f"Copy verified at {abs_dest}, but moving source to Recycle Bin failed: {del_err}",
                    }

        return {
            "status": "success",
            "source": abs_source,
            "destination": abs_dest,
            "copied_size": format_size(copied_bytes),
            "copied_files": copied_files,
            "source_deleted": source_deleted,
            "junction_created": junction_created,
            "message": f"Successfully backed up {folder_name} ({format_size(copied_bytes)}) to {abs_dest}",
        }
    except Exception as e:
        return {
            "status": "error",
            "message": f"Backup failed: {str(e)}",
        }
