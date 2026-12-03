import pytest
from clean_axi.core import config
from clean_axi.core.config import (
    add_locked_pattern,
    get_locked_patterns,
    is_path_locked,
    remove_locked_pattern,
)
from clean_axi.modules.backup import backup_folder
from clean_axi.modules.compressor import compress_path_lzx
from clean_axi.modules.electron import parse_semver
from clean_axi.modules.python_audit import audit_python_site_packages


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    """Isolate ~/.cleanaxirc so tests never mutate the user's real config."""
    cfg_file = tmp_path / ".cleanaxirc"
    monkeypatch.setattr(config, "CONFIG_FILE", str(cfg_file))
    return cfg_file


def test_locklist_defaults():
    patterns = get_locked_patterns()
    assert "*recording*" in patterns
    assert "*.kdbx" in patterns
    assert "*.key" in patterns
    assert is_path_locked("C:\\Users\\Demo\\Videos\\Screen Recordings\\test.mp4") is True
    assert is_path_locked("C:\\Users\\Demo\\Documents\\secrets.kdbx") is True
    assert is_path_locked("C:\\Users\\Demo\\Projects\\my_app") is False


def test_locklist_add_remove():
    test_pat = "my_secret_project_*"
    assert add_locked_pattern(test_pat) is True
    assert is_path_locked("C:\\projects\\my_secret_project_v1") is True
    assert remove_locked_pattern(test_pat) is True
    assert is_path_locked("C:\\projects\\my_secret_project_v1") is False


def test_electron_semver_parse():
    assert parse_semver("app-3.6.4") == (3, 6, 4)
    assert parse_semver("app-3.6.10") == (3, 6, 10)
    assert parse_semver("app-3.6.10") > parse_semver("app-3.6.4")
    assert parse_semver("app-3.6.6") > parse_semver("app-3.6.4")


def test_compressor_dry_run(tmp_path):
    test_dir = tmp_path / "dummy_sdk"
    test_dir.mkdir()
    (test_dir / "file.txt").write_text("hello world " * 100)

    res = compress_path_lzx(str(test_dir), dry_run=True)
    assert res["status"] == "dry_run"
    assert "est_compressed" in res


def test_backup_dry_run(tmp_path):
    source = tmp_path / "my_dataset"
    source.mkdir()
    (source / "data.csv").write_text("col1,col2\n1,2\n")

    dest = tmp_path / "ssd_backup"
    res = backup_folder(str(source), str(dest), create_junction=True, dry_run=True)
    assert res["status"] == "dry_run"
    assert len(res["actions"]) >= 2


def test_python_audit_no_crash():
    res = audit_python_site_packages(min_size_mb=100)
    assert "packages" in res
    assert "total_heavy_size" in res
