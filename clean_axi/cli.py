import argparse
import json
import os
import sys

from clean_axi.core.scanner import run_full_scan
from clean_axi.core.cleaner import execute_cleaning
from clean_axi.core.utils import get_disk_usage, format_size
from clean_axi.core.config import get_locked_patterns, add_locked_pattern, remove_locked_pattern, is_path_locked
from clean_axi.modules.stale import scan_stale_projects, archive_project
from clean_axi.modules.stager import scan_unorganized_files, compress_sql_file
from clean_axi.modules.env_manager import inspect_environment_variables, set_user_environment_variable
from clean_axi.modules.triage import run_interactive_triage
from clean_axi.modules.compressor import compress_path_lzx, find_sdk_path
from clean_axi.modules.backup import backup_folder
from clean_axi.modules.python_audit import audit_python_site_packages

def print_table_format(scan_data):
    """Render human-friendly transparent terminal table."""
    disk = scan_data["disk"]
    print("=" * 80)
    print(f" CLEAN-AXI (v0.3.0) | Disk {disk['drive']} Status: {disk['free']} Free / {disk['total']} Total ({disk['used_percent']}% Used)")
    print(f" TOTAL RECLAIMABLE STORAGE: {scan_data['reclaimable']}")
    if scan_data.get("locked_bytes", 0) > 0:
        print(f" PROTECTED STORAGE (Locked Vault): {scan_data['locked_total']}")
    print("=" * 80)

    for cat_key, cat in scan_data["categories"].items():
        print(f"\n[ {cat['name'].upper()} ] - Subtotal: {cat['total']} ({cat['count']} items)")
        print("-" * 80)
        print(f" {'ID':<26} | {'SIZE':<10} | {'NAME / PATH'}")
        print("-" * 80)
        if not cat["items"]:
            print("  (No items found or already clean)")
        for item in cat["items"]:
            short_path = item["path"]
            if len(short_path) > 42:
                short_path = "..." + short_path[-39:]
            lock_badge = " [LOCKED]" if item.get("locked") else ""
            print(f" {item['id']:<26} | {item['size']:<10} | {item['name']}{lock_badge}")
            print(f"   └─ Path: {short_path}")

    print("\n" + "=" * 80)
    print(" COMMAND TIPS:")
    print("  Clean safe items:   clean-axi clean --all")
    print("  Manage locklist:    clean-axi lock list")
    print("  In-place compress:  clean-axi compact --sdk flutter")
    print("  Audit global python:clean-axi audit-python")
    print("  Backup to SSD:      clean-axi backup <source> <ssd_path> --link")
    print("  Relocate cache env: clean-axi env set --var GRADLE_USER_HOME --val E:\\.gradle")
    print("=" * 80 + "\n")

def print_toon_format(scan_data):
    """
    Render ultra-compact, token-dense format (TOON) designed specifically
    for AI agents (Antigravity/agy/Claude) to read with minimal token footprint.
    """
    disk = scan_data["disk"]
    print(f"[DISK] Drive={disk['drive']} Free={disk['free']} Used={disk['used']} Total={disk['total']} Reclaimable={scan_data['reclaimable']} Locked={scan_data.get('locked_total', '0 B')}")
    for cat_key, cat in scan_data["categories"].items():
        print(f"[{cat_key.upper()}] Count={cat['count']} Total={cat['total']}")
        for item in cat["items"]:
            locked_str = " locked=true" if item.get("locked") else ""
            print(f"  item: id={item['id']} size={item['size']} path=\"{item['path']}\" desc=\"{item['description']}\"{locked_str}")

def handle_lock_command(args):
    """Manage persistent safety locklist patterns."""
    action = args.action if args.action else "list"
    if action == "list":
        patterns = get_locked_patterns()
        print("\n" + "=" * 60)
        print(" PERSISTENT SAFETY LOCKLIST (Vault Protected Patterns)")
        print("=" * 60)
        for p in patterns:
            print(f"  [LOCKED] {p}")
        print("-" * 60)
        print(" Protected files and folders will NEVER be deleted by cleaner.")
        print(" Use 'clean-axi lock add <pattern>' or 'remove <pattern>'.")
        print("=" * 60 + "\n")
    elif action == "add":
        if not args.pattern:
            print("[ERROR] Pattern required. Example: clean-axi lock add \"unmas*\"")
            return
        if add_locked_pattern(args.pattern):
            print(f"\n[OK] Pattern '{args.pattern}' added to persistent locklist!\n")
        else:
            print(f"\n[INFO] Pattern '{args.pattern}' is already locked.\n")
    elif action == "remove":
        if not args.pattern:
            print("[ERROR] Pattern required. Example: clean-axi lock remove \"unmas*\"")
            return
        if remove_locked_pattern(args.pattern):
            print(f"\n[OK] Pattern '{args.pattern}' removed from persistent locklist.\n")
        else:
            print(f"\n[INFO] Pattern '{args.pattern}' not found in locklist.\n")

