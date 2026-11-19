import os
import shutil
import subprocess
from clean_axi.core.utils import get_directory_size, format_size

def backup_folder(source_path, target_ssd_path, create_junction=False, delete_source=False, dry_run=False):
    """
    Safely copies/migrates a large directory (e.g. project, dataset, media)
    from local Drive C: to an external SSD.
    Optionally replaces the local directory with a Windows Directory Junction
    (mklink /J) so all applications continue to find the files at the original path.
    """
    if not os.path.exists(source_path):
        return {
            "status": "error",
            "message": f"Source path does not exist: {source_path}"
        }

    total_bytes = get_directory_size(source_path)
    folder_name = os.path.basename(os.path.normpath(source_path))

    # If target_ssd_path is a directory (like E:\BACKUP), append folder_name
    final_dest = target_ssd_path
    if os.path.isdir(target_ssd_path) or target_ssd_path.endswith("\\") or target_ssd_path.endswith("/"):
        final_dest = os.path.join(target_ssd_path, folder_name)

    if dry_run:
        actions = [f"Copy {source_path} ({format_size(total_bytes)}) -> {final_dest}"]
        if delete_source:
            actions.append(f"Delete local source {source_path} after copy")
        if create_junction:
            actions.append(f"Create Directory Junction: {source_path} <==> {final_dest}")
        return {
            "status": "dry_run",
            "source": source_path,
            "destination": final_dest,
            "size": format_size(total_bytes),
            "actions": actions,
            "message": f"[DRY RUN] Would backup {folder_name} to {final_dest}"
        }

    # Ensure parent destination directory exists
    parent_dest = os.path.dirname(final_dest)
    if parent_dest and not os.path.exists(parent_dest):
        os.makedirs(parent_dest, exist_ok=True)

    try:
        # Robocopy is much faster and more reliable than shutil on Windows
        # Flags: /E (recursive incl empty), /COPY:DAT (data, attributes, timestamps), /R:1 /W:1 (fast retry)
        robo_cmd = ["robocopy", source_path, final_dest, "/E", "/COPY:DAT", "/R:1", "/W:1", "/NFL", "/NDL", "/NJH", "/NJS"]
        subprocess.run(robo_cmd, capture_output=True, check=False)
        # Note: Robocopy returns exit codes 0-7 for successful copy operations

        copied_bytes = get_directory_size(final_dest)

        junction_created = False
        source_deleted = False

        if delete_source or create_junction:
            # Delete local source directory
            shutil.rmtree(source_path, ignore_errors=True)
            source_deleted = True

        if create_junction:
            # Create NTFS Directory Junction (mklink /J source final_dest)
            # cmd /c mklink /J "source" "destination"
            mklink_cmd = ["cmd", "/c", "mklink", "/J", source_path, final_dest]
            res_link = subprocess.run(mklink_cmd, capture_output=True, text=True, check=False)
            junction_created = res_link.returncode == 0

        return {
            "status": "success",
            "source": source_path,
            "destination": final_dest,
            "copied_size": format_size(copied_bytes),
            "source_deleted": source_deleted,
            "junction_created": junction_created,
            "message": f"Successfully backed up {folder_name} ({format_size(copied_bytes)}) to {final_dest}"
        }
    except Exception as e:
        return {
            "status": "error",
            "message": f"Backup failed: {str(e)}"
        }
