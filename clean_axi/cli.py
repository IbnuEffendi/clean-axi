import argparse
import json
import os
import sys

from clean_axi import __version__
from clean_axi.core.cleaner import execute_cleaning
from clean_axi.core.config import (
    add_locked_pattern,
    get_locked_patterns,
    get_project_dirs,
    is_path_locked,
    remove_locked_pattern,
)
from clean_axi.core.safety import validate_safe_name
from clean_axi.core.scanner import run_full_scan
from clean_axi.core.utils import get_available_drives
from clean_axi.modules.app_audit import audit_installed_apps
from clean_axi.modules.backup import backup_folder
from clean_axi.modules.cold_archive import create_cold_archive, scan_old_files
from clean_axi.modules.compressor import compress_path_lzx, find_sdk_path
from clean_axi.modules.disk_map import map_disk_usage
from clean_axi.modules.env_manager import inspect_environment_variables, set_user_environment_variable
from clean_axi.modules.python_audit import audit_python_site_packages
from clean_axi.modules.ram_audit import (
    audit_ram_and_background,
    scan_startup_entries,
    set_hkcu_startup_enabled,
)
from clean_axi.modules.stager import compress_sql_file, scan_unorganized_files
from clean_axi.modules.stale import archive_project, scan_stale_projects
from clean_axi.modules.triage import run_interactive_triage


def print_table_format(scan_data):
    """Render human-friendly transparent terminal table."""
    disk = scan_data["disk"]
    print("=" * 84)
    print(
        f" CLEAN-AXI (v{__version__}) | Disk {disk['drive']} Status: "
        f"{disk['free']} Free / {disk['total']} Total ({disk['used_percent']}% Used)"
    )
    print(
        f" RECLAIMABLE: {scan_data['reclaimable']} "
        f"(Tier 1 Safe: {scan_data.get('tier1_reclaimable', '0 B')} | "
        f"Tier 2 Confirm: {scan_data.get('tier2_reclaimable', '0 B')})"
    )
    if scan_data.get("locked_bytes", 0) > 0:
        print(f" PROTECTED STORAGE (Locked Vault): {scan_data['locked_total']}")
    print("=" * 84)

    for _, cat in scan_data["categories"].items():
        print(f"\n[ {cat['name'].upper()} ] - Subtotal: {cat['total']} ({cat['count']} items)")
        print("-" * 84)
        print(f" {'ID':<26} | {'SIZE':<10} | {'TIER':<10} | {'NAME / PATH'}")
        print("-" * 84)
        if not cat["items"]:
            print("  (No items found or already clean)")
        for item in cat["items"]:
            short_path = item["path"]
            if len(short_path) > 52:
                short_path = "..." + short_path[-49:]
            lock_badge = " [LOCKED]" if item.get("locked") else ""
            tier_badge = "T1-SAFE" if item.get("risk_tier") == "tier1_safe" else "T2-CONFIRM"
            print(f" {item['id']:<26} | {item['size']:<10} | {tier_badge:<10} | {item['name']}{lock_badge}")
            print(f"   +- Path: {short_path} (Action: {item.get('recommended_action', 'confirm_delete')})")

    print("\n" + "=" * 84)
    print(" COMMAND TIPS:")
    print("  Built-in disk map:     clean-axi map --format toon")
    print("  App & bloatware audit: clean-axi audit-apps --format toon")
    print("  Preview safe clean:    clean-axi clean --all --dry-run")
    print("  Clean Tier 1 (Trash):  clean-axi clean --all")
    print("  Manage locklist:       clean-axi lock list")
    print("=" * 84 + "\n")


def print_toon_format(scan_data):
    """
    Render ultra-compact, token-dense format (TOON) designed for AI agents.
    """
    disk = scan_data["disk"]
    print(
        f"[DISK] Drive={disk['drive']} Free={disk['free']} Used={disk['used']} "
        f"Total={disk['total']} Reclaimable={scan_data['reclaimable']} "
        f"Tier1={scan_data.get('tier1_reclaimable', '0 B')} "
        f"Tier2={scan_data.get('tier2_reclaimable', '0 B')} "
        f"Locked={scan_data.get('locked_total', '0 B')}"
    )
    for cat_key, cat in scan_data["categories"].items():
        print(f"[{cat_key.upper()}] Count={cat['count']} Total={cat['total']}")
        for item in cat["items"]:
            locked_str = " locked=true" if item.get("locked") else ""
            tier = item.get("risk_tier", "tier2_confirm")
            action = item.get("recommended_action", "confirm_delete")
            impact_str = f" impact=\"{item['impact']}\"" if item.get("impact") else ""
            print(
                f"  item: id={item['id']} size={item['size']} tier={tier} "
                f"action={action} path=\"{item['path']}\" desc=\"{item['description']}\"{impact_str}{locked_str}"
            )


