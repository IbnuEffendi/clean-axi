import os
import json
import fnmatch

CONFIG_FILE = os.path.expanduser("~/.cleanaxirc")

DEFAULT_LOCKED_PATTERNS = [
    "*unmas*",
    "*recording*",
    "*.mkv",
    "*.mp4",
    "unmasastamanik.sql"
]

def load_config():
    """Load configuration from ~/.cleanaxirc or create default."""
    if not os.path.exists(CONFIG_FILE):
        config = {
            "version": "1.0",
            "locked_patterns": DEFAULT_LOCKED_PATTERNS,
            "external_drive": "E:\\"
        }
        save_config(config)
        return config

    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if "locked_patterns" not in data:
                data["locked_patterns"] = DEFAULT_LOCKED_PATTERNS
            return data
    except Exception:
        return {
            "version": "1.0",
            "locked_patterns": DEFAULT_LOCKED_PATTERNS,
            "external_drive": "E:\\"
        }

def save_config(config):
    """Save configuration to ~/.cleanaxirc."""
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
        return True
    except Exception:
        return False

def get_locked_patterns():
    """Get list of active locked patterns."""
    config = load_config()
    return config.get("locked_patterns", DEFAULT_LOCKED_PATTERNS)

def add_locked_pattern(pattern):
    """Add a new pattern to the persistent locklist."""
    config = load_config()
    patterns = config.get("locked_patterns", [])
    if pattern not in patterns:
        patterns.append(pattern)
        config["locked_patterns"] = patterns
        save_config(config)
        return True
    return False

def remove_locked_pattern(pattern):
    """Remove a pattern from the persistent locklist."""
    config = load_config()
    patterns = config.get("locked_patterns", [])
    if pattern in patterns:
        patterns.remove(pattern)
        config["locked_patterns"] = patterns
        save_config(config)
        return True
    return False

def is_path_locked(path_or_name, custom_excludes=None):
    """Check if a path or filename matches any locked pattern."""
    patterns = get_locked_patterns()[:]
    if custom_excludes:
        patterns.extend(custom_excludes)

    norm_target = path_or_name.lower().replace("\\", "/")
    target_name = os.path.basename(path_or_name).lower()

    for pat in patterns:
        pat_clean = pat.lower().strip()
        if fnmatch.fnmatch(target_name, pat_clean) or fnmatch.fnmatch(norm_target, f"*{pat_clean}*"):
            return True
        if pat_clean in norm_target:
            return True

    return False
