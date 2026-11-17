import os
import shutil
from clean_axi.core.utils import format_size
from clean_axi.modules.stager import scan_unorganized_files

DEFAULT_DESTINATIONS = {
    "1": ("3_PROJECT/active", "Active projects in development"),
    "2": ("3_PROJECT/academic", "College tasks, thesis, assignments"),
    "3": ("3_PROJECT/clients", "Client & production work"),
    "4": ("3_PROJECT/_playground", "Temporary experiments & vibe coding"),
    "5": ("Documents/DATASETS", "Dedicated ML datasets & model weights"),
    "6": ("_EXTERNAL_SSD", "Move to external drive archive")
}

def resolve_destination(key, user_profile, external_drive="D:\\"):
    """Maps a user choice key to an absolute directory path on disk."""
    if key == "1":
        return os.path.join(user_profile, "Documents", "3_PROJECT", "active")
    elif key == "2":
        return os.path.join(user_profile, "Documents", "3_PROJECT", "academic")
    elif key == "3":
        return os.path.join(user_profile, "Documents", "3_PROJECT", "clients")
    elif key == "4":
        return os.path.join(user_profile, "Documents", "3_PROJECT", "_playground")
    elif key == "5":
        return os.path.join(user_profile, "Documents", "DATASETS")
    elif key == "6":
        if os.path.exists(external_drive):
            return os.path.join(external_drive, "ARCHIVES")
        return os.path.join(user_profile, "Documents", "3_PROJECT", "_ARCHIVES")
    return None

def run_interactive_triage(external_drive="D:\\"):
    """
    Interactive quick categorizer for unorganized files.
    Prompts destination for unorganized files one by one.
    """
    user_profile = os.environ.get("USERPROFILE", "")
    data = scan_unorganized_files()

    # Collect files that need triage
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
    print("  [d] Delete file")
    print("  [s] Skip this file")
    print("  [q] Quit triage")
    print("-" * 75)

    moved_count = 0
    deleted_count = 0

    for idx, c in enumerate(candidates, 1):
        file_path = c["path"]
        file_name = os.path.basename(file_path)
        print(f"\n[{idx}/{len(candidates)}] {c['type']} | {c['size']} | {file_name}")

        try:
            choice = input("  Select destination [1-6, d, s, q]: ").strip().lower()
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
            try:
                os.remove(file_path)
                print(f"  -> Deleted {file_name} successfully.")
                deleted_count += 1
            except Exception as e:
                print(f"  -> Error deleting: {e}")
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
    print(f" TRIAGE COMPLETE: {moved_count} file(s) organized, {deleted_count} file(s) deleted.")
    print("=" * 75 + "\n")
