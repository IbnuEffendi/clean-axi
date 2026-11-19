import os
import subprocess

ENV_TARGETS = {
    "GRADLE_USER_HOME": {
        "name": "Gradle Build & Dependency Cache",
        "default_location": os.path.join(os.environ.get("USERPROFILE", ""), ".gradle"),
        "description": "Directory where Gradle stores wrapper and jar caches. Move to external SSD to save 3+ GB on C:."
    },
    "HF_HOME": {
        "name": "HuggingFace Model Cache",
        "default_location": os.path.join(os.environ.get("USERPROFILE", ""), ".cache", "huggingface"),
        "description": "Directory where AI model weights are cached. Move to SSD to save 10+ GB on C:."
    },
    "CARGO_TARGET_DIR": {
        "name": "Rust Unified Target Directory",
        "default_location": "Per-project ./target folder",
        "description": "Unified location for Rust build artifacts instead of duplicating in every project."
    },
    "CARGO_HOME": {
        "name": "Rust Package & Registry Cache",
        "default_location": os.path.join(os.environ.get("USERPROFILE", ""), ".cargo"),
        "description": "Location of downloaded crates and registry cache."
    },
    "PLAYWRIGHT_BROWSERS_PATH": {
        "name": "Playwright Browser Binaries",
        "default_location": os.path.join(os.environ.get("LOCALAPPDATA", ""), "ms-playwright"),
        "description": "Location of browser binaries downloaded by Playwright/MCP agents."
    }
}

def inspect_environment_variables():
    """
    Checks the status of storage-heavy environment variables.
    Returns status of whether they are customized or polluting C:.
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
            "description": meta["description"]
        })
    return results

def set_user_environment_variable(var_name, value):
    """
    Sets a permanent Windows User Environment Variable using PowerShell.
    Does not require Administrator privileges.
    """
    var_upper = var_name.upper()
    if var_upper not in ENV_TARGETS:
        return {"status": "error", "message": f"Unsupported variable: {var_name}. Supported: {list(ENV_TARGETS.keys())}"}

    ps_command = f"[System.Environment]::SetEnvironmentVariable('{var_upper}', '{value}', 'User')"
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_command],
            capture_output=True,
            text=True,
            timeout=5
        )
        if proc.returncode == 0:
            return {
                "status": "success",
                "variable": var_upper,
                "value": value,
                "message": f"Successfully set {var_upper}={value} in Windows User Environment!"
            }
        else:
            return {"status": "error", "message": proc.stderr.strip()}
    except Exception as e:
        return {"status": "error", "message": str(e)}
