import ctypes
from ctypes import wintypes
import os
import shutil
import stat
import subprocess


FILE_ATTRIBUTE_REPARSE_POINT = 0x0400
FO_DELETE = 3
FOF_SILENT = 0x0004
FOF_NOCONFIRMATION = 0x0010
FOF_ALLOWUNDO = 0x0040
FOF_NOERRORUI = 0x0400


class SHFILEOPSTRUCTW(ctypes.Structure):
    """Win32 SHFILEOPSTRUCTW structure for Recycle Bin operations."""

    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", ctypes.c_uint),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", wintypes.WORD),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


def is_junction_or_symlink(path):
    """Return True if path is a symlink, Windows NTFS junction, or reparse point."""
    if not path:
        return False
    try:
        if os.path.islink(path):
            return True
        isjunction_fn = getattr(os.path, "isjunction", None)
        if isjunction_fn and isjunction_fn(path):
            return True
        st = os.lstat(path)
        attrs = getattr(st, "st_file_attributes", 0)
        if attrs & FILE_ATTRIBUTE_REPARSE_POINT:
            return True
        if stat.S_ISLNK(st.st_mode):
            return True
    except OSError:
        return False
    return False


def _normalize_win_path(path):
    """Normalize a path to an absolute lowercased form without trailing slash (except drive root)."""
    norm = os.path.abspath(os.path.normpath(path)).lower()
    if len(norm) > 3 and norm.endswith(("\\", "/")):
        norm = norm.rstrip("\\/")
    return norm


def is_subpath(child, parent):
    """Return True if child is equal to or inside parent directory."""
    if not child or not parent:
        return False
    try:
        c = _normalize_win_path(child)
        p = _normalize_win_path(parent)
        return os.path.commonpath([c, p]) == p
    except ValueError:
        return False


def is_protected_system_path(path):
    """
    Return True if path points to a drive root, Windows OS directory,
    or critical top-level user/system root that must never be wiped or moved.
    Subdirectories inside AppData\\Local\\Temp or AppData\\Local\\Spotify\\Data are allowed.
    """
    if not path:
        return True

    norm = _normalize_win_path(path)
    # Drive root like C:\ or D:\
    if os.path.dirname(norm) == norm:
        return True

    sys_drive = os.environ.get("SystemDrive", "C:").lower().rstrip("\\/")
    windows_dir = _normalize_win_path(os.environ.get("SystemRoot", f"{sys_drive}\\Windows"))

    # Windows OS directory and everything inside it
    if is_subpath(norm, windows_dir):
        return True

    # Special protected Windows volume/system folders (exact or children)
    special_subtrees = [
        f"{sys_drive}\\system volume information",
        f"{sys_drive}\\$recycle.bin",
        f"{sys_drive}\\recovery",
    ]
    for subtree in special_subtrees:
        if is_subpath(norm, subtree):
            return True

    # Exact top-level system roots (never delete/move the root itself)
    exact_protected = {
        f"{sys_drive}\\program files",
        f"{sys_drive}\\program files (x86)",
        f"{sys_drive}\\programdata",
        f"{sys_drive}\\users",
    }

    user_profile = os.environ.get("USERPROFILE", "")
    if user_profile:
        up = _normalize_win_path(user_profile)
        exact_protected.update({
            up,
            os.path.join(up, "appdata"),
            os.path.join(up, "appdata", "local"),
            os.path.join(up, "appdata", "roaming"),
            os.path.join(up, "appdata", "locallow"),
            os.path.join(up, "documents"),
            os.path.join(up, "desktop"),
            os.path.join(up, "downloads"),
            os.path.join(up, "pictures"),
            os.path.join(up, "videos"),
        })

    return norm in exact_protected


def validate_safe_name(name):
    """Validate a single folder/project name to block path traversal or drive specs."""
    if not name or not isinstance(name, str):
        return False
    stripped = name.strip()
    if not stripped or stripped in {".", ".."}:
        return False
    if any(ch in name for ch in ("/", "\\", ":", "\x00")):
        return False
    if ".." in name:
        return False
    return True