def _print_map_output(map_data, fmt):
    """Render built-in disk map in json, toon, or table format."""
    if fmt == "json":
        print(json.dumps(map_data, indent=2))
        return

    if fmt == "toon":
        roots_str = ";".join(map_data["roots"])
        print(
            f"[MAP_SUMMARY] Preset={map_data['preset']} ScannedDirs={map_data['scanned_dirs']} "
            f"Elapsed={map_data['elapsed_seconds']}s SizeOnDisk={map_data['size_on_disk']} Roots=\"{roots_str}\""
        )
        print(f"[MAP_DIRS] Count={len(map_data['top_dirs'])}")
        for d in map_data["top_dirs"]:
            locked_str = " locked=true" if d.get("locked") else ""
            print(
                f"  dir: size={d['size']} depth={d['depth']} cat={d['category']} "
                f"action={d['recommended_action']} path=\"{d['path']}\"{locked_str}"
            )
        print(f"[MAP_FILES] Count={len(map_data['top_files'])}")
        for f in map_data["top_files"]:
            locked_str = " locked=true" if f.get("locked") else ""
            print(
                f"  file: size={f['size']} cat={f['category']} "
                f"action={f['recommended_action']} path=\"{f['path']}\"{locked_str}"
            )
        return

    print("\n" + "=" * 92)
    print(
        f" BUILT-IN DISK SPACE MAP | Scanned {map_data['scanned_dirs']} dirs in "
        f"{map_data['elapsed_seconds']}s"
    )
    print(f" Roots: {', '.join(map_data['roots'])}")
    print("=" * 92)
    print(f"\n[ TOP DIRECTORIES (max_depth={map_data['max_depth']}) ]")
    print("-" * 92)
    print(f" {'SIZE':<11} | {'CATEGORY':<17} | {'ACTION':<20} | {'PATH'}")
    print("-" * 92)
    for d in map_data["top_dirs"]:
        lock_badge = " [LOCKED]" if d.get("locked") else ""
        print(f" {d['size']:<11} | {d['category']:<17} | {d['recommended_action']:<20} | {d['path']}{lock_badge}")

    print(f"\n[ TOP LARGE FILES (>={map_data['min_size_mb']} MB) ]")
    print("-" * 92)
    if not map_data["top_files"]:
        print("  (No individual files above threshold)")
    for f in map_data["top_files"]:
        lock_badge = " [LOCKED]" if f.get("locked") else ""
        print(f" {f['size']:<11} | {f['category']:<17} | {f['recommended_action']:<20} | {f['path']}{lock_badge}")
    print("=" * 92 + "\n")


def _print_app_audit_output(audit_data, fmt):
    """Render installed apps, unused apps, and bloatware audit output."""
    if fmt == "json":
        print(json.dumps(audit_data, indent=2))
        return

    if fmt == "toon":
        print(
            f"[APP_AUDIT] Scanned={audit_data['total_scanned']} Win32={audit_data['win32_count']} "
            f"UWP={audit_data['uwp_count']} Bloatware={audit_data['bloatware_count']} "
            f"Unused={audit_data['unused_count']} ThresholdDays={audit_data['unused_days_threshold']}"
        )
        print(f"[BLOATWARE] Count={len(audit_data['bloatware'])}")
        for app in audit_data["bloatware"]:
            print(
                f"  app: name=\"{app['name']}\" source={app['source']} size=\"{app['size']}\" "
                f"last_used=\"{app['last_used']}\" reason=\"{app['bloatware_reason']}\""
            )
        print(f"[UNUSED_APPS] Count={len(audit_data['unused_apps'])}")
        for app in audit_data["unused_apps"]:
            print(
                f"  app: name=\"{app['name']}\" source={app['source']} size=\"{app['size']}\" "
                f"days_unused={app['days_since_used']} confidence={app['usage_confidence']} "
                f"last_used=\"{app['last_used']}\""
            )
        return

    print("\n" + "=" * 92)
    print(
        f" INSTALLED APPS & BLOATWARE AUDIT | Scanned: {audit_data['total_scanned']} "
        f"(Win32: {audit_data['win32_count']}, Store/UWP: {audit_data['uwp_count']})"
    )
    print(
        f" Bloatware Candidates: {audit_data['bloatware_count']} | "
        f"Unused (>{audit_data['unused_days_threshold']}d): {audit_data['unused_count']} (Read-only report)"
    )
    print("=" * 92)

    print("\n[ 1. BLOATWARE CANDIDATES ]")
    print("-" * 92)
    if not audit_data["bloatware"]:
        print("  (No bloatware signatures detected)")
    for app in audit_data["bloatware"]:
        print(f"  {app['size']:<11} | [{app['source'].upper()}] {app['name']}")
        print(f"    Reason: {app['bloatware_reason']}")
        print(f"    Action: {app['suggested_action']}")

    print(f"\n[ 2. UNUSED APPS (No activity > {audit_data['unused_days_threshold']} days) ]")
    print("-" * 92)
    if not audit_data["unused_apps"]:
        print("  (No unused apps detected above threshold)")
    for app in audit_data["unused_apps"][:25]:
        days = app["days_since_used"] if app["days_since_used"] is not None else "?"
        print(
            f"  {app['size']:<11} | {days}d unused ({app['usage_confidence']}) | "
            f"{app['name']} [last: {app['last_used']}]"
        )

    print("\nNote: Runtimes/drivers (VC++, .NET, DirectX, Intel/AMD/NVIDIA) are protected and never flagged.")
    print("=" * 92 + "\n")


