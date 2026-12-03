# clean-axi

Safe Windows PC optimization for storage, RAM, startup apps, and bloatware using built-in disk mapping.
Built as both a standalone CLI tool and an AI agent skill with strict reversibility and low token overhead.

![clean-axi 4-phase guided workflow](docs/assets/workflow-diagram.svg)

---

## Ringkasan Singkat Bahasa Indonesia

- **Fungsi utama** membersihkan cache aman ke Recycle Bin, memetakan folder terbesar secara otomatis, mengaudit aplikasi lama maupun bloatware, serta mengecek pemakaian RAM beserta startup diam-diam.
- **Keamanan terjamin** memakai Windows Recycle Bin sebagai mode bawaan, locklist untuk melindungi folder penting, pemblokiran path sistem, serta tanpa pernah mematikan proses secara paksa.
- **Cara pasang cepat** clone repo ini lalu jalankan `.\install.bat` untuk menginstal CLI sekaligus mendaftarkan skill ke Antigravity, Claude Code, dan `.agents`.
- **Contoh prompt natural** cukup ketik *"bersihkan dan optimalkan laptop saya"*, *"disk C penuh cek folder terbesar"*, maupun *"cek RAM, startup diam-diam, dan bloatware"* di AI agent Anda.

---

## Benchmarks and Comparisons

Without a structured skill, an AI agent either dumps huge raw PowerShell tables into context or parses verbose JSON payloads.
With `clean-axi`, the agent reads compact TOON summaries, runs built-in multi-threaded disk mapping, and follows a verified 4-phase safety playbook.

![Agent context payload and speed benchmark](docs/assets/benchmark-comparison.svg)

### Same-Data Output Format Benchmark

Measured across `scan`, `audit-apps`, and `audit-ram` on the exact same Windows 11 system state:

| Output Format | Total Characters | Estimated Tokens | Size vs JSON |
| :--- | :--- | :--- | :--- |
| `--format json` | `159,257` | `~39,814` | Baseline |
| `--format table` | `11,253` | `~2,813` | `92.9%` smaller |
| `--format toon` | `10,720` | `~2,680` | **`93.3%` smaller** |

### Workflow and Speed Comparison

| Metric | Without Skill | With `clean-axi` Skill |
| :--- | :--- | :--- |
| **Raw Diagnostic Payload** | `100,966` chars and `~25,242` est. tokens across `Get-Process`, `Get-AppxPackage`, `Win32_Service` | `10,720` chars and `~2,680` est. tokens across `scan`, `audit-apps`, `audit-ram` - **89.4% reduction** |
| **Disk Scan Speed on Documents** | `5.62s` via single-threaded `Get-ChildItem -Recurse` with no tree ranking | `4.16s` via multi-threaded `map` with top-folder tree, file ranking, and category tags |
| **Agent Turn Overhead** | Multiple ad-hoc commands with manual `PermissionError` and junction retries | Structured read-only commands with built-in permission and junction handling |
| **App and RAM Visibility** | Unfiltered process and package lists with no usage age | Win32 + UWP + `UserAssist` history + grouped RAM + Startup + curated optional services |

---

## Why clean-axi vs Conventional GUI Cleaners

| Aspect | Conventional GUI Cleaners | `clean-axi` |
| :--- | :--- | :--- |
| **Workflow** | Manual GUI clicks with no AI agent guidance | AI-native CLI and interactive 4-phase guided skill |
| **Default Deletion** | Permanent deletion by default | **Windows Recycle Bin** by default with `--dry-run` preview |
| **Folder Protection** | Manual per-folder exclusion lists | **Persistent locklist** plus automatic system path and junction guards |
| **Registry Risk** | Often includes aggressive registry cleaners | Zero registry cleaning to preserve OS stability |
| **Developer and AI Context** | Blind to `node_modules`, `target`, `.venv`, `.ollama`, `.huggingface`, and `.sql` dumps | Detects dev artifacts, checks Git `stale` age, gzips `.sql`, compresses SDKs with `NTFS LZX`, and moves folders via Directory Junctions |
| **Background Footprint** | Installs resident updaters, background services, and upgrade prompts | Zero background services when idle and 100% local open-source Python |

---

## Terminal Preview

![clean-axi monochrome CLI preview](docs/assets/cli-preview.svg)

---

## Quick Install

Requires Windows 10 or Windows 11 with Python 3.8+ and `pip`.

### Option 1 - Automatic Windows Installer

Clone the repository and run `install.bat` to install `clean-axi` globally and copy `SKILL.md` into every detected agent folder for Antigravity, Claude Code, and `.agents`:

```powershell
git clone https://github.com/IbnuEffendi/clean-axi.git
cd clean-axi
.\install.bat
```

### Option 2 - Manual Setup

1. Install the CLI package globally:
   ```powershell
   git clone https://github.com/IbnuEffendi/clean-axi.git
   cd clean-axi
   pip install -e .
   ```
