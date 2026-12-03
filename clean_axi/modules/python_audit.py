import os
import shutil
import sys
from clean_axi.core.utils import get_directory_size, format_size

def audit_python_site_packages(min_size_mb=40):
    """
    Audits the current global Python site-packages directory to find heavy
    libraries (e.g. TensorFlow, PyTorch, CatBoost, SciPy) that consume disk space.
    """
    packages = []
    site_packages_dirs = []

    for p in sys.path:
        if "site-packages" in p and os.path.isdir(p):
            site_packages_dirs.append(p)

    if not site_packages_dirs:
        # Fallback common location for Windows user installation
        user_profile = os.environ.get("USERPROFILE", "")
        py_base = os.path.join(user_profile, "AppData", "Local", "Programs", "Python")
        if os.path.exists(py_base):
            for d in os.listdir(py_base):
                sp = os.path.join(py_base, d, "Lib", "site-packages")
                if os.path.exists(sp):
                    site_packages_dirs.append(sp)

    min_bytes = min_size_mb * 1024 * 1024

    for sp in site_packages_dirs:
        try:
            for item in os.listdir(sp):
                item_path = os.path.join(sp, item)
                if os.path.isdir(item_path) and not item.endswith(".dist-info"):
                    size_bytes = get_directory_size(item_path)
                    if size_bytes >= min_bytes:
                        packages.append({
                            "name": item,
                            "path": item_path,
                            "size_bytes": size_bytes,
                            "size": format_size(size_bytes),
                            "site_packages": sp
                        })
        except Exception:
            continue

    packages.sort(key=lambda x: x["size_bytes"], reverse=True)
    total_heavy_bytes = sum(p["size_bytes"] for p in packages)

    return {
        "packages": packages,
        "total_heavy_bytes": total_heavy_bytes,
        "total_heavy_size": format_size(total_heavy_bytes),
        "site_packages_locations": site_packages_dirs,
        "uv_installed": shutil.which("uv") is not None,
    }
