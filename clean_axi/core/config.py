import json
import os
import fnmatch

from clean_axi.core.utils import get_available_drives

CONFIG_FILE = os.path.expanduser("~/.cleanaxirc")

DEFAULT_LOCKED_PATTERNS = [
    "*recording*",
    "*.mkv",
    "*.mp4",
    "*.kdbx",
    "*.key",
    "*.pem",
    "*.p12",
    "*.pfx",
]


def load_config():
    """Load configuration from ~/.cleanaxirc or create universal default."""
    if not os.path.exists(CONFIG_FILE):
        config = {
            "version": "1.1",
            "locked_patterns": DEFAULT_LOCKED_PATTERNS[:],
            "external_drive": None,
        }
        save_config(config)
        return config

    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if "locked_patterns" not in data or not isinstance(data["locked_patterns"], list):
                data["locked_patterns"] = DEFAULT_LOCKED_PATTERNS[:]
            if "external_drive" not in data:
                data["external_drive"] = None
            return data
    except Exception:
        return {
            "version": "1.1",
            "locked_patterns": DEFAULT_LOCKED_PATTERNS[:],
            "external_drive": None,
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
    pat = pattern.strip() if isinstance(pattern, str) else ""
    if not pat:
        return False
    config = load_config()
    patterns = config.get("locked_patterns", [])
    if pat not in patterns:
        patterns.append(pat)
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
    if not path_or_name:
        return False
    patterns = get_locked_patterns()[:]
    if custom_excludes:
        patterns.extend(custom_excludes)

    norm_target = path_or_name.lower().replace("\\", "/")
    target_name = os.path.basename(path_or_name).lower()

    for pat in patterns:
        if not isinstance(pat, str):
            continue
        pat_clean = pat.lower().strip()
        if not pat_clean:
            continue
        if fnmatch.fnmatch(target_name, pat_clean) or fnmatch.fnmatch(norm_target, f"*{pat_clean}*"):
            return True
        if pat_clean in norm_target:
            return True

    return False


def detect_secondary_drive(preferred=None):
    """Return configured external drive if mounted, else auto-detect first non-C: drive."""
    if preferred and os.path.exists(preferred):
        return preferred

    config = load_config()
    cfg_drive = config.get("external_drive")
    if cfg_drive and os.path.exists(cfg_drive):
        return cfg_drive

    sys_drive = os.environ.get("SystemDrive", "C:").upper().rstrip("\\/")
    for drv in get_available_drives():
        if drv["drive"] != sys_drive:
            return drv["root"]
    return None


def get_project_dirs(custom_dir=None):
    """
    Return candidate project workspace directories.
    Uses custom_dir if supplied, else config['project_dirs'], else auto-discovers
    common developer directories before falling back to cwd.
    """
    if custom_dir:
        return [custom_dir]

    config = load_config()
    configured = config.get("project_dirs")
    if isinstance(configured, list) and configured:
        existing = [p for p in configured if os.path.isdir(p)]
        if existing:
            return existing

    user_profile = os.environ.get("USERPROFILE", os.path.expanduser("~"))
    candidates = [
        os.path.join(user_profile, "Documents", "3_PROJECT"),
        os.path.join(user_profile, "Projects"),
        os.path.join(user_profile, "Documents", "Projects"),
        os.path.join(user_profile, "source", "repos"),
        os.path.join(user_profile, "dev"),
        os.path.join(user_profile, "code"),
    ]
    found = []
    seen = set()
    for p in candidates:
        norm = os.path.abspath(p).lower()
        if norm not in seen and os.path.isdir(p):
            seen.add(norm)
            found.append(p)

    return found if found else [os.getcwd()]