def handle_compact_command(args):
    """Handles in-place transparent NTFS compression."""
    target_path = None
    if args.sdk:
        target_path = find_sdk_path(args.sdk)
        if not target_path:
            print(f"[ERROR] Could not automatically locate SDK for '{args.sdk}'. Please specify the directory path.")
            return
    elif args.path:
        target_path = args.path
    else:
        print("[ERROR] Please provide a path or use --sdk <flutter|android>.")
        return

    algo = args.algorithm if args.algorithm else "LZX"
    print(f"\n[COMPRESS] Compressing {target_path} in-place using NTFS {algo}...")
    res = compress_path_lzx(target_path, algorithm=algo, dry_run=args.dry_run)
    if res["status"] == "success":
        print(f"[SUCCESS] {res['message']}")
    elif res["status"] == "dry_run":
        print(f"{res['message']}")
        print(f"  Initial: {res['initial_size']} -> Est. Compressed: {res['est_compressed']} (Save {res['est_savings']})")
    else:
        print(f"[ERROR] {res.get('message')}")
    print()

def handle_backup_command(args):
    """Handles backing up a folder to SSD with optional Directory Junction."""
    print(f"\n[BACKUP] Starting backup: {args.source} -> {args.dest}")
    res = backup_folder(
        source_path=args.source,
        target_ssd_path=args.dest,
        create_junction=args.link,
        delete_source=args.delete_source,
        dry_run=args.dry_run
    )
    if res["status"] == "success":
        print(f"[SUCCESS] {res['message']}")
        if res.get("junction_created"):
            print(f"  [JUNCTION LINKED] {res['source']} is now linked to {res['destination']}.")
            print("  Files remain seamlessly accessible at original path without using C: storage!")
    elif res["status"] == "dry_run":
        print(f"{res['message']}")
        for a in res.get("actions", []):
            print(f"  - {a}")
    else:
        print(f"[ERROR] {res.get('message')}")
    print()

def handle_python_audit_command(args):
    """Audits global Python site-packages for large libraries."""
    res = audit_python_site_packages(min_size_mb=args.min_mb)
    print("\n" + "=" * 70)
    print(f" PYTHON GLOBAL SITE-PACKAGES AUDIT | Heavy Total: {res['total_heavy_size']}")
    print("=" * 70)
    print(f" {'PACKAGE':<30} | {'SIZE':<10} | {'PATH'}")
    print("-" * 70)
    if not res["packages"]:
        print("  (No heavy packages found above threshold)")
    for p in res["packages"]:
        print(f" {p['name']:<30} | {p['size']:<10} | {p['path']}")
    print("-" * 70)
    print(" Tip: Use 'uv init' and 'uv add <package>' in project folders for")
    print(" zero-duplication virtual environments via hardlinks!")
    print("=" * 70 + "\n")

def handle_stale_command(args):
    """Handle listing and analyzing stale projects."""
    projects = scan_stale_projects(base_dir=args.project_dir, stale_days=args.days)
    stale_count = sum(1 for p in projects if p["status"] == "stale")
    idle_count = sum(1 for p in projects if p["status"] == "idle")
    active_count = sum(1 for p in projects if p["status"] == "active")

    print("\n" + "=" * 85)
    print(f" PROJECT FRESHNESS REPORT | Active: {active_count} | Idle: {idle_count} | Stale (>{args.days}d): {stale_count}")
    print("=" * 85)
    print(f" {'STATUS':<8} | {'PROJECT':<24} | {'TOTAL':<10} | {'ARTIFACTS':<10} | {'LAST ACTIVE'}")
    print("-" * 85)

    for p in projects:
        tag = f"[{p['status'].upper()}]"
        print(f" {tag:<8} | {p['name']:<24} | {p['total_size']:<10} | {p['artifact_size']:<10} | {p['last_active']} ({p['days_inactive']}d ago)")

    print("-" * 85)
    print(" Tip: Run 'clean-axi archive --project <name>' to clean artifacts and zip to SSD.")
    print("=" * 85 + "\n")

