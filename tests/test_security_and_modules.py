import codecs
from datetime import datetime, timedelta, timezone
import gzip
import os
import struct
import tarfile
from types import SimpleNamespace

import pytest

from clean_axi import cli
from clean_axi.core import cleaner, config, safety
from clean_axi.modules import app_audit, backup, cold_archive, disk_map, env_manager, ram_audit, stager


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    """Isolate ~/.cleanaxirc for all security/module tests."""
    cfg_file = tmp_path / ".cleanaxirc"
    monkeypatch.setattr(config, "CONFIG_FILE", str(cfg_file))
    return cfg_file


def test_safety_protected_system_paths():
    assert safety.is_protected_system_path("C:\\") is True
    assert safety.is_protected_system_path("C:\\Windows") is True
    assert safety.is_protected_system_path("C:\\Windows\\System32") is True
    assert safety.is_protected_system_path("C:\\Program Files") is True
    user_profile = os.environ.get("USERPROFILE", "")
    if user_profile:
        assert safety.is_protected_system_path(user_profile) is True
        assert safety.is_protected_system_path(os.path.join(user_profile, "Documents")) is True
        assert safety.is_protected_system_path(os.path.join(user_profile, "AppData", "Local", "Temp")) is False


def test_safety_subpath_and_safe_name():
    assert safety.is_subpath("C:\\a\\b\\c", "C:\\a\\b") is True
    assert safety.is_subpath("C:\\a\\b", "C:\\a\\b\\c") is False
    assert safety.is_subpath("D:\\a", "C:\\a") is False

    assert safety.validate_safe_name("my-project") is True
    assert safety.validate_safe_name("..\\secret") is False
    assert safety.validate_safe_name("a/b") is False
    assert safety.validate_safe_name("C:foo") is False
    assert safety.validate_safe_name("") is False


def test_env_manager_uses_winreg_and_rejects_control_chars(monkeypatch):
    # Ensure no subprocess is ever invoked
    def forbid_subprocess(*args, **kwargs):
        raise AssertionError("subprocess must not be used by env_manager")

    monkeypatch.setattr(env_manager, "subprocess", SimpleNamespace(run=forbid_subprocess), raising=False)

    bad = env_manager.set_user_environment_variable("HF_HOME", "D:\\cache\nmalicious")
    assert bad["status"] == "error"

    unsupported = env_manager.set_user_environment_variable("PATH", "C:\\bad")
    assert unsupported["status"] == "error"

    writes = []

    class DummyKey:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    fake_winreg = SimpleNamespace(
        HKEY_CURRENT_USER="HKCU",
        KEY_SET_VALUE=2,
        REG_SZ=1,
        REG_EXPAND_SZ=2,
        OpenKey=lambda hive, sub, res, acc: DummyKey(),
        SetValueEx=lambda k, name, res, rtype, val: writes.append((name, rtype, val)),
    )
    monkeypatch.setattr(env_manager, "winreg", fake_winreg)
    monkeypatch.setattr(env_manager, "_broadcast_env_change", lambda: None)

    ok = env_manager.set_user_environment_variable("HF_HOME", "C:\\ai_cache\\hf")
    assert ok["status"] == "success"
    assert writes == [("HF_HOME", 1, "C:\\ai_cache\\hf")]


def test_backup_aborts_when_robocopy_fails_and_preserves_source(tmp_path, monkeypatch):
    source = tmp_path / "important_proj"
    source.mkdir()
    secret_file = source / "code.py"
    secret_file.write_text("print('keep me')")

    dest = tmp_path / "dest_drive"
    dest.mkdir()

    monkeypatch.setattr(
        backup.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(returncode=16, stdout="", stderr="disk error"),
    )

    res = backup.backup_folder(str(source), str(dest), create_junction=True, delete_source=True)
    assert res["status"] == "error"
    assert secret_file.exists()
    assert secret_file.read_text() == "print('keep me')"


def test_backup_blocks_locked_protected_and_self_nested(tmp_path):
    locked_dir = tmp_path / "my_recording_dir"
    locked_dir.mkdir()
    (locked_dir / "clip.mp4").write_text("video")
    dest = tmp_path / "dest"
    dest.mkdir()

    res_locked = backup.backup_folder(str(locked_dir), str(dest), delete_source=True)
    assert res_locked["status"] == "error"
    assert "locklist" in res_locked["message"].lower()

    res_sys = backup.backup_folder("C:\\Windows", str(dest), delete_source=True)
    assert res_sys["status"] == "error"

    normal = tmp_path / "normal"
    normal.mkdir()
    res_nested = backup.backup_folder(str(normal), str(normal / "sub"))
    assert res_nested["status"] == "error"


