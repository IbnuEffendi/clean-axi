import os
import shutil
import subprocess
from clean_axi.core.safety import is_junction_or_symlink, is_protected_system_path
from clean_axi.core.utils import format_size, get_dir_size


def find_sdk_path(sdk_name):
    """Attempt to locate common SDK paths."""
    sdk_name = sdk_name.lower()
    if sdk_name == "flutter":
        common_paths = [
            "C:\\data\\flutter",
            "C:\\src\\flutter",
            "C:\\flutter",
            os.path.expanduser("~/flutter"),
        ]
        for p in common_paths:
            if os.path.exists(p) and os.path.exists(os.path.join(p, "bin", "flutter")):
                return p
        flutter_bin = shutil.which("flutter")
        if flutter_bin:
            bin_dir = os.path.dirname(flutter_bin)
            return os.path.dirname(bin_dir)
    elif sdk_name == "android":
        local_sdk = os.path.join(os.environ.get("USERPROFILE", ""), "AppData", "Local", "Android", "Sdk")
        if os.path.exists(local_sdk):
            return local_sdk
    return None


def compress_path_lzx(target_path, algorithm="LZX", dry_run=False):
    """
    Apply Windows NTFS CompactOS compression (LZX) to shrink static SDKs or
    runtimes in-place without breaking execution or moving files.
    Measures true size-on-disk before and after compression.
    """
    if not target_path or not os.path.exists(target_path):
        return {
            "status": "error",
            "message": f"Path not found: {target_path}",
        }

    if is_protected_system_path(target_path):
        return {
            "status": "error",
            "message": f"Blocked protected system path: {target_path}",
        }

    if is_junction_or_symlink(target_path):
        return {
            "status": "error",
            "message": f"Blocked junction or symlink target: {target_path}",
        }

    initial_bytes, _ = get_dir_size(target_path, use_size_on_disk=True)

    if dry_run:
        est_compressed = int(initial_bytes * 0.55)
        return {
            "status": "dry_run",
            "path": target_path,
            "initial_size": format_size(initial_bytes),
            "est_compressed": format_size(est_compressed),
            "est_savings": format_size(max(0, initial_bytes - est_compressed)),
            "message": f"[DRY RUN] Would compress {target_path} using NTFS {algorithm} (Est. save ~45%)",
        }

    cmd = ["compact.exe", "/C", f"/S:{target_path}", "/A", "/I", "/Q", f"/EXE:{algorithm}", "*"]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            err = res.stderr.strip() or res.stdout.strip() or f"Exit code {res.returncode}"
            return {
                "status": "error",
                "message": f"compact.exe failed ({res.returncode}): {err}",
            }

        final_bytes, _ = get_dir_size(target_path, use_size_on_disk=True)
        saved_bytes = max(0, initial_bytes - final_bytes)

        return {
            "status": "success",
            "path": target_path,
            "algorithm": algorithm,
            "initial_size": format_size(initial_bytes),
            "final_size": format_size(final_bytes),
            "saved_bytes": saved_bytes,
            "saved_size": format_size(saved_bytes),
            "output": res.stdout,
            "message": (
                f"Successfully applied NTFS {algorithm} compression to {target_path}: "
                f"{format_size(initial_bytes)} -> {format_size(final_bytes)} (Saved {format_size(saved_bytes)})."
            ),
        }
    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to execute compact.exe: {str(e)}",
        }