def handle_archive_command(args):
    """Handle archiving a project cleanly."""
    user_profile = os.environ.get("USERPROFILE", "")
    default_projects = os.path.join(user_profile, "Documents", "3_PROJECT")
    proj_dir = args.project_dir if args.project_dir else default_projects
    target_proj_path = os.path.join(proj_dir, args.project)

    default_dest = args.dest if args.dest else os.path.join(proj_dir, "_ARCHIVES")

    res = archive_project(
        target_proj_path,
        default_dest,
        clean_artifacts=not args.keep_artifacts,
        create_zip=True,
        dry_run=args.dry_run
    )

    print("\n" + "=" * 60)
    if res["status"] == "success":
        print(f" [ARCHIVE SUCCESS] Project: {res['project']}")
        print(f"   Initial Size:      {res['initial_size']}")
        print(f"   Artifacts Cleaned: {res['artifacts_cleaned']}")
        print(f"   Final Zip Size:    {res['archive_size']} (Saved {res['saved_size']}!)")
        print(f"   Archive Path:      {res['archive_path']}")
    elif res["status"] == "dry_run":
        print(res["message"])
    else:
        print(f" [ARCHIVE ERROR] {res.get('message', 'Failed')}")
    print("=" * 60 + "\n")

def handle_stage_command(args):
    """Handle scanning Downloads, Videos, and Pictures for unorganized files."""
    data = scan_unorganized_files()

    print("\n" + "=" * 80)
    print(" SMART STAGING & UNORGANIZED FILES REPORT")
    print("=" * 80)

    print(f"\n[ 1. OLD INSTALLERS IN DOWNLOADS (>7 days) ] - Count: {len(data['installers'])}")
    print("-" * 80)
    for item in data["installers"][:8]:
        print(f"  {item['size']:<10} | {item['days_old']}d old | {item['name']}")

    print(f"\n[ 2. LARGE ARCHIVES IN DOWNLOADS (>50 MB) ] - Count: {len(data['large_archives'])}")
    print("-" * 80)
    for item in data["large_archives"][:8]:
        print(f"  {item['size']:<10} | {item['name']}")

    print(f"\n[ 3. UNNAMED SCREEN RECORDINGS IN VIDEOS ] - Count: {len(data['unnamed_videos'])}")
    print("-" * 80)
    for item in data["unnamed_videos"][:8]:
        print(f"  {item['size']:<10} | {item['days_old']}d old | {item['name']}")

    print(f"\n[ 4. MISPLACED NON-PHOTOS IN PICTURES ] - Count: {len(data['misplaced_in_pictures'])}")
    print("-" * 80)
    for item in data["misplaced_in_pictures"][:8]:
        print(f"  {item['size']:<10} | {item['name']} ({item['type']})")

    print(f"\n[ 5. RAW SQL DUMPS IN PROJECTS (>100 MB) ] - Count: {len(data['large_sql_dumps'])}")
    print("-" * 80)
    for item in data["large_sql_dumps"]:
        print(f"  {item['size']:<10} | {item['name']}")
        print(f"   └─ Path: {item['path']}")

    print("\n" + "=" * 80 + "\n")

def handle_compress_sql_command(args):
    """Handle compressing large SQL files."""
    data = scan_unorganized_files()
    sql_files = data["large_sql_dumps"]

    if not sql_files:
        print("[INFO] No raw SQL dumps (>100 MB) detected.")
        return

    print("\n" + "=" * 60)
    print(f" SQL COMPRESSION ({len(sql_files)} file(s) found)")
    print("=" * 60)

    for item in sql_files:
        p = item["path"]
        res = compress_sql_file(p, delete_original=args.delete_original, dry_run=args.dry_run)
        if res["status"] == "success":
            print(f" [OK] {res['file']}: {res['original_size']} -> {res['compressed_size']} ({res['savings_percent']}% saved!)")
            print(f"      Compressed: {res['compressed_path']}")
        elif res["status"] == "dry_run":
            print(f" {res['message']}")
        else:
            print(f" [ERROR] {res.get('message')}")
    print("=" * 60 + "\n")

def handle_env_command(args):
    """Handle inspecting and configuring storage environment variables."""
    if args.action == "set":
        if not args.var or not args.val:
            print("[ERROR] Both --var and --val are required for 'env set'.")
            sys.exit(1)
        res = set_user_environment_variable(args.var, args.val)
        print(f"\n[{res['status'].upper()}] {res['message']}\n")
    else:
        results = inspect_environment_variables()
        print("\n" + "=" * 80)
        print(" STORAGE ENVIRONMENT VARIABLES STATUS")
        print("=" * 80)
        for r in results:
            status_tag = "[CUSTOM]" if r["is_set"] else "[DEFAULT C:]"
            print(f" {status_tag:<12} {r['variable']} ({r['name']})")
            print(f"   Current: {r['current_value']}")
            print(f"   Desc:    {r['description']}\n")
        print(" Tip: Use 'clean-axi env set --var GRADLE_USER_HOME --val E:\\.gradle' to move cache.")
        print("=" * 80 + "\n")

