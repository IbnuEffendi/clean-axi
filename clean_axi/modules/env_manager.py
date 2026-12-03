import ctypes
import os

if os.name == "nt":
    import winreg
else:
    winreg = None


ENV_TARGETS = {
    "GRADLE_USER_HOME": {
        "name": "Gradle Build & Dependency Cache",
        "default_location": os.path.join(os.environ.get("USERPROFILE", ""), ".gradle"),
        "description": "Directory where Gradle stores wrapper and jar caches. Move to secondary drive to save 3+ GB on C:.",
    },
    "HF_HOME": {
        "name": "HuggingFace Model Cache",
        "default_location": os.path.join(os.environ.get("USERPROFILE", ""), ".cache", "huggingface"),
        "description": "Directory where AI model weights are cached. Move to secondary drive to save 10+ GB on C:.",
    },
    "OLLAMA_MODELS": {
        "name": "Ollama Local LLM Weights",
        "default_location": os.path.join(os.environ.get("USERPROFILE", ""), ".ollama", "models"),
        "description": "Directory where Ollama stores local LLM GGUF weights. Relocate to secondary drive to free tens of GB.",
    },
    "UV_CACHE_DIR": {
        "name": "uv Python Package Cache",
        "default_location": os.path.join(os.environ.get("LOCALAPPDATA", ""), "uv", "cache"),
        "description": "Hardlink package cache used by uv. Move to same drive as projects or secondary SSD.",
    },
    "CARGO_TARGET_DIR": {
        "name": "Rust Unified Target Directory",
        "default_location": "Per-project ./target folder",
        "description": "Unified location for Rust build artifacts instead of duplicating in every project.",
    },
    "CARGO_HOME": {
        "name": "Rust Package & Registry Cache",
        "default_location": os.path.join(os.environ.get("USERPROFILE", ""), ".cargo"),
        "description": "Location of downloaded crates and registry cache.",
    },
    "PLAYWRIGHT_BROWSERS_PATH": {
        "name": "Playwright Browser Binaries",
        "default_location": os.path.join(os.environ.get("LOCALAPPDATA", ""), "ms-playwright"),
        "description": "Location of browser binaries downloaded by Playwright/MCP agents.",
    },
}


def inspect_environment_variables():
    """
    Check the status of storage-heavy environment variables.
    Returns status of whether they are customized or using default C: paths.
    """
    results = []
    for var_name, meta in ENV_TARGETS.items():
        current_val = os.environ.get(var_name, None)
        results.append({
            "variable": var_name,
            "name": meta["name"],
            "current_value": current_val if current_val else "(Not set - using default C: path)",
            "is_set": current_val is not None,
            "default_path": meta["default_location"],
            "description": meta["description"],
        })
    return results


def _broadcast_env_change():
    """Notify Windows Explorer and running apps of HKCU\\Environment change."""
    if os.name != "nt":
        return
    try:
        hwnd_broadcast = 0xFFFF
        wm_settingchange = 0x001A
        smto_abortifhung = 0x0002
        ctypes.windll.user32.SendMessageTimeoutW(
            hwnd_broadcast,
            wm_settingchange,
            0,
            ctypes.c_wchar_p("Environment"),
            smto_abortifhung,
            2000,
            None,
        )
    except Exception:
        pass


def set_user_environment_variable(var_name, value):
    """
    Set a permanent Windows User Environment Variable directly via winreg
    (HKCU\\Environment) without spawning any shell or PowerShell process.
    """
    var_upper = var_name.upper().strip() if isinstance(var_name, str) else ""
    if var_upper not in ENV_TARGETS:
        return {
            "status": "error",
            "message": f"Unsupported variable: {var_name}. Supported: {list(ENV_TARGETS.keys())}",
        }

    if not isinstance(value, str) or not value.strip():
        return {"status": "error", "message": "Environment variable value cannot be empty."}

    if any(ch in value for ch in ("\r", "\n", "\x00")):
        return {"status": "error", "message": "Invalid control characters in environment value."}

    clean_val = value.strip()
    if winreg is None:
        return {"status": "error", "message": "Registry environment management is only supported on Windows."}

    drive, _ = os.path.splitdrive(clean_val)
    warning = None
    if drive and not os.path.exists(drive + "\\"):
        warning = f"Warning: Target drive {drive}\\ is not currently mounted."

    reg_type = winreg.REG_EXPAND_SZ if "%" in clean_val else winreg.REG_SZ

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, var_upper, 0, reg_type, clean_val)
        _broadcast_env_change()
        os.environ[var_upper] = clean_val
        msg = f"Successfully set {var_upper}={clean_val} in HKCU\\Environment."
        if warning:
            msg = f"{msg} ({warning})"
        return {
            "status": "success",
            "variable": var_upper,
            "value": clean_val,
            "warning": warning,
            "message": msg,
        }
    except Exception as e:
        return {"status": "error", "message": f"Failed to write registry environment variable: {e}"}