def test_backup_atomic_junction_rollback_on_failure(tmp_path, monkeypatch):
    source = tmp_path / "dataset"
    source.mkdir()
    (source / "a.txt").write_text("hello world")
    dest = tmp_path / "ssd"
    dest.mkdir()

    # Copy actually runs via robocopy or mocked copy
    def fake_run(cmd, **kw):
        if cmd[0] == "robocopy":
            dst = cmd[2]
            os.makedirs(dst, exist_ok=True)
            with open(os.path.join(dst, "a.txt"), "w", encoding="utf-8") as f:
                f.write("hello world")
            return SimpleNamespace(returncode=1, stdout="", stderr="")
        raise AssertionError(f"Unexpected cmd: {cmd}")

    monkeypatch.setattr(backup.subprocess, "run", fake_run)
    monkeypatch.setattr(backup, "create_directory_junction", lambda l, t: (False, "access denied"))

    res = backup.backup_folder(str(source), str(dest), create_junction=True)
    assert res["status"] == "error"
    assert "rolled back" in res["message"].lower()
    assert (source / "a.txt").exists()


def test_cleaner_safety_recycle_bin_and_locklist(tmp_path, monkeypatch):
    # 1. Protected system path blocked
    res_sys = cleaner.clean_target_item({"id": "sys", "name": "Win", "path": "C:\\Windows", "size_bytes": 100})
    assert res_sys["status"] == "blocked"

    # 2. Directory with one normal file and one locked file defaults to Recycle Bin
    target_dir = tmp_path / "app_cache"
    target_dir.mkdir()
    normal_file = target_dir / "temp.bin"
    locked_file = target_dir / "keep_recording.mp4"
    normal_file.write_bytes(b"x" * 100)
    locked_file.write_bytes(b"y" * 100)

    recycled = []

    def fake_recycle(p):
        recycled.append(p)
        os.remove(p)
        return True, ""

    monkeypatch.setattr(cleaner, "move_to_recycle_bin", fake_recycle)

    res = cleaner.clean_target_item({"id": "cache", "name": "App Cache", "path": str(target_dir), "size_bytes": 200})
    assert res["status"] == "partial"
    assert str(normal_file) in recycled
    assert not normal_file.exists()
    assert locked_file.exists()


def test_compress_sql_verifies_integrity_and_respects_locklist(tmp_path, monkeypatch):
    locked_sql = tmp_path / "secret_recording_dump.sql"
    locked_sql.write_text("INSERT INTO t VALUES (1);\n" * 50)

    res = stager.compress_sql_file(str(locked_sql), delete_original=True)
    assert res["status"] == "success"
    assert res["locked"] is True
    assert res["original_deleted"] is False
    assert locked_sql.exists()
    assert (tmp_path / "secret_recording_dump.sql.gz").exists()

    # Verify corrupt gzip prevents original deletion
    normal_sql = tmp_path / "normal.sql"
    normal_sql.write_text("SELECT 1;\n" * 50)
    monkeypatch.setattr(stager, "_verify_gzip_integrity", lambda gz, sz: False)
    res_bad = stager.compress_sql_file(str(normal_sql), delete_original=True)
    assert res_bad["status"] == "error"
    assert normal_sql.exists()