def _print_ram_audit_output(ram_data, fmt):
    """Render RAM, background processes, startup entries, and optional services."""
    if fmt == "json":
        print(json.dumps(ram_data, indent=2))
        return

    mem = ram_data["memory"]
    summ = ram_data["summary"]
    if fmt == "toon":
        print(
            f"[RAM_SUMMARY] Used={mem['used']} Available={mem['available']} Total={mem['total']} "
            f"UsedPct={mem['used_percent']}% BgHogs={summ['background_hog_count']} "
            f"StartupEnabled={summ['startup_enabled_count']}/{summ['startup_total_count']} "
            f"OptionalServices={summ['optional_service_count']}"
        )
        print(f"[BG_PROCESSES] Count={len(ram_data['top_processes'])}")
        for p in ram_data["top_processes"]:
            print(
                f"  proc: name=\"{p['name']}\" mem=\"{p['memory']}\" count={p['process_count']} "
                f"bg={str(p['is_background']).lower()} cat={p['category']} reason=\"{p['reason']}\""
            )
        print(f"[STARTUP_APPS] Count={len(ram_data['startup_entries'])}")
        for s in ram_data["startup_entries"]:
            print(
                f"  startup: name=\"{s['name']}\" scope={s['scope']} enabled={str(s['enabled']).lower()} "
                f"cat={s['category']} cli_toggle={str(s['can_toggle_via_cli']).lower()} cmd=\"{s['command']}\""
            )
        print(f"[OPTIONAL_SERVICES] Count={len(ram_data['optional_services'])}")
        for svc in ram_data["optional_services"]:
            print(
                f"  service: name=\"{svc['name']}\" state={svc['state']} start={svc['start_mode']} "
                f"cat={svc['category']} reason=\"{svc['reason']}\" impact=\"{svc['impact']}\""
            )
        return

    print("\n" + "=" * 92)
    print(
        f" RAM, BACKGROUND PROCESSES, STARTUP & SERVICES AUDIT | "
        f"RAM: {mem['used']} Used / {mem['total']} Total ({mem['used_percent']}% | Free: {mem['available']})"
    )
    print("=" * 92)

    print("\n[ 1. TOP MEMORY CONSUMERS & HIDDEN BACKGROUND PROCESSES ]")
    print("-" * 92)
    print(f" {'PROCESS':<26} | {'RAM':<10} | {'BG':<4} | {'CATEGORY':<20} | {'NOTE'}")
    print("-" * 92)
    for p in ram_data["top_processes"]:
        bg_tag = "YES" if p["is_background"] else "NO"
        print(f" {p['name']:<26} | {p['memory']:<10} | {bg_tag:<4} | {p['category']:<20} | {p['reason']}")

    print(f"\n[ 2. STARTUP APPS & LOGON TASKS ({summ['startup_enabled_count']} enabled / {summ['startup_total_count']} total) ]")
    print("-" * 92)
    for s in ram_data["startup_entries"]:
        st = "ENABLED " if s["enabled"] else "DISABLED"
        toggle = " [CLI-TOGGLE]" if s["can_toggle_via_cli"] else ""
        print(f"  [{st}] ({s['scope']:<14}) {s['name']} [{s['category']}]{toggle}")

    print(f"\n[ 3. CURATED OPTIONAL / BLOATWARE SERVICES ({len(ram_data['optional_services'])} detected) ]")
    print("-" * 92)
    if not ram_data["optional_services"]:
        print("  (No optional or bloatware services running/auto-starting)")
    for svc in ram_data["optional_services"]:
        print(f"  {svc['name']:<32} | {svc['state']:<8} | {svc['start_mode']:<6} | {svc['category']}")
        print(f"    Reason: {svc['reason']} ({svc['impact']})")

    print("\nTip: Use 'clean-axi startup disable \"<name>\" --dry-run' for reversible HKCU startup control.")
    print("=" * 92 + "\n")