def move_to_recycle_bin(path):
    """
    Move a file or directory to the Windows Recycle Bin using SHFileOperationW.
    Returns (success: bool, error_message: str).
    """
    if not path or not os.path.exists(path):
        return False, f"Path does not exist: {path}"
    if is_protected_system_path(path):
        return False, f"Blocked protected system path: {path}"
    if is_junction_or_symlink(path):
        return False, f"Blocked junction/symlink target: {path}"

    if os.name != "nt":
        return False, "Recycle Bin via SHFileOperationW is only supported on Windows"

    abs_path = os.path.abspath(os.path.normpath(path))
    p_from = abs_path + "\0\0"
    flags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_NOERRORUI | FOF_SILENT

    op = SHFILEOPSTRUCTW()
    op.hwnd = None
    op.wFunc = FO_DELETE
    op.pFrom = ctypes.c_wchar_p(p_from)
    op.pTo = None
    op.fFlags = flags
    op.fAnyOperationsAborted = False
    op.hNameMappings = None
    op.lpszProgressTitle = None

    try:
        res = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    except Exception as e:
        return False, f"SHFileOperationW invocation failed: {e}"

    if res == 0 and not op.fAnyOperationsAborted:
        return True, ""
    return False, f"SHFileOperationW failed with code {res}"


def create_directory_junction(link_path, target_path):
    """
    Create an NTFS Directory Junction safely without cmd /c string interpolation.
    Passes paths via dedicated environment variables to PowerShell New-Item.
    Returns (success: bool, error_message: str).
    """
    if not link_path or not target_path:
        return False, "Both link_path and target_path are required"
    if any(ch in link_path or ch in target_path for ch in ("\r", "\n", "\x00")):
        return False, "Invalid control characters in junction path"

    abs_link = os.path.abspath(os.path.normpath(link_path))
    abs_target = os.path.abspath(os.path.normpath(target_path))

    if os.path.exists(abs_link):
        return False, f"Junction link path already exists: {abs_link}"
    if not os.path.isdir(abs_target):
        return False, f"Junction target directory does not exist: {abs_target}"

    env = os.environ.copy()
    env["CLEAN_AXI_LINK"] = abs_link
    env["CLEAN_AXI_TARGET"] = abs_target

    ps_cmd = (
        "New-Item -ItemType Junction -Path $env:CLEAN_AXI_LINK "
        "-Target $env:CLEAN_AXI_TARGET -ErrorAction Stop | Out-Null"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if res.returncode == 0 and is_junction_or_symlink(abs_link):
            return True, ""
        err = res.stderr.strip() or res.stdout.strip() or f"Exit code {res.returncode}"
        return False, err
    except Exception as e:
        return False, str(e)


def get_running_process_paths():
    """
    Return a set of lowercased executable paths for currently running processes.
    Gracefully returns an empty set if inspection fails.
    """
    if os.name != "nt":
        return set()
    ps_cmd = (
        "Get-Process | Where-Object { $_.Path } | "
        "Select-Object -ExpandProperty Path"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if res.returncode != 0:
            return set()
        return {
            _normalize_win_path(line.strip())
            for line in res.stdout.splitlines()
            if line.strip()
        }
    except Exception:
        return set()


def is_dir_in_use_by_process(dir_path, running_paths):
    """Return True if any running process executable resides inside dir_path."""
    if not dir_path or not running_paths:
        return False
    for proc_path in running_paths:
        if is_subpath(proc_path, dir_path):
            return True
    return False


def delete_directory_tree(path):
    """
    Permanently delete a directory tree while collecting errors instead of hiding them.
    Returns (success: bool, errors: list[str]).
    """
    errors = []

    def _on_error(func, failed_path, exc_info):
        exc = exc_info[1] if isinstance(exc_info, tuple) else exc_info
        errors.append(f"{failed_path}: {exc}")

    try:
        if hasattr(shutil, "rmtree"):
            # Python 3.12+ supports onexc, older versions use onerror
            import inspect
            sig = inspect.signature(shutil.rmtree)
            if "onexc" in sig.parameters:
                shutil.rmtree(path, onexc=_on_error)
            else:
                shutil.rmtree(path, onerror=_on_error)
    except Exception as e:
        errors.append(str(e))

    return len(errors) == 0, errors