def test_cli_hardening_flags_and_tier_filtering(monkeypatch, capsys):
    parser = cli.build_parser()
    clean_actions = {a.dest for a in parser._subparsers._group_actions[0].choices["clean"]._actions}
    assert "force_locked" not in clean_actions
    assert "include_tier2" in clean_actions
    assert "permanent" in clean_actions

    # Path traversal blocked in archive
    with pytest.raises(SystemExit) as exc:
        cli.main(["archive", "--project", "..\\Windows"])
    assert exc.value.code == 1

    # clean --all defaults to Tier 1 only
    cleaned_ids = []
    fake_scan = {
        "disk": {"drive": "C:", "free": "10 GB", "total": "100 GB", "used_percent": 90},
        "reclaimable": "20 MB",
        "tier1_reclaimable": "10 MB",
        "tier2_reclaimable": "10 MB",
        "locked_total": "0 B",
        "categories": {
            "apps": {"name": "Apps", "total": "10 MB", "count": 1, "items": []},
            "agents": {"name": "Agents", "total": "0 B", "count": 0, "items": []},
            "projects": {"name": "Projects", "total": "10 MB", "count": 1, "items": []},
        },
        "all_items": [
            {"id": "t1_cache", "name": "T1 Cache", "path": "C:\\Temp\\x", "size": "10 MB", "size_bytes": 10, "risk_tier": "tier1_safe", "locked": False},
            {"id": "t2_proj", "name": "T2 Node", "path": "C:\\Proj\\node_modules", "size": "10 MB", "size_bytes": 10, "risk_tier": "tier2_confirm", "locked": False},
        ],
    }
    monkeypatch.setattr(cli, "run_full_scan", lambda **kw: fake_scan)
    monkeypatch.setattr(cli, "execute_cleaning", lambda items, **kw: cleaned_ids.extend(i["id"] for i in items))

    cli.main(["clean", "--all", "--dry-run"])
    assert cleaned_ids == ["t1_cache"]

    cleaned_ids.clear()
    cli.main(["clean", "--all", "--include-tier2", "--dry-run"])
    assert cleaned_ids == ["t1_cache", "t2_proj"]


def test_disk_map_ranks_and_classifies(tmp_path):
    big_dir = tmp_path / "my_project" / "node_modules"
    big_dir.mkdir(parents=True)
    big_file = big_dir / "bundle.bin"
    big_file.write_bytes(b"a" * (2 * 1024 * 1024))

    cache_dir = tmp_path / "AppData" / "Local" / "Temp"
    cache_dir.mkdir(parents=True)
    (cache_dir / "t.tmp").write_bytes(b"b" * (1 * 1024 * 1024))

    res = disk_map.map_disk_usage(root_paths=[str(tmp_path)], max_depth=3, top_dirs=10, top_files=10, min_size_mb=1)
    assert res["scanned_dirs"] >= 4
    dir_paths = [d["path"] for d in res["top_dirs"]]
    assert str(big_dir) in dir_paths
    assert str(cache_dir) in dir_paths

    nm_entry = next(d for d in res["top_dirs"] if d["path"] == str(big_dir))
    assert nm_entry["category"] == "dev_artifacts"
    assert nm_entry["recommended_action"] == "confirm_delete"

    assert any(f["path"] == str(big_file) for f in res["top_files"])


def test_app_audit_userassist_and_protection():
    # Build synthetic 72-byte UserAssist binary entry
    dt = datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
    filetime = int((dt - datetime(1601, 1, 1, tzinfo=timezone.utc)).total_seconds() * 10_000_000)
    buf = bytearray(72)
    struct.pack_into("<I", buf, 4, 7)
    struct.pack_into("<Q", buf, 60, filetime)

    runs, parsed_dt = app_audit.parse_userassist_binary(bytes(buf))
    assert runs == 7
    assert parsed_dt.year == 2025 and parsed_dt.month == 1 and parsed_dt.day == 15

    # ROT13 check
    assert codecs.decode(codecs.encode("C:\\Program Files\\MyApp\\myapp.exe", "rot_13"), "rot_13").endswith("myapp.exe")

    # Protected runtimes must never be flagged as bloatware
    vcpp = app_audit.classify_app({
        "name": "Microsoft Visual C++ 2015-2022 Redistributable (x64)",
        "package_id": "vcpp",
        "publisher": "Microsoft Corporation",
        "usage_status": "unused",
    })
    assert vcpp["category"] == "protected"

    intel_drv = app_audit.classify_app({
        "name": "Intel(R) Graphics Driver",
        "package_id": "intel",
        "publisher": "Intel Corporation",
        "usage_status": "unused",
    })
    assert intel_drv["category"] == "protected"

    usb_eth = app_audit.classify_app({
        "name": "RD9700 USB Ethernet Adapter",
        "package_id": "rd9700",
        "publisher": "Corechip",
        "usage_status": "unused",
    })
    assert usb_eth["category"] == "protected"

    maint = app_audit.classify_app({
        "name": "Mozilla Maintenance Service",
        "package_id": "mozmaint",
        "publisher": "Mozilla",
        "usage_status": "unused",
    })
    assert maint["category"] == "protected"

    # Bloatware signature detected cleanly
    bloat = app_audit.classify_app({
        "name": "Clipchamp.Clipchamp",
        "package_id": "Clipchamp.Clipchamp_2.0",
        "publisher": "Clipchamp",
        "source": "uwp",
        "uninstall_hint": "Remove-AppxPackage Clipchamp",
        "usage_status": "unused",
    })
    assert bloat["category"] == "bloatware"