def _print_startup_list(entries, fmt):
    """Render startup list in table, toon, or json format."""
    if fmt == "json":
        print(json.dumps(entries, indent=2))
        return
    if fmt == "toon":
        print(f"[STARTUP_APPS] Count={len(entries)}")
        for s in entries:
            print(
                f"  startup: name=\"{s['name']}\" scope={s['scope']} enabled={str(s['enabled']).lower()} "
                f"cat={s['category']} cli_toggle={str(s['can_toggle_via_cli']).lower()} cmd=\"{s['command']}\""
            )
        return
    print("\n" + "=" * 88)
    print(f" WINDOWS STARTUP ENTRIES ({len(entries)} total)")
    print("=" * 88)
    for s in entries:
        st = "ENABLED " if s["enabled"] else "DISABLED"
        toggle = " [CLI-TOGGLE]" if s["can_toggle_via_cli"] else ""
        print(f"  [{st}] {s['scope']:<14} | {s['name']} ({s['category']}){toggle}")
        if s["command"]:
            print(f"    Cmd: {s['command']}")
    print("=" * 88 + "\n")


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
            print("[ERROR] Pattern required. Example: clean-axi lock add \"secret_project*\"")
            return
        if add_locked_pattern(args.pattern):
            print(f"\n[OK] Pattern '{args.pattern}' added to persistent locklist!\n")
        else:
            print(f"\n[INFO] Pattern '{args.pattern}' is already locked or invalid.\n")
    elif action == "remove":
        if not args.pattern:
            print("[ERROR] Pattern required. Example: clean-axi lock remove \"secret_project*\"")
            return
        if remove_locked_pattern(args.pattern):
            print(f"\n[OK] Pattern '{args.pattern}' removed from persistent locklist.\n")
        else:
            print(f"\n[INFO] Pattern '{args.pattern}' not found in locklist.\n")


