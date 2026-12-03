# clean-axi

Safe Windows PC optimization for storage, RAM, startup apps, and bloatware without WizTree.
Built as both a standalone CLI tool and an AI agent skill with strict reversibility and low token overhead.

![clean-axi 4-phase guided workflow](docs/assets/workflow-diagram.svg)

---

## Ringkasan Singkat Bahasa Indonesia

- **Fungsi utama** membersihkan cache aman ke Recycle Bin, memetakan folder terbesar tanpa WizTree, mengaudit aplikasi lama maupun bloatware, serta mengecek pemakaian RAM beserta startup diam-diam.
- **Keamanan terjamin** memakai Windows Recycle Bin sebagai mode bawaan, locklist untuk melindungi folder penting, pemblokiran path sistem, serta tanpa pernah mematikan proses secara paksa.
- **Cara pasang cepat** clone repo ini lalu jalankan `.\install.bat` untuk menginstal CLI sekaligus mendaftarkan skill ke Antigravity, Claude Code, dan `.agents`.
- **Contoh prompt natural** cukup ketik *"bersihkan dan optimalkan laptop saya"*, *"disk C penuh cek tanpa WizTree"*, maupun *"cek RAM, startup diam-diam, dan bloatware"* di AI agent Anda.

---

## Why Use the Skill - Benchmark Comparison

Without a structured skill, an AI agent has to dump raw PowerShell tables and guess which folders are safe to touch.
With `clean-axi`, the agent reads compact TOON summaries, skips manual WizTree exports, and follows a verified 4-phase safety playbook.

![Agent context payload benchmark](docs/assets/benchmark-comparison.svg)

| Metric | Without Skill | With `clean-axi` Skill |
| :--- | :--- | :--- |
| **Context Payload** | `100,966` chars and `~25,242` est. tokens across `Get-Process`, `Get-AppxPackage`, `Win32_Service` | `10,709` chars and `~2,677` est. tokens across `scan`, `audit-apps`, `audit-ram` - **89.4% reduction** |
| **Disk Discovery** | Manual WizTree CSV export before the agent can see Drive C | Built-in multi-threaded `map` with auto-categorized paths and zero Admin prompts |
| **App and RAM Visibility** | Unfiltered raw process and package lists with no usage age | Win32 + UWP + `UserAssist` history + grouped RAM + Startup + curated optional services |
| **Deletion Safety** | Ad-hoc `Remove-Item` risk with no tiering or undo | Recycle Bin by default, persistent locklist, 4-tier risk gating, mandatory `--dry-run` |
| **User Experience** | Agent either dumps raw scripts on the user or acts blindly | Interactive Q&A guides uncertain users before changing any state |

Numbers above were measured directly on Windows 11 with Python 3.13 across `scan`, `audit-apps`, and `audit-ram`.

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
- *"My C drive is almost full, map the biggest folders without WizTree."*
- *"Check why my laptop is slow, inspect silent background apps, startup programs, and bloatware."*
- *"Cek aplikasi yang sudah lama tidak dipakai dan bloatware yang aman dihapus."*

---

## Safety Architecture

- **Reversible by default** because `clean`, `backup --delete-source`, `archive`, and `compress-sql --delete-original` send removed items to the Windows Recycle Bin unless `--permanent` is explicitly passed.
- **Persistent locklist** stored in `~/.cleanaxirc` protects sensitive folders across every destructive module.
- **Protected system boundaries** block Drive roots, `Windows`, `Program Files`, `UserProfile` roots, NTFS junctions, and path traversal names.
- **Zero auto-kill and zero auto-uninstall** because `audit-apps`, `audit-ram`, and optional service checks are strictly read-only, while `startup disable` only toggles reversible `HKCU` `StartupApproved` flags.
- **Verified migrations** check `robocopy` exit codes, byte counts, and file counts before atomic NTFS Junction swaps with automatic rollback on failure.

---

## Developer Details and Full CLI Reference

<details>
<summary>Expand Full CLI Reference</summary>

### Disk Status and WizTree-Free Mapping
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
clean-axi stage
clean-axi triage
clean-axi compress-sql --all --dry-run
clean-axi audit-python
```

</details>

<details>
<summary>Expand Developer Architecture Notes</summary>

- `clean_axi/core/safety.py` implements Win32 `SHFileOperationW` Recycle Bin deletion, `GetCompressedFileSizeW` helpers, junction detection, protected system path guards, and PowerShell `New-Item -ItemType Junction` via environment variables without shell interpolation.
- `clean_axi/modules/disk_map.py` uses `ThreadPoolExecutor` over `os.scandir` while skipping junctions and classifying paths into `cache`, `dev_artifacts`, `dev_sdk`, `ai_models`, `vm_container`, `games`, `media_downloads`, and `app_data`.
- `clean_axi/modules/app_audit.py` reads Win32 `Uninstall` keys via `winreg`, `Get-AppxPackage` via JSON, and ROT13 + 72-byte binary timestamps from `UserAssist` while shielding runtimes and drivers.
- `clean_axi/modules/ram_audit.py` reads physical memory via `GlobalMemoryStatusEx`, groups background processes by `MainWindowHandle`, inspects `Run` + `StartupApproved\Run` + Startup folders + logon tasks, and filters running/auto services through a curated optional-service allowlist.
- `clean_axi/modules/env_manager.py` writes `HKCU\Environment` directly through `winreg` and broadcasts `WM_SETTINGCHANGE`.
- `tests/` runs 20 isolated unit tests with `pytest` and never mutates real `~/.cleanaxirc` or Windows Registry keys.

</details>