def test_ram_audit_memory_and_process_classification():
    mem = ram_audit.get_memory_summary()
    assert mem["total_bytes"] > 0
    assert 0 <= mem["used_percent"] <= 100

    assert ram_audit.classify_process("lsass", True)[0] == "system_protected"
    assert ram_audit.classify_process("dwm", True)[0] == "system_protected"
    assert ram_audit.classify_process("MsMpEng", True)[0] == "system_protected"

    assert ram_audit.classify_process("OneDrive", True)[0] == "bloat_or_optional_bg"
    assert ram_audit.classify_process("CCleaner64", True)[0] == "bloat_or_optional_bg"
    assert ram_audit.classify_process("WidgetService", True)[0] == "bloat_or_optional_bg"
    assert ram_audit.classify_process("ollama", True)[0] == "bloat_or_optional_bg"


def test_ram_audit_service_classification_and_startup_toggle(monkeypatch):
    # Core services must never be flagged
    assert ram_audit.classify_service("Dhcp", "DHCP Client", "Running", "Auto") is None
    assert ram_audit.classify_service("Audiosrv", "Windows Audio", "Running", "Auto") is None
    assert ram_audit.classify_service("WinDefend", "Microsoft Defender Antivirus Service", "Running", "Auto") is None

    # Curated optional / bloatware services are flagged
    assert ram_audit.classify_service("DiagTrack", "Connected User Experiences and Telemetry", "Running", "Auto")["category"] == "bloatware_service"
    assert ram_audit.classify_service("CCleanerPerformanceOptimizerService", "CCleaner Performance Optimizer", "Running", "Auto")["category"] == "bloatware_service"
    assert ram_audit.classify_service("XboxNetApiSvc", "Xbox Live Networking Service", "Running", "Manual")["category"] == "advisory_service"
    assert ram_audit.classify_service("postgresql-x64-18", "postgresql-x64-18", "Running", "Auto")["category"] == "advisory_service"

    # Mock winreg for safe HKCU startup toggle tests
    writes = []

    class DummyRunKey:
        def __init__(self, values):
            self.values = values

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    fake_run_entries = [
        ("SecurityHealth", "C:\\Windows\\System32\\SecurityHealthSystray.exe", 1),
        ("OneDrive", "C:\\Program Files\\Microsoft OneDrive\\OneDrive.exe /background", 1),
    ]

    def fake_open_key(hive, subkey, res, access):
        return DummyRunKey(fake_run_entries)

    def fake_enum_value(key, idx):
        if idx >= len(key.values):
            raise OSError("no more")
        return key.values[idx]

    fake_winreg = SimpleNamespace(
        HKEY_CURRENT_USER="HKCU",
        KEY_READ=1,
        KEY_SET_VALUE=2,
        REG_BINARY=3,
        OpenKey=fake_open_key,
        EnumValue=fake_enum_value,
        CreateKeyEx=lambda hive, sub, res, acc: DummyRunKey([]),
        SetValueEx=lambda k, name, res, rtype, val: writes.append((name, rtype, val)),
    )
    monkeypatch.setattr(ram_audit, "winreg", fake_winreg)

    blocked = ram_audit.set_hkcu_startup_enabled("SecurityHealth", False)
    assert blocked["status"] == "blocked"

    dry = ram_audit.set_hkcu_startup_enabled("OneDrive", False, dry_run=True)
    assert dry["status"] == "dry_run"
    assert writes == []

    ok_dis = ram_audit.set_hkcu_startup_enabled("OneDrive", False, dry_run=False)
    assert ok_dis["status"] == "success"
    assert writes[-1] == ("OneDrive", 3, b"\x03\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00")

    ok_en = ram_audit.set_hkcu_startup_enabled("OneDrive", True, dry_run=False)
    assert ok_en["status"] == "success"
    assert writes[-1] == ("OneDrive", 3, b"\x02\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00")


