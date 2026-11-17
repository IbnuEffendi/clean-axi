import os
from clean_axi.core.utils import get_dir_size, format_size

def get_agent_targets():
    """Returns standard definitions of AI agent, MCP, and CLI tool caches."""
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    user_profile = os.environ.get("USERPROFILE", "")

    return [
        {
            "id": "playwright_browsers",
            "name": "Playwright Headless Browsers",
            "category": "agents",
            "path": os.path.join(local_app_data, "ms-playwright"),
            "description": "Chromium/Firefox binaries downloaded by AI browser agents and Playwright MCP",
            "safe": True
        },
        {
            "id": "npm_cache",
            "name": "NPM / NPX Execution Cache",
            "category": "agents",
            "path": os.path.join(local_app_data, "npm-cache"),
            "description": "Cached packages from npx one-off executions and npm installs",
            "safe": True
        },
        {
            "id": "pip_cache",
            "name": "Python Pip Wheel Cache",
            "category": "agents",
            "path": os.path.join(local_app_data, "pip", "cache"),
            "description": "Cached python wheels and tarballs from pip install commands",
            "safe": True
        },
        {
            "id": "huggingface_models",
            "name": "HuggingFace AI Model Weights",
            "category": "agents",
            "path": os.path.join(user_profile, ".cache", "huggingface"),
            "description": "Downloaded transformer models and AI weights from huggingface_hub",
            "safe": True
        },
        {
            "id": "zed_agent_runtimes",
            "name": "Zed Editor Agent Runtimes",
            "category": "agents",
            "path": os.path.join(local_app_data, "Zed", "external_agents"),
            "description": "Installed node dependencies for Zed external AI agents",
            "safe": True
        }
    ]

def scan_agent_brain():
    """
    Specifically scan .gemini agent brain directories for orphaned build artifacts
    such as scratch/target folders left behind by coding agents.
    """
    user_profile = os.environ.get("USERPROFILE", "")
    brain_dir = os.path.join(user_profile, ".gemini", "antigravity-cli", "brain")
    orphaned_items = []

    if not os.path.exists(brain_dir):
        return orphaned_items

    try:
        with os.scandir(brain_dir) as sessions:
            for session in sessions:
                if session.is_dir():
                    scratch_dir = os.path.join(session.path, "scratch")
                    if os.path.exists(scratch_dir):
                        # Check for build artifacts in scratch
                        for artifact_name in ["target", "node_modules", ".venv", "build"]:
                            art_path = os.path.join(scratch_dir, artifact_name)
                            if os.path.exists(art_path):
                                size_bytes, file_count = get_dir_size(art_path)
                                if size_bytes > 5 * 1024 * 1024: # > 5 MB
                                    orphaned_items.append({
                                        "id": f"brain_scratch_{session.name[:8]}_{artifact_name}",
                                        "name": f"Agent Scratch ({session.name[:8]}.../{artifact_name})",
                                        "category": "agents",
                                        "path": art_path,
                                        "description": f"Orphaned build folder inside agent session scratch",
                                        "safe": True,
                                        "size_bytes": size_bytes,
                                        "size": format_size(size_bytes),
                                        "file_count": file_count
                                    })
    except (PermissionError, OSError):
        pass

    return orphaned_items

def scan_agents():
    """Scan and compute real-time sizes for agent targets."""
    targets = get_agent_targets()
    results = []
    for t in targets:
        path = t["path"]
        if os.path.exists(path):
            size_bytes, file_count = get_dir_size(path)
            if size_bytes > 0:
                results.append({
                    "id": t["id"],
                    "name": t["name"],
                    "category": t["category"],
                    "path": path,
                    "description": t["description"],
                    "safe": t["safe"],
                    "size_bytes": size_bytes,
                    "size": format_size(size_bytes),
                    "file_count": file_count
                })

    # Add orphaned agent brain scratch items
    results.extend(scan_agent_brain())
    return results
