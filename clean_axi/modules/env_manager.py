import os
import subprocess

ENV_TARGETS = {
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
    if var_name not in ENV_TARGETS:
        return {"status": "error", "message": f"Unsupported variable: {var_name}"}

    ps_command = f"[System.Environment]::SetEnvironmentVariable('{var_name}', '{value}', 'User')"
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
                "variable": var_name,
                "value": value,
                "message": f"Successfully set {var_name}={value} in Windows User Environment!"
            }
        else:
            return {"status": "error", "message": proc.stderr.strip()}
    except Exception as e:
        return {"status": "error", "message": str(e)}