def test_cli_accepts_audit_ram_and_startup():
    parser = cli.build_parser()
    args_ram = parser.parse_args(["audit-ram", "--format", "toon", "--top", "10"])
    assert args_ram.command == "audit-ram"
    assert args_ram.format == "toon"
    assert args_ram.top == 10

    args_st = parser.parse_args(["startup", "disable", "OneDrive", "--dry-run"])
    assert args_st.command == "startup"
    assert args_st.action == "disable"
    assert args_st.name == "OneDrive"
    assert args_st.dry_run is True

    args_old = parser.parse_args(["old-files", "--days", "120", "--min-mb", "30", "--format", "toon"])
    assert args_old.command == "old-files"
    assert args_old.days == 120
    assert args_old.min_mb == 30

    args_cold = parser.parse_args(["cold-archive", "a.sql", "b.txt", "--remove-originals", "--dry-run"])
    assert args_cold.command == "cold-archive"
    assert args_cold.paths == ["a.sql", "b.txt"]
    assert args_cold.remove_originals is True
    assert args_cold.dry_run is True


def test_cold_archive_scan_and_lzma_creation(tmp_path, monkeypatch):
    assert cold_archive.classify_compressibility("dump.sql")[0] == "high"
    assert cold_archive.classify_compressibility("report.pdf")[0] == "medium"
    assert cold_archive.classify_compressibility("video.mp4")[0] == "low"

    docs = tmp_path / "Docs"
    docs.mkdir()
    old_sql = docs / "legacy.sql"
    old_sql.write_text("INSERT INTO logs VALUES ('abc');\n" * 60000)
    old_mp4 = docs / "clip_recording.mp4"
    old_mp4.write_bytes(b"\x00" * (2 * 1024 * 1024))

    old_ts = (datetime.now(timezone.utc) - timedelta(days=120)).timestamp()
    os.utime(old_sql, (old_ts, old_ts))
    os.utime(old_mp4, (old_ts, old_ts))

    scan_res = cold_archive.scan_old_files(roots=[str(docs)], older_than_days=90, min_size_mb=1)
    assert scan_res["compressible_count"] == 1
    assert scan_res["already_compressed_count"] == 1
    assert scan_res["compressible_est_savings_bytes"] > 0

    dest = tmp_path / "ColdBackups"
    dry = cold_archive.create_cold_archive(
        [str(old_sql), str(old_mp4)],
        dest_dir=str(dest),
        remove_originals=True,
        dry_run=True,
    )
    assert dry["status"] == "dry_run"
    assert dry["est_savings_bytes"] > 0
    assert str(old_mp4) in dry["locked_skipped"]

    recycled = []

    def fake_recycle(p):
        recycled.append(p)
        os.remove(p)
        return True, ""

    monkeypatch.setattr(cold_archive, "move_to_recycle_bin", fake_recycle)

    res = cold_archive.create_cold_archive(
        [str(old_sql), str(old_mp4)],
        dest_dir=str(dest),
        archive_name="test-cold",
        remove_originals=True,
        dry_run=False,
    )
    assert res["status"] == "success"
    assert os.path.exists(res["archive_path"])
    assert res["removed_count"] == 1
    assert str(old_sql) in recycled
    assert not old_sql.exists()
    # Locked file must remain untouched
    assert old_mp4.exists()
    assert str(old_mp4) in res["locked_kept"]

    with tarfile.open(res["archive_path"], "r:xz") as tf:
        names = tf.getnames()
        assert "manifest.txt" in names
        assert any(n.endswith("/legacy.sql") for n in names)


def test_cold_archive_old_folders_weighted_estimates(tmp_path):
    root = tmp_path / "Personal"
    doc_folder = root / "Tugas_Lama"
    pic_folder = root / "Foto_Trip"
    doc_folder.mkdir(parents=True)
    pic_folder.mkdir(parents=True)

    old_ts = (datetime.now(timezone.utc) - timedelta(days=120)).timestamp()
    for i in range(3):
        f = doc_folder / f"notes_{i}.txt"
        f.write_text("hello clean-axi " * 30000)
        os.utime(f, (old_ts, old_ts))

        p = pic_folder / f"img_{i}.jpg"
        p.write_bytes(b"\xff\xd8" * (250 * 1024))
        os.utime(p, (old_ts, old_ts))

    res = cold_archive.scan_old_files(roots=[str(root)], older_than_days=90, min_size_mb=1)
    assert res["old_folders_count"] == 2
    by_name = {f["name"]: f for f in res["old_folders"]}

    assert by_name["Tugas_Lama"]["est_savings_pct"] >= 70.0
    assert "Good Cold Archive candidate" in by_name["Tugas_Lama"]["recommendation"]

    assert by_name["Foto_Trip"]["est_savings_pct"] <= 5.0
    assert "sort and delete" in by_name["Foto_Trip"]["recommendation"]