2. Copy `SKILL.md` into your AI agent skill directory:
   ```powershell
   # Antigravity / Gemini
   mkdir "$env:USERPROFILE\.gemini\config\skills\clean-axi" -Force
   Copy-Item ".\SKILL.md" "$env:USERPROFILE\.gemini\config\skills\clean-axi\SKILL.md" -Force

   # Claude Code
   mkdir "$env:USERPROFILE\.claude\skills\clean-axi" -Force
   Copy-Item ".\SKILL.md" "$env:USERPROFILE\.claude\skills\clean-axi\SKILL.md" -Force

   # Generic .agents
   mkdir "$env:USERPROFILE\.agents\skills\clean-axi" -Force
   Copy-Item ".\SKILL.md" "$env:USERPROFILE\.agents\skills\clean-axi\SKILL.md" -Force
   ```
3. Verify the installation:
   ```powershell
   clean-axi status
   ```

---

## Natural Prompt Examples

You do not need to memorize CLI flags once `SKILL.md` is installed.
Ask your AI agent in plain English or Indonesian:

- *"Clean and optimize my PC, check both storage and RAM."*
- *"Run a full audit of storage, RAM, startup, and unused apps so I can pick once."*
- *"Audit lengkap storage, RAM, startup, dan aplikasi lama sekalian biar sekali jalan."*
- *"My C drive is almost full, map the biggest folders automatically."*
- *"Check why my laptop is slow, inspect silent background apps, startup programs, and bloatware."*
- *"Cek aplikasi yang sudah lama tidak dipakai dan bloatware yang aman dihapus."*

---

## Developer Details and Full CLI Reference

<details>
<summary>Expand Full CLI Reference</summary>

### Disk Status and Built-In Mapping
```sh
clean-axi status
clean-axi map --format table
clean-axi map --preset system --depth 3 --top 20
clean-axi map --format toon
```

### Safe Hygiene Scan and Cleanup
```sh
clean-axi scan --format table
clean-axi clean --all --dry-run
clean-axi clean --all
clean-axi clean --target spotify_cache --dry-run
clean-axi clean --all --include-tier2 --dry-run
```

### RAM, Background Processes, Startup, and Services
```sh
clean-axi audit-ram
clean-axi audit-ram --format toon
clean-axi startup list
clean-axi startup disable "<entry-name>" --dry-run
clean-axi startup enable "<entry-name>"
```

### Installed Apps and Bloatware Audit
```sh
clean-axi audit-apps
clean-axi audit-apps --unused-days 90 --format toon
clean-axi audit-apps --bloatware-only
```

### SDK Compression, Junction Backup, Staging, and Environment Relocation
```sh
clean-axi compact --sdk flutter --dry-run
clean-axi backup "C:\path\to\dataset" "D:\DATASETS" --link --dry-run
clean-axi env check
clean-axi env set --var HF_HOME --val D:\ai_cache\hf
clean-axi lock list
clean-axi lock add "client_secret*"
clean-axi stale --days 45
clean-axi archive --project my-old-app --dest D:\ARCHIVES --dry-run
clean-axi old-files --days 90 --min-mb 20
clean-axi cold-archive "C:\path\to\old_folder" --remove-originals --dry-run
clean-axi stage
clean-axi triage
clean-axi compress-sql --all --dry-run
clean-axi audit-python
```

</details>

<details>
<summary>Expand Developer Architecture Notes</summary>

- `clean_axi/core/safety.py` implements Win32 `SHFileOperationW` Recycle Bin deletion, junction detection, protected system path guards, and PowerShell `New-Item -ItemType Junction` via environment variables without shell interpolation.
- `clean_axi/modules/disk_map.py` uses `ThreadPoolExecutor` over `os.scandir` while skipping junctions and classifying paths into `cache`, `dev_artifacts`, `dev_sdk`, `ai_models`, `vm_container`, `games`, `media_downloads`, and `app_data`.
- `clean_axi/modules/cold_archive.py` scans old files by `mtime` and compressibility, estimates LZMA savings upfront, writes single-file `.tar.xz` cold archives with `manifest.txt`, and verifies full stream decompression before recycling unlocked originals.
- `clean_axi/modules/app_audit.py` reads Win32 `Uninstall` keys via `winreg`, `Get-AppxPackage` via JSON, and ROT13 plus 72-byte binary timestamps from `UserAssist` while shielding runtimes and drivers.
- `clean_axi/modules/ram_audit.py` reads physical memory via `GlobalMemoryStatusEx`, groups background processes by `MainWindowHandle`, inspects `Run` plus `StartupApproved\Run` plus Startup folders plus logon tasks, and filters running services through a curated optional-service allowlist.
- `clean_axi/modules/env_manager.py` writes `HKCU\Environment` directly through `winreg` and broadcasts `WM_SETTINGCHANGE`.
- `tests/` runs isolated unit tests with `pytest` and never mutates real `~/.cleanaxirc` or Windows Registry keys.

</details>