def handle_compact_command(args):
    """Handle in-place transparent NTFS compression."""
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
    """Handle backing up a folder to secondary drive with optional Directory Junction."""
    print(f"\n[BACKUP] Starting backup: {args.source} -> {args.dest}")
    res = backup_folder(
        source_path=args.source,
        target_ssd_path=args.dest,
        create_junction=args.link,
        delete_source=args.delete_source,
        dry_run=args.dry_run,
        permanent=args.permanent,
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
    """Audit global Python site-packages for large libraries."""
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
    if res.get("uv_installed"):
        print(" Status: 'uv' is installed. Use 'uv init' and 'uv add <pkg>' for hardlinked virtualenvs.")
    else:
        print(" Recommendation: Install 'uv' (winget install astral-sh.uv) to avoid duplicating")
        print(" heavy Python packages across projects via zero-copy hardlinks!")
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
        lock_tag = " [LOCKED]" if p.get("locked") else ""
        print(
            f" {tag:<8} | {p['name']:<24} | {p['total_size']:<10} | "
            f"{p['artifact_size']:<10} | {p['last_active']} ({p['days_inactive']}d ago){lock_tag}"
        )

    print("-" * 85)
    print(" Tip: Run 'clean-axi archive --project <name> --dry-run' before archiving to secondary drive.")
    print("=" * 85 + "\n")


def handle_archive_command(args):
    """Handle archiving a project cleanly with path traversal validation."""
    if not validate_safe_name(args.project):
        print(f"\n[ARCHIVE ERROR] Invalid project name '{args.project}'. Use a plain folder name without path separators or '..'.\n")
        sys.exit(1)

    proj_roots = get_project_dirs(args.project_dir)
    target_proj_path = None
    proj_dir = proj_roots[0]
    for root in proj_roots:
        candidate = os.path.join(root, args.project)
        if os.path.exists(candidate):
            proj_dir = root
            target_proj_path = candidate
            break
    if target_proj_path is None:
        target_proj_path = os.path.join(proj_dir, args.project)

    default_dest = args.dest if args.dest else os.path.join(proj_dir, "_ARCHIVES")

    res = archive_project(
        target_proj_path,
        default_dest,
        clean_artifacts=not args.keep_artifacts,
        create_zip=True,
        dry_run=args.dry_run,
        permanent=args.permanent,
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
    """Handle scanning Downloads, Videos, Pictures, and Projects for unorganized files."""
    data = scan_unorganized_files(project_base_dir=getattr(args, "project_dir", None))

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
        lock_badge = " [LOCKED]" if item.get("locked") else ""
        print(f"  {item['size']:<10} | {item['name']}{lock_badge}")
        print(f"   +- Path: {item['path']}")

    print("\n" + "=" * 80 + "\n")


def handle_compress_sql_command(args):
    """Handle compressing large SQL files with gzip verification."""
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
        res = compress_sql_file(
            p,
            delete_original=args.delete_original,
            dry_run=args.dry_run,
            permanent=args.permanent,
        )
        if res["status"] == "success":
            print(f" [OK] {res['file']}: {res['original_size']} -> {res['compressed_size']} ({res['savings_percent']}% saved!)")
            print(f"      Compressed: {res['compressed_path']}")
            if res.get("message"):
                print(f"      Note: {res['message']}")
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
        print(" Tip: Use 'clean-axi env set --var GRADLE_USER_HOME --val D:\\.gradle' to move cache.")
        print("=" * 80 + "\n")


def build_parser():
    """Construct the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="clean-axi",
        description="Transparent Developer, App & AI Agent Storage Hygiene Tool",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Command: scan
    scan_parser = subparsers.add_parser("scan", help="Scan storage and display reclaimable items")
    scan_parser.add_argument("--format", choices=["table", "toon", "json"], default="table", help="Output format")
    scan_parser.add_argument("--project-dir", type=str, default=None, help="Custom project workspace directory")
    scan_parser.add_argument("--min-mb", type=int, default=10, help="Minimum artifact size in MB to display")

    # Command: map (built-in disk space mapper)
    map_parser = subparsers.add_parser("map", help="Built-in multi-threaded disk usage mapper by top directories and files")
    map_parser.add_argument("path", nargs="?", default=None, help="Optional root path to map")
    map_parser.add_argument("--preset", choices=["user", "system", "all"], default="user", help="Scan preset if no path provided")
    map_parser.add_argument("--depth", type=int, default=3, help="Maximum directory depth to include")
    map_parser.add_argument("--top", type=int, default=20, help="Number of top directories to show")
    map_parser.add_argument("--min-mb", type=int, default=50, help="Minimum size in MB for large files/dirs")
    map_parser.add_argument("--size-on-disk", action="store_true", help="Measure NTFS allocated size on disk")
    map_parser.add_argument("--format", choices=["table", "toon", "json"], default="table", help="Output format")

    # Command: audit-apps
    apps_parser = subparsers.add_parser("audit-apps", help="Audit installed apps, unused apps, and bloatware (read-only)")
    apps_parser.add_argument("--unused-days", type=int, default=90, help="Inactivity threshold in days")
    apps_parser.add_argument("--bloatware-only", action="store_true", help="Only include bloatware candidates")
    apps_parser.add_argument("--format", choices=["table", "toon", "json"], default="table", help="Output format")

    # Command: audit-ram
    ram_parser = subparsers.add_parser("audit-ram", help="Audit RAM usage, hidden background apps, startup entries, and optional services")
    ram_parser.add_argument("--top", type=int, default=20, help="Number of top memory processes to show")
    ram_parser.add_argument("--min-mb", type=int, default=30, help="Minimum working set memory in MB")
    ram_parser.add_argument("--format", choices=["table", "toon", "json"], default="table", help="Output format")

    # Command: startup
    startup_parser = subparsers.add_parser("startup", help="List or reversibly toggle HKCU startup entries")
    startup_parser.add_argument("action", choices=["list", "disable", "enable"], nargs="?", default="list", help="Startup action")
    startup_parser.add_argument("name", nargs="?", default=None, help="HKCU Run startup entry name to disable/enable")
    startup_parser.add_argument("--dry-run", action="store_true", help="Preview startup change without writing Registry")
    startup_parser.add_argument("--format", choices=["table", "toon", "json"], default="table", help="Output format")

    # Command: clean
    clean_parser = subparsers.add_parser("clean", help="Clean reclaimable items with Recycle Bin safety")
    clean_parser.add_argument("--all", action="store_true", help="Clean Tier 1 safe items (add --include-tier2 for Tier 2)")
    clean_parser.add_argument("--include-tier2", action="store_true", help="Include Tier 2 items (dev artifacts, heavy AI/package caches)")
    clean_parser.add_argument("--category", choices=["apps", "agents", "projects"], help="Clean only a specific category")
    clean_parser.add_argument("--target", type=str, help="Clean a single specific item ID")
    clean_parser.add_argument("--exclude", type=str, nargs="*", default=[], help="Exclude items matching keywords")
    clean_parser.add_argument("--permanent", action="store_true", help="Permanently delete instead of moving to Recycle Bin")
    clean_parser.add_argument("--dry-run", action="store_true", help="Preview/simulate actions without deleting anything")
    clean_parser.add_argument("--verbose", action="store_true", help="Print individual cleaned files")
    clean_parser.add_argument("--project-dir", type=str, default=None, help="Custom project workspace directory")

    # Command: lock
    lock_parser = subparsers.add_parser("lock", help="Manage persistent safety locklist patterns")
    lock_parser.add_argument("action", choices=["list", "add", "remove"], nargs="?", default="list", help="Locklist action")
    lock_parser.add_argument("pattern", nargs="?", default=None, help="Pattern to add or remove")

    # Command: compact
    compact_parser = subparsers.add_parser("compact", help="Apply in-place transparent NTFS LZX compression to SDKs")
    compact_parser.add_argument("path", nargs="?", default=None, help="Target directory to compress")
    compact_parser.add_argument("--sdk", choices=["flutter", "android"], help="Auto-locate and compress a known SDK")
    compact_parser.add_argument("--algorithm", choices=["LZX", "XPRESS16K", "XPRESS4K"], default="LZX", help="Compression algorithm")
    compact_parser.add_argument("--dry-run", action="store_true", help="Estimate compression savings without executing")

    # Command: backup
    backup_parser = subparsers.add_parser("backup", help="Safely copy a folder to secondary drive with optional Junction link")
    backup_parser.add_argument("source", help="Source folder path on local drive")
    backup_parser.add_argument("dest", help="Destination path on secondary drive (e.g. D:\\BACKUP)")
    backup_parser.add_argument("--link", action="store_true", help="Replace local folder with Directory Junction")
    backup_parser.add_argument("--delete-source", action="store_true", help="Move local source to Recycle Bin after verified copy")
    backup_parser.add_argument("--permanent", action="store_true", help="Permanently delete local source instead of Recycle Bin")
    backup_parser.add_argument("--dry-run", action="store_true", help="Simulate backup without copying or deleting files")

    # Command: audit-python
    audit_py_parser = subparsers.add_parser("audit-python", help="Audit heavy global Python site-packages (>40 MB)")
    audit_py_parser.add_argument("--min-mb", type=int, default=40, help="Minimum package size in MB to display")

    # Command: stale
    stale_parser = subparsers.add_parser("stale", help="Analyze project freshness & inactivity (Git + filesystem)")
    stale_parser.add_argument("--days", type=int, default=45, help="Days threshold for a project to be considered stale")
    stale_parser.add_argument("--project-dir", type=str, default=None, help="Custom project workspace directory")

    # Command: archive
    archive_parser = subparsers.add_parser("archive", help="Clean artifacts and archive a project to zip")
    archive_parser.add_argument("--project", type=str, required=True, help="Project folder name to archive")
    archive_parser.add_argument("--dest", type=str, default=None, help="Destination directory (e.g. D:\\ARCHIVES)")
    archive_parser.add_argument("--keep-artifacts", action="store_true", help="Don't clean node_modules/target before zipping")
    archive_parser.add_argument("--permanent", action="store_true", help="Permanently delete cleaned artifacts instead of Recycle Bin")
    archive_parser.add_argument("--dry-run", action="store_true", help="Simulate archiving without modifying files")
    archive_parser.add_argument("--project-dir", type=str, default=None, help="Custom project workspace directory")

    # Command: stage
    stage_parser = subparsers.add_parser("stage", help="Scan unorganized files in Downloads, Videos, Pictures, and Projects")
    stage_parser.add_argument("--project-dir", type=str, default=None, help="Custom project workspace directory")

    # Command: triage
    triage_parser = subparsers.add_parser("triage", help="Interactive quick categorizer for unorganized files")
    triage_parser.add_argument("--external-drive", type=str, default=None, help="Secondary drive root letter (auto-detected if omitted)")

    # Command: compress-sql
    sql_parser = subparsers.add_parser("compress-sql", help="Compress raw .sql files to .sql.gz (saves ~90% space)")
    sql_parser.add_argument("--all", action="store_true", help="Compress all detected large SQL files")
    sql_parser.add_argument("--delete-original", action="store_true", help="Move raw .sql to Recycle Bin after verified gzip")
    sql_parser.add_argument("--permanent", action="store_true", help="Permanently delete raw .sql after verified gzip")
    sql_parser.add_argument("--dry-run", action="store_true", help="Simulate compression without writing files")

    # Command: env
    env_parser = subparsers.add_parser("env", help="Inspect and configure cache environment variables")
    env_parser.add_argument("action", choices=["check", "set"], nargs="?", default="check", help="Action to perform")
    env_parser.add_argument("--var", type=str, help="Environment variable name (e.g. GRADLE_USER_HOME)")
    env_parser.add_argument("--val", type=str, help="Value/path for the environment variable")

    # Command: status
    subparsers.add_parser("status", help="Quick disk usage summary across all mounted drives")

    # Command: old-files
    old_parser = subparsers.add_parser("old-files", help="Scan old personal files with LZMA compression savings estimates")
    old_parser.add_argument("--days", type=int, default=90, help="Minimum file age in days (mtime)")
    old_parser.add_argument("--min-mb", type=int, default=20, help="Minimum file size in MB")
    old_parser.add_argument("--top", type=int, default=20, help="Maximum items per section")
    old_parser.add_argument("--format", choices=["table", "toon", "json"], default="table", help="Output format")

    # Command: cold-archive
    cold_parser = subparsers.add_parser("cold-archive", help="Bundle selected old files/folders into a single verified .tar.xz archive")
    cold_parser.add_argument("paths", nargs="+", help="File or folder paths to archive")
    cold_parser.add_argument("--dest", type=str, default=None, help="Output folder (default: Documents\\_COLD_BACKUPS)")
    cold_parser.add_argument("--name", type=str, default=None, help="Archive filename (default: YYYYMMDD-cold-backup.tar.xz)")
    cold_parser.add_argument("--remove-originals", action="store_true", help="Move unlocked originals to Recycle Bin after verification")
    cold_parser.add_argument("--permanent", action="store_true", help="Permanently delete originals instead of Recycle Bin")
    cold_parser.add_argument("--dry-run", action="store_true", help="Estimate compressed size and preview without creating archive")

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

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

    elif args.command == "map":
        roots = [args.path] if args.path else None
        map_data = map_disk_usage(
            root_paths=roots,
            max_depth=args.depth,
            top_dirs=args.top,
            min_size_mb=args.min_mb,
            preset=args.preset,
            use_size_on_disk=args.size_on_disk,
        )
        _print_map_output(map_data, args.format)

    elif args.command == "audit-apps":
        audit_data = audit_installed_apps(
            unused_days=args.unused_days,
            bloatware_only=args.bloatware_only,
        )
        _print_app_audit_output(audit_data, args.format)

    elif args.command == "audit-ram":
        ram_data = audit_ram_and_background(top_n=args.top, min_mb=args.min_mb)
        _print_ram_audit_output(ram_data, args.format)

    elif args.command == "startup":
        if args.action == "list":
            entries = scan_startup_entries()
            _print_startup_list(entries, args.format)
        else:
            if not args.name:
                print(f"[ERROR] Startup entry name required for 'startup {args.action}'.")
                sys.exit(1)
            res = set_hkcu_startup_enabled(
                args.name,
                enabled=(args.action == "enable"),
                dry_run=args.dry_run,
            )
            print(f"\n[{res['status'].upper()}] {res['message']}\n")
            if res["status"] in {"error", "blocked"}:
                sys.exit(1)

    elif args.command == "status":
        drives = get_available_drives()
        for drv in drives:
            print(f"{drv['drive']} Free: {drv['free']} / {drv['total']} ({drv['used_percent']}% used)")

    elif args.command == "old-files":
        old_data = scan_old_files(
            older_than_days=args.days,
            min_size_mb=args.min_mb,
            max_items=args.top,
        )
        if args.format == "json":
            print(json.dumps(old_data, indent=2))
        elif args.format == "toon":
            print(
                f"[OLD_FILES] ThresholdDays={old_data['older_than_days']} MinMB={old_data['min_size_mb']} "
                f"Total={old_data['total_size']} Compressible={old_data['compressible_size']} "
                f"EstCompressed={old_data['compressible_est_compressed']} EstSavings={old_data['compressible_est_savings']} "
                f"AlreadyCompressed={old_data['already_compressed_size']} OldFolders={old_data.get('old_folders_count', 0)}"
            )
            print(f"[COMPRESSIBLE] Count={len(old_data['compressible_files'])}")
            for f in old_data["compressible_files"]:
                lock_str = " locked=true" if f["locked"] else ""
                print(
                    f"  file: size={f['size']} est_compressed={f['est_compressed']} est_savings={f['est_savings']} "
                    f"days_old={f['days_old']} level={f['compressibility']} path=\"{f['path']}\"{lock_str}"
                )
            print(f"[ALREADY_COMPRESSED] Count={len(old_data['already_compressed_files'])}")
            for f in old_data["already_compressed_files"]:
                lock_str = " locked=true" if f["locked"] else ""
                print(
                    f"  file: size={f['size']} days_old={f['days_old']} note=\"{f['note']}\" "
                    f"path=\"{f['path']}\"{lock_str}"
                )
            print(f"[OLD_FOLDERS] Count={len(old_data.get('old_folders', []))}")
            for fld in old_data.get("old_folders", []):
                lock_str = " locked=true" if fld["locked"] else ""
                print(
                    f"  folder: size={fld['size']} files={fld['file_count']} days_old={fld['days_old']} "
                    f"est_compressed={fld['est_compressed']} est_savings={fld['est_savings']} "
                    f"savings_pct={fld['est_savings_pct']}% media_pct={fld['media_pct']}% "
                    f"rec=\"{fld['recommendation']}\" path=\"{fld['path']}\"{lock_str}"
                )
        else:
            print("\n" + "=" * 92)
            print(
                f" OLD FILES SCAN (>{old_data['older_than_days']}d, >={old_data['min_size_mb']} MB) | "
                f"Total: {old_data['total_size']}"
            )
            print(
                f" Compressible: {old_data['compressible_size']} -> Est. Compressed: "
                f"{old_data['compressible_est_compressed']} (Est. Save: {old_data['compressible_est_savings']})"
            )
            print("=" * 92)
            print("\n[ 1. COMPRESSIBLE OLD FILES (Good candidates for cold-archive) ]")
            print("-" * 92)
            if not old_data["compressible_files"]:
                print("  (No compressible old files found)")
            for f in old_data["compressible_files"]:
                lock_badge = " [LOCKED]" if f["locked"] else ""
                print(
                    f"  {f['size']:<10} -> ~{f['est_compressed']:<10} (Save {f['est_savings']}) | "
                    f"{f['days_old']}d old | {f['path']}{lock_badge}"
                )
            print("\n[ 2. ALREADY-COMPRESSED MEDIA / ARCHIVES (Low compression savings) ]")
            print("-" * 92)
            if not old_data["already_compressed_files"]:
                print("  (No old media/archive files found)")
            for f in old_data["already_compressed_files"]:
                lock_badge = " [LOCKED]" if f["locked"] else ""
                print(f"  {f['size']:<10} | {f['days_old']}d old | {f['path']}{lock_badge}")
            print(f"\n[ 3. OLD FOLDERS (Many small/medium files inactive > {old_data['older_than_days']}d) ]")
            print("-" * 92)
            if not old_data.get("old_folders"):
                print("  (No inactive old folders found above threshold)")
            for fld in old_data.get("old_folders", []):
                lock_badge = " [LOCKED]" if fld["locked"] else ""
                print(
                    f"  {fld['size']:<10} ({fld['file_count']} files) -> ~{fld['est_compressed']:<10} "
                    f"(Save {fld['est_savings']} / {fld['est_savings_pct']}%) | {fld['days_old']}d old | {fld['path']}{lock_badge}"
                )
                print(f"    Rec: {fld['recommendation']}")
            print("\nTip: Sort & delete unneeded files first, then run 'clean-axi cold-archive <paths...> --remove-originals --dry-run'.")
            print("=" * 92 + "\n")

    elif args.command == "cold-archive":
        res = create_cold_archive(
            paths=args.paths,
            dest_dir=args.dest,
            archive_name=args.name,
            remove_originals=args.remove_originals,
            dry_run=args.dry_run,
            permanent=args.permanent,
        )
        print("\n" + "=" * 70)
        if res["status"] == "dry_run":
            print(res["message"])
            if res.get("locked_skipped"):
                print(f"  Note: {len(res['locked_skipped'])} locked item(s) will be copied but NOT removed.")
        elif res["status"] == "success":
            print(f" [COLD ARCHIVE SUCCESS] {res['archive_path']}")
            print(f"   Original Size:   {res['original_size']}")
            print(f"   Compressed Size: {res['archive_size']} (Saved {res['saved_size']} / {res['savings_percent']}%)")
            print(f"   Originals Moved: {res['removed_count']} item(s)")
            if res.get("locked_kept"):
                print(f"   Locked Kept:     {len(res['locked_kept'])} item(s) untouched")
        else:
            print(f" [COLD ARCHIVE ERROR] {res.get('message')}")
        print("=" * 70 + "\n")
        if res["status"] == "error":
            sys.exit(1)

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
            if not args.include_tier2:
                skipped_t2 = [i for i in items_to_clean if i.get("risk_tier") != "tier1_safe"]
                if skipped_t2:
                    print(f"[INFO] Skipping {len(skipped_t2)} Tier 2 item(s) in '{args.category}'. Pass --include-tier2 after confirming with user.")
                items_to_clean = [i for i in items_to_clean if i.get("risk_tier") == "tier1_safe"]
            if not items_to_clean:
                print(f"[INFO] Category '{args.category}' has no eligible items.")
                sys.exit(0)
        elif args.all:
            if args.include_tier2:
                items_to_clean = all_items
            else:
                skipped_t2 = [i for i in all_items if i.get("risk_tier") != "tier1_safe"]
                if skipped_t2:
                    print(f"[INFO] --all targets Tier 1 safe items only (skipping {len(skipped_t2)} Tier 2 item(s); pass --include-tier2 to include them).")
                items_to_clean = [i for i in all_items if i.get("risk_tier") == "tier1_safe"]
        else:
            print("[INFO] No target or category specified. Running in preview mode (--dry-run) for Tier 1 safe items:")
            items_to_clean = [i for i in all_items if i.get("risk_tier") == "tier1_safe"]
            args.dry_run = True

        filtered = []
        for item in items_to_clean:
            if item.get("locked") or is_path_locked(item["path"], custom_excludes=args.exclude):
                print(f" [LOCKED VAULT] Skipping protected item: {item['name']} ({item['path']})")
            else:
                filtered.append(item)
        items_to_clean = filtered

        if not items_to_clean:
            print("[INFO] No eligible items to clean (all protected by locklist or already clean).")
            sys.exit(0)

        execute_cleaning(
            items_to_clean,
            dry_run=args.dry_run,
            verbose=args.verbose,
            permanent=args.permanent,
            custom_excludes=args.exclude,
        )


if __name__ == "__main__":
    main()
