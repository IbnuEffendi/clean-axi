import argparse
import json
import sys
from clean_axi.core.scanner import run_full_scan
from clean_axi.core.cleaner import execute_cleaning
from clean_axi.core.utils import get_disk_usage, format_size

def print_table_format(scan_data):
    """Render human-friendly transparent terminal table."""
    disk = scan_data["disk"]
    print("=" * 80)
    print(f" CLEAN-AXI (v0.1.0) | Disk {disk['drive']} Status: {disk['free']} Free / {disk['total']} Total ({disk['used_percent']}% Used)")
    print(f" TOTAL RECLAIMABLE STORAGE: {scan_data['reclaimable']}")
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
            print(f" {item['id']:<26} | {item['size']:<10} | {item['name']}")
            print(f"   └─ Path: {short_path}")

    print("\n" + "=" * 80)
    print(" COMMAND TIPS:")
    print("  Simulate:  python -m clean_axi clean --dry-run")
    print("  Clean all: python -m clean_axi clean --all")
    print("  Clean cat: python -m clean_axi clean --category apps")
    print("  Clean one: python -m clean_axi clean --target spotify_cache")
    print("=" * 80 + "\n")

def print_toon_format(scan_data):
    """
    Render ultra-compact, token-dense format (TOON) designed specifically
    for AI agents (Antigravity/agy/Claude) to read with minimal token footprint.
    """
    disk = scan_data["disk"]
    print(f"[DISK] Drive={disk['drive']} Free={disk['free']} Used={disk['used']} Total={disk['total']} Reclaimable={scan_data['reclaimable']}")
    for cat_key, cat in scan_data["categories"].items():
        print(f"[{cat_key.upper()}] Count={cat['count']} Total={cat['total']}")
        for item in cat["items"]:
            print(f"  item: id={item['id']} size={item['size']} path=\"{item['path']}\" desc=\"{item['description']}\"")

def main():
    parser = argparse.ArgumentParser(
        prog="clean-axi",
        description="Transparent Developer, App & Agent Storage Hygiene Tool"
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
    clean_parser.add_argument("--dry-run", action="store_true", help="Preview/simulate actions without deleting anything")
    clean_parser.add_argument("--verbose", action="store_true", help="Print individual deleted files")
    clean_parser.add_argument("--project-dir", type=str, default=None, help="Custom project workspace directory")

    # Command: status
    subparsers.add_parser("status", help="Quick 1-line disk and reclaimable space summary")

    args = parser.parse_args()

    # Default to 'scan' if no command provided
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

        execute_cleaning(items_to_clean, dry_run=args.dry_run, verbose=args.verbose)

if __name__ == "__main__":
    main()