def main():
    parser = argparse.ArgumentParser(
        prog="clean-axi",
        description="Transparent Developer, App & AI Agent Storage Hygiene Tool"
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Command: scan
    scan_parser = subparsers.add_parser("scan", help="Scan storage and display reclaimable items")
    scan_parser.add_argument("--format", choices=["table", "toon", "json"], default="table", help="Output format")
    scan_parser.add_argument("--project-dir", type=str, default=None, help="Custom project workspace directory")
    scan_parser.add_argument("--min-mb", type=int, default=10, help="Minimum artifact size in MB to display")

    # Command: clean
    clean_parser = subparsers.add_parser("clean", help="Clean reclaimable items with full transparency")
    clean_parser.add_argument("--all", action="store_true", help="Clean all detected reclaimable items")
    clean_parser.add_argument("--category", choices=["apps", "agents", "projects"], help="Clean only a specific category")
    clean_parser.add_argument("--target", type=str, help="Clean a single specific item ID")
    clean_parser.add_argument("--exclude", type=str, nargs="*", default=[], help="Exclude items matching keywords (e.g. --exclude unmas)")
    clean_parser.add_argument("--force-locked", action="store_true", help="Force cleaning even if matched by persistent locklist")
    clean_parser.add_argument("--dry-run", action="store_true", help="Preview/simulate actions without deleting anything")
    clean_parser.add_argument("--verbose", action="store_true", help="Print individual deleted files")
    clean_parser.add_argument("--project-dir", type=str, default=None, help="Custom project workspace directory")

    # Command: lock
    lock_parser = subparsers.add_parser("lock", help="Manage persistent safety locklist patterns")
    lock_parser.add_argument("action", choices=["list", "add", "remove"], nargs="?", default="list", help="Locklist action")
    lock_parser.add_argument("pattern", nargs="?", default=None, help="Pattern to add or remove (e.g. 'unmas*')")

    # Command: compact
    compact_parser = subparsers.add_parser("compact", help="Apply in-place transparent NTFS LZX compression to SDKs")
    compact_parser.add_argument("path", nargs="?", default=None, help="Target directory to compress")
    compact_parser.add_argument("--sdk", choices=["flutter", "android"], help="Auto-locate and compress a known SDK")
    compact_parser.add_argument("--algorithm", choices=["LZX", "XPRESS16K", "XPRESS4K"], default="LZX", help="Compression algorithm")
    compact_parser.add_argument("--dry-run", action="store_true", help="Estimate compression savings without executing")

    # Command: backup
    backup_parser = subparsers.add_parser("backup", help="Safely copy a project or folder to SSD with optional Junction link")
    backup_parser.add_argument("source", help="Source folder path on local drive")
    backup_parser.add_argument("dest", help="Destination path on external SSD (e.g. E:\\BACKUP)")
    backup_parser.add_argument("--link", action="store_true", help="Replace local folder with Directory Junction (mklink /J)")
    backup_parser.add_argument("--delete-source", action="store_true", help="Delete local source folder after verified copy")
    backup_parser.add_argument("--dry-run", action="store_true", help="Simulate backup without copying or deleting files")

    # Command: audit-python
    audit_py_parser = subparsers.add_parser("audit-python", help="Audit heavy global Python site-packages (>40 MB)")
    audit_py_parser.add_argument("--min-mb", type=int, default=40, help="Minimum package size in MB to display")

    # Command: stale
    stale_parser = subparsers.add_parser("stale", help="Analyze project freshness & inactivity (Git + filesystem)")
    stale_parser.add_argument("--days", type=int, default=45, help="Days threshold for a project to be considered stale")
    stale_parser.add_argument("--project-dir", type=str, default=None, help="Custom project workspace directory")

    # Command: archive
    archive_parser = subparsers.add_parser("archive", help="Clean artifacts and archive a project to SSD or zip")
    archive_parser.add_argument("--project", type=str, required=True, help="Project folder name to archive")
    archive_parser.add_argument("--dest", type=str, default=None, help="Destination directory (e.g. D:\\ARCHIVES)")
    archive_parser.add_argument("--keep-artifacts", action="store_true", help="Don't clean node_modules/target before zipping")
    archive_parser.add_argument("--dry-run", action="store_true", help="Simulate archiving without modifying files")
    archive_parser.add_argument("--project-dir", type=str, default=None, help="Custom project workspace directory")

    # Command: stage
    subparsers.add_parser("stage", help="Scan unorganized files in Downloads, Videos, and Pictures")

    # Command: triage
    triage_parser = subparsers.add_parser("triage", help="Interactive quick categorizer for unorganized files")
    triage_parser.add_argument("--external-drive", type=str, default="D:\\", help="External drive root letter")

    # Command: compress-sql
    sql_parser = subparsers.add_parser("compress-sql", help="Compress raw .sql files to .sql.gz (saves ~90% space)")
    sql_parser.add_argument("--all", action="store_true", help="Compress all detected large SQL files")
    sql_parser.add_argument("--delete-original", action="store_true", help="Delete raw uncompressed .sql file after gzip")
    sql_parser.add_argument("--dry-run", action="store_true", help="Simulate compression without writing files")

    # Command: env
    env_parser = subparsers.add_parser("env", help="Inspect and configure cache environment variables")
    env_parser.add_argument("action", choices=["check", "set"], nargs="?", default="check", help="Action to perform")
    env_parser.add_argument("--var", type=str, help="Environment variable name (e.g. GRADLE_USER_HOME)")
    env_parser.add_argument("--val", type=str, help="Value/path for the environment variable")

    # Command: status
    subparsers.add_parser("status", help="Quick 1-line disk and reclaimable space summary")

    args = parser.parse_args()

    if not args.command or args.command == "scan":
        fmt = getattr(args, "format", "table")
        proj_dir = getattr(args, "project_dir", None)
        min_mb = getattr(args, "min_mb", 10)
        data = run_full_scan(project_base_dir=proj_dir, min_project_artifact_mb=min_mb)
        if fmt == "json":
            print(json.dumps(data, indent=2))
        elif fmt == "toon":
            print_toon_format(data)
        else:
            print_table_format(data)

    elif args.command == "status":
        disk = get_disk_usage("C:\\")
        print(f"C: Free: {disk['free']} / {disk['total']} ({disk['used_percent']}% used)")

    elif args.command == "lock":
        handle_lock_command(args)

    elif args.command == "compact":
        handle_compact_command(args)

    elif args.command == "backup":
        handle_backup_command(args)

    elif args.command == "audit-python":
        handle_python_audit_command(args)

    elif args.command == "stale":
        handle_stale_command(args)

    elif args.command == "archive":
        handle_archive_command(args)

    elif args.command == "stage":
        handle_stage_command(args)

    elif args.command == "triage":
        run_interactive_triage(external_drive=args.external_drive)

    elif args.command == "compress-sql":
        handle_compress_sql_command(args)

    elif args.command == "env":
        handle_env_command(args)

    elif args.command == "clean":
        proj_dir = args.project_dir
        scan_data = run_full_scan(project_base_dir=proj_dir)
        all_items = scan_data["all_items"]

        items_to_clean = []
        if args.target:
            items_to_clean = [i for i in all_items if i["id"].lower() == args.target.lower()]
            if not items_to_clean:
                print(f"[ERROR] Target item ID '{args.target}' not found in scan results.")
                sys.exit(1)
        elif args.category:
            items_to_clean = scan_data["categories"][args.category]["items"]
            if not items_to_clean:
                print(f"[INFO] Category '{args.category}' has no reclaimable items.")
                sys.exit(0)
        elif args.all:
            items_to_clean = all_items
        else:
            print("[INFO] No target or category specified. Run with --dry-run, --all, or --category <apps|agents|projects>")
            print("Running in preview mode (--dry-run) for all items:")
            items_to_clean = all_items
            args.dry_run = True

        # Automatic Locklist Protection
        filtered = []
        for item in items_to_clean:
            is_locked = item.get("locked") or is_path_locked(item["path"], custom_excludes=args.exclude)
            if is_locked and not args.force_locked:
                print(f" [LOCKED VAULT] Skipping protected item: {item['name']} ({item['path']})")
            else:
                filtered.append(item)
        items_to_clean = filtered

        if not items_to_clean:
            print("[INFO] No eligible items to clean (all protected by locklist or already clean).")
            sys.exit(0)

        execute_cleaning(items_to_clean, dry_run=args.dry_run, verbose=args.verbose)

if __name__ == "__main__":
    main()
