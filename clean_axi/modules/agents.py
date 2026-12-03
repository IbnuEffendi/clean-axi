import os
from clean_axi.core.utils import format_size, get_dir_size


def get_agent_targets():
    """Return standard definitions of AI agent, MCP, and CLI tool caches."""
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    user_profile = os.environ.get("USERPROFILE", "")

    return [
        {
            "id": "playwright_browsers",
            "name": "Playwright Headless Browsers",
            "category": "agents",
            "path": os.path.join(local_app_data, "ms-playwright"),
            "description": "Chromium/Firefox binaries downloaded by AI browser agents and Playwright MCP",
            "impact": "Headless browser binaries must be re-downloaded via playwright install when needed",
            "safe": False,
            "risk_tier": "tier2_confirm",
            "recommended_action": "confirm_delete",
        },
        {
            "id": "npm_cache",
            "name": "NPM / NPX Execution Cache",
            "category": "agents",
            "path": os.path.join(local_app_data, "npm-cache"),
            "description": "Cached packages from npx one-off executions and npm installs",
            "impact": "Low impact; does not break existing node_modules, only requires internet for future npm/npx installs",
            "safe": False,
            "risk_tier": "tier2_confirm",
            "recommended_action": "confirm_delete",
        },
        {
            "id": "pip_cache",
            "name": "Python Pip Wheel Cache",
            "category": "agents",
            "path": os.path.join(local_app_data, "pip", "cache"),
            "description": "Cached python wheels and tarballs from pip install commands",
            "impact": "Low impact; does not break existing .venv, only requires internet for future pip installs",
            "safe": False,
            "risk_tier": "tier2_confirm",
            "recommended_action": "confirm_delete",
        },
        {
            "id": "huggingface_models",
            "name": "HuggingFace AI Model Weights",
            "category": "agents",
            "path": os.path.join(user_profile, ".cache", "huggingface"),
            "description": "Downloaded transformer models and AI weights (consider moving via HF_HOME instead of deleting)",
            "impact": "High impact; local AI models will be removed and must be re-downloaded (consider moving via HF_HOME)",
            "safe": False,
            "risk_tier": "tier2_confirm",
            "recommended_action": "relocate_env_or_move",
        },
        {
            "id": "zed_agent_runtimes",
            "name": "Zed Editor Agent Runtimes",
            "category": "agents",
            "path": os.path.join(local_app_data, "Zed", "external_agents"),
            "description": "Installed node dependencies for Zed external AI agents",
            "impact": "Zed external agent adapters will be re-downloaded automatically next time Zed opens an agent",
            "safe": False,
            "risk_tier": "tier2_confirm",
            "recommended_action": "confirm_delete",
        },
    ]


def scan_agent_brain():
    """
    Scan .gemini agent brain directories for orphaned build artifacts
    such as scratch/target folders left behind by coding agents.
    """
    user_profile = os.environ.get("USERPROFILE", "")
    brain_dirs = [
        ("antigravity", os.path.join(user_profile, ".gemini", "antigravity", "brain")),
        ("antigravity_cli", os.path.join(user_profile, ".gemini", "antigravity-cli", "brain")),
    ]
    orphaned_items = []

    for label, brain_dir in brain_dirs:
        if not os.path.exists(brain_dir):
            continue
        try:
            with os.scandir(brain_dir) as sessions:
                for session in sessions:
                    if not session.is_dir():
                        continue
                    scratch_dir = os.path.join(session.path, "scratch")
                    if not os.path.exists(scratch_dir):
                        continue
                    for artifact_name in ["target", "node_modules", ".venv", "build"]:
                        art_path = os.path.join(scratch_dir, artifact_name)
                        if os.path.exists(art_path):
                            size_bytes, file_count = get_dir_size(art_path)
                            if size_bytes > 5 * 1024 * 1024:
                                orphaned_items.append({
                                    "id": f"brain_{label}_{session.name[:8]}_{artifact_name}",
                                    "name": f"Agent Scratch ({session.name[:8]}.../{artifact_name})",
                                    "category": "agents",
                                    "path": art_path,
                                    "description": "Orphaned build folder inside agent session scratch",
                                    "safe": True,
                                    "risk_tier": "tier1_safe",
                                    "recommended_action": "delete_recycle",
                                    "size_bytes": size_bytes,
                                    "size": format_size(size_bytes),
                                    "file_count": file_count,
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
        if path and os.path.exists(path):
            size_bytes, file_count = get_dir_size(path)
            if size_bytes > 0:
                results.append({
                    "id": t["id"],
                    "name": t["name"],
                    "category": t["category"],
                    "path": path,
                    "description": t["description"],
                    "impact": t.get("impact", ""),
                    "safe": t["safe"],
                    "risk_tier": t["risk_tier"],
                    "recommended_action": t["recommended_action"],
                    "size_bytes": size_bytes,
                    "size": format_size(size_bytes),
                    "file_count": file_count,
                })

    results.extend(scan_agent_brain())
    return results
