import os
import shutil
from clean_axi.core.config import detect_secondary_drive, get_project_dirs, is_path_locked
from clean_axi.core.safety import is_protected_system_path, move_to_recycle_bin
from clean_axi.modules.stager import scan_unorganized_files

DEFAULT_DESTINATIONS = {
    "1": ("Projects/active", "Active projects in development"),
    "2": ("Projects/archive", "Completed or reference projects"),
    "3": ("Documents/DATASETS", "Dedicated ML datasets & model weights"),
    "4": ("External Drive ARCHIVES", "Move to secondary drive archive"),
}


def resolve_destination(key, user_profile, external_drive=None):
    """Map a user choice key to an absolute directory path on disk."""
    project_roots = get_project_dirs()
    primary_projects = project_roots[0] if project_roots else os.path.join(user_profile, "Projects")
    sec_drive = detect_secondary_drive(preferred=external_drive)

    if key == "1":
        return os.path.join(primary_projects, "active")
    elif key == "2":
        return os.path.join(primary_projects, "_ARCHIVES")
    elif key == "3":
        return os.path.join(user_profile, "Documents", "DATASETS")
    elif key == "4":
        if sec_drive and os.path.exists(sec_drive):
            return os.path.join(sec_drive, "ARCHIVES")
        return os.path.join(primary_projects, "_ARCHIVES")
    return None


def run_interactive_triage(external_drive=None):
    """
    Interactive quick categorizer for unorganized files.
    Uses Recycle Bin deletion with explicit confirmation and locklist protection.
    """
    user_profile = os.environ.get("USERPROFILE", "")
    data = scan_unorganized_files()

    candidates = []
    for item in data.get("installers", []):
        candidates.append({"type": "Old Installer", "path": item["path"], "size": item["size"]})
    for item in data.get("large_archives", []):
        candidates.append({"type": "Large Archive", "path": item["path"], "size": item["size"]})
    for item in data.get("unnamed_videos", []):
        candidates.append({"type": "Screen Recording", "path": item["path"], "size": item["size"]})
    for item in data.get("misplaced_in_pictures", []):
        candidates.append({"type": "Misplaced Asset", "path": item["path"], "size": item["size"]})

    if not candidates:
        print("\n[INFO] No unorganized files found! Downloads, Videos, and Pictures are all clean.\n")
        return

    print("\n" + "=" * 75)
    print(f" QUICK TRIAGE & CATEGORIZER ({len(candidates)} file(s) found)")
    print("=" * 75)
    print(" DESTINATION OPTIONS:")
    for k, (name, desc) in DEFAULT_DESTINATIONS.items():
        print(f"  [{k}] {name:<26} ({desc})")
    print("  [d] Move file to Recycle Bin")
    print("  [s] Skip this file")
    print("  [q] Quit triage")
    print("-" * 75)

    moved_count = 0
    deleted_count = 0

    for idx, c in enumerate(candidates, 1):
        file_path = c["path"]
        file_name = os.path.basename(file_path)
        locked_badge = " [LOCKED]" if is_path_locked(file_path) else ""
        print(f"\n[{idx}/{len(candidates)}] {c['type']} | {c['size']} | {file_name}{locked_badge}")

        try:
            choice = input("  Select destination [1-4, d, s, q]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\nTriage aborted by user.")
            break

        if choice == "q":
            print("Exiting triage.")
            break
        elif choice == "s" or not choice:
            print("  -> Skipped.")
            continue
        elif choice == "d":
            if is_path_locked(file_path) or is_protected_system_path(file_path):
                print("  -> [BLOCKED] File is protected by locklist or system protection.")
                continue
            try:
                confirm = input(f"  Confirm moving '{file_name}' to Recycle Bin? [y/N]: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print("\nTriage aborted by user.")
                break
            if confirm != "y":
                print("  -> Deletion cancelled.")
                continue
            ok, err = move_to_recycle_bin(file_path)
            if ok:
                print(f"  -> Moved {file_name} to Recycle Bin.")
                deleted_count += 1
            else:
                print(f"  -> Error moving to Recycle Bin: {err}")
        elif choice in DEFAULT_DESTINATIONS:
            dest_dir = resolve_destination(choice, user_profile, external_drive)
            if dest_dir:
                try:
                    os.makedirs(dest_dir, exist_ok=True)
                    dest_file_path = os.path.join(dest_dir, file_name)
                    shutil.move(file_path, dest_file_path)
                    print(f"  -> Moved to: {dest_dir}")
                    moved_count += 1
                except Exception as e:
                    print(f"  -> Error moving file: {e}")
        else:
            print("  -> Invalid option. Skipped.")

    print("\n" + "=" * 75)
    print(f" TRIAGE COMPLETE: {moved_count} file(s) organized, {deleted_count} file(s) recycled.")
    print("=" * 75 + "\n")
